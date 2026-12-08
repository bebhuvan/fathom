"""CLI commands for managing, validating, auditing, syncing, and live-probing Fathom's source registry."""

from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import time

from fathom.config import FathomConfig
from fathom.db import open_db
from fathom.ingest.cohort import (
    load_source_registry,
    sync_sources_to_db,
    validate_source_registry,
)
from fathom.ingest.dates import resolve_item_date
from fathom.ingest.openalex import OpenAlexClient
from fathom.ingest.pdf_waterfall import resolve_and_extract_pdf
from fathom.ingest.rss import fetch_single_feed
from fathom.ingest.urls import canonicalize_url
from fathom.models import IngestKind


def cmd_sources_validate(args: argparse.Namespace, config: FathomConfig) -> int:
    cfg = config
    if getattr(args, "file", ""):
        cfg = FathomConfig(**{**config.__dict__, "sources_registry_path": Path(args.file)})
    sources = load_source_registry(cfg, include_inactive=True)
    ok, errors, warnings = validate_source_registry(sources)
    active = [s for s in sources if s.get("status") == "active"]
    payload = {
        "ok": ok,
        "registry_path": str(cfg.sources_registry_path),
        "total_sources": len(sources),
        "by_status": dict(Counter(s.get("status", "active") for s in sources)),
        "active_by_speed": dict(Counter(s.get("primary_speed") for s in active)),
        "active_by_format": dict(Counter(s.get("format_kind") for s in active)),
        "active_by_domain": dict(Counter(s.get("default_domain") for s in active)),
        "errors": errors,
        "warnings": warnings,
    }
    print(json.dumps(payload, indent=2))
    return 0 if ok else 1


def cmd_sources_sync_db(_args: argparse.Namespace, config: FathomConfig) -> int:
    conn = open_db(config.db_path)
    counts = sync_sources_to_db(conn, config)
    print(json.dumps({"ok": True, "db_path": str(config.db_path), "synced": counts}, indent=2))
    return 0


def cmd_sources_audit(_args: argparse.Namespace, config: FathomConfig) -> int:
    conn = open_db(config.db_path)
    now = int(time.time())
    rows = conn.execute(
        """
        SELECT s.id, s.name, s.tier, s.pedigree, s.region, s.beat,
               COALESCE(s.primary_speed, 'slow_read') AS primary_speed,
               COALESCE(s.format_kind, 'analyst_dispatch') AS format_kind,
               COALESCE(s.status, 'active') AS status,
               s.expects_pdf, s.last_status,
               COUNT(i.id) AS item_cnt,
               MAX(i.published_ts) AS newest_ts,
               SUM(CASE WHEN i.access_state = 'OPEN_FULL_PDF' THEN 1 ELSE 0 END) AS pdf_cnt,
               SUM(CASE WHEN i.access_state = 'ABSTRACT_ONLY' THEN 1 ELSE 0 END) AS abs_cnt,
               SUM(CASE WHEN i.access_state = 'STUB_OR_NOISE' THEN 1 ELSE 0 END) AS stub_cnt
        FROM sources s
        LEFT JOIN items i ON s.id = i.source_id
        GROUP BY s.id
        ORDER BY s.id
        """
    ).fetchall()

    zero_items: list[dict] = []
    stale_180d: list[dict] = []
    high_stub: list[dict] = []
    zero_pdf: list[dict] = []

    for r in rows:
        if r["status"] != "active":
            continue
        cnt = int(r["item_cnt"] or 0)
        ped = str(r["pedigree"])
        if cnt == 0:
            zero_items.append({"id": r["id"], "name": r["name"], "speed": r["primary_speed"], "last_status": r["last_status"]})
            continue
        newest_ts = int(r["newest_ts"] or 0)
        if newest_ts > 0 and (now - newest_ts) > 180 * 86400 and ped != "MICROBLOG_RADAR":
            stale_180d.append({"id": r["id"], "name": r["name"], "days_old": int((now - newest_ts) / 86400), "items": cnt})
        stub_cnt = int(r["stub_cnt"] or 0)
        if ped != "MICROBLOG_RADAR" and stub_cnt / max(1, cnt) >= 0.60:
            high_stub.append({"id": r["id"], "name": r["name"], "stub_pct": round(100.0 * stub_cnt / cnt, 1), "items": cnt})
        if int(r["expects_pdf"] or 0) == 1 and int(r["pdf_cnt"] or 0) == 0:
            zero_pdf.append({"id": r["id"], "name": r["name"], "abs": int(r["abs_cnt"] or 0), "items": cnt})

    summary = {
        "total_db_sources": len(rows),
        "by_status": dict(Counter(str(r["status"]) for r in rows)),
        "active_by_speed": dict(Counter(str(r["primary_speed"]) for r in rows if r["status"] == "active")),
        "active_by_format": dict(Counter(str(r["format_kind"]) for r in rows if r["status"] == "active")),
        "active_zero_items_count": len(zero_items),
        "active_zero_items": zero_items,
        "active_stale_180d_count": len(stale_180d),
        "active_stale_180d": sorted(stale_180d, key=lambda x: -x["days_old"]),
        "active_high_stub_count": len(high_stub),
        "active_high_stub": high_stub,
        "active_expects_pdf_zero_pdfs_count": len(zero_pdf),
        "active_expects_pdf_zero_pdfs": zero_pdf,
    }
    print(json.dumps(summary, indent=2))
    return 0


