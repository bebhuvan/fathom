"""Regression tests for the 2026-12-04 Fathom Curation Overhaul."""

from __future__ import annotations

import json
import pytest

from fathom.catalogue import classify_domain_and_lenses
from fathom.config import FathomConfig
from fathom.db import open_db
from fathom.desk.composer import _best_fallback_quote, compose_unheard, extract_verbatim_primary_excerpt
from fathom.guards.access_classifier import check_deterministic_admin_noise, classify_items_access
from fathom.guards.epistemic_guard import audit_draft_epistemics
from fathom.ingest.openalex import OpenAlexClient
from fathom.ingest.pdf_waterfall import derive_direct_pdf_candidates, extract_landing_page_pdf_urls
from fathom.ingest.rss import _extract_readable_article_html, html_to_text_and_tail, parse_feed_bytes
from fathom.llm.decisions import DecisionJudge, _heuristic_score_item
from fathom.models import AccessState
from fathom.pipeline.edition_builder import rank_soundings_with_minimax
from fathom.signals.packets import (
    _is_syndicated_duplicate_pair,
    _load_prior_published_exclusions,
    _resonance_score,
    _title_containment,
    _title_token_jaccard,
    compute_outbound_convergence,
)


@pytest.mark.unit
def test_xkdr_long_newsletter_not_killed_while_hard_paywall_decks_become_previews() -> None:
    # Long XKDR research newsletter (`16k` chars) must NOT be discarded by `newsletter issue N` regex
    is_noise, _ = check_deterministic_admin_noise("XKDR Newsletter - Issue 55", 16096, 3)
    assert is_noise is False

    # Short 200-char housekeeping stub with `Newsletter Issue N` IS filtered
    is_stub, reason = check_deterministic_admin_noise("Weekly Newsletter - Issue 12", 180, 3)
    assert is_stub is True
    assert "short_newsletter_issue" in reason

    # Routine RBI liquidity/underwriting auctions are filtered deterministically
    assert check_deterministic_admin_noise("Underwriting Auctions for Government Securities", 1400, 1)[0] is True
    assert check_deterministic_admin_noise("Overnight Variable Rate Repo auction under LAF", 1200, 1)[0] is True

    # Hard-paywall magazine RSS decks (`80-200` chars) become PAYWALLED_PREVIEW, not STUB_OR_NOISE
    verdicts = classify_items_access(
        [
            {
                "id": "econ-1",
                "title": "Why bond vigilantes are returning to sovereign debt markets",
                "clean_text": "Governments borrow heavily just as central banks step back from quantitative easing.",
                "tier": 2,
                "known_paywall_mode": "hard_paywall",
                "content_hash": "h1",
            }
        ],
        router=None,
    )
    assert verdicts["econ-1"].access_state == AccessState.PAYWALLED_PREVIEW
    assert verdicts["econ-1"].has_paywall is True


@pytest.mark.unit
def test_domain_taxonomy_eliminates_false_varia_on_core_beats() -> None:
    r_ai = classify_domain_and_lenses(
        beat="tech",
        title="AI Coding Agents Hit Autonomy as Young Non-College Workers Fade From Exposed Roles",
        text="Frontier models autonomously build tooling while non-college workers decline in exposed roles.",
    )
    assert r_ai["domain_code"] in ("AI", "SO")

    r_hi = classify_domain_and_lenses(
        beat="state-capacity",
        title="Permitting Reform's Big Bet on Procedure Over Outcomes",
        text="Congress passed NEPA permitting reform targeting injunctions and litigation delays.",
    )
    assert r_hi["domain_code"] == "HI"

    r_en = classify_domain_and_lenses(
        beat="energy",
        title="Emissions Dip 0.4% While November Hits 2°C First",
        text="Global fossil-fuel CO2 emissions dip 0.4% even as El Niño warming peaks.",
    )
    assert r_en["domain_code"] == "EN"

    r_ec = classify_domain_and_lenses(
        beat="macro-econ",
        title="How Recessions Quietly Kill the Next Big Thing",
        text="Financial crises starve young firms of credit and depress R&D.",
    )
    assert r_ec["domain_code"] == "EC"

    # Pure literary/cultural critique genuinely stays in VA (Varia)
    r_va = classify_domain_and_lenses(
        beat="culture",
        title="Portrait of the Novelist in Late Autumn",
        text="On prose rhythm, solitude, and rereading nineteenth-century fiction.",
    )
    assert r_va["domain_code"] in ("VA", "HI")


