"""
Crash-proof NVIDIA NIM + Google Decisions Router:
  - Token-bucket rate limiter (default 28 RPM ceiling under NVIDIA's 40 RPM free limit)
  - Per-model circuit breaker with automatic role-chain failover
  - SQLite content-hash caching (`llm_cache` and `embeddings_cache`)
  - O(log N) recursive batch bisection when embeddings hit HTTP 422 content-safety false positives
  - PaddleOCR bounding-box -> reading-order line reconstruction + Multimodal VLM adapters
"""

from __future__ import annotations

import base64
import hashlib
import json
import math
import random
import re
import sqlite3
import threading
import time
import urllib.error
import urllib.request
from typing import Callable

from fathom.config import FathomConfig
from fathom.db import pack_vector_f32, unpack_vector_f32
from fathom.llm.registry import (
    AI_PADDLEOCR_URL,
    AI_RERANK_URL,
    EMBED_PRIMARY_MODEL,
    GEMINI_DECISIONS_URL,
    INTEGRATE_EMBED_URL,
    RERANK_PRIMARY_MODEL,
    RETIRED_OR_UNSTABLE_MODELS,
    ROLE_FALLBACK_CHAINS,
    ModelSpec,
    resolve_spec,
)

TransportFn = Callable[[str, dict[str, str], bytes, int], tuple[int, str]]