def cmd_sources_probe(args: argparse.Namespace, config: FathomConfig) -> int:
    cfg = config
    if getattr(args, "file", ""):
        cfg = FathomConfig(**{**config.__dict__, "sources_registry_path": Path(args.file)})
    all_sources = load_source_registry(cfg, include_inactive=bool(args.id))
    selected = list(all_sources)

    if args.id:
        wanted = {s.strip() for s in args.id.split(",") if s.strip()}
        selected = [s for s in selected if s["id"] in wanted]
    if args.speed:
        selected = [s for s in selected if args.speed in (s.get("eligible_speeds") or []) or s.get("primary_speed") == args.speed]
    if args.new_only:
        conn = open_db(cfg.db_path)
        db_cnts = {
            str(r[0]): int(r[1] or 0)
            for r in conn.execute("SELECT source_id, COUNT(*) FROM items GROUP BY source_id").fetchall()
        }
        selected = [s for s in selected if db_cnts.get(s["id"], 0) == 0]
    if args.limit > 0:
        selected = selected[: args.limit]

    if not selected:
        print(json.dumps({"ok": False, "error": "No matching sources to probe"}, indent=2))
        return 1

    oa_client = OpenAlexClient()
    now_ts = int(time.time())
    results: list[dict] = []
    failures = 0

    for src in selected:
        sid = src["id"]
        ik = src.get("ingest_kind", IngestKind.RSS.value)
        if ik == IngestKind.OPENALEX.value:
            time.sleep(0.2)
            try:
                works = oa_client.fetch_feed_works(src["openalex_filter"], per_page=min(4, int(src.get("per_page", 6))))
                newest_date = max((w.published_date for w in works if w.published_date), default="")
                rec: dict = {
                    "id": sid,
                    "ingest_kind": ik,
                    "ok": len(works) > 0,
                    "items": len(works),
                    "newest_date": newest_date,
                }
                if args.pdf and src.get("expects_pdf") and works:
                    pdf_ok = False
                    pdf_detail = "no_pdf_candidate"
                    for w in works[:3]:
                        iid = hashlib.sha256(f"{sid}|{canonicalize_url(w.landing_url)}".encode("utf-8")).hexdigest()[:16]
                        yr = int(w.published_date[:4]) if w.published_date[:4].isdigit() else None
                        res = resolve_and_extract_pdf(
                            iid,
                            w.title,
                            w.landing_url,
                            cfg,
                            doi=w.doi,
                            published_year=yr,
                            allow_title_oa_search=True,
                            openalex_pdf_urls=w.candidate_pdf_urls,
                            openalex_client=oa_client,
                        )
                        if res.resolved:
                            pdf_ok = True
                            pdf_detail = f"ok:{res.resolution_source}:{res.page_count}p:{res.extracted_chars}c"
                            break
                        pdf_detail = res.failure_reason or "unresolved"
                    rec["pdf_ok"] = pdf_ok
                    rec["pdf_detail"] = pdf_detail
                    if not pdf_ok:
                        rec["ok"] = False
                if not rec["ok"]:
                    failures += 1
                results.append(rec)
            except Exception as exc:
                failures += 1
                results.append({"id": sid, "ingest_kind": ik, "ok": False, "error": f"{type(exc).__name__}: {str(exc)[:120]}"})
            continue

        out = fetch_single_feed(src, cfg)
        newest_age_h = None
        avg_len = 0
        if out.entries:
            ages: list[float] = []
            for ent in out.entries:
                _, pts = resolve_item_date(ent.raw_published, ent.url, src.get("site_url") or src["feed_url"])
                if pts > 0:
                    ages.append(max(0.0, (now_ts - pts) / 3600.0))
            if ages:
                newest_age_h = round(min(ages), 1)
            avg_len = round(sum(len(e.clean_text) for e in out.entries) / len(out.entries))

        rec = {
            "id": sid,
            "ingest_kind": ik,
            "ok": out.ok and (len(out.entries) > 0 or out.not_modified),
            "status": out.status_label,
            "items": len(out.entries),
            "newest_age_hours": newest_age_h,
            "avg_clean_len": avg_len,
        }
        if args.pdf and src.get("expects_pdf") and out.entries:
            pdf_ok = False
            pdf_detail = "no_pdf_candidate"
            for ent in out.entries[:3]:
                iid = hashlib.sha256(f"{sid}|{ent.canonical_url}".encode("utf-8")).hexdigest()[:16]
                res = resolve_and_extract_pdf(
                    iid,
                    ent.title,
                    ent.url,
                    cfg,
                    doi=ent.doi,
                    allow_title_oa_search=(src.get("pedigree") in ("WORKING_PAPER", "ACADEMIC_JOURNAL")),
                    pdf_enclosure_url=ent.pdf_enclosure_url,
                    outbound_links=ent.outbound_links,
                    openalex_client=oa_client,
                )
                if res.resolved:
                    pdf_ok = True
                    pdf_detail = f"ok:{res.resolution_source}:{res.page_count}p:{res.extracted_chars}c"
                    break
                pdf_detail = res.failure_reason or "unresolved"
            rec["pdf_ok"] = pdf_ok
            rec["pdf_detail"] = pdf_detail
            if not pdf_ok:
                rec["ok"] = False

        if not rec["ok"]:
            failures += 1
        results.append(rec)

    print(
        json.dumps(
            {
                "ok": failures == 0,
                "probed": len(results),
                "passed": len(results) - failures,
                "failed": failures,
                "results": results,
            },
            indent=2,
        )
    )
    return 0 if failures == 0 else 1