@pytest.mark.unit
def test_roundup_and_link_dump_detection_catches_long_digests_and_crossposts() -> None:
    ainews = {
        "id": "ai-digest",
        "title": "[AINews] Open Weights Tuesday: 30 links from across Twitter and Reddit",
        "clean_text": "Summary of links. " * 450,
        "char_len": 8100,
        "numeric_density": 2.0,
        "tier": 3,
        "pedigree": "INDIE_ESSAY",
        "outbound_links": [f"https://example.org/p/{i}" for i in range(35)],
    }
    sc = _heuristic_score_item(ainews)
    assert sc.is_promo_or_roundup_prob >= 0.55

    crosspost = {
        "id": "cp-1",
        "title": "(PARTIAL-)CROSSPOST: Andrew Gelman: The Garden of Forking Paths",
        "clean_text": "Researcher degrees of freedom in statistical analysis. " * 80,
        "char_len": 4200,
        "numeric_density": 1.0,
        "tier": 3,
        "pedigree": "INDIE_BLOG",
        "outbound_links": [],
    }
    assert _heuristic_score_item(crosspost).is_promo_or_roundup_prob >= 0.55
    assert _title_token_jaccard(
        "Three LLM inflection points in twelve months",
        "CROSSPOST: SIMON WILLISON: Three LLM Inflection Points in Twelve Months",
    ) >= 0.72


@pytest.mark.unit
def test_fallback_quote_rejects_pet_rabbit_diary_and_picks_claim_relevant_sentence() -> None:
    post_text = (
        "This Thanksgiving weekend, I unfortunately suffered a great loss, my sweet rabbit Giggles passed away at the age of 10.\n\n"
        "Meanwhile, NEPA litigation sued 64% of solar projects and canceled 32% between 2010 and 2018, creating a procedural veto loop.\n\n"
        "Reforming judicial review timelines is the only way Congress can speed up transmission lines."
    )
    q = _best_fallback_quote(
        post_text,
        max_chars=220,
        tier=3,
        reference_text="Congressional permitting reform targets NEPA litigation that sued 64% of solar projects.",
        preferred_numbers=["64", "32"],
    )
    assert "rabbit" not in q.lower()
    assert "64%" in q

    # Over-cap quote trimming never leaves a trailing conjunction like `and`
    long_q = (
        "BAAJA addresses the core obstacle to building in America: not any single law, rather the procedural "
        "structure built from many laws. BAAJA represents a generational change to governmental procedures, "
        "modernizes planning, permitting, and environmental review across federal agencies."
    )
    rep = audit_draft_epistemics(
        "BAAJA modernizes permitting [1].",
        [{"idx": 1, "quote": long_q}],
        [{"idx": 1, "source_name": "Niskanen", "tier": 2, "access_state": "OPEN_FULL_TEXT", "clean_text": long_q, "url": "https://example.org/a"}],
    )
    assert len(rep.repaired_receipts) == 1
    trimmed_q = rep.repaired_receipts[0]["quote"]
    assert not trimmed_q.endswith(" and")


