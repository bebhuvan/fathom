"""
Recency-Gated Hybrid Packet Assembler, Outbound Convergence (including Microblog Radar),
& Disproportionate Silence Engine.
"""

from __future__ import annotations

import hashlib
import json
import re
import sqlite3
import time
import urllib.parse
from collections import defaultdict

from fathom.config import FathomConfig
from fathom.guards.epistemic_guard import validate_packet_eligibility
from fathom.llm.decisions import DecisionJudge
from fathom.llm.router import NIMRouter, cosine_similarity
from fathom.models import AccessState, DocumentChunk


def _load_chunks_for_item(conn: sqlite3.Connection, item_id: str) -> list[DocumentChunk]:
    rows = conn.execute(
        """
        SELECT chunk_index, section_kind, page_start, page_end, extraction_method, text
        FROM document_chunks
        WHERE item_id = ?
        ORDER BY chunk_index ASC
        """,
        (item_id,),
    ).fetchall()
    return [
        DocumentChunk(
            item_id=item_id,
            chunk_index=int(r["chunk_index"]),
            section_kind=str(r["section_kind"]),
            page_start=r["page_start"],
            page_end=r["page_end"],
            extraction_method=str(r["extraction_method"]),
            text=str(r["text"]),
        )
        for r in rows
    ]


def compute_outbound_convergence(all_items: list[dict], radar_items: list[dict] | None = None, limit: int = 12) -> list[dict]:
    citations: dict[str, list[dict]] = defaultdict(list)
    combined = list(all_items) + list(radar_items or [])
    for it in combined:
        seen_for_src: set[str] = set()
        for ext_u in it.get("outbound_links") or []:
            if ext_u in seen_for_src:
                continue
            seen_for_src.add(ext_u)
            citations[ext_u].append(
                {
                    "source_id": it["source_id"],
                    "source_name": it["source_name"],
                    "pedigree": it.get("pedigree", ""),
                    "post_title": it["title"],
                    "post_url": it["url"],
                    "ui_icon": it.get("ui_icon", "open-article"),
                }
            )

    converged = []
    for ext_url, cites in citations.items():
        distinct_sources = {c["source_id"] for c in cites}
        if len(distinct_sources) < 2:
            continue
        parts = urllib.parse.urlsplit(ext_url)
        if parts.path in ("", "/"):
            continue
        host = parts.netloc.lower().lstrip("www.")
        converged.append(
            {
                "external_url": ext_url,
                "host": host,
                "distinct_source_count": len(distinct_sources),
                "cited_by": cites[:6],
            }
        )
    converged.sort(key=lambda x: x["distinct_source_count"], reverse=True)
    return converged[:limit]


def _topic_bucket(beat: str, title: str = "", text_head: str = "") -> str:
    sample = f"{title} {text_head[:500]}".lower()
    if any(
        k in sample
        for k in ("openai", "anthropic", "claude", "llm", "nvidia", "jensen huang", "h100", "blackwell", "artificial intelligence", "open-weight")
    ):
        return "ai-tech"
    b = (beat or "").lower()
    if any(k in b for k in ("ai", "tech", "semi")):
        return "ai-tech"
    if "india" in b or any(k in sample for k in ("india", "rbi", "rupee", "mumbai")):
        return "india"
    if any(k in b for k in ("energy", "mineral", "climate")):
        return "energy-minerals"
    if any(k in b for k in ("geo", "china", "defense", "trade", "chokepoint")):
        return "geopolitics-trade"
    if any(k in b for k in ("bio", "science", "math")):
        return "science-bio"
    if any(k in b for k in ("macro", "econ", "finance", "central", "dev")):
        return "macro-econ"
    return b or "general"


