"""
Stateful, crash-resilient daily ingestion, ETag caching, PDF/Unpaywall resolution,
email-drop ingestion, access classification, and FTS5/vector indexing pipeline.
"""

from __future__ import annotations

import hashlib
import json
import re
import sqlite3
import time
import uuid

from fathom.config import FathomConfig
from fathom.guards.access_classifier import classify_items_access, contract_for_item
from fathom.ingest.cohort import (
    OPENALEX_SOURCES,
    build_rss_cohort,
    load_openalex_sources,
    sync_sources_to_db,
)
from fathom.ingest.dates import resolve_item_date
from fathom.ingest.email_drop import load_email_drop_entries
from fathom.ingest.openalex import OpenAlexClient
from fathom.ingest.pdf_waterfall import resolve_and_extract_pdf
from fathom.ingest.rss import fetch_feed_cohort
from fathom.ingest.urls import canonicalize_url
from fathom.llm.router import NIMRouter
from fathom.models import AccessState


def compute_numeric_density(text: str) -> float:
    nums = len(re.findall(r"\b\d+(?:\.\d+)?%?", text or ""))
    words = max(1, len((text or "").split()))
    return round(nums / (words / 100.0), 3)


def seed_field_guides(conn: sqlite3.Connection, config: FathomConfig) -> int:
    seed_path = config.root_dir / "data" / "field_guides_init.json"
    if not seed_path.exists():
        return 0
    payload = json.loads(seed_path.read_text(encoding="utf-8"))
    now_iso = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    count = 0
    for g in payload.get("field_guides") or []:
        conn.execute(
            """
            INSERT INTO field_guides(slug, title, subtitle, lens_summary, sort_order, active, updated_at)
            VALUES (?, ?, ?, ?, ?, 1, ?)
            ON CONFLICT(slug) DO UPDATE SET
                title=excluded.title,
                subtitle=excluded.subtitle,
                lens_summary=excluded.lens_summary,
                sort_order=excluded.sort_order
            """,
            (g["slug"], g["title"], g["subtitle"], g["lens_summary"], int(g.get("sort_order", 0)), now_iso),
        )
        for th in g.get("threads") or []:
            conn.execute(
                """
                INSERT INTO threads(slug, guide_slug, question, started_at, updated_at)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(slug) DO UPDATE SET
                    guide_slug=excluded.guide_slug,
                    centroid_vector_json=CASE WHEN threads.question != excluded.question THEN '' ELSE threads.centroid_vector_json END,
                    question=excluded.question
                """,
                (th["slug"], g["slug"], th["question"], now_iso[:10], now_iso),
            )
            count += 1
    conn.commit()
    return count


