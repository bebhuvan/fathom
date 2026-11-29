"""
Opt-in live integration & model-calibration benchmarks (`pytest -m live`).
Tests real NVIDIA NIM classification (`bolt-e4b` + `ising-calibration-1.5-31b`),
live `smallweb-rss.pages.dev` Substack proxy, OpenAlex *MIT International Security*,
and NBER working-paper PDF acquisition + verification.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from fathom.config import FathomConfig
from fathom.db import open_db
from fathom.guards.access_classifier import classify_items_access
from fathom.llm.router import NIMRouter
from fathom.pipeline.edition_builder import build_and_export_edition
from fathom.pipeline.orchestrator import run_incremental_ingest
from fathom.pipeline.verifier import verify_database_integrity


@pytest.mark.live
def test_live_model_calibrated_paywall_and_satire_accuracy() -> None:
    cfg = FathomConfig.from_env()
    if not cfg.nvidia_api_key:
        pytest.skip("NVIDIA_API_KEY not set")

    eval_path = cfg.root_dir / "data" / "eval" / "access_calibration_set.json"
    cases = json.loads(eval_path.read_text(encoding="utf-8"))["cases"]
    router = NIMRouter(cfg, conn=None)
    verdicts = classify_items_access(cases, router, conn=None)

    for c in cases:
        v = verdicts[c["id"]]
        allowed_states = (
            {c["expected_access_state"], "STUB_OR_NOISE"}
            if c.get("expected_is_satire")
            else {c["expected_access_state"]}
        )
        assert v.has_paywall == c["expected_has_paywall"], f"Paywall mismatch on {c['id']}: {v}"
        assert v.is_satire_or_fiction == c["expected_is_satire"], f"Satire mismatch on {c['id']}: {v}"
        assert v.access_state.value in allowed_states, f"State mismatch on {c['id']}: {v}"


@pytest.mark.live
def test_live_end_to_end_selective_ingest_pdf_openalex_and_proxy(tmp_path: Path) -> None:
    base_cfg = FathomConfig.from_env()
    if not base_cfg.nvidia_api_key:
        pytest.skip("NVIDIA_API_KEY not set")

    cfg = FathomConfig(
        db_path=tmp_path / "live_fathom.db",
        pdf_cache_dir=tmp_path / "pdfs",
        nvidia_api_key=base_cfg.nvidia_api_key,
        gemini_api_key=base_cfg.gemini_api_key,
        substack_proxy_url=base_cfg.substack_proxy_url,
        max_items_per_feed=4,
    )
    conn = open_db(cfg.db_path)
    router = NIMRouter(cfg, conn=conn)

    # Test 4 distinct mechanisms simultaneously:
    # 1) `nber-new` (RSS -> direct PDF `%PDF` extraction into multi-page chunks)
    # 2) `oa-mit-isec` (OpenAlex hybrid academic journal: OA PDF vs ABSTRACT_ONLY)
    # 3) `sub-chartbook` (Substack routed via live `smallweb-rss.pages.dev` proxy)
    # 4) `sw-thezvi` (Malformed XML feed recovered via tolerant parser)
    stats = run_incremental_ingest(
        conn,
        cfg,
        router=router,
        include_openalex=True,
        resolve_pdfs=True,
        max_pdfs_per_run=3,
        source_filter={"nber-new", "oa-mit-isec", "sub-chartbook", "sw-thezvi"},
    )
    assert stats["sources_healthy"] >= 3
    assert stats["items_touched"] >= 8

    rep = verify_database_integrity(conn, min_healthy_sources=3)
    assert rep.ok is True, f"Integrity errors: {rep.errors}"
    assert rep.metrics["full_pdf_verified_items"] >= 1

    # Also verify live OWID/World Bank enrichment + Two-Pass Desk + Running Threads + Atomic Export!
    cfg_export = FathomConfig(
        db_path=cfg.db_path,
        pdf_cache_dir=cfg.pdf_cache_dir,
        site_cache_dir=tmp_path / "site_cache",
        nvidia_api_key=cfg.nvidia_api_key,
        gemini_api_key=cfg.gemini_api_key,
        substack_proxy_url=cfg.substack_proxy_url,
    )
    ed_stats = build_and_export_edition(
        conn,
        cfg_export,
        router,
        max_packets=2,
        max_papers=1,
        max_indies=1,
        refresh_open_data=True,
    )
    assert (ed_stats["soundings_ready"] + ed_stats["soundings_needs_eye"]) >= 1
    assert (cfg_export.site_cache_dir / "latest_edition.json").exists()
    assert (cfg_export.site_cache_dir / "field_guides.json").exists()
    assert (cfg_export.site_cache_dir / "threads.json").exists()
