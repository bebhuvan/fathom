"""Unit tests for the Three-Speed Taxonomy, declarative source registry, PDF waterfall repairs, and feed parsers."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from fathom.catalogue import provenance_for_pedigree
from fathom.config import FathomConfig
from fathom.db import open_db, pack_vector_f32
from fathom.desk.composer import compose_opening_line, compose_unheard
from fathom.ingest.cohort import (
    load_source_registry,
    sync_sources_to_db,
    validate_source_registry,
)
from fathom.ingest.pdf_waterfall import (
    derive_direct_pdf_candidates,
    extract_landing_page_pdf_urls,
    resolve_and_extract_pdf,
)
from fathom.ingest.rss import _extract_readable_article_html, parse_feed_bytes
from fathom.llm.registry import EMBED_PRIMARY_MODEL
from fathom.llm.router import NIMRouter
from fathom.pipeline.orchestrator import seed_field_guides
from fathom.signals.packets import assemble_edition_candidates
from fathom.signals.stream import build_and_export_stream_wire

V23_PROVENANCE_KINDS = {"institution", "research", "analyst", "writer", "essayist"}
V23_CLASS_CODES = {"EC", "GP", "AI", "EN", "SC", "HI", "SO", "VA"}


@pytest.mark.unit
def test_sources_registry_validates_and_maps_to_v23_contracts() -> None:
    cfg = FathomConfig()
    all_sources = load_source_registry(cfg, include_inactive=True)
    ok, errors, _warnings = validate_source_registry(all_sources)
    assert ok is True, f"Registry validation errors: {errors}"
    assert errors == []

    active_sources = load_source_registry(cfg, include_inactive=False)
    assert len(active_sources) >= 350

    for src in active_sources:
        prov = provenance_for_pedigree(str(src["pedigree"]), int(src["tier"]))
        assert prov["kind"] in V23_PROVENANCE_KINDS, f"{src['id']} mapped to invalid provenanceKind {prov['kind']}"
        assert str(src["default_domain"]) in V23_CLASS_CODES, f"{src['id']} has invalid domain {src['default_domain']}"


@pytest.mark.unit
def test_sync_sources_to_db_preserves_items_and_writes_taxonomy_columns(tmp_path: Path) -> None:
    cfg = FathomConfig(db_path=tmp_path / "sync.db")
    conn = open_db(cfg.db_path)

    # Pre-seed an item belonging to an active source to verify non-destructive sync
    conn.execute(
        """
        INSERT INTO sources(id, name, tier, pedigree, region, beat, feed_url)
        VALUES ('nber-new', 'Old Name', 1, 'WORKING_PAPER', 'global', 'macro-econ', 'https://back.nber.org/rss/new.xml')
        """
    )
    conn.execute(
        """
        INSERT INTO items(id, source_id, title, url, canonical_url, published_at, published_ts, clean_text, char_len, numeric_density, outbound_links_json, content_hash, access_state, ui_icon)
        VALUES ('keep-item-1', 'nber-new', 'Historical Paper', 'https://www.nber.org/papers/w1', 'https://www.nber.org/papers/w1', '2026-11-01T00:00:00Z', 1793491200, 'Text body.', 10, 0.0, '[]', 'hash-keep-1', 'OPEN_FULL_TEXT', 'open-article')
        """
    )
    conn.commit()

    counts = sync_sources_to_db(conn, cfg)
    assert counts["total"] >= 350
    assert counts["active"] >= 300

    # Historical item survived
    kept = conn.execute("SELECT id, title FROM items WHERE id = 'keep-item-1'").fetchone()
    assert kept is not None and kept["title"] == "Historical Paper"

    # New taxonomy columns were written on synced rows
    nber = conn.execute(
        "SELECT ingest_kind, primary_speed, eligible_speeds_json, format_kind, status, verified_at FROM sources WHERE id = 'nber-new'"
    ).fetchone()
    assert nber is not None
    assert nber["primary_speed"] == "slow_research"
    assert "slow_research" in json.loads(nber["eligible_speeds_json"])
    assert nber["format_kind"] == "working_paper"
    assert nber["status"] == "active"
    assert nber["verified_at"]

    bbc = conn.execute(
        "SELECT primary_speed, format_kind, pedigree, status FROM sources WHERE id = 'bbc-world'"
    ).fetchone()
    assert bbc is not None
    assert bbc["primary_speed"] == "fast"
    assert bbc["format_kind"] == "news_wire"
    assert bbc["pedigree"] == "NEWS_WIRE"
    assert bbc["status"] == "active"


@pytest.mark.unit
def test_stream_wire_72h_window_news_wire_cap_and_preprint_convergence(tmp_path: Path) -> None:
    cfg = FathomConfig(
        db_path=tmp_path / "stream.db",
        site_cache_dir=tmp_path / "site_cache",
        nvidia_api_key="",
        gemini_api_key="",
        stream_window_hours=72,
    )
    conn = open_db(cfg.db_path)
    seed_field_guides(conn, cfg)
    now_ts = 1796600000

    # Seed 8 distinct NEWS_WIRE sources + 6 analyst/central-bank fast sources + arxiv + radar
    for idx in range(1, 9):
        conn.execute(
            """
            INSERT INTO sources(id, name, tier, pedigree, region, beat, feed_url, primary_speed, eligible_speeds_json, format_kind, status)
            VALUES (?, ?, 2, 'NEWS_WIRE', 'global', 'macro-econ', ?, 'fast', '["fast"]', 'news_wire', 'active')
            """,
            (f"nw-{idx}", f"Wire Desk {idx}", f"https://wire{idx}.example/rss"),
        )
    for idx in range(1, 7):
        conn.execute(
            """
            INSERT INTO sources(id, name, tier, pedigree, region, beat, feed_url, primary_speed, eligible_speeds_json, format_kind, status)
            VALUES (?, ?, 1, 'CENTRAL_BANK', 'global', 'central-banks', ?, 'fast', '["fast","slow_research"]', 'central_bank_research', 'active')
            """,
            (f"cb-{idx}", f"Central Bank {idx}", f"https://cb{idx}.example/rss"),
        )
    conn.execute(
        """
        INSERT INTO sources(id, name, tier, pedigree, region, beat, feed_url, primary_speed, eligible_speeds_json, format_kind, status)
        VALUES
        ('arxiv-cs-ai', 'arXiv AI', 1, 'WORKING_PAPER', 'global', 'ai-systems', 'https://rss.arxiv.org/rss/cs.AI', 'slow_research', '["slow_research","deep"]', 'preprint', 'active'),
        ('rad-1', 'Radar 1', 3, 'MICROBLOG_RADAR', 'global', 'ai-systems', 'https://bsky.app/profile/r1/rss', 'radar', '["radar"]', 'radar', 'active'),
        ('rad-2', 'Radar 2', 3, 'MICROBLOG_RADAR', 'global', 'ai-systems', 'https://bsky.app/profile/r2/rss', 'radar', '["radar"]', 'radar', 'active')
        """
    )

    def _insert_item(
        iid: str,
        sid: str,
        title: str,
        url: str,
        age_sec: int,
        text: str,
        ig: float,
        vec: list[float],
        outbound: list[str] | None = None,
        access_state: str = "OPEN_FULL_TEXT",
        pclass: str = "EC",
    ) -> None:
        ch = f"hash-{iid}"
        conn.execute(
            """
            INSERT INTO items(id, source_id, title, url, canonical_url, published_at, published_ts, clean_text, char_len, numeric_density, outbound_links_json, content_hash, noise_filtered, access_state, ui_icon)
            VALUES (?, ?, ?, ?, ?, '2026-12-06T00:00:00Z', ?, ?, ?, 4.5, ?, ?, 0, ?, 'open-article')
            """,
            (iid, sid, title, url, url, now_ts - age_sec, text, len(text), json.dumps(outbound or []), ch, access_state),
        )
        conn.execute(
            "INSERT INTO embeddings_cache(content_hash, model, dim, vector_blob) VALUES (?, ?, 4, ?)",
            (ch, EMBED_PRIMARY_MODEL, pack_vector_f32(vec)),
        )
        conn.execute(
            """
            INSERT INTO decision_scores(item_id, content_hash, judge_backend, is_primary_prob, is_promo_or_roundup_prob, india_transmission_prob, half_life, information_gain, primary_class, domain_confidence, region_lens, secondary_classes_json, scored_at)
            VALUES (?, ?, 'calibrated-fallback-v3', 0.8, 0.05, 0.1, 'pulse', ?, ?, 0.85, 'global', '[]', '2026-12-06T00:00:00Z')
            """,
            (iid, ch, ig, pclass),
        )

    topics = [
        ("Baltic Grid Synchronisation Cutoff Hits Power Tariffs", [1.0, 0.0, 0.0, 0.0], "EN"),
        ("Red Sea Freight Insurance Rates Surge 34% in Week", [0.0, 1.0, 0.0, 0.0], "GP"),
        ("Japanese Wage Bargains Push Ten-Year JGB Yields Higher", [0.0, 0.0, 1.0, 0.0], "EC"),
        ("German Steelmaker Cuts Arc Furnace Output by 19%", [0.0, 0.0, 0.0, 1.0], "EN"),
        ("Chile Copper Concentrate Smelting Fees Turn Negative", [0.7, 0.7, 0.0, 0.0], "EC"),
        ("Nigerian Sovereign Bond Auction Clears at 18.4% Yield", [0.7, 0.0, 0.7, 0.0], "GP"),
        ("Korean HBM4 Memory Packaging Lead Times Stretch to 28 Weeks", [0.0, 0.7, 0.7, 0.0], "AI"),
        ("Brazilian Soy Port Loading Queues Exceed 42 Days", [0.0, 0.7, 0.0, 0.7], "SC"),
    ]
    for idx, (ttl, vec, pcls) in enumerate(topics, 1):
        _insert_item(
            f"item-nw-{idx}",
            f"nw-{idx}",
            ttl,
            f"https://wire{idx}.example/story-{idx}",
            3600 * idx,
            f"{ttl}. Official customs and market settlements on December 6, 2026 show measurable supply bottlenecks across regional terminals and futures contracts. " * 3,
            1.65,
            vec,
            pclass=pcls,
        )

    # 6 fresh central bank / fast analyst items so total >= 12 inside 72h and non-wire pool exists
    cb_topics = [
        ("Federal Reserve Reserve Balances Drop $48 Billion in Settlement Week", [0.5, 0.5, 0.5, 0.0], "EC"),
        ("European Central Bank Collateral Haircut Schedule Adjusted for Covered Bonds", [0.5, 0.5, 0.0, 0.5], "EC"),
        ("Reserve Bank of India Forward Dollar Book Rises to $61 Billion", [0.5, 0.0, 0.5, 0.5], "GP"),
        ("Bank of England Repo Facility Takeup Hits 24 Billion Pounds", [0.0, 0.5, 0.5, 0.5], "EC"),
        ("Monetary Authority of Singapore Liquidity Stress Tests Banks", [0.9, 0.1, 0.3, 0.2], "GP"),
        ("Bank of Canada Payment Clearing Volume Sets Fourth-Quarter High", [0.1, 0.9, 0.2, 0.3], "EC"),
    ]
    for idx, (ttl, vec, pcls) in enumerate(cb_topics, 1):
        _insert_item(
            f"item-cb-{idx}",
            f"cb-{idx}",
            ttl,
            f"https://cb{idx}.example/note-{idx}",
            1800 * idx,
            f"{ttl}. Institutional balance sheet statistics released on December 6, 2026 quantify liquidity demand across clearing members. " * 3,
            1.75,
            vec,
            pclass=pcls,
        )

    # Stale 5-day-old NEWS_WIRE item (must be excluded by 72h fast window)
    _insert_item(
        "item-nw-stale",
        "nw-1",
        "Stale Five Day Old Shipping Update Beyond Fast Window",
        "https://wire1.example/stale-old",
        5 * 86400,
        "Stale shipping news from five days ago that should remain outside the 72-hour fast Speed-1 wire window. " * 4,
        1.90,
        [-0.5, -0.5, 0.0, 0.0],
        pclass="GP",
    )

    # Unconverged arXiv preprint (0 external/radar hits -> must NOT enter Speed 1)
    _insert_item(
        "item-arxiv-unconv",
        "arxiv-cs-ai",
        "Unconverged Preprint on Sparse Tensor Routing Benchmarks",
        "https://arxiv.org/abs/2612.00001",
        2400,
        "We benchmark sparse routing kernels on synthetic datasets with 18% throughput improvement across A100 GPUs. " * 4,
        2.10,
        [-0.7, 0.0, -0.7, 0.0],
        access_state="OPEN_FULL_PDF",
        pclass="AI",
    )

    # Converged arXiv preprint (2 radar citations -> allowed into Speed 1)
    conv_url = "https://arxiv.org/abs/2612.00002"
    _insert_item(
        "item-arxiv-conv",
        "arxiv-cs-ai",
        "Deterministic Cryptographic Attestation for Frontier Model Weights",
        conv_url,
        1500,
        "We measure hardware root-of-trust attestation overhead at 1.4% latency across multi-node training clusters. " * 4,
        2.15,
        [0.0, 0.0, 0.0, -1.0],
        access_state="OPEN_FULL_PDF",
        pclass="AI",
    )
    for r_idx in (1, 2):
        conn.execute(
            """
            INSERT INTO items(id, source_id, title, url, canonical_url, published_at, published_ts, clean_text, char_len, numeric_density, outbound_links_json, content_hash, noise_filtered, access_state, ui_icon)
            VALUES (?, ?, ?, ?, ?, '2026-12-06T00:00:00Z', ?, 'Converging post', 15, 0.0, ?, ?, 1, 'STUB_OR_NOISE', 'none')
            """,
            (
                f"rad-item-{r_idx}",
                f"rad-{r_idx}",
                f"Check arxiv paper {r_idx}",
                f"https://bsky.app/post/{r_idx}",
                f"https://bsky.app/post/{r_idx}",
                now_ts - 600,
                json.dumps([conv_url]),
                f"hash-rad-{r_idx}",
            ),
        )
    conn.commit()

    router = NIMRouter(cfg, conn=conn, sleeper=lambda _: None)
    payload = build_and_export_stream_wire(conn, cfg, router, edition_slug="edition-2026-12-07", max_entries=14, now_ts=now_ts)

    lead_ids = [e["lead_link"]["item_id"] for e in payload["entries"]]
    assert "item-nw-stale" not in lead_ids
    assert "item-arxiv-unconv" not in lead_ids
    assert "item-arxiv-conv" in lead_ids

    # Check merit-first selection across NEWS_WIRE, central banks, and converged preprints without artificial 50% wire truncation
    wire_count = sum(1 for e in payload["entries"] if e["lead_link"]["pedigree"] == "NEWS_WIRE")
    cb_count = sum(1 for e in payload["entries"] if e["lead_link"]["pedigree"] == "CENTRAL_BANK")
    assert wire_count >= 1
    assert cb_count >= 1
    assert len(payload["entries"]) == 14
    assert all(e["lead_link"]["provenance_kind"] in V23_PROVENANCE_KINDS for e in payload["entries"])


@pytest.mark.unit
def test_composer_read_minutes_and_unheard_doc_kind(tmp_path: Path) -> None:
    cfg = FathomConfig(db_path=tmp_path / "comp.db", nvidia_api_key="", gemini_api_key="")
    conn = open_db(cfg.db_path)
    router = NIMRouter(cfg, conn=conn, sleeper=lambda _: None)

    # Full essay is 14,400 chars, even if packet excerpt passed to composer was truncated at 5,500 chars
    essay_item = {
        "item_id": "essay-1",
        "source_name": "Works in Progress",
        "pedigree": "INDIE_ESSAY",
        "tier": 2,
        "beat": "history",
        "title": "Why Victorian Municipal Sewerage Transformed Urban Mortality",
        "url": "https://worksinprogress.co/issue/victorian-sewerage",
        "published_at": "2026-12-01T00:00:00Z",
        "access_state": "OPEN_FULL_TEXT",
        "ui_icon": "open-article",
        "has_paywall": False,
        "char_len": 14400,
        "clean_text": (
            "Engineers in nineteenth-century London rebuilt the Thames embankment to separate storm runoff from domestic waste across sixty miles of brick tunnels. "
            * 35
        )[:5500],
    }
    opening = compose_opening_line(None, essay_item)
    assert opening["read_minutes"] == 12

    gov_brief = {
        "item_id": "gov-1",
        "source_name": "EveryCRSReport",
        "pedigree": "PUBLIC_INSTITUTION",
        "format_kind": "gov_policy_brief",
        "tier": 2,
        "beat": "policy",
        "title": "Transformer Supply Chain Vulnerabilities in the Bulk Power System",
        "url": "https://www.everycrsreport.com/reports/IN12760.html",
        "published_at": "2026-12-02T00:00:00Z",
        "access_state": "OPEN_FULL_PDF",
        "ui_icon": "pdf-verified",
        "has_paywall": False,
        "clean_text": "Large power transformers over 100 MVA face domestic manufacturing lead times exceeding 120 weeks because grain-oriented electrical steel capacity remains concentrated.",
    }
    res_gov = compose_unheard(conn, cfg, router, gov_brief)
    assert res_gov["doc_kind"] == "Government brief"

    tt_brief = {**gov_brief, "item_id": "tt-1", "source_name": "CEEW", "pedigree": "THINK_TANK", "format_kind": "think_tank_brief"}
    res_tt = compose_unheard(conn, cfg, router, tt_brief)
    assert res_tt["doc_kind"] == "Think-tank brief"


@pytest.mark.unit
def test_packets_three_speed_routing_and_arxiv_gate(tmp_path: Path) -> None:
    cfg = FathomConfig(
        db_path=tmp_path / "pkts.db",
        site_cache_dir=tmp_path / "site_cache",
        nvidia_api_key="",
        gemini_api_key="",
        soundings_max_age_days=10,
    )
    conn = open_db(cfg.db_path)
    seed_field_guides(conn, cfg)
    now_ts = 1796600000

    conn.execute(
        """
        INSERT INTO sources(id, name, tier, pedigree, region, beat, feed_url, primary_speed, eligible_speeds_json, format_kind, status)
        VALUES
        ('bbc-w', 'BBC News World', 2, 'NEWS_WIRE', 'global', 'geopolitics', 'https://feeds.bbci.co.uk/news/world/rss.xml', 'fast', '["fast"]', 'news_wire', 'active'),
        ('gdn-w', 'Guardian World', 2, 'NEWS_WIRE', 'global', 'geopolitics', 'https://www.theguardian.com/world/rss', 'fast', '["fast"]', 'news_wire', 'active'),
        ('nber-wp', 'NBER Working Papers', 1, 'WORKING_PAPER', 'global', 'macro-econ', 'https://back.nber.org/rss/new.xml', 'slow_research', '["slow_research","deep"]', 'working_paper', 'active'),
        ('an-blog', 'Macro Dispatch', 2, 'ANALYST_DESK', 'global', 'macro-econ', 'https://macrodispatch.example/rss', 'slow_read', '["fast","slow_read","deep"]', 'analyst_dispatch', 'active'),
        ('ceew-tt', 'CEEW', 2, 'THINK_TANK', 'india', 'energy', 'https://www.ceew.in/rss.xml', 'slow_research', '["slow_research"]', 'think_tank_brief', 'active'),
        ('essay-long', 'Deep Essayist', 3, 'INDIE_ESSAY', 'global', 'history', 'https://essayist.example/rss', 'slow_read', '["slow_read","deep"]', 'long_essay', 'active'),
        ('arxiv-ai', 'arXiv AI', 1, 'WORKING_PAPER', 'global', 'ai-systems', 'https://rss.arxiv.org/rss/cs.AI', 'slow_research', '["slow_research","deep"]', 'preprint', 'active')
        """
    )

    def _seed_item(
        iid: str,
        sid: str,
        title: str,
        url: str,
        text: str,
        *,
        access_state: str = "OPEN_FULL_TEXT",
        ig: float = 1.9,
        half_life: str = "lindy",
        vec: list[float],
        num_density: float = 5.0,
    ) -> None:
        ch = f"ch-{iid}"
        conn.execute(
            """
            INSERT INTO items(id, source_id, title, url, canonical_url, published_at, published_ts, clean_text, char_len, numeric_density, outbound_links_json, content_hash, noise_filtered, access_state, ui_icon)
            VALUES (?, ?, ?, ?, ?, '2026-12-05T00:00:00Z', ?, ?, ?, ?, '[]', ?, 0, ?, ?)
            """,
            (
                iid,
                sid,
                title,
                url,
                url,
                now_ts - 3600,
                text,
                len(text),
                num_density,
                ch,
                access_state,
                "pdf-verified" if access_state == "OPEN_FULL_PDF" else "open-article",
            ),
        )
        conn.execute(
            "INSERT INTO embeddings_cache(content_hash, model, dim, vector_blob) VALUES (?, ?, 4, ?)",
            (ch, EMBED_PRIMARY_MODEL, pack_vector_f32(vec)),
        )
        conn.execute(
            """
            INSERT INTO decision_scores(item_id, content_hash, judge_backend, is_primary_prob, is_promo_or_roundup_prob, india_transmission_prob, half_life, information_gain, primary_class, domain_confidence, region_lens, secondary_classes_json, scored_at)
            VALUES (?, ?, 'calibrated-fallback-v3', 0.85, 0.05, 0.2, ?, ?, 'EC', 0.85, 'global', '[]', '2026-12-06T00:00:00Z')
            """,
            (iid, ch, half_life, ig),
        )

    # Pair of NEWS_WIRE articles that are close in topic -> must NOT form a Speed-3 Sounding packet
    wire_txt = "Diplomatic talks in Geneva concluded with a preliminary framework on maritime transit corridors and tariff exemptions. " * 25
    _seed_item("nw-a", "bbc-w", "Geneva Maritime Corridor Talks Produce Framework", "https://bbc.example/1", wire_txt, vec=[0.0, 0.0, 1.0, 0.0], half_life="pulse")
    _seed_item("nw-b", "gdn-w", "Transit Corridor Framework Agreed After Geneva Talks", "https://guardian.example/1", wire_txt, vec=[0.0, 0.0, 0.92, 0.39], half_life="pulse")

    # Deep multi-source pair (Tier 1 NBER + Tier 2 Analyst Dispatch) -> SHOULD form Speed-3 packet
    nber_txt = "Customs microdata across 42,000 Harmonized System shipments between 2019 and 2025 reveal that tariff pass-through into intermediary ports rose 19.4% after origin enforcement tightened. " * 12
    an_txt = "Third-country transshipment invoices and container dwell-time series confirm that rule-of-origin audits raised landed component prices by 14% across electronics assembly hubs. " * 12
    _seed_item("nber-1", "nber-wp", "Origin Enforcement and Third-Country Tariff Pass-Through", "https://www.nber.org/papers/w88881", nber_txt, access_state="OPEN_FULL_PDF", ig=2.30, vec=[1.0, 0.0, 0.0, 0.0])
    _seed_item("an-1", "an-blog", "How Customs Audits Repriced Electronics Assembly Hubs", "https://macrodispatch.example/p/customs", an_txt, access_state="OPEN_FULL_TEXT", ig=2.20, vec=[0.90, 0.43, 0.0, 0.0])

    # Tier-2 Think-Tank Brief -> SHOULD be eligible for Unheard (`paper_to_pulse`)
    ceew_txt = "District-level smart meter telemetry across 180,000 feeders in Uttar Pradesh shows feeder AT&C losses declined 6.4 percentage points when prepaid billing and peak TOU tariffs paired together. " * 10
    _seed_item("tt-ceew", "ceew-tt", "Feeder AT&C Loss Reduction Under Prepaid Smart Metering", "https://www.ceew.in/publications/smart-meters", ceew_txt, access_state="OPEN_FULL_PDF", vec=[0.0, 0.0, 0.0, 1.0], num_density=6.0)

    # Unreviewed arXiv gating in Unheard: low-ig & non-PDF must fail; 3 passing preprints must cap at <= 2
    _seed_item("ax-lowig", "arxiv-ai", "Low Gain Preprint Without Threshold", "https://arxiv.org/abs/2612.10001", "Synthetic benchmark evaluation on toy datasets with minor variations. " * 25, access_state="OPEN_FULL_PDF", ig=1.60, vec=[-0.6, -0.6, 0.0, 0.0], num_density=7.0)
    _seed_item("ax-nopdf", "arxiv-ai", "Abstract Only Preprint Missing Full PDF", "https://arxiv.org/abs/2612.10002", "Formal proof notes without downloaded PDF body in cache yet. " * 25, access_state="OPEN_FULL_TEXT", ig=2.10, vec=[0.0, -0.6, -0.6, 0.0], num_density=7.0)
    for k, vec in [(1, [-1.0, 0.0, 0.0, 0.0]), (2, [0.0, -1.0, 0.0, 0.0]), (3, [0.0, 0.0, -1.0, 0.0])]:
        _seed_item(
            f"ax-ok-{k}",
            "arxiv-ai",
            f"Verified Scaling Law Preprint Study {k}",
            f"https://arxiv.org/abs/2612.2000{k}",
            f"Empirical measurement {k} across 64 distributed H100 clusters shows memory bandwidth bounds training convergence. " * 16,
            access_state="OPEN_FULL_PDF",
            ig=2.15,
            vec=vec,
            num_density=8.0,
        )

    # Genuine long-form essay (>= 3,200 chars) -> SHOULD appear in Opening Lines; NEWS_WIRE (even >= 3,200 chars) MUST NOT
    essay_body = "Hydraulic civilisations along the Indus and Yellow River basins negotiated sediment deposition through decentralized canal guilds rather than centralized corvee decrees. " * 26
    _seed_item("essay-ok", "essay-long", "Canal Guilds and the Politics of Silt", "https://essayist.example/canal-guilds", essay_body, access_state="OPEN_FULL_TEXT", ig=2.05, half_life="lindy", vec=[0.0, 0.0, 0.0, -1.0])

    conn.commit()
    router = NIMRouter(cfg, conn=conn, sleeper=lambda _: None)
    ed = assemble_edition_candidates(conn, cfg, router, max_packets=6, now_ts=now_ts, edition_slug="edition-2026-12-07")

    pkt_anchor_sids = [p["sources"][0]["item_id"] for p in ed["packets"]]
    assert "nber-1" in pkt_anchor_sids
    assert "nw-a" not in pkt_anchor_sids and "nw-b" not in pkt_anchor_sids
    for p in ed["packets"]:
        assert p["sources"][0].get("pedigree") != "NEWS_WIRE"
        if len(p["sources"]) == 1:
            assert p["sources"][0].get("format_kind") != "preprint"

    unheard_ids = [u["item_id"] for u in ed["paper_to_pulse"]]
    assert "tt-ceew" in unheard_ids
    assert "ax-lowig" not in unheard_ids
    assert "ax-nopdf" not in unheard_ids
    preprint_in_unheard = [i for i in unheard_ids if i.startswith("ax-ok-")]
    assert len(preprint_in_unheard) <= 2

    opening_ids = [o["item_id"] for o in ed["indie_long_reads"]]
    assert "essay-ok" in opening_ids
    assert "nw-a" not in opening_ids and "nw-b" not in opening_ids


@pytest.mark.unit
def test_pdf_waterfall_and_rss_parser_fixes(tmp_path: Path) -> None:
    sample_pdf = Path(__file__).resolve().parents[2] / "data/raw/sample_paper.pdf"
    if not sample_pdf.exists():
        pytest.skip("sample_paper.pdf fixture missing")
    pdf_bytes = sample_pdf.read_bytes()

    cfg = FathomConfig(db_path=tmp_path / "wf.db", pdf_cache_dir=tmp_path / "pdfs")

    # 1. Landing-page fallback in resolve_and_extract_pdf when no direct URL pattern matches
    html_landing = (
        b"<html><head><meta name='citation_pdf_url' content='www.nyulawreview.org/wp-content/uploads/article.pdf'></head>"
        b"<body><a href='/wp-content/uploads/privacy-policy.pdf'>Privacy</a></body></html>"
    )

    def _fetcher(url: str, timeout: int, max_b: int) -> tuple[int, bytes, str]:
        if url == "https://nyulawreview.org/issues/vol101/article/":
            return 200, html_landing, "text/html|https://nyulawreview.org/issues/vol101/article/"
        if url == "https://www.nyulawreview.org/wp-content/uploads/article.pdf":
            return 200, pdf_bytes, "application/pdf"
        return 404, b"", "not_found"

    res = resolve_and_extract_pdf(
        "lp-1",
        "Article Title",
        "https://nyulawreview.org/issues/vol101/article/",
        cfg,
        pdf_fetcher=_fetcher,
    )
    assert res.resolved is True
    assert res.resolution_source == "landing_citation_pdf"

    # 2. Protocol-less www. normalization + FOOTER_OR_NAV_PDF_RE filtering
    extracted = extract_landing_page_pdf_urls("https://nyulawreview.org/issues/vol101/article/", html_landing)
    assert "https://www.nyulawreview.org/wp-content/uploads/article.pdf" in extracted
    assert all("privacy-policy" not in u for u in extracted)

    # 3. Direct PDF derivation for RSF Journal and APS PRX
    assert "https://www.rsfjournal.org/content/rsfjss/12/4/1.full.pdf" in derive_direct_pdf_candidates("https://www.rsfjournal.org/cgi/content/short/12/4/1")
    assert "https://journals.aps.org/prx/pdf/10.1103/PhysRevX.15.011001" in derive_direct_pdf_candidates(
        "https://link.aps.org/doi/10.1103/PhysRevX.15.011001"
    )

    # 4. World Bank OKR DSpace 7 HAL+JSON parser (including okr.pdfurl -> pdf_enclosure_url)
    okr_json = json.dumps(
        {
            "_embedded": {
                "searchResult": {
                    "_embedded": {
                        "objects": [
                            {
                                "_embedded": {
                                    "indexableObject": {
                                        "uuid": "ce8b7aa8-0914-4348-ad72-7b7ea99af6c6",
                                        "metadata": {
                                            "dc.title": [{"value": "Structural Credit Misallocation"}],
                                            "dc.description.abstract": [{"value": "We estimate credit wedges across 40 countries."}],
                                            "dc.date.issued": [{"value": "2026-12-03"}],
                                            "dc.identifier.doi": [{"value": "10.1596/1813-9450-11513"}],
                                            "okr.pdfurl": [{"value": "https://documents.worldbank.org/curated/en/099/pdf/IDU.pdf"}],
                                        },
                                    }
                                }
                            }
                        ]
                    }
                }
            }
        }
    ).encode("utf-8")
    okr_entries = parse_feed_bytes(okr_json, source_url="https://openknowledge.worldbank.org/server/api/discover/search/objects")
    assert len(okr_entries) == 1
    assert okr_entries[0].pdf_enclosure_url == "https://documents.worldbank.org/curated/en/099/pdf/IDU.pdf"
    assert okr_entries[0].doi == "10.1596/1813-9450-11513"

    # 5. WP REST v2 JSON array parser
    wp_json = json.dumps(
        [
            {
                "link": "https://www.frbsf.org/economic-letter/2026/11/test/",
                "date_gmt": "2026-11-24T12:00:00",
                "title": {"rendered": "Monetary Policy Transmission Speeds"},
                "content": {"rendered": "<p>High-frequency Treasury yields respond within 30 minutes.</p>"},
            }
        ]
    ).encode("utf-8")
    wp_entries = parse_feed_bytes(wp_json, source_url="https://www.frbsf.org/wp-json/wp/v2/economic_letter")
    assert len(wp_entries) == 1
    assert wp_entries[0].title == "Monetary Policy Transmission Speeds"

    # 6. Longest-<article> HTML rescue when a short teaser card precedes the main essay
    html_multi = (
        "<html><body>"
        "<article class='card'>Related article teaser</article>"
        "<article class='post-body'><p>" + ("Main analytical essay prose about market microstructure. " * 20) + "</p></article>"
        "</body></html>"
    )
    frag = _extract_readable_article_html(html_multi)
    assert "Main analytical essay prose" in frag


@pytest.mark.unit
def test_existing_site_cache_matches_v23_schema_enums() -> None:
    ed_path = Path(__file__).resolve().parents[2] / "data/site_cache/latest_edition.json"
    stm_path = Path(__file__).resolve().parents[2] / "data/site_cache/stream.json"
    if ed_path.exists():
        ed = json.loads(ed_path.read_text(encoding="utf-8"))
        for s in ed.get("soundings") or []:
            assert s.get("domain_code", "VA") in V23_CLASS_CODES
            for src in s.get("sources") or []:
                if src.get("provenance_kind"):
                    assert src["provenance_kind"] in V23_PROVENANCE_KINDS
    if stm_path.exists():
        stm = json.loads(stm_path.read_text(encoding="utf-8"))
        for e in stm.get("entries") or []:
            assert e.get("domain_code", "VA") in V23_CLASS_CODES
            if (e.get("lead_link") or {}).get("provenance_kind"):
                assert e["lead_link"]["provenance_kind"] in V23_PROVENANCE_KINDS
