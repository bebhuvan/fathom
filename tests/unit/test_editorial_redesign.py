"""Regression and architecture tests for Fathom's full-pool curation, clustering, and hygiene redesign."""

from __future__ import annotations

import json
from pathlib import Path
import time

import pytest

from fathom.catalogue import enrich_edition_with_catalogue_metadata
from fathom.config import FathomConfig
from fathom.db import open_db, pack_vector_f32
from fathom.desk.composer import compose_opening_line, extract_clean_opening_line
from fathom.desk.text_hygiene import (
    clean_snippet_for_llm,
    is_non_english_text,
    normalize_shared_article_url,
    strip_leading_editorial_chrome,
)
from fathom.enrich.figures import verify_and_render_figure
from fathom.llm.registry import EMBED_PRIMARY_MODEL
from fathom.llm.router import NIMRouter
from fathom.pipeline.orchestrator import seed_field_guides
from fathom.signals.packets import load_factual_pool
from fathom.signals.stream import build_and_export_stream_wire


@pytest.mark.unit
def test_text_hygiene_strips_chrome_blocks_bad_urls_and_catches_non_english() -> None:
    # 1. URL normalizer blocks Substack auth, Reddit submit, font CDN, and strips escaped JSON debris
    assert normalize_shared_article_url('https://substack.com/sign-in?redirect=/foo') == ""
    assert normalize_shared_article_url('https://www.reddit.com/submit?url=https://dw.com/x') == ""
    assert normalize_shared_article_url('https://fonts.gstatic.com/s/font.woff2') == ""
    assert normalize_shared_article_url('https://www.nber.org/papers/w39999","foo":"bar"}') == "nber.org/papers/w39999"

    # 2. Leading newsletter chrome, hiatus apologies, hiring blurbs, and book-review cards are skipped
    owl = (
        "Note: I haven't released anything in a while. Between my move to SF and my job things were busy.\n\n"
        "A decade-long study of bacterial quorum sensing shows autoinducer thresholds flip colony metabolism within 14 minutes."
    )
    assert extract_clean_opening_line(owl, title="Quorum Sensing") == (
        "A decade-long study of bacterial quorum sensing shows autoinducer thresholds flip colony metabolism within 14 minutes."
    )

    sinocism = (
        "Sinocism is expanding its team and hiring a Senior China Researcher! See the announcement below for details.\n\n"
        "Beijing's latest Politburo readout ties 2026 local bond quotas directly to industrial equipment upgrades."
    )
    snip = clean_snippet_for_llm(sinocism, title="Mediator, Not Guarantor", max_chars=240)
    assert "expanding its team" not in snip
    assert snip.startswith("Beijing's latest Politburo readout")

    pub_books = (
        "Being reviewed:\nThe Unsettled Archive: Politics After Decolonization\nBy Jane Doe\n"
        "Harvard University Press, 2026\nBuy\n"
        "For decades, colonial customs ledgers sat unindexed in port warehouses while fiscal historians modeled trade from treaty tables alone."
    )
    stripped = strip_leading_editorial_chrome(pub_books, title="Review: The Unsettled Archive")
    assert stripped.startswith("For decades, colonial customs ledgers sat unindexed")

    knowable = (
        "LAYOUT MENU\nInsert PARAGRAPH\nInsert IMAGE CAROUSEL Position FULL\n"
        "Researchers on the Pacific coasts of Costa Rica and Chile are seeking to understand how slow earthquakes work."
    )
    assert extract_clean_opening_line(knowable, title="Slow earthquakes").startswith("Researchers on the Pacific coasts")

    assert normalize_shared_article_url("https://whatsapp.com/channel/0029VaAvwQJ90x34WZ6FDg36") == ""
    assert normalize_shared_article_url("https://www.thehindugroup.com/privacy.html") == ""

    # 3. Language gate rejects German/French/CJK while sparing English essays referencing foreign names
    assert is_non_english_text("Karlsruhes neue Zurückhaltung", "Das Bundesverfassungsgericht hat über die Schuldenbremse und den Haushalt entschieden.") is True
    assert is_non_english_text("Structural Reforms and Growth (French)", "Une analyse des réformes structurelles en Europe.") is True
    assert is_non_english_text(
        "The Bundesbank's Gold Reserve Strategy",
        "Over the past decade, German reserve managers repatriated 300 tonnes of bullion from Paris and New York vaults.",
    ) is False