def register_sources_subparser(subparsers) -> None:
    p_src = subparsers.add_parser("sources", help="Validate, audit, sync, or live-probe Fathom's source registry")
    s_sub = p_src.add_subparsers(dest="sources_cmd", required=True)

    p_val = s_sub.add_parser("validate", help="Validate data/sources.json against the source governance rubric")
    p_val.add_argument("--file", default="", help="Optional path to a candidate sources JSON file")

    s_sub.add_parser("sync-db", help="Non-destructively sync data/sources.json into data/fathom.db")
    s_sub.add_parser("audit", help="Report source health, staleness, stubs, and PDF yield from data/fathom.db")

    p_prb = s_sub.add_parser("probe", help="Live-probe feeds and PDF downloads before admitting or fixing sources")
    p_prb.add_argument("--id", default="", help="Comma-separated source IDs to probe")
    p_prb.add_argument("--speed", default="", help="Filter active sources by speed (fast|slow_read|slow_research|deep|radar)")
    p_prb.add_argument("--new-only", action="store_true", help="Probe only active sources with 0 items in data/fathom.db")
    p_prb.add_argument("--pdf", action="store_true", help="Also verify live %%PDF- download & pdftotext extraction on expects_pdf=true sources")
    p_prb.add_argument("--limit", type=int, default=0, help="Max sources to probe")
    p_prb.add_argument("--file", default="", help="Optional path to a candidate sources JSON file")


def handle_sources_cmd(args: argparse.Namespace, config: FathomConfig) -> int:
    dispatch = {
        "validate": cmd_sources_validate,
        "sync-db": cmd_sources_sync_db,
        "audit": cmd_sources_audit,
        "probe": cmd_sources_probe,
    }
    return dispatch[args.sources_cmd](args, config)
