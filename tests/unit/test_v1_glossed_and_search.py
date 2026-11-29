"""Unit tests for Fathom V1 Glossed-Leaf normalizers, quote-verified SVG figures, FTS5 safety, SSRF guard, and binary vectors."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import pytest

from fathom.db import open_db, pack_vector_f32, unpack_vector_f32
from fathom.desk.composer import (
    extract_clean_opening_line,
    extract_verbatim_primary_excerpt,
    normalize_contrast_pair,
)
from fathom.enrich.figures import verify_and_render_figure
from fathom.guards.access_classifier import has_deterministic_paywall_cliff
from fathom.guards.epistemic_guard import audit_draft_epistemics, validate_packet_eligibility
from fathom.ingest.email_drop import load_email_drop_entries
from fathom.ingest.net_guard import UnsafeTargetError, assert_safe_public_url, is_safe_public_http_url
from fathom.ingest.openalex import OpenAlexClient
from fathom.config import FathomConfig
from fathom.models import AccessState
from fathom.search.engine import build_fts5_match_query
from fathom.site.renderer import safe_json_for_script
from fathom.site.server import serve_fathom_site


@pytest.mark.unit
def test_fts5_query_builder_resists_syntax_injection_and_punctuation(tmp_path: Path) -> None:
    conn = open_db(tmp_path / "fts.db")
    conn.execute(
        "INSERT INTO items_fts(id, source_id, title, clean_text) VALUES ('i1', 's1', 'U.S.-China Tariff & RBI 7.0% Shift', 'Mundell-Fleming trilemma analysis')"
    )
    hostile_queries = [
        'U.S.-China: (7.0%) OR AND NEAR "Mundell-Fleming" * ^',
        "RBI's -- [trilemma] / 2026:2027!",
        'unclosed "quote with (parens) AND trailing OR',
        "--- ::: () [] ***",
    ]
    for hq in hostile_queries:
        strict_q, broad_q = build_fts5_match_query(hq)
        if strict_q:
            conn.execute("SELECT id FROM items_fts WHERE items_fts MATCH ?", (strict_q,)).fetchall()
            conn.execute("SELECT id FROM items_fts WHERE items_fts MATCH ?", (broad_q,)).fetchall()


@pytest.mark.unit
def test_packed_float32_vector_roundtrip_and_migration_backfill(tmp_path: Path) -> None:
    db_file = tmp_path / "vec.db"
    raw_conn = sqlite3.connect(db_file)
    raw_conn.execute(
        "CREATE TABLE embeddings_cache (content_hash TEXT, model TEXT, dim INTEGER, vector_json TEXT, PRIMARY KEY (content_hash, model))"
    )
    raw_conn.execute(
        "INSERT INTO embeddings_cache VALUES ('h1', 'm1', 4, '[0.25, -0.5, 1.0, 0.125]')"
    )
    raw_conn.commit()
    raw_conn.close()

    conn = open_db(db_file)
    row = conn.execute("SELECT vector_json, vector_blob FROM embeddings_cache WHERE content_hash = 'h1'").fetchone()
    assert row["vector_json"] == ""
    assert row["vector_blob"] is not None
    unpacked = list(unpack_vector_f32(bytes(row["vector_blob"])))
    assert unpacked == pytest.approx([0.25, -0.5, 1.0, 0.125], rel=1e-6)

    blob2 = pack_vector_f32([0.1, 0.2, 0.3])
    assert list(unpack_vector_f32(blob2)) == pytest.approx([0.1, 0.2, 0.3], rel=1e-6)


@pytest.mark.unit
def test_figure_verifier_blocks_sign_inversion_euro_decimals_nan_and_year_collision() -> None:
    quotes = {
        1: "Extreme poverty in India fell from 47.5 percent in 1993 and 27.1 percent in 2011 down to 2.6 percent in 2023.",
        2: "Inference runs at 40-50% gross margins, though asset life is unknown.",
        3: "Eurozone output fell -2.5% while inflation stood at 2,5% in 2026 [2].",
    }
    sources = {k: {"source_name": f"Src {k}", "clean_text": v} for k, v in quotes.items()}

    # 1. Honest numbers literally in quote [1] -> renders clean SVG with XSS escaped
    good_fig = verify_and_render_figure(
        {
            "side": "left",
            "kind": "trend",
            "title": "Extreme poverty <script>alert(1)</script>",
            "unit": "%",
            "source_idx": 1,
            "points": [
                {"label": "1993", "value": 47.5},
                {"label": "2011", "value": 27.1},
                {"label": "2023", "value": 2.6},
            ],
        },
        quotes,
        sources,
    )
    assert good_fig is not None
    assert "<script>" not in good_fig["svg"] and "&lt;script&gt;" in good_fig["svg"]

    # 2. Sign inversion (`+2.5` against `"-2.5%"`) MUST be rejected (`H4`)!
    assert (
        verify_and_render_figure(
            {"side": "left", "kind": "bar_compare", "title": "Flip", "unit": "%", "source_idx": 3, "points": [{"label": "GDP", "value": 2.5}]},
            quotes,
            sources,
        )
        is None
    )
    # Whereas true `-2.5` IS accepted!
    assert (
        verify_and_render_figure(
            {"side": "left", "kind": "bar_compare", "title": "True Neg", "unit": "%", "source_idx": 3, "points": [{"label": "GDP", "value": -2.5}]},
            quotes,
            sources,
        )
        is not None
    )

    # 3. European decimal `"2,5%"` MUST NOT match `25` (`H4`)!
    assert (
        verify_and_render_figure(
            {"side": "left", "kind": "bar_compare", "title": "Euro 10x", "unit": "%", "source_idx": 3, "points": [{"label": "CPI", "value": 25}]},
            quotes,
            sources,
        )
        is None
    )

    # 4. Citation `[2]` or year `2026` MUST NOT satisfy value `2` or `2026` (`H4`)!
    assert (
        verify_and_render_figure(
            {"side": "left", "kind": "bar_compare", "title": "Cite Match", "unit": "%", "source_idx": 3, "points": [{"label": "2026", "value": 2}]},
            quotes,
            sources,
        )
        is None
    )

    # 5. `NaN` and `Inf` MUST NOT crash (`H4`)!
    assert (
        verify_and_render_figure(
            {"side": "left", "kind": "bar_compare", "title": "NaN", "unit": "%", "source_idx": 1, "points": [{"label": "X", "value": float("nan")}]},
            quotes,
            sources,
        )
        is None
    )
    assert (
        verify_and_render_figure(
            {"side": "left", "kind": "bar_compare", "title": "Inf", "unit": "%", "source_idx": 1, "points": [{"label": "X", "value": float("inf")}]},
            quotes,
            sources,
        )
        is None
    )


@pytest.mark.unit
def test_ssrf_guard_openalex_year_gate_paywall_cliffs_and_epistemic_brackets(tmp_path: Path) -> None:
    # C4: SSRF guard blocks loopback, metadata IP, private RFC1918, and non-HTTP schemes
    for bad_url in ("http://127.0.0.1:8080/secret", "http://169.254.169.254/latest/meta-data/", "file:///etc/passwd", "http://[::1]/x"):
        assert is_safe_public_http_url(bad_url) is False
        with pytest.raises(UnsafeTargetError):
            assert_safe_public_url(bad_url)

    # C4: Email drop enforces `email-` prefix & drops SSRF URLs
    drop_dir = tmp_path / "data" / "email_drop"
    drop_dir.mkdir(parents=True)
    (drop_dir / "spoof.json").write_text(
        json.dumps(
            {
                "items": [
                    {"source_id": "rbi-press", "title": "Hijack Attempt", "url": "https://www.piie.com/brief/2026-tariff", "pdf_url": "http://127.0.0.1/evil.pdf"},
                    {"source_id": "piie", "title": "Loopback URL", "url": "http://169.254.169.254/meta"},
                ]
            }
        ),
        encoding="utf-8",
    )
    cfg = FathomConfig(root_dir=tmp_path)
    recs = load_email_drop_entries(cfg)
    assert len(recs) == 1
    assert recs[0]["source"]["id"] == "email-rbi-press"  # Cannot overwrite `rbi-press`!
    assert recs[0]["pdf_enclosure_url"] == ""  # Loopback pdf_url stripped!

    # C1: OpenAlex title search rejects 1996 paper when expected_year is 2026
    oa = OpenAlexClient(
        json_get=lambda url, t: {
            "results": [
                {
                    "id": "https://openalex.org/W1996",
                    "title": "What Does Monetary Policy Do?",
                    "publication_date": "1996-06-01",
                    "primary_location": {"landing_page_url": "https://brookings.edu/1996"},
                }
            ]
        }
    )
    assert oa.resolve_work(title="What does monetary policy need to know now?", expected_year=2026) is None

    # H1: Custom-domain Substack `/p/` URL ending in `\n\nRead more` detected deterministically
    is_cliff, reason = has_deterministic_paywall_cliff(
        {
            "source_id": "sw-understandingai",
            "url": "https://www.understandingai.org/p/some-article",
            "clean_text": "Introductory setup paragraphs on AI economics.\n\nRead more",
            "raw_tail_text": "Introductory setup paragraphs on AI economics.\n\nRead more",
        }
    )
    assert is_cliff is True and "cliff" in reason

    # H2: Solo Tier-2 / Tier-3 independent writer Soundings are blocked (`allow_solo_sounding=False`)
    ok_indie_solo, _ = validate_packet_eligibility(
        [{"idx": 1, "tier": 3, "access_state": AccessState.OPEN_FULL_TEXT.value}]
    )
    assert ok_indie_solo is False
    ok_tier1_solo, _ = validate_packet_eligibility(
        [{"idx": 1, "tier": 1, "access_state": AccessState.OPEN_FULL_TEXT.value}]
    )
    assert ok_tier1_solo is True

    # H3: Multi-citation bracket `[1, 3]` catches BOTH `abstract_overreach_on_[1]` and `dangling_citation:[3]`
    rep = audit_draft_epistemics(
        "Regression table specifications in Table II show a 4% drop [1, 3].",
        [],
        [{"idx": 1, "tier": 1, "access_state": AccessState.ABSTRACT_ONLY.value, "clean_text": "Short abstract."}],
        auxiliary_cited_text="Tripwire cites dropped source [4].",
    )
    assert any("abstract_overreach_on_[1]" in v for v in rep.violations)
    assert "dangling_citation:[3]" in rep.violations
    assert "dangling_citation:[4]" in rep.violations

    # M4: Server refuses to expose workspace root directory
    with pytest.raises(ValueError, match="Refusing to serve workspace root"):
        serve_fathom_site(cfg, site_dir=tmp_path)


@pytest.mark.unit
def test_opening_line_and_unheard_extractors_strip_bylines_and_speech_salutations() -> None:
    baldwin_post = (
        "By Richard Baldwin, Professor of International Economics, IMD Business School, Lausanne. 28 August 2026.\n\n"
        "Since 2008, China out-built America five to one in factories. America out-built China two to one in offices."
    )
    opening = extract_clean_opening_line(baldwin_post, title="Slowbalisation")
    assert opening.startswith("Since 2008, China out-built America")

    rbi_speech = {
        "pedigree": "CENTRAL_BANK",
        "source_name": "RBI Speeches",
        "title": "Address by Governor",
        "clean_text": (
            "Distinguished dignitaries, industry leaders, ladies and gentlemen, a very good morning to you all.\n\n"
            "2. It gives me great pleasure to be here at the SME Summit.\n\n"
            "MSMEs account for about 31 per cent of India's GDP, 35 per cent of manufacturing output, and nearly half of exports."
        ),
    }
    excerpt, kind = extract_verbatim_primary_excerpt(rbi_speech)
    assert kind == "Speech"
    assert excerpt.startswith("MSMEs account for about 31 per cent")


@pytest.mark.unit
def test_safe_json_for_script_blocks_script_tag_breakout() -> None:
    attack = {"headline": '</script><script>alert("xss")</script>'}
    encoded = safe_json_for_script(attack)
    assert "</script>" not in encoded
    assert json.loads(encoded)["headline"] == '</script><script>alert("xss")</script>'