def _upsert_item_and_chunks(
    conn: sqlite3.Connection,
    *,
    source: dict,
    title: str,
    url: str,
    canonical_url: str,
    doi: str,
    raw_published: str,
    clean_text: str,
    raw_tail_text: str,
    outbound_links: list[str],
    now_iso: str,
    config: FathomConfig,
    pdf_enclosure_url: str = "",
    is_substack_html: bool = False,
    openalex_pdf_urls: list[str] | None = None,
    openalex_client: OpenAlexClient | None = None,
    router: NIMRouter | None = None,
    resolve_pdfs: bool = True,
    max_pdfs_counter: list[int] | None = None,
    max_pdfs_limit: int = 15,
    full_char_len: int = 0,
    word_count: int = 0,
) -> tuple[dict, bool]:
    """Upsert one ingested item + optional verified PDF chunks; returns `(item_dict, is_new)`."""
    item_id = hashlib.sha256(f"{source['id']}|{canonical_url}".encode("utf-8")).hexdigest()[:16]
    existing = conn.execute(
        "SELECT published_at, first_seen_at, pdf_status, pdf_local_path, pdf_page_count, pdf_url FROM items WHERE id = ?",
        (item_id,),
    ).fetchone()

    is_new = existing is None
    existing_pub = str(existing["published_at"]) if existing else None
    first_seen = str(existing["first_seen_at"] or now_iso) if existing else now_iso

    pub_iso, pub_ts = resolve_item_date(
        raw_published,
        url,
        source.get("site_url") or source.get("feed_url", ""),
        existing_iso=existing_pub,
        max_future_days=config.max_future_days,
    )

    pdf_resolved = False
    pdf_url = str(existing["pdf_url"] or "") if existing else ""
    pdf_local = str(existing["pdf_local_path"] or "") if existing else ""
    pdf_status = str(existing["pdf_status"] or "") if existing else ""
    pdf_pages = int(existing["pdf_page_count"] or 0) if existing else 0

    existing_chunk_cnt = conn.execute(
        "SELECT COUNT(*) FROM document_chunks WHERE item_id = ?", (item_id,)
    ).fetchone()[0]
    if existing_chunk_cnt > 0 and pdf_pages > 0:
        pdf_resolved = True

    can_try_pdf = (
        resolve_pdfs
        and not pdf_resolved
        and bool(source.get("expects_pdf"))
        and (max_pdfs_counter is None or max_pdfs_counter[0] < max_pdfs_limit)
    )
    res = None
    if can_try_pdf:
        if max_pdfs_counter is not None:
            max_pdfs_counter[0] += 1
        pub_yr = int(pub_iso[:4]) if pub_iso[:4].isdigit() else None
        allow_title_oa = source.get("pedigree") in ("WORKING_PAPER", "ACADEMIC_JOURNAL")
        res = resolve_and_extract_pdf(
            item_id,
            title,
            url,
            config,
            doi=doi,
            published_year=pub_yr,
            allow_title_oa_search=allow_title_oa,
            pdf_enclosure_url=pdf_enclosure_url,
            outbound_links=outbound_links,
            openalex_pdf_urls=openalex_pdf_urls,
            openalex_client=openalex_client,
            router=router,
        )
        if res.resolved and res.chunks:
            pdf_resolved = True
            pdf_url = res.pdf_url
            pdf_local = res.local_pdf_path
            pdf_status = f"ok:{res.resolution_source}"
            pdf_pages = res.page_count
            merged_sections = "\n\n".join(c.text for c in res.chunks if c.text)
            combined_full = f"{clean_text}\n\n{merged_sections}" if clean_text else merged_sections
            full_char_len = max(full_char_len, len(combined_full))
            word_count = max(word_count, len(combined_full.split()))
            clean_text = combined_full[:24000]
        else:
            pdf_status = res.failure_reason or "unresolved"
    elif pdf_resolved:
        # Preserve extracted PDF chunks in `clean_text` on subsequent re-ingests so `clean_text` & `content_hash` never shrink!
        stored_chunks = [
            str(r[0])
            for r in conn.execute(
                "SELECT text FROM document_chunks WHERE item_id = ? ORDER BY chunk_index ASC", (item_id,)
            ).fetchall()
            if r[0]
        ]
        if stored_chunks:
            merged_sections = "\n\n".join(stored_chunks)
            combined_full = f"{clean_text}\n\n{merged_sections}" if clean_text else merged_sections
            full_char_len = max(full_char_len, len(combined_full))
            word_count = max(word_count, len(combined_full.split()))
            clean_text = combined_full[:24000]

    eff_full_chars = max(full_char_len, len(clean_text))
    eff_words = max(word_count, len(clean_text.split()))
    content_hash = hashlib.sha256(f"{title}\n{clean_text[:5000]}\n{pdf_resolved}".encode("utf-8")).hexdigest()
    num_dens = compute_numeric_density(clean_text)

    conn.execute(
        """
        INSERT INTO items(
            id, source_id, title, url, canonical_url, doi, published_at, published_ts, first_seen_at,
            clean_text, char_len, full_char_len, word_count, numeric_density, outbound_links_json, content_hash,
            pdf_url, pdf_local_path, pdf_status, pdf_page_count
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(id) DO UPDATE SET
            title=excluded.title,
            published_at=excluded.published_at,
            published_ts=excluded.published_ts,
            clean_text=excluded.clean_text,
            char_len=excluded.char_len,
            full_char_len=MAX(COALESCE(items.full_char_len, 0), excluded.full_char_len),
            word_count=MAX(COALESCE(items.word_count, 0), excluded.word_count),
            numeric_density=excluded.numeric_density,
            outbound_links_json=excluded.outbound_links_json,
            content_hash=excluded.content_hash,
            pdf_url=excluded.pdf_url,
            pdf_local_path=excluded.pdf_local_path,
            pdf_status=excluded.pdf_status,
            pdf_page_count=excluded.pdf_page_count
        """,
        (
            item_id,
            source["id"],
            title,
            url,
            canonical_url,
            doi,
            pub_iso,
            pub_ts,
            first_seen,
            clean_text,
            len(clean_text),
            eff_full_chars,
            eff_words,
            num_dens,
            json.dumps(outbound_links),
            content_hash,
            pdf_url,
            pdf_local,
            pdf_status,
            pdf_pages,
        ),
    )

    if can_try_pdf and pdf_resolved and res is not None and existing_chunk_cnt == 0:
        conn.execute("DELETE FROM document_chunks WHERE item_id = ?", (item_id,))
        conn.execute("DELETE FROM document_chunks_fts WHERE item_id = ?", (item_id,))
        for ch in res.chunks:
            conn.execute(
                """
                INSERT INTO document_chunks(item_id, chunk_index, section_kind, page_start, page_end, extraction_method, text)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (item_id, ch.chunk_index, ch.section_kind, ch.page_start, ch.page_end, ch.extraction_method, ch.text),
            )
            conn.execute(
                """
                INSERT INTO document_chunks_fts(item_id, chunk_index, section_kind, page_start, text)
                VALUES (?, ?, ?, ?, ?)
                """,
                (item_id, ch.chunk_index, ch.section_kind, ch.page_start or 1, ch.text),
            )

    item_dict = {
        "id": item_id,
        "source_id": source["id"],
        "source_name": source["name"],
        "tier": source["tier"],
        "pedigree": source["pedigree"],
        "known_paywall_mode": source.get("known_paywall_mode", "auto"),
        "requires_proxy": bool(source.get("requires_proxy")),
        "is_substack_html": is_substack_html,
        "expects_pdf": bool(source.get("expects_pdf")),
        "pdf_resolved": pdf_resolved,
        "pdf_status": pdf_status,
        "pdf_page_count": pdf_pages,
        "title": title,
        "url": url,
        "published_ts": pub_ts,
        "clean_text": clean_text,
        "raw_tail_text": raw_tail_text,
        "content_hash": content_hash,
    }
    return item_dict, is_new


def run_incremental_ingest(
    conn: sqlite3.Connection,
    config: FathomConfig,
    *,
    router: NIMRouter | None = None,
    include_openalex: bool = True,
    include_radar: bool = True,
    resolve_pdfs: bool = True,
    max_pdfs_per_run: int = 220,
    source_filter: set[str] | None = None,
) -> dict:
    """
    Execute full incremental multi-source ingest + conditional 304 caching + PDF/Unpaywall waterfall
    + email dropzone + model-calibrated access gating.
    """
    run_id = f"ing-{int(time.time())}-{uuid.uuid4().hex[:6]}"
    now_iso = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    conn.execute(
        "INSERT INTO pipeline_runs(run_id, stage, status, started_at) VALUES (?, 'ingest', 'RUNNING', ?)",
        (run_id, now_iso),
    )
    conn.commit()

    seed_field_guides(conn, config)
    sync_sources_to_db(conn, config)
    oa_client = OpenAlexClient()
    rss_cohort = build_rss_cohort(config, include_radar=include_radar)
    if source_filter:
        rss_cohort = [s for s in rss_cohort if s["id"] in source_filter]

    # Attach cached `etag` / `last_modified` / `item_count` from SQLite for polite 304 checks
    cached_headers = {
        str(r["id"]): (str(r["etag"] or ""), str(r["last_modified"] or ""), int(r["item_count"] or 0))
        for r in conn.execute("SELECT id, etag, last_modified, item_count FROM sources").fetchall()
    }
    for s in rss_cohort:
        et, lm, prev_cnt = cached_headers.get(s["id"], ("", "", 0))
        s["etag"] = et
        s["last_modified"] = lm
        s["prev_item_count"] = prev_cnt

    outcomes = fetch_feed_cohort(rss_cohort, config)
    touched_items: list[dict] = []
    pdf_counter = [0]
    ok_sources = 0
    not_modified_sources = 0
    new_items = 0

    for out in outcomes:
        src = out.source
        if out.ok:
            ok_sources += 1
        if out.not_modified:
            not_modified_sources += 1
        effective_count = int(src.get("prev_item_count", 0)) if out.not_modified else len(out.entries)
        conn.execute(
            """
            INSERT INTO sources(
                id, name, tier, pedigree, region, beat, feed_url, site_url,
                requires_proxy, expects_pdf, known_paywall_mode,
                ingest_kind, primary_speed, eligible_speeds_json, format_kind,
                status, status_reason, verified_at, etag, last_modified,
                last_status, item_count, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
                name=excluded.name,
                tier=excluded.tier,
                pedigree=excluded.pedigree,
                site_url=excluded.site_url,
                requires_proxy=excluded.requires_proxy,
                expects_pdf=excluded.expects_pdf,
                known_paywall_mode=excluded.known_paywall_mode,
                ingest_kind=excluded.ingest_kind,
                primary_speed=excluded.primary_speed,
                eligible_speeds_json=excluded.eligible_speeds_json,
                format_kind=excluded.format_kind,
                status=excluded.status,
                status_reason=excluded.status_reason,
                verified_at=excluded.verified_at,
                etag=excluded.etag,
                last_modified=excluded.last_modified,
                last_status=excluded.last_status,
                item_count=excluded.item_count,
                updated_at=excluded.updated_at
            """,
            (
                src["id"],
                src["name"],
                src["tier"],
                src["pedigree"],
                src["region"],
                src["beat"],
                src["feed_url"],
                src.get("site_url", ""),
                int(bool(src.get("requires_proxy"))),
                int(bool(src.get("expects_pdf"))),
                src.get("known_paywall_mode", "auto"),
                src.get("ingest_kind", "rss"),
                src.get("primary_speed", "slow_read"),
                json.dumps(src.get("eligible_speeds") or ["fast", "slow_read", "deep"]),
                src.get("format_kind", "analyst_dispatch"),
                src.get("status", "active"),
                src.get("status_reason", ""),
                src.get("verified_at", ""),
                out.etag,
                out.last_modified,
                out.status_label,
                effective_count,
                now_iso,
            ),
        )

        src_new = 0
        src_pdf_counter = [0]
        for entry in out.entries:
            allow_src_pdf = resolve_pdfs and (src_pdf_counter[0] < 4) and (pdf_counter[0] < max_pdfs_per_run)
            item_dict, was_new = _upsert_item_and_chunks(
                conn,
                source=src,
                title=entry.title,
                url=entry.url,
                canonical_url=entry.canonical_url,
                doi=entry.doi,
                raw_published=entry.raw_published,
                clean_text=entry.clean_text,
                raw_tail_text=entry.raw_tail_text,
                outbound_links=entry.outbound_links,
                now_iso=now_iso,
                config=config,
                pdf_enclosure_url=entry.pdf_enclosure_url,
                is_substack_html=entry.is_substack_html,
                openalex_client=oa_client,
                router=None,
                resolve_pdfs=allow_src_pdf,
                max_pdfs_counter=src_pdf_counter,
                max_pdfs_limit=4,
                full_char_len=entry.full_char_len,
                word_count=entry.word_count,
            )
            if allow_src_pdf and item_dict.get("pdf_resolved"):
                pdf_counter[0] += 1
            touched_items.append(item_dict)
            if was_new:
                src_new += 1
                new_items += 1

        conn.execute(
            """
            INSERT INTO fetch_logs(run_id, source_id, status, http_code, used_proxy, item_count, new_item_count, latency_ms, error, fetched_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                run_id,
                src["id"],
                "ok" if out.ok else "error",
                out.http_code,
                int(out.used_proxy),
                len(out.entries),
                src_new,
                out.latency_ms,
                out.error,
                now_iso,
            ),
        )
        conn.commit()

    # 2. OpenAlex Academic Journals & Working Papers
    oa_pool = load_openalex_sources(config) if config.sources_registry_path != FathomConfig().sources_registry_path else (load_openalex_sources(config) or OPENALEX_SOURCES)
    oa_sources = [s for s in oa_pool if not source_filter or s["id"] in source_filter] if include_openalex else []
    for oa_src in oa_sources:
        t0 = time.perf_counter()
        try:
            works = oa_client.fetch_feed_works(oa_src["openalex_filter"], per_page=int(oa_src.get("per_page", 6)))
            ok_sources += 1
            conn.execute(
                """
                INSERT INTO sources(
                    id, name, tier, pedigree, region, beat, feed_url, site_url,
                    requires_proxy, expects_pdf, known_paywall_mode,
                    ingest_kind, primary_speed, eligible_speeds_json, format_kind,
                    status, status_reason, verified_at, last_status, item_count, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0, ?, ?, 'openalex', ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    ingest_kind='openalex',
                    primary_speed=excluded.primary_speed,
                    eligible_speeds_json=excluded.eligible_speeds_json,
                    format_kind=excluded.format_kind,
                    status=excluded.status,
                    verified_at=excluded.verified_at,
                    last_status=excluded.last_status,
                    item_count=excluded.item_count,
                    updated_at=excluded.updated_at
                """,
                (
                    oa_src["id"],
                    oa_src["name"],
                    oa_src["tier"],
                    oa_src["pedigree"],
                    oa_src["region"],
                    oa_src["beat"],
                    f"openalex:{oa_src['openalex_filter']}",
                    oa_src.get("site_url") or "https://openalex.org",
                    int(bool(oa_src.get("expects_pdf", True))),
                    oa_src.get("known_paywall_mode", "freemium"),
                    oa_src.get("primary_speed", "slow_research"),
                    json.dumps(oa_src.get("eligible_speeds") or ["slow_research", "deep"]),
                    oa_src.get("format_kind", "peer_reviewed_journal"),
                    oa_src.get("status", "active"),
                    oa_src.get("status_reason", ""),
                    oa_src.get("verified_at", ""),
                    f"OK OpenAlex ({len(works)} works)",
                    len(works),
                    now_iso,
                ),
            )
            src_new = 0
            oa_pdf_counter = [0]
            for w in works:
                allow_oa_pdf = resolve_pdfs and (oa_pdf_counter[0] < 4) and (pdf_counter[0] < max_pdfs_per_run)
                body_txt = w.abstract_text or f"{w.title} ({w.venue_name}, {w.published_date})"
                item_dict, was_new = _upsert_item_and_chunks(
                    conn,
                    source=oa_src,
                    title=w.title,
                    url=w.landing_url,
                    canonical_url=canonicalize_url(w.landing_url),
                    doi=w.doi,
                    raw_published=w.published_date,
                    clean_text=body_txt,
                    raw_tail_text=body_txt[-500:],
                    outbound_links=[],
                    now_iso=now_iso,
                    config=config,
                    openalex_pdf_urls=w.candidate_pdf_urls,
                    openalex_client=oa_client,
                    router=None,
                    resolve_pdfs=allow_oa_pdf,
                    max_pdfs_counter=oa_pdf_counter,
                    max_pdfs_limit=4,
                )
                if allow_oa_pdf and item_dict.get("pdf_resolved"):
                    pdf_counter[0] += 1
                touched_items.append(item_dict)
                if was_new:
                    src_new += 1
                    new_items += 1
            conn.execute(
                """
                INSERT INTO fetch_logs(run_id, source_id, status, http_code, used_proxy, item_count, new_item_count, latency_ms, error, fetched_at)
                VALUES (?, ?, 'ok', 200, 0, ?, ?, ?, '', ?)
                """,
                (run_id, oa_src["id"], len(works), src_new, int((time.perf_counter() - t0) * 1000), now_iso),
            )
            conn.commit()
        except Exception as exc:
            conn.execute(
                """
                INSERT INTO fetch_logs(run_id, source_id, status, http_code, used_proxy, item_count, new_item_count, latency_ms, error, fetched_at)
                VALUES (?, ?, 'error', 0, 0, 0, 0, ?, ?, ?)
                """,
                (run_id, oa_src["id"], int((time.perf_counter() - t0) * 1000), str(exc)[:140], now_iso),
            )
            conn.commit()

    # 3. Email-to-JSON Think-Tank Dropzone (`data/email_drop/*.json`)
    email_records = load_email_drop_entries(config) if not source_filter else []
    for rec in email_records:
        esrc = rec["source"]
        conn.execute(
            """
            INSERT INTO sources(
                id, name, tier, pedigree, region, beat, feed_url, site_url,
                requires_proxy, expects_pdf, known_paywall_mode, last_status, item_count, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0, ?, ?, 'OK Email Drop', 1, ?)
            ON CONFLICT(id) DO UPDATE SET last_status='OK Email Drop', item_count=item_count+1, updated_at=excluded.updated_at
            """,
            (
                esrc["id"],
                esrc["name"],
                esrc["tier"],
                esrc["pedigree"],
                esrc["region"],
                esrc["beat"],
                esrc["feed_url"],
                esrc["site_url"],
                int(esrc["expects_pdf"]),
                esrc["known_paywall_mode"],
                now_iso,
            ),
        )
        item_dict, was_new = _upsert_item_and_chunks(
            conn,
            source=esrc,
            title=rec["title"],
            url=rec["url"],
            canonical_url=rec["canonical_url"],
            doi=rec["doi"],
            raw_published=rec["raw_published"],
            clean_text=rec["clean_text"],
            raw_tail_text=rec["raw_tail_text"],
            outbound_links=rec["outbound_links"],
            now_iso=now_iso,
            config=config,
            pdf_enclosure_url=rec["pdf_enclosure_url"],
            openalex_client=oa_client,
            router=router,
            resolve_pdfs=resolve_pdfs,
        )
        touched_items.append(item_dict)
        if was_new:
            new_items += 1
    if email_records:
        conn.commit()

    # 4. Classify Access State, Paywall Icons, and Satire Gate across non-radar touched items
    radar_items = [it for it in touched_items if it.get("pedigree") == "MICROBLOG_RADAR"]
    prose_items = [it for it in touched_items if it.get("pedigree") != "MICROBLOG_RADAR"]

    verdicts = classify_items_access(prose_items, router, conn=conn) if prose_items else {}
    state_counts: dict[str, int] = {}

    for rit in radar_items:
        # Microblog radar items are strictly metadata/outbound-link signals — NEVER indexed into `items_fts` or prose!
        conn.execute(
            """
            UPDATE items
            SET access_state = 'STUB_OR_NOISE',
                evidence_depth = 'METADATA_ONLY',
                has_paywall = 0,
                paywall_prob = 0.0,
                ui_icon = 'none',
                is_satire = 0,
                noise_filtered = 1,
                noise_reason = 'microblog_radar_link_only'
            WHERE id = ?
            """,
            (rit["id"],),
        )
        conn.execute("DELETE FROM items_fts WHERE id = ?", (rit["id"],))
        state_counts["MICROBLOG_RADAR"] = state_counts.get("MICROBLOG_RADAR", 0) + 1

    for it in prose_items:
        iid = it["id"]
        v = verdicts[iid]
        contract = contract_for_item(v, int(it["tier"]))
        is_noise = 1 if (v.access_state == AccessState.STUB_OR_NOISE or v.is_satire_or_fiction) else 0
        noise_reason = v.reason if is_noise else ""
        if v.is_satire_or_fiction:
            noise_reason = f"satire_or_fiction:{v.satire_prob:.2f}"

        state_counts[v.access_state.value] = state_counts.get(v.access_state.value, 0) + 1

        conn.execute(
            """
            UPDATE items
            SET access_state = ?,
                evidence_depth = ?,
                has_paywall = ?,
                paywall_prob = ?,
                ui_icon = ?,
                is_satire = ?,
                noise_filtered = ?,
                noise_reason = ?
            WHERE id = ?
            """,
            (
                v.access_state.value,
                contract.evidence_depth.value,
                int(v.has_paywall),
                v.paywall_prob,
                contract.ui_icon.value,
                int(v.is_satire_or_fiction),
                is_noise,
                noise_reason,
                iid,
            ),
        )
        conn.execute("DELETE FROM items_fts WHERE id = ?", (iid,))
        if not is_noise:
            conn.execute(
                "INSERT INTO items_fts(id, source_id, title, clean_text) VALUES (?, ?, ?, ?)",
                (iid, it["source_id"], it["title"], it["clean_text"]),
            )
    conn.commit()

    stats = {
        "run_id": run_id,
        "sources_attempted": len(rss_cohort) + len(oa_sources),
        "sources_healthy": ok_sources,
        "sources_not_modified_304": not_modified_sources,
        "email_drop_items": len(email_records),
        "items_touched": len(touched_items),
        "new_items": new_items,
        "pdfs_attempted": pdf_counter[0],
        "access_state_breakdown": state_counts,
    }
    conn.execute(
        "UPDATE pipeline_runs SET status = 'OK', finished_at = ?, stats_json = ? WHERE run_id = ?",
        (time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), json.dumps(stats), run_id),
    )
    conn.commit()
    return stats


def run_incremental_embeddings(conn: sqlite3.Connection, router: NIMRouter, limit: int = 250) -> dict:
    """Embed non-noise factual items missing from `embeddings_cache` via rate-limited NIMRouter."""
    rows = conn.execute(
        """
        SELECT i.id, i.title, i.clean_text, i.content_hash
        FROM items i
        JOIN sources s ON s.id = i.source_id
        LEFT JOIN embeddings_cache e ON e.content_hash = i.content_hash
        WHERE i.noise_filtered = 0 AND i.is_satire = 0
          AND s.pedigree != 'MICROBLOG_RADAR'
          AND e.content_hash IS NULL
        ORDER BY i.published_ts DESC
        LIMIT ?
        """,
        (limit,),
    ).fetchall()
    pairs = [(str(r["content_hash"]), f"{r['title']}\n\n{str(r['clean_text'])[:1800]}") for r in rows]
    before_calls = router.call_stats["api_calls"]
    vecs = router.embed_passages(pairs)
    return {
        "candidate_items": len(rows),
        "embedded_ready": len(vecs),
        "api_calls_used": router.call_stats["api_calls"] - before_calls,
        "bisections": router.call_stats["bisections"],
    }