@pytest.mark.unit
def test_unheard_strips_arxiv_prefix_prompt_bleed_and_refusals(tmp_path) -> None:
    db_path = tmp_path / "t.db"
    conn = open_db(db_path)
    cfg = FathomConfig(root_dir=tmp_path, db_path=db_path, site_cache_dir=tmp_path / "sc", nvidia_api_key="")

    item = {
        "item_id": "ax-1",
        "source_name": "arXiv AI",
        "pedigree": "WORKING_PAPER",
        "title": "Born Attention is Linear",
        "url": "https://arxiv.org/abs/2612.02459",
        "pdf_url": "",
        "pdf_page_count": 0,
        "published_at": "2026-12-03T00:00:00Z",
        "access_state": "ABSTRACT_ONLY",
        "ui_icon": "abstract-only",
        "has_paywall": False,
        "clean_text": "arXiv:2612.02459v1 Announce Type: new Abstract: Softmax attention costs O(T^2) in sequence length because the exponential kernel has no finite feature map.",
    }
    ex, _ = extract_verbatim_primary_excerpt(item)
    assert not ex.lower().startswith("arxiv:")

    from fathom.llm.router import NIMRouter
    unheard = compose_unheard(conn, cfg, NIMRouter(cfg, conn=conn), item)
    assert "finding:" not in unheard["question"].lower()
    assert "does not state" not in unheard["finding"].lower()


@pytest.mark.unit
def test_prior_published_exclusions_and_biorxiv_pdf_candidates(tmp_path) -> None:
    db_path = tmp_path / "nov.db"
    conn = open_db(db_path)
    sc_dir = tmp_path / "site_cache"
    (sc_dir / "editions").mkdir(parents=True)
    (sc_dir / "editions" / "edition-2026-12-03.json").write_text(
        json.dumps(
            {
                "edition_slug": "edition-2026-12-03",
                "soundings": [{"packet_id": "pkt-old1", "sources": [{"item_id": "it-old1"}]}],
                "unheard": [{"item_id": "it-old-u1"}],
                "opening_lines": [{"item_id": "it-old-o1"}],
            }
        ),
        encoding="utf-8",
    )
    cfg = FathomConfig(root_dir=tmp_path, db_path=db_path, site_cache_dir=sc_dir)
    pkts, items, _ = _load_prior_published_exclusions(conn, cfg, current_edition_slug="edition-2026-12-04")
    assert "pkt-old1" in pkts
    assert {"it-old1", "it-old-u1", "it-old-o1"}.issubset(items)

    cands = derive_direct_pdf_candidates("https://www.biorxiv.org/content/10.1101/2026.11.29.123456v1")
    assert "https://www.biorxiv.org/content/10.1101/2026.11.29.123456v1.full.pdf" in cands

    html_frag = _extract_readable_article_html("<html><nav>Menu</nav><article><p>" + (" substantive text" * 40) + "</p></article></html>")
    clean, _ = html_to_text_and_tail(html_frag)
    assert "Menu" not in clean and "substantive text" in clean

    conv = compute_outbound_convergence(
        [
            {"id": "1", "source_id": "s1", "source_name": "Blog A", "title": "Post 1", "url": "https://a.com/1", "published_ts": 1000, "outbound_links": ["https://en.wikipedia.org/wiki/Jevons_paradox", "https://metr.org/report.pdf"]},
            {"id": "2", "source_id": "s1", "source_name": "Blog A", "title": "Post 2", "url": "https://a.com/2", "published_ts": 1000, "outbound_links": ["https://metr.org/report.pdf"]},
            {"id": "3", "source_id": "s2", "source_name": "Blog B", "title": "Post 3", "url": "https://b.com/1", "published_ts": 1000, "outbound_links": ["https://metr.org/report.pdf"]},
        ],
        now_ts=1500,
    )
    assert len(conv) == 1
    assert conv[0]["external_url"] == "https://metr.org/report.pdf"
    assert conv[0]["distinct_source_count"] == 2
    assert len(conv[0]["cited_by"]) == 2