def _default_transport(url: str, headers: dict[str, str], body: bytes, timeout: int) -> tuple[int, str]:
    req = urllib.request.Request(url, data=body, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status, resp.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read().decode("utf-8", errors="replace")


class TokenBucket:
    """Thread-safe token bucket enforcing steady request pacing."""

    def __init__(self, rpm: float, clock: Callable[[], float] = time.monotonic, sleeper: Callable[[float], None] = time.sleep) -> None:
        self.rate_per_sec = max(0.05, rpm / 60.0)
        self.capacity = max(1.0, min(4.0, rpm / 10.0))
        self.tokens = self.capacity
        self.clock = clock
        self.sleeper = sleeper
        self.last_refill = self.clock()
        self._lock = threading.Lock()

    def acquire(self, cost: float = 1.0) -> float:
        waited = 0.0
        while True:
            with self._lock:
                now = self.clock()
                elapsed = max(0.0, now - self.last_refill)
                self.tokens = min(self.capacity, self.tokens + elapsed * self.rate_per_sec)
                self.last_refill = now
                if self.tokens >= cost:
                    self.tokens -= cost
                    return waited
                needed = (cost - self.tokens) / self.rate_per_sec
            self.sleeper(min(needed, 2.0))
            waited += min(needed, 2.0)


def strip_think_tags(text: str) -> str:
    cleaned = re.sub(r"<think>.*?</think>", "", text or "", flags=re.S | re.I)
    cleaned = re.sub(r"<think>.*$", "", cleaned, flags=re.S | re.I)
    return cleaned.strip()


def parse_json_object(raw: str) -> dict | None:
    cleaned = strip_think_tags(raw)
    fence = re.search(r"```(?:json)?\s*(\{.*\})\s*```", cleaned, flags=re.S)
    if fence:
        cleaned = fence.group(1)
    else:
        s, e = cleaned.find("{"), cleaned.rfind("}")
        if s != -1 and e > s:
            cleaned = cleaned[s : e + 1]
    try:
        obj = json.loads(cleaned)
        return obj if isinstance(obj, dict) else None
    except Exception:
        return None


def reconstruct_paddleocr_text(detections: list[dict], line_y_tol: float = 0.014) -> str:
    """
    Sort PaddleOCR bounding boxes into top-to-bottom, left-to-right lines.
    PaddleOCR returns normalized [0..1] or pixel vertices in `bounding_box.points`.
    """
    items: list[tuple[float, float, str]] = []
    for det in detections or []:
        pred = det.get("text_prediction") or {}
        txt = str(pred.get("text") or "").strip()
        if not txt:
            continue
        pts = (det.get("bounding_box") or {}).get("points") or []
        if pts and isinstance(pts[0], dict):
            xs = [float(p.get("x", 0.0)) for p in pts]
            ys = [float(p.get("y", 0.0)) for p in pts]
            y_mid = sum(ys) / len(ys)
            x_min = min(xs)
        else:
            y_mid, x_min = 0.0, 0.0
        items.append((y_mid, x_min, txt))

    if not items:
        return ""

    max_y = max(it[0] for it in items)
    tol = line_y_tol if max_y <= 1.5 else 14.0
    items.sort(key=lambda t: (t[0], t[1]))

    lines: list[list[tuple[float, str]]] = []
    line_ys: list[float] = []
    for y, x, txt in items:
        if lines and abs(y - line_ys[-1]) <= tol:
            lines[-1].append((x, txt))
        else:
            lines.append([(x, txt)])
            line_ys.append(y)

    rendered = []
    for line in lines:
        line.sort(key=lambda t: t[0])
        rendered.append("  ".join(tok for _, tok in line))
    return "\n".join(rendered)


class NIMRouter:
    """Unified, resilient gateway for NVIDIA Build NIMs + Google Decisions API."""

    def __init__(
        self,
        config: FathomConfig,
        conn: sqlite3.Connection | None = None,
        transport: TransportFn | None = None,
        sleeper: Callable[[float], None] = time.sleep,
    ) -> None:
        self.config = config
        self.conn = conn
        self.transport = transport or _default_transport
        self.sleeper = sleeper
        self.integrate_bucket = TokenBucket(config.nim_rpm_ceiling, sleeper=sleeper)
        self.ai_cv_bucket = TokenBucket(config.nim_rpm_ceiling, sleeper=sleeper)
        self._failure_counts: dict[str, int] = {}
        self._tripped_until: dict[str, float] = {}
        self.call_stats: dict[str, int] = {"cache_hits": 0, "api_calls": 0, "failovers": 0, "bisections": 0}

    def is_circuit_open(self, model_id: str) -> bool:
        until = self._tripped_until.get(model_id, 0.0)
        if until and time.monotonic() < until:
            return True
        if until:
            self._tripped_until.pop(model_id, None)
            self._failure_counts[model_id] = 0
        return False

    def _record_failure(self, model_id: str) -> None:
        cnt = self._failure_counts.get(model_id, 0) + 1
        self._failure_counts[model_id] = cnt
        if cnt >= 2:
            # Trip circuit breaker for 120s so remaining items don't stall
            self._tripped_until[model_id] = time.monotonic() + 120.0

    def _record_success(self, model_id: str) -> None:
        self._failure_counts[model_id] = 0
        self._tripped_until.pop(model_id, None)

    def _post_with_retry(
        self,
        url: str,
        headers: dict[str, str],
        payload: dict,
        timeout: int,
        bucket: TokenBucket,
    ) -> tuple[int, str]:
        raw_body = json.dumps(payload).encode("utf-8")
        max_attempts = self.config.nim_max_retries + 1
        last_status = -1
        last_body = ""
        for attempt in range(max_attempts):
            bucket.acquire(1.0)
            self.call_stats["api_calls"] += 1
            try:
                status, body = self.transport(url, headers, raw_body, timeout)
            except Exception as exc:
                status, body = -1, str(exc)
            last_status, last_body = status, body
            if status == 200:
                return status, body
            if status in (429, 500, 502, 503, 504, -1) and attempt < max_attempts - 1:
                backoff = (2.5 * (2**attempt)) + random.uniform(0.0, 0.5)
                self.sleeper(backoff)
                continue
            return status, body
        return last_status, last_body

    def chat_role(
        self,
        role: str,
        messages: list[dict],
        *,
        temperature: float = 0.15,
        max_tokens: int = 4096,
        json_mode: bool = True,
        exclude_family: str | None = None,
        use_cache: bool = True,
    ) -> tuple[str, ModelSpec]:
        """Execute chat completion across a role's verified fallback chain."""
        chain_keys = ROLE_FALLBACK_CHAINS.get(role)
        if not chain_keys:
            spec = resolve_spec(role)
            chain = [spec]
        else:
            chain = [resolve_spec(k) for k in chain_keys]

        if exclude_family:
            filtered = [s for s in chain if s.family != exclude_family]
            if not filtered:
                raise RuntimeError(f"No cross-family model available for role '{role}' excluding family '{exclude_family}'")
            chain = filtered

        last_err = ""
        for idx, spec in enumerate(chain):
            if self.is_circuit_open(spec.model_id):
                last_err = f"circuit_open:{spec.model_id}"
                continue
            try:
                content = self.chat_spec(
                    spec,
                    messages,
                    temperature=temperature,
                    max_tokens=max_tokens,
                    json_mode=json_mode,
                    use_cache=use_cache,
                )
                if idx > 0:
                    self.call_stats["failovers"] += 1
                return content, spec
            except RuntimeError as exc:
                last_err = str(exc)
                self._record_failure(spec.model_id)
                continue
        raise RuntimeError(f"All models failed for role '{role}': {last_err}")

    def chat_spec(
        self,
        spec: ModelSpec,
        messages: list[dict],
        *,
        temperature: float = 0.15,
        max_tokens: int = 4096,
        json_mode: bool = True,
        use_cache: bool = True,
    ) -> str:
        if spec.model_id in RETIRED_OR_UNSTABLE_MODELS:
            raise ValueError(RETIRED_OR_UNSTABLE_MODELS[spec.model_id])
        if not self.config.nvidia_api_key:
            raise RuntimeError("NVIDIA_API_KEY is required for NIM calls")

        cache_key = hashlib.sha256(
            json.dumps(
                {"m": spec.model_id, "j": json_mode, "t": temperature, "msgs": messages},
                sort_keys=True,
            ).encode("utf-8")
        ).hexdigest()

        if use_cache and self.conn is not None:
            row = self.conn.execute(
                "SELECT response_text FROM llm_cache WHERE cache_key = ?", (cache_key,)
            ).fetchone()
            if row and str(row[0]).strip():
                cached_txt = str(row[0])
                if not json_mode or parse_json_object(cached_txt) is not None:
                    self.call_stats["cache_hits"] += 1
                    return cached_txt

        payload: dict = {
            "model": spec.model_id,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
            **spec.extra_body,
        }
        if json_mode and spec.supports_json_object:
            payload["response_format"] = {"type": "json_object"}

        headers = {
            "Authorization": f"Bearer {self.config.nvidia_api_key}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        }
        status, body = self._post_with_retry(
            spec.endpoint_url, headers, payload, spec.default_timeout_sec, self.integrate_bucket
        )
        # Retry once without response_format if backend rejects json_object
        if status == 400 and json_mode and "response_format" in body:
            payload.pop("response_format", None)
            status, body = self._post_with_retry(
                spec.endpoint_url, headers, payload, spec.default_timeout_sec, self.integrate_bucket
            )

        if status != 200:
            raise RuntimeError(f"HTTP {status} from {spec.model_id}: {body[:240]}")

        parsed = json.loads(body)
        choice0 = (parsed.get("choices") or [{}])[0]
        finish_reason = choice0.get("finish_reason")
        content = strip_think_tags(choice0.get("message", {}).get("content") or "")
        if not content:
            raise RuntimeError(f"Empty content from {spec.model_id}")
        if json_mode and parse_json_object(content) is None:
            raise RuntimeError(f"Malformed or truncated JSON from {spec.model_id} (finish_reason={finish_reason})")

        self._record_success(spec.model_id)
        if use_cache and self.conn is not None:
            self.conn.execute(
                "INSERT OR REPLACE INTO llm_cache(cache_key, model, response_text, created_at) VALUES (?, ?, ?, ?)",
                (cache_key, spec.model_id, content, time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())),
            )
            self.conn.commit()
        return content

    def embed_passages(
        self,
        items: list[tuple[str, str]],
        *,
        model: str = EMBED_PRIMARY_MODEL,
        input_type: str = "passage",
        batch_size: int = 16,
    ) -> dict[str, list[float]]:
        """
        Batch-embed `(content_hash, text)` pairs with SQLite caching and
        O(log N) recursive bisection on HTTP 422 content-safety false positives.
        """
        results: dict[str, list[float]] = {}
        missing: list[tuple[str, str]] = []

        for chash, text in items:
            if self.conn is not None:
                row = self.conn.execute(
                    "SELECT vector_blob, vector_json FROM embeddings_cache WHERE content_hash = ? AND model = ?",
                    (chash, model),
                ).fetchone()
                if row:
                    self.call_stats["cache_hits"] += 1
                    if row[0] is not None:
                        results[chash] = list(unpack_vector_f32(bytes(row[0])))
                        continue
                    if row[1]:
                        results[chash] = json.loads(row[1])
                        continue
            missing.append((chash, text))

        if not missing:
            return results
        if not self.config.nvidia_api_key:
            raise RuntimeError("NVIDIA_API_KEY is required for embeddings")

        headers = {
            "Authorization": f"Bearer {self.config.nvidia_api_key}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        }

        def _embed_slice(batch: list[tuple[str, str]]) -> None:
            if not batch:
                return
            payload = {
                "model": model,
                "input": [txt[:2000] for _, txt in batch],
                "input_type": input_type,
                "encoding_format": "float",
            }
            status, body = self._post_with_retry(
                INTEGRATE_EMBED_URL, headers, payload, 45, self.integrate_bucket
            )
            if status == 200:
                data = json.loads(body).get("data") or []
                for obj in data:
                    chash, _ = batch[obj["index"]]
                    vec = obj["embedding"]
                    results[chash] = vec
                    if self.conn is not None:
                        self.conn.execute(
                            "INSERT OR REPLACE INTO embeddings_cache(content_hash, model, dim, vector_json, vector_blob) VALUES (?, ?, ?, '', ?)",
                            (chash, model, len(vec), pack_vector_f32(vec)),
                        )
                if self.conn is not None:
                    self.conn.commit()
                return

            if status in (400, 422, -1, 500, 502, 503, 504):
                if len(batch) == 1:
                    # Single offending passage: try shorter clean title/head slice once, else skip cleanly
                    chash, txt = batch[0]
                    short_payload = {
                        "model": model,
                        "input": [txt[:500]],
                        "input_type": input_type,
                        "encoding_format": "float",
                    }
                    st2, b2 = self._post_with_retry(
                        INTEGRATE_EMBED_URL, headers, short_payload, 30, self.integrate_bucket
                    )
                    if st2 == 200:
                        vec = json.loads(b2)["data"][0]["embedding"]
                        results[chash] = vec
                        if self.conn is not None:
                            self.conn.execute(
                                "INSERT OR REPLACE INTO embeddings_cache(content_hash, model, dim, vector_json, vector_blob) VALUES (?, ?, ?, '', ?)",
                                (chash, model, len(vec), pack_vector_f32(vec)),
                            )
                            self.conn.commit()
                    return
                self.call_stats["bisections"] += 1
                mid = len(batch) // 2
                _embed_slice(batch[:mid])
                _embed_slice(batch[mid:])
                return

            raise RuntimeError(f"Embedding HTTP {status}: {body[:220]}")

        for i in range(0, len(missing), batch_size):
            _embed_slice(missing[i : i + batch_size])

        return results

    def ocr_image_paddle(self, image_bytes: bytes, mime: str = "image/jpeg") -> str:
        """Run NVIDIA-hosted `baidu/paddleocr` on a rendered PDF page image (`~1.27s`)."""
        if not self.config.nvidia_api_key:
            raise RuntimeError("NVIDIA_API_KEY is required for PaddleOCR")
        b64 = base64.b64encode(image_bytes).decode("ascii")
        payload = {"input": [{"type": "image_url", "url": f"data:{mime};base64,{b64}"}]}
        headers = {
            "Authorization": f"Bearer {self.config.nvidia_api_key}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        }
        status, body = self._post_with_retry(AI_PADDLEOCR_URL, headers, payload, 35, self.ai_cv_bucket)
        if status != 200:
            raise RuntimeError(f"PaddleOCR HTTP {status}: {body[:200]}")
        dets = (json.loads(body).get("data") or [{}])[0].get("text_detections") or []
        return reconstruct_paddleocr_text(dets)

    def transcribe_page_vlm(self, image_bytes: bytes, mime: str = "image/jpeg", mode: str = "table") -> str:
        """
        Transcribe dense multi-column PDF tables or charts into verified Markdown.
        - `mode="fast"` -> `nemotron-3-nano-omni-30b-a3b-reasoning` (`~1.89s`)
        - `mode="table"` -> `nemotron-3.5-super-vl-120b-a12b` (`~4.87s`)
        """
        role = "table_vision" if mode == "table" else "fast_vision"
        b64 = base64.b64encode(image_bytes).decode("ascii")
        prompt = (
            "Transcribe all tables, chart labels, and prose on this research paper page into clean Markdown. "
            "Preserve every number, negative sign, decimal, standard error in parentheses, and footnote verbatim. "
            "Never invent values."
        )
        msgs = [
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": prompt},
                    {"type": "image_url", "image_url": {"url": f"data:{mime};base64,{b64}"}},
                ],
            }
        ]
        txt, _ = self.chat_role(role, msgs, temperature=0.0, max_tokens=2048, json_mode=False)
        return txt

    def rerank(
        self,
        query: str,
        passages: list[str],
        fallback_scores: list[float] | None = None,
    ) -> list[tuple[int, float]]:
        """Score passages via `nemotron-3.5-rerank-8b`; returns sorted `(original_idx, logit)`."""
        if not passages:
            return []
        if not self.config.nvidia_api_key:
            if fallback_scores:
                return sorted(enumerate(fallback_scores), key=lambda x: x[1], reverse=True)
            return [(i, 0.0) for i in range(len(passages))]

        payload = {
            "model": RERANK_PRIMARY_MODEL,
            "query": {"text": query[:1400]},
            "passages": [{"text": p[:1400]} for p in passages],
            "truncate": "END",
        }
        headers = {
            "Authorization": f"Bearer {self.config.nvidia_api_key}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        }
        status, body = self._post_with_retry(AI_RERANK_URL, headers, payload, 30, self.ai_cv_bucket)
        if status == 200:
            rankings = json.loads(body).get("rankings") or []
            out = [(int(r["index"]), float(r["logit"])) for r in rankings]
            out.sort(key=lambda x: x[1], reverse=True)
            return out
        if fallback_scores is not None:
            return sorted(enumerate(fallback_scores), key=lambda x: x[1], reverse=True)
        return [(i, 0.0) for i in range(len(passages))]

    def gemini_decisions(self, input_text: str, questions: dict, use_cache: bool = True) -> dict | None:
        """
        Call Google AI Studio `gemini-decision-1` (`0` output tokens, calibrated probabilities).
        Uses `x-goog-api-key` header (keeping API key out of URLs) and caches in `llm_cache`.
        """
        if not self.config.gemini_api_key:
            return None
        cache_key = hashlib.sha256(
            json.dumps({"m": "gemini-decision-1", "in": input_text[:24000], "q": questions}, sort_keys=True).encode("utf-8")
        ).hexdigest()
        if use_cache and self.conn is not None:
            row = self.conn.execute("SELECT response_text FROM llm_cache WHERE cache_key = ?", (cache_key,)).fetchone()
            if row and row[0]:
                self.call_stats["cache_hits"] += 1
                return json.loads(str(row[0]))

        payload = {
            "model": "gemini-decision-1",
            "input": input_text[:24000],
            "questions": questions,
        }
        headers = {
            "Content-Type": "application/json",
            "Accept": "application/json",
            "x-goog-api-key": self.config.gemini_api_key,
        }
        status, body = self._post_with_retry(GEMINI_DECISIONS_URL, headers, payload, 25, self.ai_cv_bucket)
        if status != 200:
            return None
        parsed = json.loads(body)
        if use_cache and self.conn is not None:
            self.conn.execute(
                "INSERT OR REPLACE INTO llm_cache(cache_key, model, response_text, created_at) VALUES (?, 'gemini-decision-1', ?, ?)",
                (cache_key, json.dumps(parsed), time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())),
            )
            self.conn.commit()
        return parsed


def cosine_similarity(a: list[float], b: list[float]) -> float:
    if len(a) != len(b):
        n = min(len(a), len(b))
        a = a[:n]
        b = b[:n]
    na = math.sqrt(math.sumprod(a, a))
    nb = math.sqrt(math.sumprod(b, b))
    return math.sumprod(a, b) / (na * nb) if na and nb else 0.0