@pytest.mark.unit
def test_full_pool_visibility_scores_older_wire_gem_and_keeps_openalex_45d(tmp_path: Path) -> None:
    cfg = FathomConfig(db_path=tmp_path / "fullpool.db", site_cache_dir=tmp_path / "site_cache")
    conn = open_db(cfg.db_path)
    conn.execute(
        """
        INSERT INTO sources(id, name, tier, pedigree, region, beat, feed_url, ingest_kind, primary_speed, eligible_speeds_json, format_kind, last_status) VALUES
        ('wire-firehose', 'Firehose Wire', 2, 'NEWS_WIRE', 'global', 'macro-econ', 'https://wire.example/rss', 'rss', 'fast', '["fast"]', 'news_wire', 'OK 200'),
        ('oa-piie', 'PIIE Briefs', 1, 'THINK_TANK', 'global', 'trade', 'https://piie.example/rss', 'openalex', 'slow_research', '["slow_research","deep"]', 'think_tank_brief', 'OK 200')
        """
    )
    now_ts = 1796000000

    # Seed 4 items from Firehose Wire in the last 36 hours:
    # items 1..3 are newer weak stubs/roundups; item #4 (oldest!) is a high-signal numerical analysis!
    for idx, (ts_off, title, body, ig) in enumerate(
        [
            (100, "Weekly roundup of links for readers", "Here are a few links around town.", 0.8),
            (200, "Podcast episode transcript with guest", "Welcome back to our weekly show.", 0.8),
            (300, "Brief market note on Monday morning", "Stocks opened slightly higher today across desks.", 1.0),
            (
                36000,
                "Container spot freight rates spike 44% across Red Sea diversions",
                "AIS berth telemetry across 410 container vessels shows 14-day rerouting added $1,850 per FEU container and raised European apparel landed costs 3.8%.",
                2.35,
            ),
        ],
        1,
    ):
        iid = f"fh-{idx}"
        ch = f"h-fh-{idx}"
        conn.execute(
            """
            INSERT INTO items(id, source_id, title, url, canonical_url, published_at, published_ts, clean_text, char_len, numeric_density, outbound_links_json, content_hash, noise_filtered, access_state, ui_icon)
            VALUES (?, 'wire-firehose', ?, ?, ?, '2026-12-07T00:00:00Z', ?, ?, ?, 4.0, '[]', ?, 0, 'OPEN_FULL_TEXT', 'open-article')
            """,
            (iid, title, f"https://wire.example/{idx}", f"https://wire.example/{idx}", now_ts - ts_off, body * 5, len(body) * 5, ch),
        )
        conn.execute(
            """
            INSERT INTO decision_scores(item_id, content_hash, judge_backend, is_primary_prob, is_promo_or_roundup_prob, india_transmission_prob, half_life, information_gain, primary_class, domain_confidence, region_lens, secondary_classes_json, scored_at)
            VALUES (?, ?, 'test-mock', 0.8, ?, 0.2, 'pulse', ?, 'EC', 0.9, 'global', '[]', '2026-12-07T00:00:00Z')
            """,
            (iid, ch, 0.85 if idx <= 2 else 0.05, ig),
        )

    # Seed an OpenAlex think-tank paper 28 days old (outside 14d, inside 45d lookback)
    oa_body = "Bilateral tariff elasticities estimated across 1,400 Harmonized System product lines indicate 62% absorption via margin compression. " * 6
    conn.execute(
        """
        INSERT INTO items(id, source_id, title, url, canonical_url, published_at, published_ts, clean_text, char_len, numeric_density, outbound_links_json, content_hash, noise_filtered, access_state, ui_icon)
        VALUES ('oa-28d', 'oa-piie', 'Trade Absorption Under Tariff Shocks', 'https://piie.example/w1', 'https://piie.example/w1', '2026-11-10T00:00:00Z', ?, ?, ?, 6.0, '[]', 'h-oa-28d', 0, 'OPEN_FULL_PDF', 'pdf-verified')
        """,
        (now_ts - 28 * 86400, oa_body, len(oa_body)),
    )
    conn.execute(
        """
        INSERT INTO decision_scores(item_id, content_hash, judge_backend, is_primary_prob, is_promo_or_roundup_prob, india_transmission_prob, half_life, information_gain, primary_class, domain_confidence, region_lens, secondary_classes_json, scored_at)
        VALUES ('oa-28d', 'h-oa-28d', 'test-mock', 0.9, 0.05, 0.2, 'arc', 2.25, 'EC', 0.92, 'global', '[]', '2026-12-07T00:00:00Z')
        """
    )
    conn.commit()

    recent_pool, _, _ = load_factual_pool(conn, cfg, now_ts=now_ts)
    recent_ids = {it["id"] for it in recent_pool}
    assert "fh-4" in recent_ids  # Item #4 was NOT blindly cut by [:2] slicing!
    assert "oa-28d" in recent_ids  # OpenAlex 28d item included via 45d window!