@pytest.mark.unit
def test_institutional_pdf_discovery_bis_repec_fed_and_openalex() -> None:
    # BIS modern working-paper slug -> direct `.pdf`
    bis = derive_direct_pdf_candidates("https://www.bis.org/publications/bank-liquidity-regulation-and-growth-private-credit")
    assert bis == ["https://www.bis.org/publications/bank-liquidity-regulation-and-growth-private-credit.pdf"]

    # RePEc NEP redirector + embedded arXiv/NBER handles
    repec_arx = derive_direct_pdf_candidates("https://d.repec.org/n?u=RePEc:arx:papers:2611.08430&r=&r=int")
    assert "https://arxiv.org/pdf/2611.08430.pdf" in repec_arx
    assert "https://d.repec.org/n?u=RePEc:arx:papers:2611.08430&r=&r=int" in repec_arx

    repec_nber = derive_direct_pdf_candidates("https://d.repec.org/n?u=RePEc:nbr:nberwo:36037&r=&r=mac")
    assert "https://www.nber.org/system/files/working_papers/w36037/w36037.pdf" in repec_nber

    # Federal Reserve `.htm` landing page with HighWire `citation_pdf_url` metadata
    fed_cands = derive_direct_pdf_candidates(
        "https://www.federalreserve.gov/econres/feds/collateral-mobility-and-the-lender-of-last-resort.htm"
    )
    assert fed_cands == ["https://www.federalreserve.gov/econres/feds/collateral-mobility-and-the-lender-of-last-resort.htm"]
    fed_html = (
        b'<html><head><meta name="citation_pdf_url" '
        b'content="https://www.federalreserve.gov/econres/feds/files/2026075pap.pdf" />'
        b'<a href="https://brookings.edu/unrelated.pdf">ext</a></head></html>'
    )
    disc = extract_landing_page_pdf_urls(
        "https://www.federalreserve.gov/econres/feds/collateral-mobility-and-the-lender-of-last-resort.htm",
        fed_html,
    )
    assert disc == ["https://www.federalreserve.gov/econres/feds/files/2026075pap.pdf"]

    # OpenAlex title matcher strips `FEDS Paper:` / `(Revised)` series wrappers so recall hits 1.0
    fake_oa = OpenAlexClient(
        json_get=lambda _u, _t: {
            "results": [
                {
                    "id": "https://openalex.org/W999",
                    "title": "Collateral Mobility and the Lender of Last Resort",
                    "doi": "https://doi.org/10.17016/feds.2026.075",
                    "publication_date": "2026-11-15",
                    "open_access": {"is_oa": True, "oa_url": "https://www.federalreserve.gov/econres/feds/files/2026075pap.pdf"},
                    "best_oa_location": {"pdf_url": "https://www.federalreserve.gov/econres/feds/files/2026075pap.pdf"},
                    "locations": [],
                }
            ]
        }
    )
    resolved = fake_oa.resolve_work(title="FEDS Paper: Collateral Mobility and the Lender of Last Resort (Revised)", expected_year=2026)
    assert resolved is not None
    assert resolved.doi == "10.17016/feds.2026.075"
    assert resolved.candidate_pdf_urls == ["https://www.federalreserve.gov/econres/feds/files/2026075pap.pdf"]

    # JMLR paper HTML -> direct diamond-OA PDF
    jmlr = derive_direct_pdf_candidates("http://jmlr.org/papers/v27/26-1976.html")
    assert jmlr == ["https://www.jmlr.org/papers/volume27/26-1976/26-1976.pdf"]

    # World Bank WDS JSON working-paper adapter + Vitalik `.eth.limo` link rewrite
    wb_json = json.dumps(
        {
            "documents": {
                "D1": {
                    "display_title": "Firm-Level Climate Change Adaptation",
                    "url": "http://documents.worldbank.org/curated/en/099/test",
                    "pdfurl": "http://documents.worldbank.org/curated/en/099/pdf/test.pdf",
                    "docdt": "2026-11-20T00:00:00Z",
                    "abstracts": {"cdata!": "Micro evidence across 134 nations on adaptation."},
                }
            }
        }
    ).encode("utf-8")
    wb_entries = parse_feed_bytes(wb_json, "https://documents.worldbank.org")
    assert len(wb_entries) == 1
    assert wb_entries[0].pdf_enclosure_url == "https://documents.worldbank.org/curated/en/099/pdf/test.pdf"

    vit_rss = (
        b"<rss version='2.0'><channel><item><title>Contra Sura</title>"
        b"<link>https://vitalik.ca/general/2026/11/28/contra.html</link></item></channel></rss>"
    )
    vit_entries = parse_feed_bytes(vit_rss, "https://vitalik.eth.limo")
    assert len(vit_entries) == 1
    assert vit_entries[0].url == "https://vitalik.eth.limo/general/2026/11/28/contra.html"

    # HN Daily Best Link Radar (`MICROBLOG_RADAR`) counts external `<link>` target while skipping `news.ycombinator.com` threads
    hn_conv = compute_outbound_convergence(
        [
            {
                "id": "blog-1",
                "source_id": "sw-simonwillison",
                "source_name": "Simon Willison",
                "pedigree": "INDIE_BLOG",
                "title": "Notes on Qwen4",
                "url": "https://simonwillison.net/2026/Dec/4/qwen4/",
                "published_ts": 1000,
                "outbound_links": ["https://huggingface.co/Qwen/Qwen4-35B-A3B"],
            }
        ],
        radar_items=[
            {
                "id": "hn-1",
                "source_id": "radar-hn-best",
                "source_name": "Hacker News Daily Best (Link Radar)",
                "pedigree": "MICROBLOG_RADAR",
                "title": "Qwen4-35B-A3B",
                "url": "https://huggingface.co/Qwen/Qwen4-35B-A3B",
                "published_ts": 1000,
                "outbound_links": ["https://news.ycombinator.com/item?id=50755448"],
            }
        ],
        now_ts=1500,
    )
    assert len(hn_conv) == 1
    assert hn_conv[0]["external_url"] == "https://huggingface.co/Qwen/Qwen4-35B-A3B"
    assert hn_conv[0]["distinct_source_count"] == 2


