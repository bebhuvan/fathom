"""
Contract tests for Fathom V1's hardened subsystems (zero external network calls):
  1. Modality quarantine + multi-source preservation + Glossed-Leaf synthesis + verified SVG figures.
  2. Incremental PDF re-ingest preserving extracted `document_chunks` text (`C2`).
  3. Triage unconditional empty-list write (`C3`) so zero `NEEDS_EYE` / `KILL`ed items survive in `latest_edition.json`.
  4. Stateful Tripwires (`HOLDING` -> `TRIPPED`) + Adversarial Cross-Family Connection Court + 3-way Hybrid Search.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from fathom.cli.triage import run_triage
from fathom.config import FathomConfig
from fathom.db import open_db
from fathom.desk.composer import compose_sounding
from fathom.ingest.pdf_waterfall import resolve_and_extract_pdf
from fathom.llm.router import NIMRouter
from fathom.memory.connections import adjudicate_thread_crossing, load_connected_threads_for_slug
from fathom.memory.threads import evaluate_thread_tripwires, upsert_sounding_tripwire
from fathom.pipeline.orchestrator import _upsert_item_and_chunks, seed_field_guides
from fathom.pipeline.verifier import verify_database_integrity
from fathom.search.engine import search_fathom
from fathom.signals.packets import compute_outbound_convergence, load_factual_pool
from fathom.site.renderer import render_static_site


@pytest.mark.contract
def test_modality_quarantine_and_glossed_leaf_with_verified_figure(tmp_path: Path) -> None:
    cfg = FathomConfig(db_path=tmp_path / "glossed.db", nvidia_api_key="nvapi-test", nim_max_retries=0)
    conn = open_db(cfg.db_path)

    pkt = {
        "packet_id": "pkt-mod-1",
        "anchor_title": "AI Capex vs Productivity",
        "beat": "macro-econ",
        "india_linked": True,  # Pre-filter packet falsely had india_linked=True from dropped source [3]
        "sources": [
            {
                "idx": 1,
                "item_id": "i-apricitas",
                "source_name": "Apricitas Economics",
                "tier": 2,
                "pedigree": "ANALYST_DESK",
                "region": "global",
                "beat": "macro-econ",
                "title": "America's $1T AI Gamble",
                "url": "https://apricitas.io/p/ai-gamble",
                "published_at": "2026-11-27T00:00:00Z",
                "access_state": "OPEN_FULL_TEXT",
                "evidence_depth": "FULL_DOCUMENT",
                "has_paywall": False,
                "ui_icon": "open-article",
                "clean_text": "Hyperscaler capital expenditure grew 118% year-on-year while US output per hour rose 2%.",
                "chunks": [],
            },
            {
                "idx": 2,
                "item_id": "i-overshoot",
                "source_name": "The Overshoot",
                "tier": 2,
                "pedigree": "ANALYST_DESK",
                "region": "global",
                "beat": "macro-econ",
                "title": "Productivity Trends in 2026",
                "url": "https://theovershoot.co/p/prod",
                "published_at": "2026-11-27T00:00:00Z",
                "access_state": "OPEN_FULL_TEXT",
                "evidence_depth": "FULL_DOCUMENT",
                "has_paywall": False,
                "ui_icon": "open-article",
                "clean_text": "Measured labor productivity remains only slightly above its 2004-2019 trendline.",
                "chunks": [],
            },
            {
                "idx": 3,
                "item_id": "i-rumor",
                "source_name": "Speculative Blog",
                "tier": 3,
                "pedigree": "INDIE_BLOG",
                "region": "india",
                "beat": "tech",
                "title": "2031 Sci-Fi Scenario",
                "url": "https://spec.org/2031",
                "published_at": "2026-11-27T00:00:00Z",
                "access_state": "OPEN_FULL_TEXT",
                "evidence_depth": "FULL_DOCUMENT",
                "has_paywall": False,
                "ui_icon": "open-article",
                "clean_text": "In 2031, orbital GPUs replaced central banks.",
                "chunks": [],
            },
        ],
    }

    def fake_transport(url: str, headers: dict, body: bytes, timeout: int) -> tuple[int, str]:
        mdl = json.loads(body.decode("utf-8"))["model"]
        if mdl == "nvidia/nemotron-3.5-super-vl-120b-a12b":
            return 200, json.dumps(
                {
                    "choices": [
                        {
                            "message": {
                                "content": json.dumps(
                                    {
                                        "modalities": {
                                            "1": "ANALYST_SYNTHESIS",
                                            "2": "ANALYST_SYNTHESIS",
                                            "3": "SPECULATIVE_OR_RUMOR",
                                        },
                                        "keep_indices": [1, 2, 3],
                                        "contrast_pair_labels": ["Promise", "Practice"],
                                        "core_tension": "Capex up 118% vs output per hour up 2%.",
                                        "concepts_to_unpack": [],
                                    }
                                )
                            }
                        }
                    ]
                }
            )
        if mdl == "nvidia/nemotron-3-ultra-550b-a55b":
            return 200, json.dumps(
                {
                    "choices": [
                        {
                            "message": {
                                "content": json.dumps(
                                    {
                                        "headline": "AI Capex Sprints Ahead of Productivity",
                                        "claim": "Hyperscaler capex jumped 118% while US output per hour rose just 2% [1, 2].",
                                        "mechanism": "Capital spending arrives immediately in GDP accounts whereas organizational workflow gains lag [1][2].",
                                        "contrast_pair": {
                                            "labels": ["Promise", "Practice"],
                                            "left_points": ["Hyperscaler capex rose 118% year-on-year [1]"],
                                            "right_points": ["Measured labor productivity hugs its 2004-2019 trendline [2]"],
                                            "open_note": "",
                                        },
                                        "figures": [
                                            {
                                                "side": "left",
                                                "kind": "bar_compare",
                                                "title": "Capex vs productivity",
                                                "unit": "%",
                                                "source_idx": 1,
                                                "points": [
                                                    {"label": "Capex", "value": 118},
                                                    {"label": "Output/hr", "value": 2},
                                                ],
                                            }
                                        ],
                                        "tripwire": {
                                            "condition": "BLS nonfarm output per hour accelerates above 3.5% for two consecutive quarters.",
                                            "watching": "BLS Productivity & Costs quarterly release",
                                        },
                                        "receipts": [
                                            {
                                                "idx": 1,
                                                "quote": "Hyperscaler capital expenditure grew 118% year-on-year while US output per hour rose 2%.",
                                            },
                                            {
                                                "idx": 2,
                                                "quote": "Measured labor productivity remains only slightly above its 2004-2019 trendline.",
                                            },
                                        ],
                                    }
                                )
                            }
                        }
                    ]
                }
            )
        return 200, json.dumps({"choices": [{"message": {"content": '{"verdict": "PASS", "pair_forced": false, "surgical_fix": ""}'}}]})

    router = NIMRouter(cfg, conn=conn, transport=fake_transport, sleeper=lambda _: None)
    leaf = compose_sounding(conn, cfg, router, pkt)
    assert leaf is not None
    assert len(leaf["sources"]) == 2  # Speculative source [3] quarantined!
    assert leaf["india_linked"] is False  # Recomputed strictly from kept_sources!
    assert leaf["editorial_status"] == "READY"
    assert leaf["contrast_pair"]["labels"] == ["Promise", "Practice"]
    assert leaf["figures"]["left"] is not None


@pytest.mark.contract
def test_reingest_preserves_pdf_chunks_and_triage_clears_all_needs_eye_soundings(tmp_path: Path) -> None:
    sample_pdf = Path(__file__).resolve().parents[2] / "data/raw/sample_paper.pdf"
    if not sample_pdf.exists():
        pytest.skip("sample_paper.pdf fixture missing")

    cfg = FathomConfig(
        db_path=tmp_path / "reingest.db",
        pdf_cache_dir=tmp_path / "pdfs",
        site_cache_dir=tmp_path / "site_cache",
    )
    conn = open_db(cfg.db_path)
    src = {
        "id": "nber-new",
        "name": "NBER",
        "tier": 1,
        "pedigree": "WORKING_PAPER",
        "region": "global",
        "beat": "macro",
        "feed_url": "https://back.nber.org/rss/new.xml",
        "site_url": "https://www.nber.org",
        "expects_pdf": True,
    }
    conn.execute(
        "INSERT INTO sources(id, name, tier, pedigree, region, beat, feed_url, last_status) VALUES ('nber-new','NBER',1,'WORKING_PAPER','global','macro','https://back.nber.org/rss/new.xml','OK 200')"
    )
    # Pre-cache sample PDF so `_upsert_item_and_chunks` resolves it offline
    import hashlib
    pdf_u = "https://www.nber.org/system/files/working_papers/w30000/w30000.pdf"
    item_id = hashlib.sha256(b"nber-new|https://www.nber.org/papers/w30000").hexdigest()[:16]
    fhash = hashlib.sha256(pdf_u.encode("utf-8")).hexdigest()[:20]
    cfg.pdf_cache_dir.mkdir(parents=True, exist_ok=True)
    (cfg.pdf_cache_dir / f"{item_id}_{fhash}.pdf").write_bytes(sample_pdf.read_bytes())

    d1, is_new1 = _upsert_item_and_chunks(
        conn,
        source=src,
        title="Test Paper",
        url="https://www.nber.org/papers/w30000",
        canonical_url="https://www.nber.org/papers/w30000",
        doi="",
        raw_published="2026-11-28T00:00:00Z",
        clean_text="Short RSS abstract.",
        raw_tail_text="Short RSS abstract.",
        outbound_links=[],
        now_iso="2026-11-28T00:00:00Z",
        config=cfg,
        resolve_pdfs=True,
    )
    assert is_new1 is True and d1["pdf_resolved"] is True
    len_after_first = len(d1["clean_text"])
    hash_after_first = d1["content_hash"]
    assert len_after_first > 500
    assert "[ABSTRACT p." not in d1["clean_text"]  # C2: Zero synthetic header tags in clean_text!

    # C2 Regression: Second incremental ingest MUST preserve full PDF `clean_text` & `content_hash`!
    d2, is_new2 = _upsert_item_and_chunks(
        conn,
        source=src,
        title="Test Paper",
        url="https://www.nber.org/papers/w30000",
        canonical_url="https://www.nber.org/papers/w30000",
        doi="",
        raw_published="2026-11-28T00:00:00Z",
        clean_text="Short RSS abstract.",
        raw_tail_text="Short RSS abstract.",
        outbound_links=[],
        now_iso="2026-11-28T01:00:00Z",
        config=cfg,
        resolve_pdfs=True,
    )
    assert is_new2 is False
    assert len(d2["clean_text"]) == len_after_first
    assert d2["content_hash"] == hash_after_first

    # C3 Regression: When ALL soundings are NEEDS_EYE, `--auto-filter-ready` MUST empty `latest_edition.json["soundings"]`!
    cfg.site_cache_dir.mkdir(parents=True, exist_ok=True)
    ed_p = cfg.site_cache_dir / "latest_edition.json"
    ed_p.write_text(
        json.dumps(
            {
                "edition_slug": "edition-2026-11-28",
                "soundings": [{"packet_id": "p-unapproved", "editorial_status": "NEEDS_EYE", "headline": "Unapproved"}],
                "tripwire_ledger": [{"packet_id": "p-unapproved", "condition": "x"}],
            }
        ),
        encoding="utf-8",
    )
    res_tri = run_triage(conn, cfg, auto_filter_ready=True)
    assert res_tri["approved_count"] == 0
    assert res_tri["held_for_review_count"] == 1
    after_ed = json.loads(ed_p.read_text(encoding="utf-8"))
    assert after_ed["soundings"] == []
    assert after_ed["tripwire_ledger"] == []


@pytest.mark.contract
def test_stateful_tripwire_transitions_to_tripped_and_adjudicates_cross_thread_ties(tmp_path: Path) -> None:
    cfg = FathomConfig(db_path=tmp_path / "ocean.db", nvidia_api_key="nvapi-test", nim_max_retries=0)
    conn = open_db(cfg.db_path)
    seed_field_guides(conn, cfg)

    tw = upsert_sounding_tripwire(
        conn,
        packet_id="pkt-old",
        thread_slug="trillion-dollar-ai-productivity-gap",
        headline="AI Capex Waits on Productivity",
        condition_text="BLS output per hour accelerates above 3.5% annualized.",
        watching_metric="BLS Productivity release",
    )
    assert tw is not None and tw["status"] == "HOLDING"

    def tw_transport(url: str, headers: dict, body: bytes, timeout: int) -> tuple[int, str]:
        return 200, json.dumps(
            {
                "choices": [
                    {
                        "message": {
                            "content": json.dumps(
                                {
                                    "evaluations": [
                                        {
                                            "id": tw["id"],
                                            "status": "TRIPPED",
                                            "reason": "Q4 BLS release reported 4.1% nonfarm output-per-hour growth.",
                                        }
                                    ]
                                }
                            )
                        }
                    }
                ]
            }
        )

    tw_router = NIMRouter(cfg, conn=conn, transport=tw_transport, sleeper=lambda _: None)
    updates = evaluate_thread_tripwires(
        conn,
        "trillion-dollar-ai-productivity-gap",
        {
            "packet_id": "pkt-new",
            "headline": "US Productivity Surges to 4.1%",
            "claim": "BLS output per hour jumped 4.1% annualized in Q4 [1].",
            "sources": [{"item_id": "bls-q4"}],
        },
        router=tw_router,
    )
    assert len(updates) == 1 and updates[0]["new_status"] == "TRIPPED"
    row_tw = conn.execute("SELECT status, triggered_by_item_id FROM tripwires WHERE id = ?", (tw["id"],)).fetchone()
    assert row_tw["status"] == "TRIPPED" and row_tw["triggered_by_item_id"] == "bls-q4"

    seen_families: list[str] = []

    def tie_transport(url: str, headers: dict, body: bytes, timeout: int) -> tuple[int, str]:
        mdl = json.loads(body.decode("utf-8"))["model"]
        seen_families.append(mdl)
        if "nemotron" in mdl:
            return 200, json.dumps(
                {
                    "choices": [
                        {
                            "message": {
                                "content": json.dumps(
                                    {
                                        "has_tie": True,
                                        "link_kind": "SHARED_BOTTLENECK",
                                        "reason_sentence": "Hyperscale AI data centers compete directly for the same high-voltage grid transformers delaying solar queues.",
                                    }
                                )
                            }
                        }
                    ]
                }
            )
        return 200, json.dumps({"choices": [{"message": {"content": '{"verdict": "APPROVED", "critique": "Direct physical transformer bottleneck."}'}}]})

    tie_router = NIMRouter(cfg, conn=conn, transport=tie_transport, sleeper=lambda _: None)
    res_tie = adjudicate_thread_crossing(
        conn,
        {"slug": "trillion-dollar-ai-productivity-gap", "question": "AI capex?", "story_so_far": "Data centers expanding."},
        {"slug": "cheap-panels-slow-grids", "question": "Grid queues?", "story_so_far": "Transformer lead times hit 4 years."},
        "Transformer lead times hit 4 years due to hyperscale data center orders.",
        ["item-grid-1"],
        crossing_key="pkt-grid-ai",
        router=tie_router,
    )
    assert res_tie is not None and res_tie["approved"] is True
    # Re-running with identical source_item_ids MUST be idempotent (weight stays 1, not 2 — M1)!
    res_tie_dup = adjudicate_thread_crossing(
        conn,
        {"slug": "trillion-dollar-ai-productivity-gap", "question": "AI capex?", "story_so_far": "Data centers expanding."},
        {"slug": "cheap-panels-slow-grids", "question": "Grid queues?", "story_so_far": "Transformer lead times hit 4 years."},
        "Transformer lead times hit 4 years due to hyperscale data center orders.",
        ["item-grid-1"],
        crossing_key="different-wall-clock-pkt-id",
        router=tie_router,
    )
    assert res_tie_dup is not None and res_tie_dup["id"] == res_tie["id"]
    peers = load_connected_threads_for_slug(conn, "trillion-dollar-ai-productivity-gap")
    assert len(peers) == 1 and peers[0]["crossings_count"] == 1


@pytest.mark.contract
def test_unpaywall_fallback_microblog_radar_quarantine_hybrid_search_and_site_render(tmp_path: Path) -> None:
    sample_pdf = Path(__file__).resolve().parents[2] / "data/raw/sample_paper.pdf"
    if not sample_pdf.exists():
        pytest.skip("sample_paper.pdf fixture missing")
    pdf_bytes = sample_pdf.read_bytes()

    cfg = FathomConfig(
        db_path=tmp_path / "full.db",
        pdf_cache_dir=tmp_path / "pdfs",
        site_cache_dir=tmp_path / "site_cache",
    )
    conn = open_db(cfg.db_path)
    seed_field_guides(conn, cfg)

    res_uw = resolve_and_extract_pdf(
        "uw-item",
        "Unpaywall Rescued Paper",
        "https://walled-publisher.com/doi/10.1234/test99",
        cfg,
        doi="10.1234/test99",
        unpaywall_lookup=lambda doi: ["https://zenodo.org/record/99/files/open.pdf"],
        pdf_fetcher=lambda u, t, m: (200, pdf_bytes, "application/pdf") if "zenodo.org" in u else (403, b"", "http_403"),
    )
    assert res_uw.resolved is True and res_uw.resolution_source == "unpaywall"

    conn.execute(
        """
        INSERT INTO sources(id, name, tier, pedigree, region, beat, feed_url, last_status) VALUES
        ('nber-new', 'NBER Working Papers', 1, 'WORKING_PAPER', 'global', 'macro-econ', 'https://back.nber.org/rss/new.xml', 'OK 200'),
        ('radar-bsky-1', 'Researcher Radar', 3, 'MICROBLOG_RADAR', 'global', 'macro-econ', 'https://bsky.app/profile/x/rss', 'OK 200')
        """
    )
    conn.execute(
        """
        INSERT INTO items(
            id, source_id, title, url, canonical_url, published_at, published_ts, clean_text, char_len,
            numeric_density, outbound_links_json, content_hash, noise_filtered, access_state, ui_icon
        ) VALUES
        ('p1', 'nber-new', 'Tariff Rerouting Through Third Countries', 'https://www.nber.org/papers/w99999', 'https://www.nber.org/papers/w99999', '2026-11-28T00:00:00Z', 1795850000, 'Abstract on trade.', 600, 4.0, '["https://bis.org/report99"]', 'hp1', 0, 'OPEN_FULL_PDF', 'pdf-verified'),
        ('r1', 'radar-bsky-1', 'Great BIS report thread', 'https://bsky.app/post/1', 'https://bsky.app/post/1', '2026-11-28T00:00:00Z', 1795850000, 'Check this link', 50, 0.0, '["https://bis.org/report99"]', 'hr1', 1, 'STUB_OR_NOISE', 'none')
        """
    )
    conn.execute("INSERT INTO items_fts(id, source_id, title, clean_text) VALUES ('p1', 'nber-new', 'Tariff Rerouting Through Third Countries', 'Abstract on trade.')")
    conn.execute(
        "INSERT INTO document_chunks(item_id, chunk_index, section_kind, page_start, page_end, extraction_method, text) "
        "VALUES ('p1', 0, 'findings', 34, 34, 'pdftotext', 'Table 7 demonstrates transshipment rules of origin evasion across port hubs.')"
    )
    conn.execute(
        "INSERT INTO document_chunks_fts(item_id, chunk_index, section_kind, page_start, text) "
        "VALUES ('p1', 0, 'findings', 34, 'Table 7 demonstrates transshipment rules of origin evasion across port hubs.')"
    )
    conn.commit()

    rep = verify_database_integrity(conn, min_healthy_sources=1)
    assert rep.ok is True, f"DB integrity errors: {rep.errors}"

    recent_pool, all_factual, radar_pool = load_factual_pool(conn, cfg, now_ts=1795850500)
    assert all(it["id"] != "r1" for it in all_factual)
    conv = compute_outbound_convergence(all_factual, radar_items=radar_pool)
    assert len(conv) == 1 and conv[0]["external_url"] == "https://bis.org/report99"

    srch = search_fathom(conn, cfg, router=None, query="transshipment rules of origin", use_semantic=False)
    assert len(srch["stream_items"]) == 1
    assert srch["stream_items"][0]["id"] == "p1"
    assert srch["stream_items"][0]["matched_pdf_page"] == 34
    assert any(t["slug"] == "tariff-rerouting-vs-real-relocation" for t in srch["ocean_threads"])

    cfg.site_cache_dir.mkdir(parents=True, exist_ok=True)
    (cfg.site_cache_dir / "latest_edition.json").write_text(
        json.dumps({"edition_slug": "edition-test", "soundings": [{"packet_id": "pkt-1", "editorial_status": "READY", "headline": "Test Headline", "body_markdown": "Legacy claim [1].\n\nLegacy mech [1].", "receipts": [{"idx": 1, "quote": "Abstract on trade.", "source_name": "NBER", "url": "https://www.nber.org", "verified": True}]}]}),
        encoding="utf-8",
    )
    site_out = tmp_path / "site_out"
    r_stats = render_static_site(cfg, out_dir=site_out)
    assert r_stats["soundings_rendered"] == 1
    assert "Legacy claim" in (site_out / "index.html").read_text(encoding="utf-8")


@pytest.mark.contract
def test_composer_drops_incoherent_single_indie_and_uncited_stragglers(tmp_path: Path) -> None:
    from fathom.desk.composer import compose_sounding, extract_verbatim_primary_excerpt

    cfg = FathomConfig(nvidia_api_key="test-key", db_path=tmp_path / "coh.db")
    conn = open_db(cfg.db_path)

    # 1. Beat Analyst keeps only [1] (Tier-2 indie) out of incoherent [1, 2] -> must return None (never resurrect [2])!
    def analyst_drops_to_one_indie(url: str, headers: dict, body: bytes, timeout: int) -> tuple[int, str]:
        return 200, json.dumps(
            {
                "choices": [
                    {
                        "message": {
                            "content": json.dumps(
                                {
                                    "modalities": {"1": "ANALYST_SYNTHESIS", "2": "ANALYST_SYNTHESIS"},
                                    "keep_indices": [1],
                                    "contrast_pair_labels": ["Headline", None],
                                    "core_tension": "Only [1] is about property.",
                                    "concepts_to_unpack": [],
                                }
                            )
                        }
                    }
                ]
            }
        )

    router1 = NIMRouter(cfg, conn=conn, transport=analyst_drops_to_one_indie, sleeper=lambda _: None)
    pkt_incoherent = {
        "packet_id": "pkt-incoh",
        "anchor_title": "Mixed Macro Bag",
        "beat": "macro-econ",
        "sources": [
            {
                "idx": 1,
                "item_id": "s1",
                "source_name": "Pekingnology",
                "pedigree": "ANALYST_DESK",
                "tier": 2,
                "region": "global",
                "beat": "macro-econ",
                "title": "China Property Bottom",
                "url": "https://pekingnology.substack.com/p/property",
                "access_state": "OPEN_FULL_TEXT",
                "ui_icon": "open-article",
                "has_paywall": False,
                "clean_text": "China residential floor space completions fell 22% year on year in October.",
            },
            {
                "idx": 2,
                "item_id": "s2",
                "source_name": "The Core",
                "pedigree": "ANALYST_DESK",
                "tier": 2,
                "region": "india",
                "beat": "india-economy",
                "title": "Mumbai Cement Prices",
                "url": "https://thecore.in/cement",
                "access_state": "OPEN_FULL_TEXT",
                "ui_icon": "open-article",
                "has_paywall": False,
                "clean_text": "Hello and welcome to the Core Report. Mumbai cement prices rose 3% in November.",
            },
        ],
    }
    assert compose_sounding(conn, cfg, router1, pkt_incoherent) is None

    # 2. Ceremonial RBI single-paragraph salutations stripped cleanly from verbatim primary excerpt
    exc, kind = extract_verbatim_primary_excerpt(
        {
            "source_name": "RBI Speeches",
            "pedigree": "CENTRAL_BANK",
            "title": "Governor Address at SME Summit",
            "clean_text": (
                "Distinguished dignitaries, ladies and gentlemen, a very good morning to you all. "
                "2. It gives me great pleasure to be here. I congratulate the organisers for bringing us together. "
                "3. Micro, Small and Medium Enterprises account for 31% of India's GDP and 35% of manufacturing output."
            ),
        }
    )
    assert kind == "Speech"
    assert exc.startswith("Micro, Small and Medium Enterprises account for 31%")
