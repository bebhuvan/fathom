#!/usr/bin/env python3
"""
Systematically probe all chat/reasoning models in `data/nvidia_models_live.json`
using per-family parameter recipes (inspired by V2 Palimpsest Rebuild):
  - nvidia/nemotron-3* : chat_template_kwargs={"enable_thinking": False} (plain for bolt-e4b)
  - minimaxai/*        : reasoning_effort="low"
  - z-ai/glm-*         : reasoning_effort="low" (fallback: enable_thinking=False)
  - others             : reasoning_effort="low" (fallback: plain payload on HTTP 400)

Saves empirical compatibility matrix to `data/nvidia_diversity_matrix.json`.
"""

from __future__ import annotations

import json
import re
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

from env_util import ROOT_DIR, require_nvidia_key

BASE_URL = "https://integrate.api.nvidia.com/v1/chat/completions"
LIVE_CATALOG = ROOT_DIR / "data" / "nvidia_models_live.json"
OUT_MATRIX = ROOT_DIR / "data" / "nvidia_diversity_matrix.json"

NEMOTRON_THINKING_RE = re.compile(r"^nvidia/nemotron-3(?:\.5)?-", re.I)


def build_candidate_configs(model_id: str) -> list[tuple[str, dict]]:
    if "bolt-e4b" in model_id.lower():
        return [("plain", {})]
    if NEMOTRON_THINKING_RE.match(model_id):
        return [("enable_thinking=false", {"chat_template_kwargs": {"enable_thinking": False}})]
    if model_id.startswith("minimaxai/"):
        return [
            ("reasoning_effort=low", {"reasoning_effort": "low"}),
            ("plain", {}),
        ]
    if model_id.startswith("z-ai/"):
        return [
            ("reasoning_effort=low", {"reasoning_effort": "low"}),
            ("enable_thinking=false", {"chat_template_kwargs": {"enable_thinking": False}}),
            ("plain", {}),
        ]
    return [
        ("reasoning_effort=low", {"reasoning_effort": "low"}),
        ("plain", {}),
    ]


def extract_json_ok(text: str) -> bool:
    cleaned = re.sub(r"<think>.*?</think>", "", text, flags=re.S | re.I).strip()
    m = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", cleaned, re.S)
    if m:
        cleaned = m.group(1)
    else:
        s, e = cleaned.find("{"), cleaned.rfind("}")
        if s != -1 and e > s:
            cleaned = cleaned[s : e + 1]
    try:
        obj = json.loads(cleaned)
        return isinstance(obj, dict) and "ok" in obj
    except Exception:
        return False


def probe_one(api_key: str, model_id: str) -> dict:
    messages = [
        {
            "role": "system",
            "content": 'Return ONLY valid JSON: {"ok": true, "model_note": "brief 5-word note"}.',
        },
        {
            "role": "user",
            "content": "Summarize why Indian component suppliers lag final assembly in 5 words inside model_note.",
        },
    ]

    last_result: dict = {"model": model_id, "working": False}
    for label, extra in build_candidate_configs(model_id):
        payload = {
            "model": model_id,
            "messages": messages,
            "temperature": 0.2,
            "max_tokens": 1024,
            **extra,
        }
        req = urllib.request.Request(
            BASE_URL,
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
                "Accept": "application/json",
            },
            method="POST",
        )
        t0 = time.perf_counter()
        try:
            with urllib.request.urlopen(req, timeout=40) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                lat = round(time.perf_counter() - t0, 2)
                choice = data["choices"][0]
                msg = choice["message"]
                content = msg.get("content") or ""
                reasoning = msg.get("reasoning_content") or ""
                json_ok = extract_json_ok(content)
                res = {
                    "model": model_id,
                    "working": len(content.strip()) > 0,
                    "http_status": resp.status,
                    "param_recipe": label,
                    "extra_params": extra,
                    "latency_s": lat,
                    "finish_reason": choice.get("finish_reason"),
                    "content_len": len(content),
                    "reasoning_len": len(reasoning),
                    "json_ok": json_ok,
                    "sample": content.strip()[:140],
                }
                if res["working"]:
                    return res
                last_result = res
        except urllib.error.HTTPError as exc:
            lat = round(time.perf_counter() - t0, 2)
            err_body = exc.read().decode("utf-8", errors="replace")[:200]
            last_result = {
                "model": model_id,
                "working": False,
                "http_status": exc.code,
                "param_recipe": label,
                "latency_s": lat,
                "error": err_body,
            }
            if exc.code == 404:
                return last_result
        except Exception as exc:
            lat = round(time.perf_counter() - t0, 2)
            last_result = {
                "model": model_id,
                "working": False,
                "http_status": None,
                "param_recipe": label,
                "latency_s": lat,
                "error": str(exc)[:200],
            }
        time.sleep(1.0)
    return last_result


def main() -> int:
    api_key = require_nvidia_key()
    catalog = json.loads(LIVE_CATALOG.read_text(encoding="utf-8"))
    models = catalog.get("categories", {}).get("chat_reasoning", [])

    results = []
    for mid in models:
        print(f"Probing {mid} ...", flush=True)
        res = probe_one(api_key, mid)
        results.append(res)
        status = "OK" if res.get("working") else "FAIL"
        print(
            f"  [{status}] status={res.get('http_status')} recipe={res.get('param_recipe')} "
            f"lat={res.get('latency_s')}s json={res.get('json_ok')} clen={res.get('content_len')} "
            f"rlen={res.get('reasoning_len')} err={res.get('error', '')[:80]}"
        )
        time.sleep(1.5)

    OUT_MATRIX.write_text(
        json.dumps(
            {
                "probed_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                "total_tested": len(results),
                "working_count": sum(1 for r in results if r.get("working")),
                "results": results,
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    print(f"\nSaved diversity matrix to {OUT_MATRIX}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