@pytest.mark.unit
def test_stream_zero_false_url_merges_cluster_consolidation_and_section_dedup(tmp_path: Path) -> None:
    cfg = FathomConfig(db_path=tmp_path / "stream.db", site_cache_dir=tmp_path / "site_cache")
    conn = open_db(cfg.db_path)
    seed_field_guides(conn, cfg)
    now_ts = 1796000000

    sources = [
        ("sb-slow", "Slow Boring", 2, "ANALYST_DESK"),
        ("sb-latam", "LatAm Risk", 3, "ANALYST_DESK"),
        ("w-bbc", "BBC News", 2, "NEWS_WIRE"),
        ("w-cnbc", "CNBC", 2, "NEWS_WIRE"),
        ("w-nyt", "NYT", 2, "NEWS_WIRE"),
        ("w-f24", "France 24", 2, "NEWS_WIRE"),
        ("w-wired", "Wired", 2, "ANALYST_DESK"),
        ("wp-ecb", "ECB Working Papers", 1, "WORKING_PAPER"),
    ]
    for sid, name, tier, ped in sources:
        conn.execute(
            "INSERT INTO sources(id, name, tier, pedigree, region, beat, feed_url, primary_speed, eligible_speeds_json, format_kind, last_status) VALUES (?, ?, ?, ?, 'global', 'ai-tech', 'https://ex.test/rss', 'fast', '[\"fast\"]', 'analyst_dispatch', 'OK 200')",
            (sid, name, tier, ped),
        )

    def _add(iid: str, sid: str, title: str, url: str, txt: str, links: list[str], vec: list[float], pcls: str, ig: float) -> None:
        ch = f"h-{iid}"
        conn.execute(
            """
            INSERT INTO items(id, source_id, title, url, canonical_url, published_at, published_ts, clean_text, char_len, numeric_density, outbound_links_json, content_hash, noise_filtered, access_state, ui_icon)
            VALUES (?, ?, ?, ?, ?, '2026-12-08T01:00:00Z', ?, ?, ?, 4.0, ?, ?, 0, 'OPEN_FULL_TEXT', 'open-article')
            """,
            (iid, sid, title, url, url, now_ts - 1800, txt, len(txt), json.dumps(links), ch),
        )
        conn.execute(
            "INSERT INTO embeddings_cache(content_hash, model, dim, vector_blob) VALUES (?, ?, 4, ?)",
            (ch, EMBED_PRIMARY_MODEL, pack_vector_f32(vec)),
        )
        conn.execute(
            "INSERT INTO decision_scores(item_id, content_hash, judge_backend, is_primary_prob, is_promo_or_roundup_prob, india_transmission_prob, half_life, information_gain, primary_class, domain_confidence, region_lens, secondary_classes_json, scored_at) VALUES (?, ?, 'test', 0.85, 0.05, 0.2, 'pulse', ?, ?, 0.9, 'global', '[]', '2026-12-08T00:00:00Z')",
            (iid, ch, ig, pcls),
        )

    # 1. Two completely unrelated items sharing `substack.com/sign-in` must NOT merge!
    _add(
        "perm-1", "sb-slow", "The Politics of Getting Things Built in Transit Corridors",
        "https://slowboring.com/p/built", "Federal transit procurement reform lowered per-mile subway tunneling costs 22%. " * 6,
        ["https://substack.com/sign-in"], [1.0, 0.0, 0.0, 0.0], "GP", 1.9,
    )
    _add(
        "drone-1", "sb-latam", "Armed Drones Reshape Cartagena Shipping Checkpoints",
        "https://latamrisk.com/p/drones", "Fibre-guided quadcopters disrupted 18 maritime fuel transfers along Colombia's coast. " * 6,
        ["https://substack.com/sign-in"], [0.0, 1.0, 0.0, 0.0], "GP", 1.85,
    )

    # 2. Five outlets covering Jensen Huang / Nvidia H200 China chips (>4 sources!) -> must merge into 1 CONVERGED cluster
    nv_vec_a = [0.0, 0.0, 0.98, 0.19]
    nv_vec_b = [0.0, 0.0, 0.94, 0.34]
    nv_txt = "Jensen Huang told senators Nvidia H200 export revenue caps in China risk shifting hyperscale cluster orders to domestic rivals. " * 5
    for idx_n, (iid, sid, tit, v) in enumerate([
        ("nv-1", "w-bbc", "Nvidia boss Jensen Huang warns lawmakers over China chip curbs", nv_vec_a),
        ("nv-2", "w-cnbc", "Jensen Huang testifies Nvidia H200 China export rule impact", nv_vec_a),
        ("nv-3", "w-nyt", "In Senate session, Nvidia CEO Huang urges revisions to China AI limits", nv_vec_a),
        ("nv-4", "w-f24", "Jensen Huang tells US Senate Nvidia China limits threaten supply lead", nv_vec_b),
        ("nv-5", "w-wired", "Why Nvidia Jensen Huang pushed senators on H200 China licenses", nv_vec_b),
    ]):
        _add(iid, sid, tit, f"https://nv.example/{idx_n}", nv_txt, ["https://commerce.gov/reports/h200-testimony"], v, "AI", 2.1 - idx_n * 0.02)

    # 3. Item already picked in Unheard -> must be excluded from Stream
    _add(
        "unheard-1", "wp-ecb", "ECB Working Paper: When Systemic SovereignLiquidity Fails",
        "https://ecb.europa.eu/pub/wp9999", "Eurosystem collateral haircuts widen 90 bps under synchronous dealer balance-sheet stress. " * 5,
        [], [0.0, 0.0, 0.0, 1.0], "EC", 2.2,
    )
    conn.commit()

    router = NIMRouter(cfg, conn=conn, sleeper=lambda _: None)
    payload = build_and_export_stream_wire(
        conn, cfg, router, edition_slug="edition-2026-12-08", exclude_item_ids={"unheard-1"}, max_entries=12, now_ts=now_ts
    )

    entries = payload["entries"]
    lead_ids = {e["lead_link"]["item_id"] for e in entries}
    assert "unheard-1" not in lead_ids

    # Check zero false Substack merge: perm-1 and drone-1 must be separate entries
    perm_entry = next(e for e in entries if e["lead_link"]["item_id"] == "perm-1")
    drone_entry = next(e for e in entries if e["lead_link"]["item_id"] == "drone-1")
    assert perm_entry["source_count"] == 1
    assert drone_entry["source_count"] == 1

    # Check 5-outlet Nvidia consolidation into a single CONVERGED entry
    nv_entries = [e for e in entries if e["lead_link"]["item_id"].startswith("nv-") or any(r["item_id"].startswith("nv-") for r in e["related_links"])]
    assert len(nv_entries) == 1
    assert nv_entries[0]["cluster_badge"] == "CONVERGED"
    assert nv_entries[0]["source_count"] == 5
    assert len(nv_entries[0]["related_links"]) == 4


