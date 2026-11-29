"""
World-Class Hybrid Search Engine (`fathom/search/engine.py`).

Hardened against adversarial audit findings (`H5`):
  - Exact positional `bm25()` weights prefixing `0.0` for every `UNINDEXED` column across all 4 FTS5 tables.
  - Per-item chunk deduplication in RRF so multi-page PDFs never swamp single-article matches.
  - SQL-level pre-filtering (`tier`, `access_state`, `region`, `published_ts`) BEFORE candidate top-K slicing.
  - Ocean Thread matching includes parent Field Guide `subtitle` and `lens_summary`.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
import sqlite3
import time
from pathlib import Path
from typing import Sequence

from fathom.config import FathomConfig
from fathom.db import unpack_vector_f32
from fathom.llm.registry import EMBED_PRIMARY_MODEL
from fathom.llm.router import NIMRouter

FTS5_RESERVED = {"and", "or", "not", "near"}


def build_fts5_match_query(raw_query: str) -> tuple[str, str]:
    q = (raw_query or "").strip()
    if not q:
        return "", ""

    phrases: list[str] = []
    for m in re.finditer(r'"([^"]+)"', q):
        words = [w for w in re.findall(r"[A-Za-z0-9]+", m.group(1)) if w]
        if words:
            phrases.append(" ".join(words))

    remainder = re.sub(r'"[^"]*"', " ", q)
    raw_tokens = re.findall(r"[A-Za-z0-9]+", remainder)
    tokens: list[str] = []
    seen: set[str] = set()
    for tok in raw_tokens:
        low = tok.lower()
        if low in FTS5_RESERVED and len(raw_tokens) > 1:
            continue
        if len(low) == 1 and not low.isdigit():
            continue
        if low not in seen:
            seen.add(low)
            tokens.append(tok)

    strict_parts: list[str] = [f'"{p}"' for p in phrases]
    broad_parts: list[str] = [f'"{p}"' for p in phrases]

    for tok in tokens[:10]:
        if tok.isalpha() and len(tok) >= 4 and tok.lower() not in FTS5_RESERVED:
            strict_parts.append(f'"{tok}"*')
            broad_parts.append(f'"{tok}"*')
        else:
            strict_parts.append(f'"{tok}"')
            broad_parts.append(f'"{tok}"')

    if not strict_parts:
        return "", ""

    return " AND ".join(strict_parts), " OR ".join(broad_parts)


def _fast_cosine(query_vec: Sequence[float], query_norm: float, cand_vec: Sequence[float]) -> float:
    if not query_norm or len(query_vec) != len(cand_vec):
        return 0.0
    dot = sum(a * b for a, b in zip(query_vec, cand_vec))
    nb = math.sqrt(sum(b * b for b in cand_vec))
    return (dot / (query_norm * nb)) if nb else 0.0


def _extract_snippet(text: str, query_terms: list[str], max_chars: int = 240) -> str:
    flat = re.sub(r"\s+", " ", (text or "")).strip()
    if len(flat) <= max_chars:
        return flat
    low = flat.lower()
    best_pos = -1
    for term in query_terms:
        if len(term) >= 2:
            pos = low.find(term.lower())
            if pos != -1:
                best_pos = pos
                break
    if best_pos == -1:
        cut = flat[: max_chars - 1]
        return (cut.rsplit(" ", 1)[0] + "…") if " " in cut else cut
    start = max(0, best_pos - 70)
    if start > 0 and " " in flat[start : start + 20]:
        start = flat.find(" ", start) + 1
    window = flat[start : start + max_chars]
    prefix = "…" if start > 0 else ""
    suffix = "…" if (start + max_chars) < len(flat) else ""
    if suffix and " " in window:
        window = window.rsplit(" ", 1)[0]
    return f"{prefix}{window}{suffix}"


def _run_fts_with_fallback(
    conn: sqlite3.Connection,
    sql_template: str,
    strict_q: str,
    broad_q: str,
    extra_params: Sequence[object],
    limit: int,
) -> list[sqlite3.Row]:
    if not strict_q:
        return []
    rows = conn.execute(sql_template, (strict_q, *extra_params, limit)).fetchall()
    if len(rows) < 3 and broad_q and broad_q != strict_q:
        seen = {r[0] for r in rows}
        for br in conn.execute(sql_template, (broad_q, *extra_params, limit)).fetchall():
            if br[0] not in seen:
                rows.append(br)
                seen.add(br[0])
                if len(rows) >= limit:
                    break
    return rows


def _build_item_filter_sql(
    tier_filter: int | None,
    access_filter: str | None,
    region_filter: str | None,
    max_age_days: int | None,
) -> tuple[str, list[object]]:
    clauses = ["i.noise_filtered = 0", "i.is_satire = 0", "s.pedigree != 'MICROBLOG_RADAR'"]
    params: list[object] = []
    if tier_filter is not None:
        clauses.append("s.tier = ?")
        params.append(int(tier_filter))
    if access_filter:
        clauses.append("i.access_state = ?")
        params.append(str(access_filter))
    if region_filter:
        clauses.append("LOWER(s.region) = LOWER(?)")
        params.append(str(region_filter))
    if max_age_days is not None:
        cutoff = int(time.time()) - (int(max_age_days) * 86400)
        clauses.append("i.published_ts >= ?")
        params.append(cutoff)
    return " AND ".join(clauses), params


def search_fathom(
    conn: sqlite3.Connection,
    config: FathomConfig,
    router: NIMRouter | None,
    query: str,
    *,
    limit: int = 15,
    tier_filter: int | None = None,
    access_filter: str | None = None,
    region_filter: str | None = None,
    max_age_days: int | None = None,
    use_semantic: bool = True,
    use_reranker: bool = True,
    rerank_top_k: int = 20,
) -> dict:
    t0 = time.perf_counter()
    clean_q = (query or "").strip()
    strict_fts, broad_fts = build_fts5_match_query(clean_q)
    query_terms = re.findall(r"[A-Za-z0-9]{2,}", clean_q)
    if not strict_fts:
        return {
            "query": clean_q,
            "latency_ms": 0,
            "mode": "empty",
            "ocean_threads": [],
            "published_leaves": [],
            "stream_items": [],
        }

    q_vec: list[float] | None = None
    q_norm = 0.0
    used_semantic = False
    if use_semantic and router is not None and router.config.nvidia_api_key:
        try:
            q_hash = hashlib.sha256(f"search_q:{clean_q.lower()}".encode("utf-8")).hexdigest()
            emb_map = router.embed_passages([(q_hash, clean_q)], input_type="query")
            q_vec = emb_map.get(q_hash)
            if q_vec:
                q_norm = math.sqrt(sum(x * x for x in q_vec))
                used_semantic = q_norm > 0
        except Exception:
            q_vec = None

    # --- 1. THE OCEAN: Running Threads (`threads` + `thread_nodes_fts` + Field Guide context) ---
    # `thread_nodes_fts(id UNINDEXED, thread_slug UNINDEXED, headline, body_note, prior_view, revised_view)` -> 6 cols!
    thread_scores: dict[str, float] = {}
    node_matches_by_thread: dict[str, dict] = {}
    seen_node_threads: set[str] = set()

    node_rows = _run_fts_with_fallback(
        conn,
        """
        SELECT id, thread_slug, headline, body_note,
               bm25(thread_nodes_fts, 0.0, 0.0, 2.5, 1.2, 1.0, 1.0) AS rank_score
        FROM thread_nodes_fts
        WHERE thread_nodes_fts MATCH ?
        ORDER BY rank_score ASC
        LIMIT ?
        """,
        strict_fts,
        broad_fts,
        (),
        25,
    )
    for rank_idx, nr in enumerate(node_rows):
        tslug = str(nr["thread_slug"])
        if tslug in seen_node_threads:
            continue
        seen_node_threads.add(tslug)
        thread_scores[tslug] = thread_scores.get(tslug, 0.0) + 1.0 / (40.0 + rank_idx)
        node_matches_by_thread[tslug] = {
            "node_id": str(nr["id"]),
            "headline": str(nr["headline"]),
            "body_note": str(nr["body_note"]),
        }

    all_threads = conn.execute(
        """
        SELECT t.slug, t.guide_slug, t.question, t.story_so_far, t.status, t.corroborating_count,
               t.centroid_vector_json, t.updated_at,
               g.title AS guide_title, g.subtitle AS guide_subtitle, g.lens_summary AS guide_lens
        FROM threads t
        JOIN field_guides g ON g.slug = t.guide_slug
        """
    ).fetchall()

    ocean_threads: list[dict] = []
    for tr in all_threads:
        tslug = str(tr["slug"])
        if region_filter and region_filter.lower() == "india" and "india" not in f"{tslug} {tr['guide_slug']} {tr['question']}".lower():
            continue
        hay = (
            f"{tslug.replace('-', ' ')} {tr['question']} {tr['story_so_far'] or ''} "
            f"{tr['guide_title']} {tr['guide_subtitle']} {tr['guide_lens']}"
        ).lower()
        lex_hits = sum(1 for qt in query_terms if qt.lower() in hay)
        score = thread_scores.get(tslug, 0.0) + (lex_hits * 0.018)
        if q_vec and tr["centroid_vector_json"]:
            try:
                t_vec = json.loads(tr["centroid_vector_json"])
                cos = _fast_cosine(q_vec, q_norm, t_vec)
                if cos >= 0.31:
                    score += cos * 0.08
            except Exception:
                pass
        if score >= 0.016:
            tw_rows = conn.execute(
                "SELECT condition_text, watching_metric, status FROM tripwires WHERE thread_slug = ? ORDER BY created_at DESC LIMIT 2",
                (tslug,),
            ).fetchall()
            conn_rows = conn.execute(
                """
                SELECT CASE WHEN thread_a = ? THEN thread_b ELSE thread_a END AS peer,
                       COUNT(*) AS crossings, MAX(reason_sentence) AS why
                FROM thread_crossings
                WHERE approved = 1 AND (thread_a = ? OR thread_b = ?)
                GROUP BY peer
                ORDER BY crossings DESC
                LIMIT 4
                """,
                (tslug, tslug, tslug),
            ).fetchall()
            ocean_threads.append(
                {
                    "slug": tslug,
                    "guide_slug": str(tr["guide_slug"]),
                    "guide_title": str(tr["guide_title"]),
                    "question": str(tr["question"]),
                    "story_so_far": str(tr["story_so_far"] or ""),
                    "status": str(tr["status"]),
                    "corroborating_count": int(tr["corroborating_count"]),
                    "matched_twist": node_matches_by_thread.get(tslug),
                    "tripwires": [dict(r) for r in tw_rows],
                    "connected_threads": [dict(r) for r in conn_rows],
                    "score": round(score, 4),
                }
            )
    ocean_threads.sort(key=lambda x: x["score"], reverse=True)

    # --- 2. PUBLISHED LEAVES (`published_leaves_fts`: 2 UNINDEXED + 4 text cols = 6 cols!) ---
    leaf_rows = _run_fts_with_fallback(
        conn,
        """
        SELECT f.packet_id, p.edition_slug, p.thread_slug, p.headline, p.claim, p.mechanism,
               p.tripwire_condition, p.watching_metric, p.published_at,
               bm25(published_leaves_fts, 0.0, 0.0, 2.5, 2.0, 1.2, 1.0) AS rank_score
        FROM published_leaves_fts f
        JOIN published_leaves p ON p.packet_id = f.packet_id
        WHERE published_leaves_fts MATCH ?
        ORDER BY rank_score ASC
        LIMIT ?
        """,
        strict_fts,
        broad_fts,
        (),
        8,
    )
    published_leaves = [
        {
            "packet_id": str(r["packet_id"]),
            "edition_slug": str(r["edition_slug"]),
            "thread_slug": str(r["thread_slug"] or ""),
            "headline": str(r["headline"]),
            "claim": str(r["claim"]),
            "snippet": _extract_snippet(str(r["mechanism"]), query_terms, 220),
            "tripwire_condition": str(r["tripwire_condition"] or ""),
            "watching_metric": str(r["watching_metric"] or ""),
            "published_at": str(r["published_at"]),
        }
        for r in leaf_rows
    ]

    # --- 3. THE STREAM & ARCHIVE: SQL Pre-Filtered 3-Way Hybrid RRF ---
    where_sql, filter_params = _build_item_filter_sql(tier_filter, access_filter, region_filter, max_age_days)
    rrf_scores: dict[str, float] = {}
    pdf_chunk_hits: dict[str, dict] = {}
    rrf_k = 60.0

    # `items_fts(id UNINDEXED, source_id UNINDEXED, title, clean_text)` -> 4 cols (`0.0, 0.0, 3.0, 1.0`)!
    fts_item_rows = _run_fts_with_fallback(
        conn,
        f"""
        SELECT items_fts.id, bm25(items_fts, 0.0, 0.0, 3.0, 1.0) AS rank_score
        FROM items_fts
        JOIN items i ON i.id = items_fts.id
        JOIN sources s ON s.id = i.source_id
        WHERE items_fts MATCH ? AND {where_sql}
        ORDER BY rank_score ASC
        LIMIT ?
        """,
        strict_fts,
        broad_fts,
        filter_params,
        60,
    )
    for rank_idx, r in enumerate(fts_item_rows):
        iid = str(r["id"])
        rrf_scores[iid] = rrf_scores.get(iid, 0.0) + 1.15 / (rrf_k + rank_idx)

    # `document_chunks_fts(item_id UNINDEXED, chunk_index UNINDEXED, section_kind UNINDEXED, page_start UNINDEXED, text)` -> 5 cols!
    fts_chunk_rows = _run_fts_with_fallback(
        conn,
        f"""
        SELECT document_chunks_fts.item_id, document_chunks_fts.section_kind,
               document_chunks_fts.page_start, document_chunks_fts.text,
               bm25(document_chunks_fts, 0.0, 0.0, 0.0, 0.0, 1.0) AS rank_score
        FROM document_chunks_fts
        JOIN items i ON i.id = document_chunks_fts.item_id
        JOIN sources s ON s.id = i.source_id
        WHERE document_chunks_fts MATCH ? AND {where_sql}
        ORDER BY rank_score ASC
        LIMIT ?
        """,
        strict_fts,
        broad_fts,
        filter_params,
        80,
    )
    # Score ONLY the best-ranking chunk per `item_id` so multi-page PDFs never flood RRF!
    dedup_chunk_rank = 0
    for cr in fts_chunk_rows:
        iid = str(cr["item_id"])
        if iid in pdf_chunk_hits:
            continue
        rrf_scores[iid] = rrf_scores.get(iid, 0.0) + 1.25 / (rrf_k + dedup_chunk_rank)
        dedup_chunk_rank += 1
        pdf_chunk_hits[iid] = {
            "section_kind": str(cr["section_kind"]),
            "page_start": int(cr["page_start"]) if cr["page_start"] is not None else None,
            "snippet": _extract_snippet(str(cr["text"]), query_terms, 230),
        }

    if q_vec is not None and used_semantic:
        vec_rows = conn.execute(
            f"""
            SELECT i.id, e.vector_blob, e.vector_json
            FROM items i
            JOIN sources s ON s.id = i.source_id
            JOIN embeddings_cache e ON e.content_hash = i.content_hash AND e.model = ?
            WHERE {where_sql}
            """,
            (EMBED_PRIMARY_MODEL, *filter_params),
        ).fetchall()
        sem_scored: list[tuple[float, str]] = []
        for vr in vec_rows:
            if vr["vector_blob"] is not None:
                c_vec = unpack_vector_f32(bytes(vr["vector_blob"]))
            elif vr["vector_json"]:
                c_vec = json.loads(vr["vector_json"])
            else:
                continue
            cos = _fast_cosine(q_vec, q_norm, c_vec)
            if cos >= 0.30:
                sem_scored.append((cos, str(vr["id"])))
        sem_scored.sort(key=lambda x: x[0], reverse=True)
        for rank_idx, (cos, iid) in enumerate(sem_scored[:60]):
            rrf_scores[iid] = rrf_scores.get(iid, 0.0) + (1.0 / (rrf_k + rank_idx)) + (cos * 0.01)

    if not rrf_scores:
        return {
            "query": clean_q,
            "latency_ms": int((time.perf_counter() - t0) * 1000),
            "mode": "hybrid_semantic" if used_semantic else "lexical_fts5",
            "ocean_threads": ocean_threads[:5],
            "published_leaves": published_leaves,
            "stream_items": [],
        }

    top_cand_ids = [iid for iid, _ in sorted(rrf_scores.items(), key=lambda kv: kv[1], reverse=True)[:60]]
    placeholders = ",".join("?" for _ in top_cand_ids)
    meta_rows = conn.execute(
        f"""
        SELECT i.id, i.source_id, i.title, i.url, i.published_at, i.published_ts,
               i.clean_text, i.access_state, i.ui_icon, i.has_paywall, i.pdf_url, i.pdf_page_count,
               s.name AS source_name, s.tier, s.pedigree, s.region, s.beat
        FROM items i
        JOIN sources s ON s.id = i.source_id
        WHERE i.id IN ({placeholders})
        """,
        top_cand_ids,
    ).fetchall()
    by_id = {str(r["id"]): r for r in meta_rows}
    filtered_ids = [iid for iid in top_cand_ids if iid in by_id]

    used_reranker = False
    rerank_pool = filtered_ids[:rerank_top_k]
    if (
        use_reranker
        and router is not None
        and router.config.nvidia_api_key
        and len(rerank_pool) > 1
    ):
        passages = []
        for iid in rerank_pool:
            r = by_id[iid]
            chunk_hit = pdf_chunk_hits.get(iid)
            body_snip = chunk_hit["snippet"] if chunk_hit else str(r["clean_text"])[:900]
            passages.append(f"{r['title']} ({r['source_name']}). {body_snip}")
        fallback = [rrf_scores[iid] for iid in rerank_pool]
        ranked = router.rerank(clean_q, passages, fallback_scores=fallback)
        used_reranker = True
        ordered_top = [rerank_pool[orig_i] for orig_i, _ in ranked]
        final_ids = ordered_top + filtered_ids[rerank_top_k:]
    else:
        final_ids = filtered_ids

    stream_items: list[dict] = []
    for iid in final_ids[:limit]:
        r = by_id[iid]
        chunk_hit = pdf_chunk_hits.get(iid)
        snippet = chunk_hit["snippet"] if chunk_hit else _extract_snippet(str(r["clean_text"]), query_terms, 240)
        stream_items.append(
            {
                "id": iid,
                "title": str(r["title"]),
                "url": str(r["url"]),
                "pdf_url": str(r["pdf_url"] or ""),
                "pdf_page_count": int(r["pdf_page_count"] or 0),
                "matched_pdf_page": chunk_hit["page_start"] if chunk_hit else None,
                "matched_section": chunk_hit["section_kind"] if chunk_hit else "body",
                "source_id": str(r["source_id"]),
                "source_name": str(r["source_name"]),
                "tier": int(r["tier"]),
                "pedigree": str(r["pedigree"]),
                "region": str(r["region"]),
                "beat": str(r["beat"]),
                "published_at": str(r["published_at"]),
                "access_state": str(r["access_state"]),
                "ui_icon": str(r["ui_icon"]),
                "has_paywall": bool(r["has_paywall"]),
                "snippet": snippet,
                "rrf_score": round(rrf_scores.get(iid, 0.0), 5),
            }
        )

    mode = "hybrid_rrf_reranked" if (used_semantic and used_reranker) else ("hybrid_rrf" if used_semantic else "lexical_fts5")
    return {
        "query": clean_q,
        "latency_ms": int((time.perf_counter() - t0) * 1000),
        "mode": mode,
        "ocean_threads": ocean_threads[:5],
        "published_leaves": published_leaves,
        "stream_items": stream_items,
    }


def export_client_search_index(conn: sqlite3.Connection, target_path: Path, max_items: int = 600) -> dict:
    threads = [
        {
            "slug": str(r["slug"]),
            "guide_title": str(r["guide_title"]),
            "question": str(r["question"]),
            "story_so_far": str(r["story_so_far"] or ""),
            "status": str(r["status"]),
        }
        for r in conn.execute(
            "SELECT t.slug, g.title AS guide_title, t.question, t.story_so_far, t.status "
            "FROM threads t JOIN field_guides g ON g.slug = t.guide_slug"
        ).fetchall()
    ]

    leaves = [
        {
            "packet_id": str(r["packet_id"]),
            "edition_slug": str(r["edition_slug"]),
            "thread_slug": str(r["thread_slug"] or ""),
            "headline": str(r["headline"]),
            "claim": str(r["claim"]),
            "tripwire": str(r["tripwire_condition"] or ""),
        }
        for r in conn.execute(
            "SELECT packet_id, edition_slug, thread_slug, headline, claim, tripwire_condition "
            "FROM published_leaves ORDER BY published_at DESC LIMIT 100"
        ).fetchall()
    ]

    items = [
        {
            "id": str(r["id"]),
            "title": str(r["title"]),
            "url": str(r["url"]),
            "pdf_url": str(r["pdf_url"] or ""),
            "source": str(r["source_name"]),
            "tier": int(r["tier"]),
            "pedigree": str(r["pedigree"]),
            "region": str(r["region"]),
            "date": str(r["published_at"])[:10],
            "icon": str(r["ui_icon"]),
            "excerpt": re.sub(r"\s+", " ", str(r["clean_text"])[:320]).strip(),
        }
        for r in conn.execute(
            """
            SELECT i.id, i.title, i.url, i.pdf_url, i.published_at, i.ui_icon, i.clean_text,
                   s.name AS source_name, s.tier, s.pedigree, s.region
            FROM items i
            JOIN sources s ON s.id = i.source_id
            WHERE i.noise_filtered = 0 AND i.is_satire = 0 AND s.pedigree != 'MICROBLOG_RADAR'
            ORDER BY i.published_ts DESC
            LIMIT ?
            """,
            (max_items,),
        ).fetchall()
    ]

    payload = {
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "threads": threads,
        "leaves": leaves,
        "items": items,
    }
    target_path.parent.mkdir(parents=True, exist_ok=True)
    tmp = target_path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(payload, separators=(",", ":")), encoding="utf-8")
    tmp.replace(target_path)
    return {"threads": len(threads), "leaves": len(leaves), "items": len(items)}