def load_factual_pool(
    conn: sqlite3.Connection,
    config: FathomConfig,
    now_ts: int | None = None,
) -> tuple[list[dict], list[dict], list[dict]]:
    """
    Returns `(recent_pool, all_factual_prose_items, recent_radar_items)`.
    Hard invariant: `MICROBLOG_RADAR` items NEVER enter `recent_pool` or `all_factual_prose_items`.
    """
    now = now_ts or int(time.time())
    max_age_sec = config.soundings_max_age_days * 86400

    rows = conn.execute(
        """
        SELECT i.id, i.source_id, i.title, i.url, i.canonical_url, i.doi,
               i.published_at, i.published_ts, i.clean_text, i.char_len, i.numeric_density,
               i.outbound_links_json, i.content_hash, i.access_state, i.evidence_depth,
               i.has_paywall, i.paywall_prob, i.ui_icon, i.pdf_url, i.pdf_page_count,
               s.name AS source_name, s.tier, s.pedigree, s.region, s.beat
        FROM items i
        JOIN sources s ON i.source_id = s.id
        WHERE i.noise_filtered = 0 AND i.is_satire = 0 AND s.pedigree != 'MICROBLOG_RADAR'
        ORDER BY i.published_ts DESC, i.char_len DESC
        """
    ).fetchall()

    all_factual: list[dict] = []
    for r in rows:
        pub_ts = int(r["published_ts"] or 0)
        is_recent = (pub_ts > 0) and ((now - pub_ts) <= max_age_sec)
        all_factual.append(
            {
                "id": str(r["id"]),
                "source_id": str(r["source_id"]),
                "source_name": str(r["source_name"]),
                "tier": int(r["tier"]),
                "pedigree": str(r["pedigree"]),
                "region": str(r["region"]),
                "beat": str(r["beat"]),
                "title": str(r["title"]),
                "url": str(r["url"]),
                "canonical_url": str(r["canonical_url"]),
                "doi": str(r["doi"] or ""),
                "published_at": str(r["published_at"]),
                "published_ts": pub_ts,
                "is_recent": is_recent,
                "clean_text": str(r["clean_text"]),
                "char_len": int(r["char_len"]),
                "numeric_density": float(r["numeric_density"]),
                "outbound_links": json.loads(r["outbound_links_json"] or "[]"),
                "content_hash": str(r["content_hash"]),
                "access_state": str(r["access_state"]),
                "evidence_depth": str(r["evidence_depth"]),
                "has_paywall": bool(r["has_paywall"]),
                "paywall_prob": float(r["paywall_prob"]),
                "ui_icon": str(r["ui_icon"]),
                "pdf_url": str(r["pdf_url"] or ""),
                "pdf_page_count": int(r["pdf_page_count"] or 0),
            }
        )

    radar_rows = conn.execute(
        """
        SELECT i.id, i.source_id, i.title, i.url, i.outbound_links_json, i.published_ts,
               s.name AS source_name, s.pedigree
        FROM items i
        JOIN sources s ON i.source_id = s.id
        WHERE s.pedigree = 'MICROBLOG_RADAR'
        ORDER BY i.published_ts DESC
        LIMIT 250
        """
    ).fetchall()
    radar_items = [
        {
            "id": str(r["id"]),
            "source_id": str(r["source_id"]),
            "source_name": str(r["source_name"]),
            "pedigree": str(r["pedigree"]),
            "title": str(r["title"]),
            "url": str(r["url"]),
            "outbound_links": json.loads(r["outbound_links_json"] or "[]"),
            "ui_icon": "none",
        }
        for r in radar_rows
        if (now - int(r["published_ts"] or 0)) <= max_age_sec
    ]

    judge = DecisionJudge(conn, router=None)
    scores_by_id = judge.score_pool([it for it in all_factual if it["is_recent"]], max_live_calls=0)

    by_src: dict[str, list[dict]] = defaultdict(list)
    for it in all_factual:
        if it["is_recent"]:
            sc = scores_by_id.get(it["id"])
            if sc and sc.is_promo_or_roundup_prob >= 0.62:
                continue
            if sc:
                it["information_gain"] = sc.information_gain
                it["catalogue_class"] = sc.primary_class
                it["secondary_classes"] = sc.secondary_classes
            by_src[it["source_id"]].append(it)

    recent_pool: list[dict] = []
    for _, s_items in by_src.items():
        s_items.sort(
            key=lambda x: (
                float(x.get("information_gain", 1.4)) * 1.15
                + (0.5 if x["access_state"] == AccessState.OPEN_FULL_PDF.value else 0.0)
                + (0.35 if x["tier"] == 1 else 0.0)
            ),
            reverse=True,
        )
        recent_pool.extend(s_items[:3])

    recent_pool.sort(key=lambda x: (x["tier"], -float(x.get("information_gain", 1.4)), -min(x["char_len"], 8000)))
    return recent_pool[:180], all_factual, radar_items