@pytest.mark.unit
def test_read_minutes_uses_word_count_catalogue_honors_llm_and_bar_blocks_duplicates(tmp_path: Path) -> None:
    # 1. Word-count-driven read_minutes breaks 15m ceiling when `word_count` is recorded
    long_essay = {
        "item_id": "ess-huge",
        "source_name": "Long Essayist",
        "pedigree": "INDIE_ESSAY",
        "tier": 2,
        "beat": "culture",
        "title": "A Thirty-Four Minute Field History",
        "url": "https://longessay.example/history",
        "published_at": "2026-12-01T00:00:00Z",
        "access_state": "OPEN_FULL_TEXT",
        "ui_icon": "open-article",
        "has_paywall": False,
        "char_len": 18000,
        "word_count": 8500,
        "clean_text": "Port archives along the Konkan coast record monsoon bills of lading spanning three centuries. " * 25,
    }
    opening = compose_opening_line(None, long_essay)
    assert opening["read_minutes"] == 37

    # 2. Catalogue honors high-confidence LLM `decision_scores` (`SO`) instead of falling back to `VA`
    cfg = FathomConfig(db_path=tmp_path / "cat.db")
    conn = open_db(cfg.db_path)
    conn.execute("INSERT INTO sources(id, name, tier, pedigree, region, beat, feed_url) VALUES ('s-aer', 'AER Insights', 1, 'ACADEMIC_JOURNAL', 'global', 'culture', 'https://aer.example/rss')")
    conn.execute(
        """
        INSERT INTO items(id, source_id, title, url, canonical_url, published_at, published_ts, clean_text, char_len, numeric_density, outbound_links_json, content_hash, noise_filtered, access_state, ui_icon)
        VALUES ('it-poor', 's-aer', 'The Missing Poor', 'https://aer.example/1', 'https://aer.example/1', '2026-12-01T00:00:00Z', 1795900000, 'Census framing excludes unhoused cohorts.', 42, 0.0, '[]', 'h-poor', 0, 'OPEN_FULL_PDF', 'pdf-verified')
        """
    )
    conn.execute(
        """
        INSERT INTO decision_scores(item_id, content_hash, judge_backend, is_primary_prob, is_promo_or_roundup_prob, india_transmission_prob, half_life, information_gain, primary_class, domain_confidence, region_lens, secondary_classes_json, scored_at)
        VALUES ('it-poor', 'h-poor', 'minimax', 0.9, 0.0, 0.1, 'lindy', 2.2, 'SO', 0.92, 'global', '[]', '2026-12-07T00:00:00Z')
        """
    )
    conn.commit()
    unheard_rows = [{"item_id": "it-poor", "source_name": "AER Insights", "pedigree": "ACADEMIC_JOURNAL", "tier": 1, "beat": "culture", "title": "The Missing Poor", "one_liner": "Census design misses disadvantaged groups.", "why_it_matters": "Reweights poverty headcounts."}]
    enrich_edition_with_catalogue_metadata(conn, "edition-2026-12-08", [], unheard_rows, [])
    assert unheard_rows[0]["domain_code"] == "SO"

    # 3. `bar_compare` rejects reusing a single cited number (`40%`) across multiple bars
    quotes = {1: "The program cut emissions by 40% in the baseline trial."}
    sources = {1: {"source_name": "Paper", "clean_text": quotes[1]}}
    dup_fig = verify_and_render_figure(
        {
            "side": "left",
            "kind": "bar_compare",
            "title": "Comparison",
            "unit": "%",
            "source_idx": 1,
            "points": [{"label": "Scenario A", "value": 40}, {"label": "Scenario B", "value": 40}],
        },
        quotes,
        sources,
    )
    assert dup_fig is None

    # 4. Primary AI lab announcements sort ahead of secondary analysts and wires in converged Stream clusters
    from fathom.signals.stream import _link_sort_key

    lab_item = {"source_id": "openai-news", "pedigree": "ANALYST_DESK", "access_state": "OPEN_FULL_TEXT", "has_paywall": False, "_info_gain": 1.8}
    wire_item = {"source_id": "the-verge", "pedigree": "NEWS_WIRE", "access_state": "OPEN_FULL_TEXT", "has_paywall": False, "_info_gain": 2.2}
    blog_item = {"source_id": "big-technology", "pedigree": "ANALYST_DESK", "access_state": "OPEN_FULL_TEXT", "has_paywall": False, "_info_gain": 2.1}
    assert sorted([wire_item, blog_item, lab_item], key=_link_sort_key)[0]["source_id"] == "openai-news"

    # 5. Author-affiliation lines do not force astrophysics papers into `china-asia`
    from fathom.catalogue import detect_region_lens

    reg, ind_flag = detect_region_lens(
        title="A millisecond pulsar in an extremely eccentric double neutron star system",
        text="1 National Astronomical Observatories, Chinese Academy of Sciences, Beijing 100101, China.\nWe report timing of PSR J0653+0443 across 200 epochs.",
    )
    assert reg == "global" and ind_flag is False
