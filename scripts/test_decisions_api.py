#!/usr/bin/env python3
"""
Test Google AI Studio's Decisions API (`gemini-decision-1` over `POST /v1beta/decisions`)
using pure Python 3 stdlib (zero pip dependencies required).

Modes:
  --mode curate  : Score every source in a sample packet on originality, India link,
                   half-life (`pulse` | `arc` | `lindy`), and 0-3 information gain.
  --mode critic  : Grade a Desk Synthesis draft against the source packet on grounding,
                   multi-source synthesis, zero AI slop, and 0-3 editorial quality.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

from env_util import ROOT_DIR, require_gemini_key

DECISIONS_URL = "https://generativelanguage.googleapis.com/v1beta/decisions"
DEFAULT_PACKET = ROOT_DIR / "data" / "sample_packets" / "packet_01_trade_india.json"

DEFAULT_DRAFT = (
    "US tariffs on Chinese final goods lifted third-country electronics exports by 19.4%, "
    "yet Chinese intermediate content embedded in those shipments rose from 14.2% to 27.8% [1]. "
    "India illustrates this paradox: electronics exports crossed USD 34.6 billion even as East Asian "
    "component imports climbed 16.8%, keeping the bilateral trade deficit with China above USD 88 billion [2]. "
    "As trade agreements tighten cumulative regional value content thresholds from 35% to 50%, "
    "assembly-heavy hubs face margin compression unless domestic sub-tier suppliers co-locate within two years [3], "
    "a shift currently hindered in India by inverted input duties and slow bonded-repair customs [4]. "
    "This view breaks if rules-of-origin audits remain loosely enforced or India's component ecosystem scales rapidly."
)


def call_decisions(api_key: str, input_text: str, questions: dict) -> tuple[dict, float]:
    payload = {
        "model": "gemini-decision-1",
        "input": input_text,
        "questions": questions,
    }
    req = urllib.request.Request(
        DECISIONS_URL,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "x-goog-api-key": api_key,
            "Content-Type": "application/json",
            "Accept": "application/json",
        },
        method="POST",
    )
    t0 = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return json.loads(resp.read().decode("utf-8")), time.perf_counter() - t0
    except urllib.error.HTTPError as exc:
        err = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"HTTP {exc.code} from Decisions API: {err[:400]}") from exc


def run_curate(api_key: str, packet: dict) -> None:
    questions = {
        "is_primary_or_original": {
            "type": "noul",
            "instructions": "Does this item present primary data, original empirical research, or first-hand policy/operational reporting?",
            "criteria": {
                "true_description": "Working paper, central bank bulletin, primary customs/trade stats, or original analytical mechanism.",
                "false_description": "PR announcement, superficial news rewrite, or unsupported opinion.",
            },
        },
        "has_india_transmission": {
            "type": "noul",
            "instructions": "Does this piece establish a concrete causal link to India's economy, supply chains, policy, or institutions?",
            "criteria": {
                "true_description": "Mentions or structurally affects Indian trade, policy, regulation, or industry.",
                "false_description": "No meaningful causal connection to India.",
            },
        },
        "half_life": {
            "type": "choice",
            "instructions": "What is the expected useful analytical shelf-life of this piece?",
            "criteria": {
                "pulse": "Short-lived breaking update relevant mainly for 48 hours.",
                "arc": "Part of a multi-week or multi-month unfolding policy/macro trajectory.",
                "lindy": "Durable structural mechanism or research relevant for 1+ years.",
            },
        },
        "information_gain": {
            "type": "score",
            "instructions": "Rate the empirical information density and analytical novelty of this piece.",
            "criteria": [
                "Pure PR, fluff, or stale rehash",
                "Competent summary with minor new framing",
                "Strong empirical figures or sharp non-obvious mechanism",
                "High-value primary data or paradigm-challenging empirical finding",
            ],
        },
    }

    print(f"=== Decisions API: Curate Sieve (`gemini-decision-1`) on {packet['packet_id']} ===\n")
    for s in packet["sources"]:
        doc = f"Source: {s['source_name']} ({s['pedigree']})\nTitle: {s['title']}\nDate: {s['date']}\n\n{s['text']}"
        res, lat = call_decisions(api_key, doc, questions)
        ans = res.get("answers", {})
        print(f"[{s['idx']}] {s['source_name']} ({lat:.2f}s | usage={res.get('usage', {})})")
        print(f"    is_primary_or_original : p={ans['is_primary_or_original']['noul']:.3f} (conf={ans['is_primary_or_original']['confidence']:.3f})")
        print(f"    has_india_transmission : p={ans['has_india_transmission']['noul']:.3f}")
        print(f"    half_life              : {ans['half_life']['choice']} {ans['half_life']['probabilities']}")
        print(f"    information_gain       : {ans['information_gain']['score']:.2f}/3.00")


def run_critic(api_key: str, packet: dict, draft: str) -> None:
    packet_text = "\n\n".join(
        f"[{s['idx']}] {s['source_name']} ({s['pedigree']}): {s['title']}\n{s['text']}"
        for s in packet["sources"]
    )
    combined_input = f"SOURCE PACKET:\n{packet_text}\n\n---\nDESK SYNTHESIS DRAFT:\n{draft}"

    questions = {
        "all_numbers_grounded": {
            "type": "noul",
            "instructions": "Is every figure, percentage, and factual claim in the DESK SYNTHESIS DRAFT directly supported by the SOURCE PACKET?",
            "criteria": {
                "true_description": "All numbers and causal claims trace faithfully to the cited sources.",
                "false_description": "Contains any hallucinated number, misattributed stat, or unsupported leap.",
            },
        },
        "multi_source_synthesis": {
            "type": "noul",
            "instructions": "Does the draft synthesize tensions across at least 2 distinct sources rather than summarizing only 1 source?",
        },
        "zero_ai_slop": {
            "type": "noul",
            "instructions": "Is the prose crisp, analytical, and free of corporate filler or empty hype phrases?",
            "criteria": {
                "true_description": "Tight FT Lex / Economist style prose.",
                "false_description": "Contains throat-clearing, buzzwords, or vague filler.",
            },
        },
        "editorial_quality": {
            "type": "score",
            "instructions": "Grade the overall editorial utility of the draft for a busy macro/tech reader.",
            "criteria": [
                "Unusable or inaccurate",
                "Generic summary, low insight",
                "Accurate and concise multi-source synthesis",
                "Sharp, verifiable, high-signal intelligence with clear falsifier",
            ],
        },
    }

    print(f"=== Decisions API: Calibrated Critic (`gemini-decision-1`) ===\n")
    res, lat = call_decisions(api_key, combined_input, questions)
    ans = res.get("answers", {})
    print(f"Latency: {lat:.2f}s | Usage: {res.get('usage', {})}")
    print(json.dumps(ans, indent=2))


def main() -> int:
    parser = argparse.ArgumentParser(description="Test Google AI Studio Decisions API (gemini-decision-1).")
    parser.add_argument("--mode", choices=("curate", "critic", "both"), default="both")
    parser.add_argument("--packet", type=Path, default=DEFAULT_PACKET)
    parser.add_argument("--draft-file", type=Path, default=None)
    args = parser.parse_args()

    api_key = require_gemini_key()
    packet = json.loads(args.packet.read_text(encoding="utf-8"))
    draft = args.draft_file.read_text(encoding="utf-8") if args.draft_file else DEFAULT_DRAFT

    if args.mode in ("curate", "both"):
        run_curate(api_key, packet)
    if args.mode in ("critic", "both"):
        if args.mode == "both":
            print()
        run_critic(api_key, packet, draft)
    return 0


if __name__ == "__main__":
    sys.exit(main())
