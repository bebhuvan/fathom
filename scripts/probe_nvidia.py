#!/usr/bin/env python3
"""Probe NVIDIA Build (`integrate.api.nvidia.com/v1`) for available models and basic chat readiness."""

from __future__ import annotations

import argparse
import json
import sys
import time
import urllib.error
import urllib.request
from collections import defaultdict

from env_util import require_nvidia_key

BASE_URL = "https://integrate.api.nvidia.com/v1"


def api_request(path: str, api_key: str, payload: dict | None = None, timeout: int = 30) -> tuple[int, dict, float]:
    url = f"{BASE_URL}{path}"
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Accept": "application/json",
    }
    if data is not None:
        headers["Content-Type"] = "application/json"

    req = urllib.request.Request(url, data=data, headers=headers, method="POST" if data else "GET")
    t0 = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = json.loads(resp.read().decode("utf-8"))
            return resp.status, body, time.perf_counter() - t0
    except urllib.error.HTTPError as exc:
        err_text = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"HTTP {exc.code} from {url}: {err_text[:400]}") from exc


def categorize_model(model_id: str) -> str:
    low = model_id.lower()
    if any(k in low for k in ("guard", "safety", "topic-control", "synthetic-video-detector")):
        return "guardrails_safety"
    if any(k in low for k in ("embed", "bge", "e5", "nvclip")):
        return "embeddings"
    if "rerank" in low:
        return "rerank"
    if any(k in low for k in ("parse", "ocr", "vision", "vlm", "neva", "vila", "cosmos-reason")):
        return "vision_or_parse"
    if any(k in low for k in ("parakeet", "canary", "whisper", "riva", "transcribe", "asr")):
        return "asr_speech"
    if any(k in low for k in ("nemotron", "deepseek", "qwen", "llama", "mistral", "gemma", "phi", "kimi", "glm", "minimax", "step-", "laguna", "ising")):
        return "chat_reasoning"
    return "other"


def main() -> int:
    parser = argparse.ArgumentParser(description="Inspect live NVIDIA Build models and test JSON completion.")
    parser.add_argument("--smoke-model", default="", help="Optional model ID to run a 1-prompt JSON smoke test.")
    parser.add_argument("--filter", default="", help="Only print models matching substring.")
    parser.add_argument("--save-json", default="", help="Optional path to save categorized model inventory JSON.")
    args = parser.parse_args()

    api_key = require_nvidia_key()
    print(f"Probing {BASE_URL}/models ...")
    _, data, elapsed = api_request("/models", api_key)
    models = sorted(item["id"] for item in data.get("data", []) if "id" in item)
    if args.filter:
        models = [m for m in models if args.filter.lower() in m.lower()]

    grouped: dict[str, list[str]] = defaultdict(list)
    for mid in models:
        grouped[categorize_model(mid)].append(mid)

    if args.save_json:
        from pathlib import Path
        out_path = Path(args.save_json)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(
            json.dumps({"total_models": len(models), "categories": dict(grouped), "all_models": models}, indent=2),
            encoding="utf-8",
        )
        print(f"Saved model catalog to {out_path}")

    print(f"Found {len(models)} models in {elapsed:.2f}s:\n")
    for group in ("chat_reasoning", "embeddings", "rerank", "vision_or_parse", "asr_speech", "guardrails_safety", "other"):
        items = grouped.get(group, [])
        if not items:
            continue
        print(f"== {group} ({len(items)}) ==")
        for m in items:
            print(f"  - {m}")
        print()

    smoke_model = args.smoke_model or next(
        (m for m in grouped["chat_reasoning"] if "nemotron-3.5-lightning" in m.lower() or "nemotron-3.5-bolt" in m.lower()),
        next((m for m in grouped["chat_reasoning"] if "nemotron" in m.lower()), grouped["chat_reasoning"][0] if grouped["chat_reasoning"] else ""),
    )
    if smoke_model:
        print(f"Running JSON smoke test on `{smoke_model}` ...")
        _, chat, lat = api_request(
            "/chat/completions",
            api_key,
            payload={
                "model": smoke_model,
                "messages": [
                    {"role": "system", "content": "Return strict JSON only: {\"ok\": true, \"note\": \"...\"}"},
                    {"role": "user", "content": "Confirm readiness in <= 8 words."},
                ],
                "temperature": 0.0,
                "max_tokens": 100,
            },
        )
        content = chat["choices"][0]["message"]["content"]
        print(f"Smoke test passed in {lat:.2f}s -> {content.strip()}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
