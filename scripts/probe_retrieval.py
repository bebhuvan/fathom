#!/usr/bin/env python3
"""
Live-test NVIDIA Build Embeddings (`integrate.api.nvidia.com/v1/embeddings`)
and NeMo Retriever Reranking (`ai.api.nvidia.com/v1/retrieval/...`) against
`data/sample_packets/packet_01_trade_india.json`.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

from env_util import ROOT_DIR, require_nvidia_key

EMBED_URL = "https://integrate.api.nvidia.com/v1/embeddings"
DEFAULT_PACKET = ROOT_DIR / "data" / "sample_packets" / "packet_01_trade_india.json"

DEFAULT_QUERY = (
    "How do US and EU rules of origin expose India's PLI electronics assembly "
    "to rising Chinese intermediate component imports?"
)

RERANK_CANDIDATES = [
    (
        "https://ai.api.nvidia.com/v1/retrieval/nvidia/nemotron-3.5-rerank-8b/reranking",
        "nvidia/nemotron-3.5-rerank-8b",
    ),
    (
        "https://ai.api.nvidia.com/v1/retrieval/nvidia/llama-3.2-nv-rerankqa-1b-v2/reranking",
        "nvidia/llama-3.2-nv-rerankqa-1b-v2",
    ),
    (
        "https://ai.api.nvidia.com/v1/retrieval/nvidia/reranking",
        "nvidia/llama-3.2-nemoretriever-500m-rerank-v2",
    ),
    (
        "https://ai.api.nvidia.com/v1/retrieval/nvidia/nv-rerankqa-mistral-4b-v3/reranking",
        "nvidia/nv-rerankqa-mistral-4b-v3",
    ),
]


def post_json(url: str, api_key: str, payload: dict, timeout: int = 30) -> tuple[dict, float]:
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        },
        method="POST",
    )
    t0 = time.perf_counter()
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8")), time.perf_counter() - t0


def cosine(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    return dot / (na * nb) if na and nb else 0.0


def main() -> int:
    parser = argparse.ArgumentParser(description="Probe NVIDIA Build embeddings and reranker endpoints.")
    parser.add_argument("--embed-model", default="nvidia/nemotron-3.5-embed-8b")
    parser.add_argument("--packet", type=Path, default=DEFAULT_PACKET)
    parser.add_argument("--query", default=DEFAULT_QUERY)
    args = parser.parse_args()

    api_key = require_nvidia_key()
    packet = json.loads(args.packet.read_text(encoding="utf-8"))
    passages = [f"{s['title']}. {s['text']}" for s in packet["sources"]]

    print(f"1) Testing Embeddings: `{args.embed_model}` at {EMBED_URL}")
    p_resp, p_lat = post_json(
        EMBED_URL,
        api_key,
        {
            "model": args.embed_model,
            "input": passages,
            "input_type": "passage",
            "encoding_format": "float",
        },
    )
    p_vecs = [item["embedding"] for item in sorted(p_resp["data"], key=lambda x: x["index"])]

    q_resp, q_lat = post_json(
        EMBED_URL,
        api_key,
        {
            "model": args.embed_model,
            "input": [args.query],
            "input_type": "query",
            "encoding_format": "float",
        },
    )
    q_vec = q_resp["data"][0]["embedding"]

    print(f"   Vector dim={len(q_vec)} | passage_batch={p_lat:.2f}s | query={q_lat:.2f}s")
    sims = sorted(
        [(cosine(q_vec, v), packet["sources"][i]["idx"], packet["sources"][i]["source_name"]) for i, v in enumerate(p_vecs)],
        reverse=True,
    )
    for score, idx, name in sims:
        print(f"   cos={score:.4f} | [{idx}] {name}")

    print("\n2) Probing NeMo Retriever Reranker endpoints:")
    rerank_ok = False
    for url, model in RERANK_CANDIDATES:
        try:
            r_resp, r_lat = post_json(
                url,
                api_key,
                {
                    "model": model,
                    "query": {"text": args.query},
                    "passages": [{"text": p} for p in passages],
                    "truncate": "END",
                },
            )
            rankings = r_resp.get("rankings", [])
            print(f"   [OK] {model} @ {url} ({r_lat:.2f}s)")
            for item in rankings:
                s = packet["sources"][item["index"]]
                print(f"        logit={item['logit']:+.4f} | [{s['idx']}] {s['source_name']}")
            rerank_ok = True
            break
        except urllib.error.HTTPError as exc:
            err = exc.read().decode("utf-8", errors="replace")[:160]
            print(f"   [HTTP {exc.code}] {model} @ {url} -> {err}")
        except Exception as exc:
            print(f"   [ERR] {model} @ {url} -> {exc}")

    return 0 if rerank_ok else 1


if __name__ == "__main__":
    sys.exit(main())
