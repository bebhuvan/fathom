"""Command-line interface for Fathom V1's multi-modal ingestion, enrichment, synthesis, search, and site rendering."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from fathom.cli.sources import handle_sources_cmd, register_sources_subparser
from fathom.cli.triage import run_triage
from fathom.config import FathomConfig
from fathom.db import open_db
from fathom.enrich.indicators import refresh_indicators
from fathom.guards.access_classifier import classify_items_access
from fathom.llm.router import NIMRouter
from fathom.pipeline.edition_builder import build_and_export_edition
from fathom.pipeline.orchestrator import run_incremental_embeddings, run_incremental_ingest, seed_field_guides
from fathom.pipeline.verifier import verify_database_integrity
from fathom.search.engine import search_fathom
from fathom.signals.stream import build_and_export_stream_wire
from fathom.site.renderer import render_static_site
from fathom.site.server import serve_fathom_site


def cmd_ingest(args: argparse.Namespace, config: FathomConfig) -> int:
    conn = open_db(config.db_path)
    router = NIMRouter(config, conn=conn) if (config.nvidia_api_key or config.gemini_api_key) else None
    src_filter = {s.strip() for s in args.sources.split(",") if s.strip()} if args.sources else None

    stats = run_incremental_ingest(
        conn,
        config,
        router=router,
        include_openalex=not args.no_openalex,
        include_radar=not args.no_radar,
        resolve_pdfs=not args.no_pdfs,
        max_pdfs_per_run=args.max_pdfs,
        source_filter=src_filter,
    )
    print(json.dumps(stats, indent=2))
    return 0


def cmd_enrich(args: argparse.Namespace, config: FathomConfig) -> int:
    conn = open_db(config.db_path)
    seeded = seed_field_guides(conn, config)
    ind_stats = refresh_indicators(conn, config, max_age_hours=0.0 if args.force else 24.0)
    print(json.dumps({"threads_seeded": seeded, **ind_stats}, indent=2))
    return 0


def cmd_index(args: argparse.Namespace, config: FathomConfig) -> int:
    conn = open_db(config.db_path)
    router = NIMRouter(config, conn=conn)
    stats = run_incremental_embeddings(conn, router, limit=args.limit)
    print(json.dumps(stats, indent=2))
    return 0


def cmd_compose(args: argparse.Namespace, config: FathomConfig) -> int:
    conn = open_db(config.db_path)
    router = NIMRouter(config, conn=conn)
    stats = build_and_export_edition(
        conn,
        config,
        router,
        max_packets=args.max_packets,
        max_papers=args.max_papers,
        max_indies=args.max_indies,
        max_stream=args.max_stream,
        refresh_open_data=not args.skip_open_data,
        edition_slot=args.slot,
    )
    site_stats = render_static_site(config)
    print(json.dumps({**stats, **site_stats}, indent=2))
    return 0


def cmd_run_daily(args: argparse.Namespace, config: FathomConfig) -> int:
    """Crash-proof daily orchestrator: Ingest -> Verify DB -> Enrich -> Compose -> Export -> Render Site."""
    conn = open_db(config.db_path)
    router = NIMRouter(config, conn=conn)
    src_filter = {s.strip() for s in args.sources.split(",") if s.strip()} if args.sources else None

    ing_stats = run_incremental_ingest(
        conn,
        config,
        router=router,
        max_pdfs_per_run=args.max_pdfs,
        source_filter=src_filter,
    )
    db_rep = verify_database_integrity(conn, min_healthy_sources=args.min_healthy)
    if not db_rep.ok:
        print(json.dumps({"ok": False, "stage": "verify_db", "errors": db_rep.errors}, indent=2), file=sys.stderr)
        return 1

    ed_stats = build_and_export_edition(
        conn,
        config,
        router,
        max_packets=args.max_packets,
        max_papers=args.max_papers,
        max_indies=args.max_indies,
        max_stream=args.max_stream,
        edition_slot=args.slot,
    )
    site_stats = render_static_site(config)
    print(json.dumps({"ok": True, "ingest": ing_stats, "edition": ed_stats, "site": site_stats}, indent=2))
    return 0


def cmd_search(args: argparse.Namespace, config: FathomConfig) -> int:
    conn = open_db(config.db_path)
    use_live = (not args.lexical_only) and bool(config.nvidia_api_key)
    router = NIMRouter(config, conn=conn) if use_live else None
    res = search_fathom(
        conn,
        config,
        router,
        args.query,
        limit=args.limit,
        tier_filter=args.tier,
        access_filter=args.access or None,
        region_filter=args.region or None,
        max_age_days=args.max_age_days,
        use_semantic=use_live,
        use_reranker=use_live and (not args.no_rerank),
    )
    print(json.dumps(res, indent=2))
    return 0


def cmd_render_site(args: argparse.Namespace, config: FathomConfig) -> int:
    out_dir = Path(args.out_dir) if args.out_dir else None
    stats = render_static_site(config, out_dir=out_dir)
    print(json.dumps(stats, indent=2))
    return 0


def cmd_serve(args: argparse.Namespace, config: FathomConfig) -> int:
    out_dir = Path(args.out_dir) if args.out_dir else (config.root_dir / "site")
    if not (out_dir / "index.html").exists():
        render_static_site(config, out_dir=out_dir)
    serve_fathom_site(
        config,
        site_dir=out_dir,
        host=args.host,
        port=args.port,
        enable_live_rerank=args.live_rerank,
    )
    return 0


def cmd_verify(args: argparse.Namespace, config: FathomConfig) -> int:
    conn = open_db(config.db_path)
    report = verify_database_integrity(conn, min_healthy_sources=args.min_healthy)
    for w in report.warnings:
        print(f"WARN: {w}", file=sys.stderr)
    for e in report.errors:
        print(f"FAIL: {e}", file=sys.stderr)
    print(json.dumps({"ok": report.ok, "metrics": report.metrics}, indent=2))
    return 0 if report.ok else 1


def cmd_eval_access(_args: argparse.Namespace, config: FathomConfig) -> int:
    eval_path = config.root_dir / "data" / "eval" / "access_calibration_set.json"
    cases = json.loads(eval_path.read_text(encoding="utf-8"))["cases"]
    router = NIMRouter(config, conn=None) if (config.nvidia_api_key or config.gemini_api_key) else None

    verdicts = classify_items_access(cases, router, conn=None)
    exact_state = 0
    exact_paywall = 0
    exact_satire = 0
    rows = []

    for c in cases:
        v = verdicts[c["id"]]
        allowed_states = (
            {c["expected_access_state"], "STUB_OR_NOISE"}
            if c.get("expected_is_satire")
            else {c["expected_access_state"]}
        )
        s_ok = v.access_state.value in allowed_states
        p_ok = v.has_paywall == c["expected_has_paywall"]
        sat_ok = v.is_satire_or_fiction == c["expected_is_satire"]
        exact_state += int(s_ok)
        exact_paywall += int(p_ok)
        exact_satire += int(sat_ok)
        rows.append(
            {
                "id": c["id"],
                "got_state": v.access_state.value,
                "expected_state": c["expected_access_state"],
                "paywall_prob": v.paywall_prob,
                "satire_prob": v.satire_prob,
                "model": v.classifier_model,
                "calibrated_by": v.calibrated_by,
                "match": s_ok and p_ok and sat_ok,
            }
        )

    n = len(cases)
    summary = {
        "total_cases": n,
        "state_accuracy": round(exact_state / n, 3),
        "paywall_icon_accuracy": round(exact_paywall / n, 3),
        "satire_gate_accuracy": round(exact_satire / n, 3),
        "details": rows,
    }
    print(json.dumps(summary, indent=2))
    return 0 if (exact_paywall == n and exact_satire == n) else 1


def cmd_status(_args: argparse.Namespace, config: FathomConfig) -> int:
    conn = open_db(config.db_path)
    report = verify_database_integrity(conn, min_healthy_sources=0)
    by_state = dict(conn.execute("SELECT access_state, COUNT(*) FROM items GROUP BY access_state").fetchall())
    by_icon = dict(conn.execute("SELECT ui_icon, COUNT(*) FROM items GROUP BY ui_icon").fetchall())
    threads_cnt = conn.execute("SELECT COUNT(*) FROM threads").fetchone()[0]
    ind_cnt = conn.execute("SELECT COUNT(*) FROM indicators_cache").fetchone()[0]
    tw_cnt = conn.execute("SELECT COUNT(*) FROM tripwires").fetchone()[0]
    cross_cnt = conn.execute("SELECT COUNT(*) FROM thread_crossings WHERE approved = 1").fetchone()[0]
    print(
        json.dumps(
            {
                "proxy_url": config.substack_proxy_url,
                "nvidia_key_configured": bool(config.nvidia_api_key),
                "gemini_key_configured": bool(config.gemini_api_key),
                "running_threads_count": threads_cnt,
                "tracked_tripwires_count": tw_cnt,
                "verified_thread_crossings_count": cross_cnt,
                "cached_indicators_count": ind_cnt,
                "metrics": report.metrics,
                "by_access_state": by_state,
                "by_ui_icon": by_icon,
            },
            indent=2,
        )
    )
    return 0


def cmd_triage(args: argparse.Namespace, config: FathomConfig) -> int:
    conn = open_db(config.db_path)
    stats = run_triage(conn, config, auto_filter_ready=args.auto_filter_ready, include_held=args.include_held)
    render_static_site(config)
    print(json.dumps(stats, indent=2))
    return 0


def cmd_stream(args: argparse.Namespace, config: FathomConfig) -> int:
    """Fast standalone refresh of Techmeme-style `stream.json` + cross-domain `network.json`."""
    import time as _time
    from fathom.memory.connections import discover_and_adjudicate_crossings
    from fathom.memory.threads import ensure_thread_centroids
    from fathom.pipeline.edition_builder import export_memory_snapshots

    conn = open_db(config.db_path)
    seed_field_guides(conn, config)
    router = NIMRouter(config, conn=conn) if (config.nvidia_api_key or config.gemini_api_key) else None
    if router and config.nvidia_api_key:
        ensure_thread_centroids(conn, router)

    ed_path = config.site_cache_dir / "latest_edition.json"
    ed = json.loads(ed_path.read_text(encoding="utf-8")) if ed_path.exists() else {}
    edition_slug = str(ed.get("edition_slug") or _time.strftime("edition-%Y-%m-%d", _time.gmtime()))

    stream_bundle = build_and_export_stream_wire(
        conn,
        config,
        router,
        edition_slug=edition_slug,
        soundings=ed.get("soundings") or [],
        max_entries=args.max_entries,
    )
    new_crossings = []
    if args.adjudicate_network and router and config.nvidia_api_key:
        new_crossings = discover_and_adjudicate_crossings(
            conn,
            [],
            router=router,
            stream_entries=stream_bundle["entries"],
        )
    mem_stats = export_memory_snapshots(conn, config)
    print(
        json.dumps(
            {
                "edition_slug": edition_slug,
                "stream_entries": stream_bundle["total_entries"],
                "class_breakdown": stream_bundle["class_breakdown"],
                "badge_breakdown": stream_bundle["badge_breakdown"],
                "new_crossings_count": len(new_crossings),
                **mem_stats,
            },
            indent=2,
        )
    )
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="fathom", description="Fathom V1 Multi-Modal Curation & Memory Engine")
    sub = p.add_subparsers(dest="cmd", required=True)

    p_ing = sub.add_parser("ingest", help="Run incremental RSS + 304 cache + proxy + OpenAlex + PDF/Unpaywall ingest")
    p_ing.add_argument("--sources", default="", help="Comma-separated source IDs to ingest selectively")
    p_ing.add_argument("--no-openalex", action="store_true")
    p_ing.add_argument("--no-radar", action="store_true", help="Skip Bluesky/Mastodon link-radar feeds")
    p_ing.add_argument("--no-pdfs", action="store_true")
    p_ing.add_argument("--max-pdfs", type=int, default=220)

    p_enr = sub.add_parser("enrich", help="Seed Field Guides/Running Threads & refresh OWID/World Bank series")
    p_enr.add_argument("--force", action="store_true")

    p_idx = sub.add_parser("index", help="Incrementally embed non-noise items via Nemotron-Embed-8B")
    p_idx.add_argument("--limit", type=int, default=250)

    p_cmp = sub.add_parser("compose", help="Compile Glossed-Leaf edition, update Threads/Tripwires/Crossings, & render site")
    p_cmp.add_argument("--max-packets", type=int, default=7)
    p_cmp.add_argument("--max-papers", type=int, default=12)
    p_cmp.add_argument("--max-indies", type=int, default=8)
    p_cmp.add_argument("--max-stream", type=int, default=80)
    p_cmp.add_argument("--skip-open-data", action="store_true")
    p_cmp.add_argument("--slot", choices=["am", "pm"], default=None, help="Optional twice-daily slot suffix (-am / -pm)")

    p_day = sub.add_parser("run-daily", help="Run full daily pipeline (ingest -> verify -> enrich -> compose -> render)")
    p_day.add_argument("--sources", default="")
    p_day.add_argument("--max-pdfs", type=int, default=220)
    p_day.add_argument("--max-packets", type=int, default=7)
    p_day.add_argument("--max-papers", type=int, default=12)
    p_day.add_argument("--max-indies", type=int, default=8)
    p_day.add_argument("--max-stream", type=int, default=80)
    p_day.add_argument("--min-healthy", type=int, default=20)
    p_day.add_argument("--slot", choices=["am", "pm"], default=None, help="Optional twice-daily slot suffix (-am / -pm)")

    p_srch = sub.add_parser("search", help="Run hybrid Ocean + Stream search (FTS5 + PDF chunks + vectors + reranker)")
    p_srch.add_argument("query", help="Search query")
    p_srch.add_argument("--limit", type=int, default=12)
    p_srch.add_argument("--tier", type=int, default=None)
    p_srch.add_argument("--access", default="")
    p_srch.add_argument("--region", default="")
    p_srch.add_argument("--max-age-days", type=int, default=None)
    p_srch.add_argument("--lexical-only", action="store_true", help="Offline sub-10ms FTS5 search without API calls")
    p_srch.add_argument("--no-rerank", action="store_true")

    p_ren = sub.add_parser("render-site", help="Compile self-contained v11 Glossed Page + Ocean Atlas into site/")
    p_ren.add_argument("--out-dir", default="")

    p_srv = sub.add_parser("serve", help="Serve compiled site/ locally with live /api/search")
    p_srv.add_argument("--host", default="127.0.0.1")
    p_srv.add_argument("--port", type=int, default=8780)
    p_srv.add_argument("--out-dir", default="")
    p_srv.add_argument("--live-rerank", action="store_true", help="Enable live NIM embeddings + reranking on /api/search")

    p_tri = sub.add_parser("triage", help="Interactive EIC 10-min triage or --auto-filter-ready gate")
    p_tri.add_argument("--auto-filter-ready", action="store_true", help="Hold NEEDS_EYE items in needs_eye_queue.json")
    p_tri.add_argument("--include-held", action="store_true", help="Also review held NEEDS_EYE drafts during interactive triage")

    p_stm = sub.add_parser("stream", help="Refresh Techmeme-style stream.json & cross-theme network.json")
    p_stm.add_argument("--max-entries", type=int, default=80)
    p_stm.add_argument("--adjudicate-network", action="store_true", help="Also run Cross-Family Connection Court on new Stream bridges")

    p_ver = sub.add_parser("verify", help="Run deterministic database & epistemic provenance checks")
    p_ver.add_argument("--min-healthy", type=int, default=1)

    register_sources_subparser(sub)
    sub.add_parser("eval-access", help="Benchmark model-calibrated paywall & satire classifier")
    sub.add_parser("status", help="Show pipeline & epistemic provenance summary")
    return p


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    config = FathomConfig.from_env()
    dispatch = {
        "ingest": cmd_ingest,
        "enrich": cmd_enrich,
        "index": cmd_index,
        "compose": cmd_compose,
        "run-daily": cmd_run_daily,
        "search": cmd_search,
        "render-site": cmd_render_site,
        "serve": cmd_serve,
        "triage": cmd_triage,
        "stream": cmd_stream,
        "verify": cmd_verify,
        "sources": handle_sources_cmd,
        "eval-access": cmd_eval_access,
        "status": cmd_status,
    }
    return dispatch[args.cmd](args, config)


if __name__ == "__main__":
    sys.exit(main())