def _format_packet_member(conn: sqlite3.Connection, idx: int, m: dict) -> dict:
    chunks = (
        _load_chunks_for_item(conn, m["id"])
        if m.get("access_state") == AccessState.OPEN_FULL_PDF.value
        else []
    )
    return {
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
        "doi": m.get("doi", ""),
        "published_at": m["published_at"],
        "access_state": m["access_state"],
        "evidence_depth": m["evidence_depth"],
        "has_paywall": m["has_paywall"],
        "paywall_prob": m["paywall_prob"],
        "ui_icon": m["ui_icon"],
        "pdf_url": m.get("pdf_url", ""),
        "pdf_page_count": m.get("pdf_page_count", 0),
        "clean_text": m["clean_text"][:5500],
        "chunks": [
            {
                "chunk_index": c.chunk_index,
                "section_kind": c.section_kind,
                "page_start": c.page_start,
                "extraction_method": c.extraction_method,
                "text": c.text,
            }
            for c in chunks
        ],
    }


def assemble_edition_candidates(
    conn: sqlite3.Connection,
    config: FathomConfig,
    router: NIMRouter,
    *,
    max_packets: int = 6,
    now_ts: int | None = None,
) -> dict:
    recent_pool, all_factual, radar_items = load_factual_pool(conn, config, now_ts=now_ts)
    embed_pairs = [(it["content_hash"], f"{it['title']}\n\n{it['clean_text'][:1800]}") for it in recent_pool]
    hash_vecs = router.embed_passages(embed_pairs) if recent_pool else {}

    vecs: dict[str, list[float]] = {
        it["id"]: hash_vecs[it["content_hash"]]
        for it in recent_pool
        if it["content_hash"] in hash_vecs
    }
    embedded_items = [it for it in recent_pool if it["id"] in vecs]

    # 1. Pairwise semantic + cross-tier resonance candidates (anchor must be FULL_DOCUMENT depth!)
    anchor_candidates = []
    for i, a in enumerate(embedded_items):
        if a["access_state"] not in (AccessState.OPEN_FULL_PDF.value, AccessState.OPEN_FULL_TEXT.value):
            continue
        va = vecs[a["id"]]
        sims: list[tuple[float, dict, float]] = []
        for j, b in enumerate(embedded_items):
            if i == j or b["source_id"] == a["source_id"]:
                continue
            if a["source_id"].split("-")[0] == b["source_id"].split("-")[0] and a["tier"] == 1 and b["tier"] == 1:
                continue
            raw_cos = cosine_similarity(va, vecs[b["id"]])
            bonus = 0.0
            if a["tier"] != b["tier"] and 1 in (a["tier"], b["tier"]):
                bonus += 0.05
            if a["region"] != b["region"]:
                bonus += 0.025
            if a["access_state"] == AccessState.OPEN_FULL_PDF.value:
                bonus += 0.02
            sims.append((raw_cos + bonus, b, raw_cos))
        sims.sort(key=lambda x: x[0], reverse=True)
        if sims and sims[0][2] >= 0.37:
            top_score, top_match, _ = sims[0]
            cross_b = 0.06 if (a["tier"] != top_match["tier"] and 1 in (a["tier"], top_match["tier"])) else 0.0
            india_b = 0.06 if ("india" in (a["region"], top_match["region"])) else 0.0
            anchor_candidates.append((top_score + cross_b + india_b, a, sims[:8]))

    anchor_candidates.sort(key=lambda x: x[0], reverse=True)

    packets: list[dict] = []
    used_ids: set[str] = set()
    beat_counts: dict[str, int] = defaultdict(int)
    tier3_counts: dict[str, int] = defaultdict(int)

    for _, anchor, top_sims in anchor_candidates:
        if len(packets) >= max_packets:
            break
        if anchor["id"] in used_ids:
            continue
        bb = _topic_bucket(anchor["beat"], anchor["title"], anchor["clean_text"])
        if beat_counts[bb] >= 2:
            continue
        if anchor["tier"] == 3 and tier3_counts[anchor["source_id"]] >= 1:
            continue
        if any(cosine_similarity(vecs[anchor["id"]], p["centroid"]) >= 0.48 for p in packets):
            continue

        avail = [
            b
            for _, b, _ in top_sims
            if b["id"] not in used_ids and not (b["tier"] == 3 and tier3_counts[b["source_id"]] >= 1)
        ][:8]
        if not avail:
            continue

        q_txt = f"{anchor['title']}. {anchor['clean_text'][:1000]}"
        p_txts = [f"{c['title']}. {c['clean_text'][:1000]}" for c in avail]
        fallback_cos = [cosine_similarity(vecs[anchor["id"]], vecs[c["id"]]) * 2.0 - 2.0 for c in avail]
        ranked = router.rerank(q_txt, p_txts, fallback_scores=fallback_cos)

        companions: list[tuple[float, dict]] = []
        seen_pref = {anchor["source_id"].split("-")[0] if anchor["tier"] == 1 else anchor["source_id"]}
        for orig_idx, logit in ranked:
            if len(companions) >= 3:
                break
            cand = avail[orig_idx]
            pref = cand["source_id"].split("-")[0] if cand["tier"] == 1 else cand["source_id"]
            if pref in seen_pref:
                continue
            c_val = cosine_similarity(vecs[anchor["id"]], vecs[cand["id"]])
            if logit > -3.8 or c_val >= 0.41:
                companions.append((logit, cand))
                seen_pref.add(pref)

        if not companions:
            continue

        members = [anchor] + [c for _, c in companions]
        formatted_sources = [_format_packet_member(conn, idx, m) for idx, m in enumerate(members, 1)]
        ok_elig, _ = validate_packet_eligibility(formatted_sources)
        if not ok_elig:
            continue

        beat_counts[bb] += 1
        for m in members:
            used_ids.add(m["id"])
            if m["tier"] == 3:
                tier3_counts[m["source_id"]] += 1

        dim = len(vecs[anchor["id"]])
        centroid = [sum(vecs[m["id"]][d] for m in members) / len(members) for d in range(dim)]

        pkt_hash = hashlib.sha256("|".join(sorted(m["id"] for m in members)).encode("utf-8")).hexdigest()[:10]
        packets.append(
            {
                "packet_id": f"pkt-{pkt_hash}",
                "kind": "multi_source",
                "anchor_title": anchor["title"],
                "beat": anchor["beat"],
                "india_linked": any(m["region"] == "india" for m in members),
                "cross_tier": len({m["tier"] for m in members}) > 1 and any(m["tier"] == 1 for m in members),
                "top_rerank_logit": round(companions[0][0], 3),
                "centroid": centroid,
                "sources": formatted_sources,
            }
        )

    # 2. Disproportionate Silence ("Unheard" / "Paper to Pulse")
    procedural_notice_re = re.compile(
        r"\b(?:certificates?\s+of\s+authorisation|automated\s+teller\s+machines?|corrigendum|"
        r"tender\s+notice|auction\s+result|underwriting\s+auction|press\s+release:\s*auction|"
        r"master\s+direction\s*[–—-]\s*amendment|list\s+of\s+holidays|caution\s+advice|recruitment\s+for)\b",
        re.I,
    )
    tier1_unused = [
        it
        for it in embedded_items
        if it["tier"] == 1
        and it["id"] not in used_ids
        and it["access_state"] in (AccessState.OPEN_FULL_PDF.value, AccessState.OPEN_FULL_TEXT.value)
        and (it["access_state"] == AccessState.OPEN_FULL_PDF.value or it["char_len"] >= 900)
        and not procedural_notice_re.search(it["title"] or "")
    ]
    silence_ranked = []
    for p in tier1_unused:
        blog_sims = [cosine_similarity(vecs[p["id"]], vecs[b["id"]]) for b in embedded_items if b["tier"] in (2, 3)]
        max_bs = max(blog_sims) if blog_sims else 0.0
        pdf_bonus = 0.8 if p["access_state"] == AccessState.OPEN_FULL_PDF.value else 0.0
        s_score = (
            min(p["numeric_density"], 12.0) * 0.25
            + (1.0 - max_bs) * 2.2
            + min(p["char_len"], 5000) / 2200.0
            + pdf_bonus
            + (0.35 if p["region"] == "india" else 0.0)
        )
        silence_ranked.append((s_score, max_bs, p))
    silence_ranked.sort(key=lambda x: x[0], reverse=True)

    if len(packets) < max_packets and silence_ranked:
        top_s_score, _, solo_p = silence_ranked[0]
        if solo_p["access_state"] == AccessState.OPEN_FULL_PDF.value or top_s_score >= 3.5:
            solo_src = [_format_packet_member(conn, 1, solo_p)]
            if validate_packet_eligibility(solo_src)[0]:
                used_ids.add(solo_p["id"])
                solo_hash = hashlib.sha256(solo_p["id"].encode("utf-8")).hexdigest()[:10]
                packets.append(
                    {
                        "packet_id": f"pkt-{solo_hash}",
                        "kind": "solo_primary_silence",
                        "anchor_title": solo_p["title"],
                        "beat": solo_p["beat"],
                        "india_linked": solo_p["region"] == "india",
                        "cross_tier": False,
                        "top_rerank_logit": 0.0,
                        "centroid": vecs[solo_p["id"]],
                        "sources": solo_src,
                    }
                )
                silence_ranked = silence_ranked[1:]

    paper_to_pulse = []
    seen_p_src: set[str] = set()
    for s_score, max_bs, p in silence_ranked:
        if len(paper_to_pulse) >= 8:
            break
        if s_score < 2.6:
            continue
        if p["source_id"] in seen_p_src or p["id"] in used_ids:
            continue
        seen_p_src.add(p["source_id"])
        used_ids.add(p["id"])
        paper_to_pulse.append(
            {
                **_format_packet_member(conn, 1, p),
                "silence_score": round(s_score, 3),
                "max_blog_overlap": round(max_bs, 3),
            }
        )

    # 3. Opening Lines (Indie Long Reads — recent <= 30d open essays, zero stubs or paywall cliffs)
    now_cutoff_sec = 30 * 86400
    ref_now = now_ts or int(time.time())
    indie_pool = [
        it
        for it in all_factual
        if it["tier"] in (2, 3)
        and it["id"] not in used_ids
        and it["access_state"] == AccessState.OPEN_FULL_TEXT.value
        and it["char_len"] >= 1500
        and it["published_ts"] > 0
        and (ref_now - it["published_ts"]) <= now_cutoff_sec
        and it["source_id"] not in {"sub-theindiacable"}
    ]
    indie_candidates = indie_pool[:60]
    indie_judge = DecisionJudge(conn, router=router)
    indie_scores = indie_judge.score_pool(indie_candidates, max_live_calls=20)
    indie_pool = [
        it
        for it in indie_candidates
        if it["id"] in indie_scores
        and indie_scores[it["id"]].is_promo_or_roundup_prob < 0.55
        and indie_scores[it["id"]].information_gain >= 1.6
    ]
    indie_pool.sort(
        key=lambda x: (
            indie_scores[x["id"]].information_gain * 2.4
            + min(x["char_len"], 12000) / 6000.0
            + min(x["numeric_density"], 10.0) * 0.15
            + (0.75 if x["region"] == "india" or indie_scores[x["id"]].region_lens == "india" else 0.0)
        ),
        reverse=True,
    )
    indie_long_reads = []
    seen_i_src: set[str] = set()
    for it in indie_pool:
        if len(indie_long_reads) >= 8:
            break
        if it["source_id"] in seen_i_src:
            continue
        seen_i_src.add(it["source_id"])
        indie_long_reads.append(_format_packet_member(conn, 1, it))

    return {
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "packets": packets,
        "paper_to_pulse": paper_to_pulse,
        "indie_long_reads": indie_long_reads,
        "outbound_convergence": compute_outbound_convergence(all_factual, radar_items=radar_items),
    }
