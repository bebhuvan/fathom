#!/usr/bin/env python3
"""
Race multiple NVIDIA Build models on:
  1. Verbatim-grounded receipt extraction (substring check against packet sources)
  2. Rubric-constrained Packet Editorializing (citations, word count, zero banned slop)
  3. Cross-family Critic evaluation

Outputs a readable comparison report to `runs/race_results.md`.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

from env_util import ROOT_DIR, require_nvidia_key

BASE_URL = "https://integrate.api.nvidia.com/v1"
DEFAULT_PACKET = ROOT_DIR / "data" / "sample_packets" / "packet_01_trade_india.json"
DEFAULT_OUT = ROOT_DIR / "runs" / "race_results.md"

BANNED_SLOP = [
    "underscores",
    "delve",
    "tapestry",
    "navigating",
    "pivotal",
    "double-edged sword",
    "only time will tell",
    "in an increasingly",
    "landscape",
    "testament to",
    "paradigm shift",
    "game-changer",
    "amidst growing",
    "sheds light on",
    "raises important questions",
]


def strip_think_tags(text: str) -> str:
    """Remove <think>...</think> reasoning blocks before JSON/prose scoring."""
    cleaned = re.sub(r"<think>.*?</think>", "", text, flags=re.S | re.I)
    # Handle truncated unclosed <think> if model ran out of tokens while thinking
    cleaned = re.sub(r"<think>.*$", "", cleaned, flags=re.S | re.I)
    return cleaned.strip()


def build_model_extra(model: str) -> dict:
    """Apply empirical per-family parameter recipes (from probe_diversity.py & Palimpsest V2)."""
    if "bolt-e4b" in model.lower():
        return {}
    if re.match(r"^nvidia/nemotron-3(?:\.5)?-", model, re.I):
        return {"chat_template_kwargs": {"enable_thinking": False}}
    if model.startswith(("minimaxai/", "mistralai/", "stepfun-ai/", "poolside/", "nvidia/ising-")):
        return {"reasoning_effort": "low"}
    return {}


def call_chat(
    api_key: str,
    model: str,
    system_prompt: str,
    user_prompt: str,
    max_tokens: int = 2048,
    json_mode: bool = False,
) -> tuple[str, float]:
    url = f"{BASE_URL}/chat/completions"
    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        "temperature": 0.2,
        "max_tokens": max_tokens,
        **build_model_extra(model),
    }
    if json_mode:
        payload["response_format"] = {"type": "json_object"}

    def _do_post(body: dict) -> tuple[str, float]:
        req = urllib.request.Request(
            url,
            data=json.dumps(body).encode("utf-8"),
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
                "Accept": "application/json",
            },
            method="POST",
        )
        t0 = time.perf_counter()
        with urllib.request.urlopen(req, timeout=90) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            msg = data["choices"][0]["message"]
            raw = msg.get("content") or ""
            return strip_think_tags(raw), time.perf_counter() - t0

    try:
        return _do_post(payload)
    except urllib.error.HTTPError as exc:
        err_body = exc.read().decode("utf-8", errors="replace")
        if exc.code == 400 and json_mode and "response_format" in err_body:
            payload.pop("response_format", None)
            try:
                return _do_post(payload)
            except urllib.error.HTTPError as exc2:
                err_body = exc2.read().decode("utf-8", errors="replace")
                raise RuntimeError(f"HTTP {exc2.code}: {err_body[:300]}") from exc2
        raise RuntimeError(f"HTTP {exc.code}: {err_body[:300]}") from exc


def extract_json_block(raw: str) -> dict | None:
    cleaned = raw.strip()
    m = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", cleaned, re.S)
    if m:
        cleaned = m.group(1)
    else:
        start = cleaned.find("{")
        end = cleaned.rfind("}")
        if start != -1 and end > start:
            cleaned = cleaned[start : end + 1]
    try:
        return json.loads(cleaned)
    except Exception:
        return None


def normalize_ws(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip().lower()


def verify_receipt_grounding(receipts: list[dict], source_texts: dict[int, str]) -> tuple[int, int]:
    grounded = 0
    total = 0
    for r in receipts:
        if not isinstance(r, dict):
            continue
        total += 1
        idx = r.get("source_idx")
        quote = normalize_ws(str(r.get("verbatim_quote", "")))
        haystack = normalize_ws(source_texts.get(idx, "")) if isinstance(idx, int) else ""
        if quote and len(quote) >= 20 and quote in haystack:
            grounded += 1
    return grounded, total


def score_editorial(text: str, num_sources: int) -> dict:
    words = len(re.findall(r"\b\w+\b", text))
    cites = sorted({int(c) for c in re.findall(r"\[(\d+)\]", text) if 1 <= int(c) <= num_sources})
    low = text.lower()
    slop_hits = [w for w in BANNED_SLOP if w in low]
    return {
        "words": words,
        "distinct_citations": cites,
        "citation_count": len(cites),
        "slop_hits": slop_hits,
    }


def format_packet_prompt(packet: dict) -> str:
    blocks = [f"TOPIC: {packet['topic']}\n"]
    for s in packet["sources"]:
        blocks.append(
            f"[{s['idx']}] ({s['pedigree']} | {s['source_name']} | {s['date']})\n"
            f"Title: {s['title']}\n"
            f"Text: {s['text']}\n"
        )
    return "\n".join(blocks)


def discover_default_models(api_key: str) -> list[str]:
    req = urllib.request.Request(
        f"{BASE_URL}/models",
        headers={"Authorization": f"Bearer {api_key}", "Accept": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        ids = [x["id"] for x in json.loads(resp.read().decode("utf-8")).get("data", [])]
    preferred_prefixes = ("nvidia/", "deepseek-ai/", "qwen/", "meta/", "mistralai/")
    picked: list[str] = []
    for pref in preferred_prefixes:
        for mid in sorted(ids):
            low = mid.lower()
            if low.startswith(pref) and not any(x in low for x in ("embed", "rerank", "parse", "guard", "safety", "vision")):
                picked.append(mid)
                break
    return picked[:4]


def main() -> int:
    parser = argparse.ArgumentParser(description="Race NVIDIA Build models on Fathom's curation & synthesis rubric.")
    parser.add_argument("--packet", type=Path, default=DEFAULT_PACKET)
    parser.add_argument("--models", nargs="+", default=[], help="Model IDs to race (auto-selects 4 families if omitted).")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    args = parser.parse_args()

    api_key = require_nvidia_key()
    packet = json.loads(args.packet.read_text(encoding="utf-8"))
    source_texts = {s["idx"]: s["text"] for s in packet["sources"]}
    packet_prompt = format_packet_prompt(packet)

    models = args.models or discover_default_models(api_key)
    if not models:
        raise SystemExit("No chat models discovered; pass --models explicitly.")

    extract_sys = (
        "You are a precision research clerk. Given numbered sources [1]..[N], return ONLY valid JSON:\n"
        "{\"receipts\": [{\"source_idx\": 1, \"buried_claim\": \"...\", \"verbatim_quote\": \"exact quote copied verbatim\", \"india_link\": \"... or null\"}]}\n"
        "Rule: verbatim_quote MUST appear word-for-word inside that source's Text."
    )
    editorial_sys = (
        "You are an editor for Fathom, an analytical intelligence ledger modeled on FT Lex and The Economist.\n"
        "Write ONE tight, disclosed Desk Synthesis paragraph (5-6 sentences, NO bullet lists, NO headings) using ONLY the numbered packet sources.\n"
        "Structure (4 moves):\n"
        "1) The Shift (1-2 sentences, concrete point upfront).\n"
        "2) The Mechanism & Tension (show how sources interact, cite [1], [2], etc. on every factual claim).\n"
        "3) The India/Macro Transmission (grounded strictly in the packet).\n"
        "4) What Breaks This View (1 sentence naming the falsifier or blind spot).\n"
        f"NEVER use these words/phrases: {', '.join(BANNED_SLOP)}."
    )

    report_lines = [
        f"# Fathom Model Race Report",
        f"- **Packet:** `{packet['packet_id']}` — {packet['topic']}",
        f"- **Models tested:** {', '.join(f'`{m}`' for m in models)}\n",
    ]

    for model in models:
        print(f"Racing `{model}` ...")
        report_lines.append(f"## `{model}`")

        try:
            raw_ext, lat_ext = call_chat(api_key, model, extract_sys, packet_prompt, max_tokens=2048, json_mode=True)
            parsed = extract_json_block(raw_ext)
            receipts = parsed.get("receipts", []) if isinstance(parsed, dict) else []
            grounded, total = verify_receipt_grounding(receipts, source_texts)
            report_lines.append(
                f"- **Extraction:** JSON valid=`{parsed is not None}` | Verbatim grounded=`{grounded}/{total}` | Latency=`{lat_ext:.2f}s`"
            )
        except Exception as exc:
            report_lines.append(f"- **Extraction Error:** `{exc}`")
        time.sleep(2.0)

        desk_note = ""
        try:
            desk_note, lat_ed = call_chat(api_key, model, editorial_sys, packet_prompt, max_tokens=1500)
            ed_metrics = score_editorial(desk_note, len(packet["sources"]))
            report_lines.append(
                f"- **Editorial:** Words=`{ed_metrics['words']}` (target 5-6 sentences) | Citations=`{ed_metrics['distinct_citations']}` | Slop hits=`{ed_metrics['slop_hits']}` | Latency=`{lat_ed:.2f}s`"
            )
        except Exception as exc:
            report_lines.append(f"- **Editorial Error:** `{exc}`")
        time.sleep(2.0)

        critic_model = next((m for m in models if m.split("/")[0] != model.split("/")[0]), model)
        if desk_note.strip():
            try:
                critic_sys = (
                    "You are a hostile copy-editor grading an editorial draft against its source packet.\n"
                    "Return ONLY valid JSON: "
                    "{\"verdict\": \"PASS|REVISE|REJECT\", \"all_numbers_grounded\": true/false, "
                    "\"true_multi_source_synthesis\": true/false, \"zero_ai_slop\": true/false, "
                    "\"explicit_uncertainty_present\": true/false, \"surgical_fix\": \"...\"}"
                )
                critic_user = f"{packet_prompt}\n\n---\nDRAFT TO GRADE:\n{desk_note}\n"
                raw_crit, lat_crit = call_chat(api_key, critic_model, critic_sys, critic_user, max_tokens=1500, json_mode=True)
                crit_json = extract_json_block(raw_crit) or {"raw": raw_crit[:200]}
                report_lines.append(
                    f"- **Cross-Family Critic (`{critic_model}`):** `{json.dumps(crit_json)}` | Latency=`{lat_crit:.2f}s`"
                )
            except Exception as exc:
                report_lines.append(f"- **Critic Error (`{critic_model}`):** `{exc}`")
            time.sleep(2.0)
        else:
            report_lines.append(f"- **Cross-Family Critic (`{critic_model}`):** Skipped (empty editorial draft)")

        report_lines.extend([
            "\n**Desk Synthesis Draft:**\n",
            f"> {desk_note.strip().replace(chr(10), ' ')}\n",
        ])

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text("\n".join(report_lines), encoding="utf-8")
    print(f"\nSaved race report to: {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
