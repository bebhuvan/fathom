#!/usr/bin/env python3
"""
Signal, Embedding, Reranking & Packet Assembly engine for Fathom Edition Zero.

Reads non-noise items from `data/fathom.db`:
  1. Batch-embeds items using `nvidia/nemotron-3.5-embed-8b` (cached in SQLite `embeddings_cache`).
  2. Computes Outbound-Link Convergence (external URLs cited by >= 2 distinct curated sources).
  3. Computes Cross-Tier Resonance (cosine similarity pairing Tier-1 institutions with Tier-2/3
     indie voices or distinct-geography institutions), verified via `nvidia/nemotron-3.5-rerank-8b`.
  4. Identifies Disproportionate Silence ("Paper to Pulse": high-density Tier-1 drops with low
     blog chatter) and Indie Long Reads (high length x empirical/conceptual depth).

Outputs `runs/packets_edition_zero.json`.
"""

from __future__ import annotations

import json
import math
import sqlite3
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import defaultdict
from pathlib import Path

from env_util import ROOT_DIR, require_nvidia_key

DB_PATH = ROOT_DIR / "data" / "fathom.db"
OUT_PACKETS = ROOT_DIR / "runs" / "packets_edition_zero.json"

EMBED_URL = "https://integrate.api.nvidia.com/v1/embeddings"
EMBED_MODEL = "nvidia/nemotron-3.5-embed-8b"
RERANK_URL = "https://ai.api.nvidia.com/v1/retrieval/nvidia/nemotron-3.5-rerank-8b/reranking"
RERANK_MODEL = "nvidia/nemotron-3.5-rerank-8b"


