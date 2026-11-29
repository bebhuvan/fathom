"""
OpenAlex Literature Trail Enricher (`literature_cache`).

When a Sounding or Paper-to-Pulse cites an academic working paper or journal article,
fetches its highest-impact foundational precursors (`referenced_works` sorted by citation count)
so readers see *where this paper sits in the intellectual lineage* (e.g., Farrell & Newman 2019).
"""

from __future__ import annotations

import json
import sqlite3
import time
import urllib.parse

from fathom.ingest.openalex import OPENALEX_BASE, OpenAlexClient, parse_openalex_work


def enrich_literature_trail(
    conn: sqlite3.Connection,
    *,
    doi: str = "",
    title: str = "",
    client: OpenAlexClient | None = None,
    max_neighbors: int = 3,
) -> list[dict]:
    lookup_key = (doi.strip().lower() or title.strip().lower()[:120])
    if not lookup_key:
        return []

    cached = conn.execute(
        "SELECT neighbors_json FROM literature_cache WHERE lookup_key = ? ORDER BY updated_at DESC LIMIT 1",
        (lookup_key,),
    ).fetchone()
    if cached and cached["neighbors_json"] is not None:
        return json.loads(cached["neighbors_json"])

    oa = client or OpenAlexClient()
    work = oa.resolve_work(doi=doi, title=title)
    now_iso = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    if not work or not work.referenced_work_ids:
        # Cache negative/empty result keyed by `empty:{lookup_key}` so we don't re-query OpenAlex on every compose run
        conn.execute(
            """
            INSERT OR REPLACE INTO literature_cache(
                work_id, lookup_key, title, venue, pub_year, is_oa, oa_pdf_url, abstract_text, neighbors_json, updated_at
            ) VALUES (?, ?, ?, '', 0, 0, '', '', '[]', ?)
            """,
            (work.work_id if work else f"miss:{lookup_key[:64]}", lookup_key, title[:160], now_iso),
        )
        conn.commit()
        return []

    # Batch-query top referenced works sorted by citation authority (`cited_by_count:desc`)
    ref_ids = "|".join(work.referenced_work_ids[:12])
    params = urllib.parse.urlencode(
        {
            "filter": f"openalex_id:{ref_ids}",
            "sort": "cited_by_count:desc",
            "per-page": str(max_neighbors),
        }
    )
    neighbors: list[dict] = []
    try:
        data = oa.json_get(f"{OPENALEX_BASE}/works?{params}", 15)
        for r in data.get("results") or []:
            nw = parse_openalex_work(r)
            neighbors.append(
                {
                    "work_id": nw.work_id,
                    "title": nw.title,
                    "authors": nw.authors[:3],
                    "year": nw.published_date[:4] if nw.published_date else "",
                    "venue": nw.venue_name,
                    "url": nw.landing_url,
                    "oa_pdf_url": nw.candidate_pdf_urls[0] if nw.candidate_pdf_urls else "",
                }
            )
    except Exception:
        return []

    conn.execute(
        """
        INSERT OR REPLACE INTO literature_cache(
            work_id, lookup_key, title, venue, pub_year, is_oa, oa_pdf_url, abstract_text, neighbors_json, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            f"{work.work_id}:{lookup_key[:40]}",
            lookup_key,
            work.title,
            work.venue_name,
            int(work.published_date[:4]) if work.published_date[:4].isdigit() else 0,
            int(work.is_oa),
            work.candidate_pdf_urls[0] if work.candidate_pdf_urls else "",
            work.abstract_text[:2000],
            json.dumps(neighbors),
            now_iso,
        ),
    )
    conn.commit()
    return neighbors
