"""Unit tests for epistemic anti-hallucination guards, quote limits, PaddleOCR geometry, and model registry."""

from __future__ import annotations

import pytest

from fathom.guards.epistemic_guard import audit_draft_epistemics, validate_packet_eligibility
from fathom.llm.registry import ROLE_FALLBACK_CHAINS, VERIFIED_MODELS, resolve_spec
from fathom.llm.router import parse_json_object, reconstruct_paddleocr_text
from fathom.models import AccessState, EpistemicContract, UIBadgeIcon


@pytest.mark.unit
def test_parse_json_object_handles_nested_objects_in_markdown_fences() -> None:
    fenced = '```json\n{"verdicts": [{"id": "a", "nested": {"k": 1}}, {"id": "b"}]}\n```'
    parsed = parse_json_object(fenced)
    assert parsed is not None
    assert len(parsed["verdicts"]) == 2


@pytest.mark.unit
def test_blocked_eol_models_fail_fast_with_reason() -> None:
    with pytest.raises(ValueError, match="HTTP 410"):
        resolve_spec("nvidia/nemotron-parse")
    with pytest.raises(ValueError, match="HTTP 404"):
        resolve_spec("google/gemma-3-12b-it")
    for model_id in (
        "thinkingmachines/inkling-2-small",
        "perplexity-ai/pplx-decider-v1.3",
        "nvidia/cosmos-reason2-8b",
        "mistralai/mistral-large-4-1t-a52b",
        "stepfun-ai/step-5-preview",
        "moonshotai/kimi-k3.1-pro",
    ):
        with pytest.raises(ValueError, match="blocked"):
            resolve_spec(model_id)


@pytest.mark.unit
def test_registry_batch_triage_and_poolside_knobs() -> None:
    assert ROLE_FALLBACK_CHAINS["batch_triage"] == ["super_vl", "minimax_critic", "lightning"]
    assert VERIFIED_MODELS["poolside_backup"].extra_body == {"chat_template_kwargs": {"enable_thinking": False}}


@pytest.mark.unit
def test_paddleocr_reconstructs_reading_order_lines() -> None:
    scrambled_boxes = [
        {"text_prediction": {"text": "2.6%"}, "bounding_box": {"points": [{"x": 0.65, "y": 0.20}, {"x": 0.72, "y": 0.20}]}},
        {"text_prediction": {"text": "Table 1: Poverty"}, "bounding_box": {"points": [{"x": 0.10, "y": 0.05}, {"x": 0.45, "y": 0.05}]}},
        {"text_prediction": {"text": "India (2023)"}, "bounding_box": {"points": [{"x": 0.10, "y": 0.205}, {"x": 0.30, "y": 0.205}]}},
    ]
    out = reconstruct_paddleocr_text(scrambled_boxes)
    assert out.splitlines() == [
        "Table 1: Poverty",
        "India (2023)  2.6%",
    ]


@pytest.mark.unit
def test_packet_eligibility_blocks_solo_paywall_or_solo_abstract() -> None:
    ok_pw, reason_pw = validate_packet_eligibility(
        [{"idx": 1, "tier": 2, "access_state": AccessState.PAYWALLED_PREVIEW.value}]
    )
    assert not ok_pw
    assert "PAYWALLED_PREVIEW" in reason_pw

    ok_abs, reason_abs = validate_packet_eligibility(
        [{"idx": 1, "tier": 1, "access_state": AccessState.ABSTRACT_ONLY.value}]
    )
    assert not ok_abs
    assert "ABSTRACT_ONLY" in reason_abs

    # Paired with an open full-PDF paper -> eligible!
    ok_pair, _ = validate_packet_eligibility(
        [
            {"idx": 1, "tier": 1, "access_state": AccessState.OPEN_FULL_PDF.value},
            {"idx": 2, "tier": 2, "access_state": AccessState.PAYWALLED_PREVIEW.value},
        ]
    )
    assert ok_pair


@pytest.mark.unit
def test_epistemic_auditor_catches_unread_pdf_table_hallucination_and_verifies_curly_quotes() -> None:
    sources = [
        {
            "idx": 1,
            "source_name": "MIT International Security",
            "tier": 1,
            "access_state": AccessState.ABSTRACT_ONLY.value,
            "clean_text": "This article analyzes subsea cable repair latency across three Indo-Pacific contingencies.",
        },
        {
            "idx": 2,
            "source_name": "NBER Working Papers",
            "tier": 1,
            "access_state": AccessState.OPEN_FULL_PDF.value,
            "clean_text": "In Table 2, we show that export licensing reduced gallium shipments by 41.5 percent in 2024.",
        },
    ]

    # Draft falsely claims "Table 4" for [1] (which is ABSTRACT_ONLY!), while rightly citing Table 2 for [2]
    bad_prose = (
        "Subsea cable repair ships face severe bottlenecks in Table 4 of the study [1]. "
        "Meanwhile, Table 2 confirms gallium shipments fell 41.5 percent [2]."
    )
    receipts = [
        {"idx": 1, "quote": "subsea cable repair latency across three Indo-Pacific contingencies."},
        {"idx": 2, "quote": "export licensing reduced gallium shipments by 41.5 percent in 2024."},
    ]
    report = audit_draft_epistemics(bad_prose, receipts, sources)
    assert not report.passed
    assert any("abstract_overreach_on_[1]" in v for v in report.violations)
    assert report.verified_receipt_count == 2

    # Fix prose so [1] stays within abstract bounds + test curly quote normalization
    sources[1]["clean_text"] = "India’s gallium imports fell “41.5 percent” – a sharp contraction."
    clean_prose = (
        "Subsea cable repair latency creates coercive bottlenecks across Indo-Pacific straits [1]. "
        "Comparable licensing rules cut gallium flows by 41.5 percent [2]."
    )
    curly_receipts = [
        {"idx": 1, "quote": "subsea cable repair latency across three Indo-Pacific contingencies."},
        {"idx": 2, "quote": 'India\'s gallium imports fell "41.5 percent" - a sharp contraction.'},
    ]
    report_ok = audit_draft_epistemics(clean_prose, curly_receipts, sources)
    assert report_ok.passed
    assert report_ok.repaired_receipts[0]["ui_icon"] == UIBadgeIcon.ABSTRACT_ONLY.value
    assert report_ok.repaired_receipts[1]["ui_icon"] == UIBadgeIcon.PDF_VERIFIED.value


@pytest.mark.unit
def test_paywall_contract_exposes_lock_icon_and_strict_quote_cap() -> None:
    c = EpistemicContract.for_state(AccessState.PAYWALLED_PREVIEW)
    assert c.has_paywall is True
    assert c.ui_icon == UIBadgeIcon.PAYWALL_LOCK
    assert c.max_verbatim_chars == 160