def post_json_retry(url: str, api_key: str, payload: dict, timeout: int = 45) -> dict:
    data = json.dumps(payload).encode("utf-8")
    for attempt in range(4):
        req = urllib.request.Request(
            url,
            data=data,
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
                "Accept": "application/json",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            body = exc.read().decode("utf-8", errors="replace")
            if exc.code in (429, 500, 502, 503, 504) and attempt < 3:
                wait = 3.0 * (attempt + 1)
                print(f"  [retry {attempt+1}] HTTP {exc.code}, sleeping {wait:.1f}s ...", flush=True)
                time.sleep(wait)
                continue
            raise RuntimeError(f"HTTP {exc.code} from {url}: {body[:300]}") from exc
    raise RuntimeError(f"Exhausted retries for {url}")


def cosine(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    return dot / (na * nb) if na and nb else 0.0


def load_candidate_items(conn: sqlite3.Connection) -> tuple[list[dict], list[dict]]:
    rows = conn.execute(
        """
        SELECT i.id, i.source_id, i.title, i.url, i.canonical_url, i.published_at,
               i.clean_text, i.char_len, i.numeric_density, i.outbound_links_json, i.content_hash,
               s.name, s.tier, s.pedigree, s.region, s.beat
        FROM items i
        JOIN sources s ON i.source_id = s.id
        WHERE i.noise_filtered = 0
        ORDER BY i.published_at DESC, i.char_len DESC
        """
    ).fetchall()

    all_items: list[dict] = []
    for r in rows:
        all_items.append({
            "id": r[0],
            "source_id": r[1],
            "title": r[2],
            "url": r[3],
            "canonical_url": r[4],
            "published_at": r[5],
            "clean_text": r[6],
            "char_len": r[7],
            "numeric_density": r[8],
            "outbound_links": json.loads(r[9] or "[]"),
            "content_hash": r[10],
            "source_name": r[11],
            "tier": r[12],
            "pedigree": r[13],
            "region": r[14],
            "beat": r[15],
        })

    # Rank per-source by depth + Tier-1 prior (up to 3 items per active source across ALL active sources)
    by_src: dict[str, list[dict]] = defaultdict(list)
    for it in all_items:
        by_src[it["source_id"]].append(it)

    selected: list[dict] = []
    for sid, src_items in by_src.items():
        src_items.sort(
            key=lambda x: min(x["char_len"], 8000) / 2500.0 + (0.4 if x["tier"] == 1 else 0.0),
            reverse=True,
        )
        selected.extend(src_items[:3])

    selected.sort(key=lambda x: (x["tier"], -min(x["char_len"], 8000)))
    return selected[:165], all_items


def ensure_embeddings(conn: sqlite3.Connection, api_key: str, items: list[dict]) -> dict[str, list[float]]:
    vecs: dict[str, list[float]] = {}
    missing: list[dict] = []

    for it in items:
        row = conn.execute(
            "SELECT vector_json FROM embeddings_cache WHERE content_hash = ? AND model = ?",
            (it["content_hash"], EMBED_MODEL),
        ).fetchone()
        if row:
            vecs[it["id"]] = json.loads(row[0])
        else:
            missing.append(it)

    print(f"Embeddings: {len(vecs)} cached, {len(missing)} to fetch via {EMBED_MODEL}")
    batch_size = 16
    for start in range(0, len(missing), batch_size):
        batch = missing[start : start + batch_size]
        texts = [f"{it['title']}\n\n{it['clean_text'][:1800]}" for it in batch]
        try:
            resp = post_json_retry(
                EMBED_URL,
                api_key,
                {
                    "model": EMBED_MODEL,
                    "input": texts,
                    "input_type": "passage",
                    "encoding_format": "float",
                },
            )
            for item_obj in resp["data"]:
                it = batch[item_obj["index"]]
                vec = item_obj["embedding"]
                vecs[it["id"]] = vec
                conn.execute(
                    "INSERT OR REPLACE INTO embeddings_cache(content_hash, model, dim, vector_json) VALUES (?, ?, ?, ?)",
                    (it["content_hash"], EMBED_MODEL, len(vec), json.dumps(vec)),
                )
            conn.commit()
            print(f"  embedded batch {start//batch_size + 1}/{(len(missing)-1)//batch_size + 1}")
        except RuntimeError as exc:
            if "HTTP 422" in str(exc) or "HTTP 400" in str(exc):
                print(f"  [batch {start//batch_size + 1} hit 422/400; isolating 1-by-1 ...]")
                for it in batch:
                    try:
                        r1 = post_json_retry(
                            EMBED_URL,
                            api_key,
                            {
                                "model": EMBED_MODEL,
                                "input": [f"{it['title']}\n\n{it['clean_text'][:1400]}"],
                                "input_type": "passage",
                                "encoding_format": "float",
                            },
                        )
                        vec = r1["data"][0]["embedding"]
                        vecs[it["id"]] = vec
                        conn.execute(
                            "INSERT OR REPLACE INTO embeddings_cache(content_hash, model, dim, vector_json) VALUES (?, ?, ?, ?)",
                            (it["content_hash"], EMBED_MODEL, len(vec), json.dumps(vec)),
                        )
                        conn.commit()
                        time.sleep(1.5)
                    except Exception as e1:
                        print(f"    [skip embed] {it['source_id']} | {it['title'][:50]} -> {str(e1)[:80]}")
            else:
                raise
        time.sleep(1.5)
    return vecs


def compute_outbound_convergence(items: list[dict]) -> list[dict]:
    url_citations: dict[str, list[dict]] = defaultdict(list)
    for it in items:
        seen_src_url: set[str] = set()
        for out_u in it["outbound_links"]:
            key = out_u
            if key in seen_src_url:
                continue
            seen_src_url.add(key)
            url_citations[key].append({
                "source_id": it["source_id"],
                "source_name": it["source_name"],
                "post_title": it["title"],
                "post_url": it["url"],
            })

    converged = []
    for ext_url, cites in url_citations.items():
        distinct_sources = {c["source_id"] for c in cites}
        if len(distinct_sources) >= 2:
            host = urllib.parse.urlsplit(ext_url).netloc.lower().lstrip("www.")
            # Skip generic root homepages or wikipedia unless specific path
            if urllib.parse.urlsplit(ext_url).path in ("", "/"):
                continue
            converged.append({
                "external_url": ext_url,
                "host": host,
                "distinct_source_count": len(distinct_sources),
                "cited_by": cites[:6],
            })
    converged.sort(key=lambda x: x["distinct_source_count"], reverse=True)
    return converged[:10]


def rerank_pair_or_cluster(api_key: str, anchor: dict, candidates: list[dict], vecs: dict[str, list[float]]) -> list[tuple[float, dict]]:
    if not candidates:
        return []
    query_text = f"{anchor['title']}. {anchor['clean_text'][:1000]}"
    passages = [{"text": f"{c['title']}. {c['clean_text'][:1000]}"} for c in candidates]
    try:
        resp = post_json_retry(
            RERANK_URL,
            api_key,
            {
                "model": RERANK_MODEL,
                "query": {"text": query_text},
                "passages": passages,
                "truncate": "END",
            },
        )
        time.sleep(1.5)
        scored = []
        for r in resp.get("rankings", []):
            scored.append((float(r["logit"]), candidates[r["index"]]))
        scored.sort(key=lambda x: x[0], reverse=True)
        return scored
    except RuntimeError:
        # Fallback if a candidate triggers 422 content safety screening
        scored = [(cosine(vecs[anchor["id"]], vecs[c["id"]]) * 2.0 - 2.0, c) for c in candidates]
        scored.sort(key=lambda x: x[0], reverse=True)
        return scored


def assemble_packets(api_key: str, items: list[dict], vecs: dict[str, list[float]]) -> tuple[list[dict], list[dict], list[dict]]:
    items = [it for it in items if it["id"] in vecs]
    n = len(items)
    # Build pairwise similarity for distinct sources
    anchor_candidates = []
    for i in range(n):
        a = items[i]
        v_a = vecs[a["id"]]
        sims: list[tuple[float, dict]] = []
        for j in range(n):
            if i == j:
                continue
            b = items[j]
            if b["source_id"] == a["source_id"]:
                continue
            # Avoid pairing two feeds from same institution (e.g., rbi-bulletin + rbi-press)
            if a["source_id"].split("-")[0] == b["source_id"].split("-")[0] and a["tier"] == 1 and b["tier"] == 1:
                continue
            s = cosine(v_a, vecs[b["id"]])
            # Bonus for Cross-Tier Resonance (Tier 1 paired with Tier 2/3) or India x Global cross
            bonus = 0.0
            if a["tier"] != b["tier"] and 1 in (a["tier"], b["tier"]):
                bonus += 0.05
            if a["region"] != b["region"]:
                bonus += 0.025
            sims.append((s + bonus, b, s))
        sims.sort(key=lambda x: x[0], reverse=True)
        if not sims:
            continue
        top_score, top_match, raw_cos = sims[0]
        # Empirical p99.4 threshold for nemotron-3.5-embed-8b is ~0.37
        if raw_cos >= 0.37:
            cross_bonus = 0.06 if (a["tier"] != top_match["tier"] and 1 in (a["tier"], top_match["tier"])) else 0.0
            india_bonus = 0.03 if ("india" in (a["region"], top_match["region"])) else 0.0
            anchor_candidates.append((top_score + cross_bonus + india_bonus, a, sims[:8]))

    anchor_candidates.sort(key=lambda x: x[0], reverse=True)

    packets: list[dict] = []
    used_item_ids: set[str] = set()
    beat_counts: dict[str, int] = defaultdict(int)
    tier3_src_counts: dict[str, int] = defaultdict(int)

    def beat_bucket(b: str) -> str:
        bl = b.lower()
        if any(k in bl for k in ("ai", "tech", "semi")):
            return "ai-tech"
        if any(k in bl for k in ("india",)):
            return "india"
        if any(k in bl for k in ("macro", "econ", "finance", "central", "trade", "dev")):
            return "macro-econ"
        return bl

    for _, anchor, top_sims in anchor_candidates:
        if len(packets) >= 6:
            break
        if anchor["id"] in used_item_ids:
            continue
        bb = beat_bucket(anchor["beat"])
        if beat_counts[bb] >= 2:
            continue
        if anchor["tier"] == 3 and tier3_src_counts[anchor["source_id"]] >= 1:
            continue

        # Rerank top 8 semantic neighbors via NeMo Retriever cross-encoder
        avail_neighbors = [
            b for _, b, _ in top_sims
            if b["id"] not in used_item_ids and not (b["tier"] == 3 and tier3_src_counts[b["source_id"]] >= 1)
        ]
        if not avail_neighbors:
            continue
        reranked = rerank_pair_or_cluster(api_key, anchor, avail_neighbors[:8], vecs)

        # Select 1-3 distinct-source companions (preferring tier/region diversity)
        companions: list[tuple[float, dict]] = []
        seen_src_prefixes = {anchor["source_id"].split("-")[0] if anchor["tier"] == 1 else anchor["source_id"]}
        for logit, cand in reranked:
            if len(companions) >= 3:
                break
            pref = cand["source_id"].split("-")[0] if cand["tier"] == 1 else cand["source_id"]
            if pref in seen_src_prefixes:
                continue
            cos_val = cosine(vecs[anchor["id"]], vecs[cand["id"]])
            if logit > -3.8 or cos_val >= 0.41:
                companions.append((logit, cand))
                seen_src_prefixes.add(pref)

        if not companions:
            continue

        members = [anchor] + [c for _, c in companions]
        tiers = {m["tier"] for m in members}
        beats = {m["beat"] for m in members}
        regions = {m["region"] for m in members}
        if len(tiers) == 1 and len(beats) == 1 and len(regions) == 1 and len(members) < 3:
            continue

        beat_counts[bb] += 1
        for m in members:
            used_item_ids.add(m["id"])
            if m["tier"] == 3:
                tier3_src_counts[m["source_id"]] += 1

        pkt_sources = []
        for idx, m in enumerate(members, 1):
            pkt_sources.append({
                "idx": idx,
                "item_id": m["id"],
                "source_id": m["source_id"],
                "source_name": m["source_name"],
                "tier": m["tier"],
                "pedigree": m["pedigree"],
                "region": m["region"],
                "beat": m["beat"],
                "title": m["title"],
                "url": m["url"],
                "date": m["published_at"],
                "text": m["clean_text"][:3500],
            })

        packets.append({
            "packet_id": f"pkt-ez-{len(packets)+1:02d}",
            "anchor_title": anchor["title"],
            "cross_tier": len(tiers) > 1 and 1 in tiers,
            "india_linked": "india" in regions,
            "top_rerank_logit": round(companions[0][0], 3),
            "sources": pkt_sources,
        })

    # Paper to Pulse ("Disproportionate Silence"): substantive Tier-1 papers/bulletins (>=400 chars)
    tier1_unused = [it for it in items if it["tier"] == 1 and it["id"] not in used_item_ids and it["char_len"] >= 400]
    paper_candidates = []
    for p in tier1_unused:
        blog_sims = [cosine(vecs[p["id"]], vecs[b["id"]]) for b in items if b["tier"] in (2, 3)]
        max_blog_sim = max(blog_sims) if blog_sims else 0.0
        silence_score = min(p["numeric_density"], 12.0) * 0.25 + (1.0 - max_blog_sim) * 2.2 + (min(p["char_len"], 4000) / 2000.0) + (0.4 if p["region"] == "india" else 0.0)
        paper_candidates.append((silence_score, max_blog_sim, p))
    paper_candidates.sort(key=lambda x: x[0], reverse=True)

    paper_to_pulse = []
    seen_p_src: set[str] = set()
    for s_score, max_bs, p in paper_candidates:
        if len(paper_to_pulse) >= 4:
            break
        if p["source_id"] in seen_p_src:
            continue
        seen_p_src.add(p["source_id"])
        used_item_ids.add(p["id"])
        paper_to_pulse.append({
            "item_id": p["id"],
            "source_id": p["source_id"],
            "source_name": p["source_name"],
            "pedigree": p["pedigree"],
            "region": p["region"],
            "title": p["title"],
            "url": p["url"],
            "date": p["published_at"],
            "numeric_density": p["numeric_density"],
            "silence_score": round(s_score, 3),
            "max_blog_overlap": round(max_bs, 3),
            "text": p["clean_text"][:3500],
        })

    # Indie Long Reads: exclude multi-story digest roundups
    indie_unused = [
        it for it in items
        if it["tier"] in (2, 3)
        and it["id"] not in used_item_ids
        and it["char_len"] >= 1400
        and it["source_id"] not in {"sub-theindiacable"}
    ]
    indie_unused.sort(
        key=lambda x: (min(x["char_len"], 10000) / 1400.0) + min(x["numeric_density"], 10.0) * 0.25 + (1.0 if x["region"] == "india" else 0.0),
        reverse=True,
    )
    indie_reads = []
    seen_i_src: set[str] = set()
    for it in indie_unused:
        if len(indie_reads) >= 5:
            break
        if it["source_id"] in seen_i_src:
            continue
        seen_i_src.add(it["source_id"])
        indie_reads.append({
            "item_id": it["id"],
            "source_id": it["source_id"],
            "source_name": it["source_name"],
            "pedigree": it["pedigree"],
            "region": it["region"],
            "beat": it["beat"],
            "title": it["title"],
            "url": it["url"],
            "date": it["published_at"],
            "char_len": it["char_len"],
            "text": it["clean_text"][:4500],
        })

    return packets, paper_to_pulse, indie_reads


def main() -> int:
    api_key = require_nvidia_key()
    conn = sqlite3.connect(DB_PATH)
    items, all_items = load_candidate_items(conn)
    if len(items) < 10:
        raise SystemExit(f"Too few items in {DB_PATH}; run scripts/ingest.py first.")

    vecs = ensure_embeddings(conn, api_key, items)
    convergence = compute_outbound_convergence(all_items)
    packets, paper_to_pulse, indie_reads = assemble_packets(api_key, items, vecs)

    out = {
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "total_candidate_items": len(items),
        "packet_count": len(packets),
        "packets": packets,
        "paper_to_pulse": paper_to_pulse,
        "indie_long_reads": indie_reads,
        "outbound_convergence": convergence,
    }
    OUT_PACKETS.parent.mkdir(parents=True, exist_ok=True)
    OUT_PACKETS.write_text(json.dumps(out, indent=2), encoding="utf-8")
    print(
        f"Built Edition Zero signals -> packets={len(packets)}, paper_to_pulse={len(paper_to_pulse)}, "
        f"indie_long_reads={len(indie_reads)}, outbound_converged={len(convergence)}"
    )
    print(f"Saved: {OUT_PACKETS}")
    return 0 if len(packets) >= 3 else 1


if __name__ == "__main__":
    sys.exit(main())