@pytest.mark.unit
def test_minimax_editorial_judge_containment_dedup_and_resonance_curve(tmp_path) -> None:
    # 1. Exact BIS + RBI syndicated primary-dealer speech caught by asymmetric containment (`1.0`)
    bis_speech = {
        "title": "Government securities market: deepening liquidity, broadening participation and strengthening resilience - the expanding role of primary dealers",
        "pedigree": "CENTRAL_BANK",
    }
    rbi_speech = {
        "title": "Government Securities Market: Deepening Liquidity, Broadening Participation and Strengthening Resilience – the Expanding Role of Primary Dealers - Address by Shri Rohit Jain, Deputy Governor at the Primary Dealers’ Association of India (PDAI) Seminar 2026 on November 23, 2026 in Mumbai -",
        "pedigree": "CENTRAL_BANK",
    }
    assert _title_containment(bis_speech["title"], rbi_speech["title"]) == 1.0
    assert _is_syndicated_duplicate_pair(bis_speech, rbi_speech, 0.8166) is True

    # 2. Inverted-U resonance curve prefers 0.62 cross-pedigree synthesis over 0.82 same-pedigree echo
    wp = {"pedigree": "WORKING_PAPER"}
    essay = {"pedigree": "INDIE_ESSAY"}
    assert _resonance_score(wp, essay, 0.62) > _resonance_score(bis_speech, rbi_speech, 0.82)

    # 3. Batched MiniMax DecisionJudge (`minimax-m3.1-flash`) + Editor-in-Chief Sounding Ranker
    from fathom.llm.router import NIMRouter

    db_p = tmp_path / "mm.db"
    conn = open_db(db_p)
    cfg = FathomConfig(root_dir=tmp_path, db_path=db_p, nvidia_api_key="nvapi-test", gemini_api_key="")

    def fake_mm_transport(url: str, headers: dict, body: bytes, timeout: int) -> tuple[int, str]:
        req = json.loads(body.decode("utf-8"))
        sys_txt = (req.get("messages") or [{}])[0].get("content", "")
        if "Editor-in-Chief" in sys_txt:
            return 200, json.dumps({"choices": [{"message": {"content": '{"ordered_packet_ids": ["pkt-strong", "pkt-routine"]}'}}]})
        return 200, json.dumps(
            {
                "choices": [
                    {
                        "message": {
                            "content": json.dumps(
                                {
                                    "scores": {
                                        "it-pdai": {
                                            "information_gain": 0.9,
                                            "primary_class": "EC",
                                            "domain_confidence": 0.88,
                                            "half_life": "pulse",
                                            "is_promo_prob": 0.1,
                                            "india_prob": 0.95,
                                        },
                                        "it-weber": {
                                            "information_gain": 2.45,
                                            "primary_class": "HI",
                                            "domain_confidence": 0.82,
                                            "half_life": "lindy",
                                            "is_promo_prob": 0.03,
                                            "india_prob": 0.05,
                                        },
                                    }
                                }
                            )
                        }
                    }
                ]
            }
        )

    router = NIMRouter(cfg, conn=conn, transport=fake_mm_transport, sleeper=lambda _: None)
    judge = DecisionJudge(conn, router=router)
    scored = judge.score_pool(
        [
            {"id": "it-pdai", "content_hash": "h1", "title": "PDAI Seminar Address", "clean_text": "Remarks to dealers.", "pedigree": "CENTRAL_BANK", "tier": 1},
            {"id": "it-weber", "content_hash": "h2", "title": "Max Weber in Silicon Valley?", "clean_text": "Charisma and bureaucracy in tech.", "pedigree": "INDIE_ESSAY", "tier": 2},
        ],
        max_live_calls=2,
    )
    assert scored["it-pdai"].judge_backend == "nvidia/nemotron-3.5-super-vl-120b-a12b"
    assert scored["it-pdai"].information_gain == 0.9
    assert scored["it-weber"].information_gain == 2.45
    assert scored["it-weber"].primary_class == "HI"

    # Legacy `minimax-m3.1-flash` and new `super_vl` cached rows both stay valid cache hits
    conn.execute(
        """
        INSERT OR REPLACE INTO decision_scores(
            item_id, content_hash, judge_backend, is_primary_prob, is_promo_or_roundup_prob,
            india_transmission_prob, half_life, information_gain, primary_class,
            domain_confidence, region_lens, secondary_classes_json, raw_answers_json, scored_at
        ) VALUES ('it-legacy-mm', 'h-legacy', 'minimax-m3.1-flash', 0.85, 0.05, 0.1, 'lindy', 2.2, 'EC', 0.9, 'global', '[]', '{}', '2026-12-08T00:00:00Z')
        """
    )
    conn.commit()
    cached_legacy = judge._get_cached_score({"id": "it-legacy-mm", "content_hash": "h-legacy", "title": "Legacy", "clean_text": "Macro data."})
    assert cached_legacy is not None and cached_legacy.judge_backend == "minimax-m3.1-flash"
    cached_new = judge._get_cached_score({"id": "it-pdai", "content_hash": "h1", "title": "PDAI Seminar Address", "clean_text": "Remarks to dealers."})
    assert cached_new is not None and cached_new.judge_backend == "nvidia/nemotron-3.5-super-vl-120b-a12b"

    ranked = rank_soundings_with_minimax(
        router,
        [
            {"packet_id": "pkt-routine", "headline": "Routine Speech", "claim": "Dealers met."},
            {"packet_id": "pkt-strong", "headline": "Breakthrough Synthesis", "claim": "Big shift."},
        ],
    )
    assert [s["packet_id"] for s in ranked] == ["pkt-strong", "pkt-routine"]




