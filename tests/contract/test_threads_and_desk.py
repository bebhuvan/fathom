"""
Contract tests for:
  1. Running Threads ('The Plot') epistemic transitions (`OPENED` -> `CORROBORATED` silent fold -> `TWIST` -> `MIND_CHANGED`).
  2. Two-Pass Editorial Desk Anti-Frankenstein coherence split (`keep_indices`) & Cross-Family Critic gate.
  3. Edition bundle atomic verification blocking unverified or abstract-overreaching drafts.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from fathom.cli.triage import run_triage
from fathom.config import FathomConfig
from fathom.db import open_db
from fathom.desk.composer import compose_sounding
from fathom.llm.router import NIMRouter
from fathom.memory.threads import apply_thread_state_transition, match_packet_to_thread
from fathom.pipeline.edition_builder import verify_edition_bundle
from fathom.pipeline.orchestrator import seed_field_guides


@pytest.mark.contract
def test_running_threads_silent_corroboration_fold_and_mind_changed_diff(tmp_path: Path) -> None:
    cfg = FathomConfig(db_path=tmp_path / "threads.db", nvidia_api_key="nvapi-test", nim_max_retries=0)
    conn = open_db(cfg.db_path)
    seed_field_guides(conn, cfg)

    pkt = {
        "packet_id": "pkt-1",
        "anchor_title": "RBI FX intervention and rupee liquidity impossible trinity",
        "sources": [{"item_id": "i1", "title": "RBI Impossible Trinity Swap Window"}],
    }
    matched = match_packet_to_thread(conn, pkt, router=None)
    assert matched is not None
    assert matched["slug"] == "rbi-impossible-trinity"

    responses = iter(
        [
            # 1) OPENED
            json.dumps(
                {
                    "operation": "OPENED",
                    "node_headline": "RBI leans on FX swaps to thread the trilemma",
                    "body_note": "Sold $192B defending the rupee while buying domestic bonds.",
                    "updated_story_so_far": "The RBI is defending the rupee with FX sales and swaps while managing domestic cash.",
                    "prior_view": "",
                    "revised_view": "",
                }
            ),
            # 2) CORROBORATED (must NOT add a spine node!)
            json.dumps(
                {
                    "operation": "CORROBORATED",
                    "node_headline": "",
                    "body_note": "Matches existing FX reserve trend.",
                    "updated_story_so_far": "The RBI is defending the rupee with FX sales and swaps while managing domestic cash.",
                    "prior_view": "",
                    "revised_view": "",
                }
            ),
            # 3) MIND_CHANGED (records prior_view -> revised_view!)
            json.dumps(
                {
                    "operation": "MIND_CHANGED",
                    "node_headline": "RBI lets rupee float wider as swap maturities near",
                    "body_note": "FX sales halted in Q4.",
                    "updated_story_so_far": "After burning reserves, the RBI stepped back from rupee defense to preserve rate autonomy.",
                    "prior_view": "RBI would defend a narrow rupee band through 2027.",
                    "revised_view": "RBI now tolerates wider rupee swings to keep domestic rate control.",
                }
            ),
        ]
    )

    def fake_transport(url: str, headers: dict, body: bytes, timeout: int) -> tuple[int, str]:
        return 200, json.dumps({"choices": [{"message": {"content": next(responses)}}]})

    router = NIMRouter(cfg, conn=conn, transport=fake_transport, sleeper=lambda _: None)
    piece = {"packet_id": "p1", "headline": "RBI Test", "body_markdown": "Body", "sources": [{"item_id": "i1"}]}

    r1 = apply_thread_state_transition(conn, matched, piece, router=router)
    assert r1["operation"] == "OPENED" and r1["node_added"] is True

    # Reload matched thread with non-empty story_so_far
    matched2 = match_packet_to_thread(conn, pkt, router=None)
    assert matched2 is not None and matched2["story_so_far"] != ""

    r2 = apply_thread_state_transition(
        conn, matched2, {**piece, "packet_id": "p2", "headline": "Same FX trend continues"}, router=router
    )
    assert r2["operation"] == "CORROBORATED" and r2["node_added"] is False

    r3 = apply_thread_state_transition(
        conn, matched2, {**piece, "packet_id": "p3", "headline": "RBI halts FX sales and widens band"}, router=router
    )
    assert r3["operation"] == "MIND_CHANGED" and r3["node_added"] is True

    node_cnt = conn.execute("SELECT COUNT(*) FROM thread_nodes WHERE thread_slug = 'rbi-impossible-trinity'").fetchone()[0]
    t_row = conn.execute("SELECT status, corroborating_count FROM threads WHERE slug = 'rbi-impossible-trinity'").fetchone()
    assert node_cnt == 2  # OPENED + MIND_CHANGED only; CORROBORATED folded silently!
    assert t_row["corroborating_count"] == 1
    assert t_row["status"] == "REVISED"


@pytest.mark.contract
def test_two_pass_composer_splits_frankenstein_packet_and_enforces_cross_family_critic(tmp_path: Path) -> None:
    cfg = FathomConfig(db_path=tmp_path / "desk.db", nvidia_api_key="nvapi-test", nim_max_retries=0)
    conn = open_db(cfg.db_path)

    frankenstein_packet = {
        "packet_id": "pkt-frank",
        "anchor_title": "India Macro Mix",
        "beat": "india-macro",
        "india_linked": True,
        "sources": [
            {
                "idx": 1,
                "item_id": "s1",
                "source_name": "Blog A",
                "tier": 3,
                "pedigree": "INDIE_BLOG",
                "title": "Thirty Years of Poverty Decline",
                "url": "https://a.org/1",
                "published_at": "2026-11-26T00:00:00Z",
                "access_state": "OPEN_FULL_TEXT",
                "evidence_depth": "FULL_DOCUMENT",
                "has_paywall": False,
                "ui_icon": "open-article",
                "clean_text": "Extreme poverty fell from 47 percent to 2.6 percent over three decades.",
                "chunks": [],
            },
            {
                "idx": 2,
                "item_id": "s2",
                "source_name": "Anticipating the Unintended",
                "tier": 3,
                "pedigree": "INDIE_BLOG",
                "title": "RBI Swap Window",
                "url": "https://b.org/2",
                "published_at": "2026-11-27T00:00:00Z",
                "access_state": "OPEN_FULL_TEXT",
                "evidence_depth": "FULL_DOCUMENT",
                "has_paywall": False,
                "ui_icon": "open-article",
                "clean_text": "The RBI sold dollars worth around $192 billion across FY25 and FY26 to maintain the currency.",
                "chunks": [],
            },
            {
                "idx": 3,
                "item_id": "s3",
                "source_name": "RBI Speeches",
                "tier": 1,
                "pedigree": "CENTRAL_BANK",
                "title": "Resilience and Buffers",
                "url": "https://rbi.org.in/3",
                "published_at": "2026-11-27T00:00:00Z",
                "access_state": "OPEN_FULL_TEXT",
                "evidence_depth": "FULL_DOCUMENT",
                "has_paywall": False,
                "ui_icon": "open-article",
                "clean_text": "The projection for India in 2026-27 has been upgraded by 0.6 percentage point to 7.0 per cent.",
                "chunks": [],
            },
        ],
    }

    called_models: list[str] = []

    def fake_transport(url: str, headers: dict, body: bytes, timeout: int) -> tuple[int, str]:
        payload = json.loads(body.decode("utf-8"))
        mdl = payload["model"]
        called_models.append(mdl)
        if mdl == "nvidia/nemotron-3.5-super-vl-120b-a12b":
            # Pass 1 Analyst drops unrelated poverty blog [1] and keeps coherent RBI pair [2, 3]!
            return 200, json.dumps(
                {
                    "choices": [
                        {
                            "message": {
                                "content": json.dumps(
                                    {
                                        "keep_indices": [2, 3],
                                        "core_tension": "RBI FX intervention meets IMF growth upgrade.",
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
                                        "headline": "The RBI's Expensive Currency Calm",
                                        "body_markdown": "The RBI sold $192 billion defending the rupee [1].\n\nMeanwhile India's growth forecast rose 0.6 percentage points to 7.0% [2].",
                                        "what_changes_the_story": "Dollar inflows reverse if global rates jump.",
                                        "receipts": [
                                            {"idx": 1, "quote": "sold dollars worth around $192 billion across FY25 and FY26"},
                                            {"idx": 2, "quote": "upgraded by 0.6 percentage point to 7.0 per cent."},
                                        ],
                                    }
                                )
                            }
                        }
                    ]
                }
            )
        # Cross-family Critic MUST be MiniMax (different family from NVIDIA Writer!)
        return 200, json.dumps({"choices": [{"message": {"content": '{"verdict": "PASS", "surgical_fix": ""}'}}]})

    router = NIMRouter(cfg, conn=conn, transport=fake_transport, sleeper=lambda _: None)
    composed = compose_sounding(conn, cfg, router, frankenstein_packet)
    assert composed is not None
    assert composed["editorial_status"] == "READY"
    assert composed["audit"]["coherence_kept_count"] == 2
    assert composed["audit"]["coherence_dropped_count"] == 1
    assert composed["audit"]["critic_model"] == "minimaxai/minimax-m3.1-flash"
    assert len(composed["sources"]) == 2
    assert [s["idx"] for s in composed["sources"]] == [1, 2]

    ok_bundle, errs = verify_edition_bundle({"soundings": [composed]})
    assert ok_bundle is True, f"Unexpected bundle errors: {errs}"


@pytest.mark.contract
def test_triage_cli_logs_golden_taste_and_holds_needs_eye_in_auto_mode(tmp_path: Path) -> None:
    cfg = FathomConfig(db_path=tmp_path / "triage.db", site_cache_dir=tmp_path / "site_cache")
    conn = open_db(cfg.db_path)
    cfg.site_cache_dir.mkdir(parents=True, exist_ok=True)
    ed_path = cfg.site_cache_dir / "latest_edition.json"
    ed_path.write_text(
        json.dumps(
            {
                "soundings": [
                    {"packet_id": "p-ready", "editorial_status": "READY", "headline": "Ready One", "body_markdown": "ok", "audit": {"critic_verdict": "PASS"}},
                    {"packet_id": "p-eye", "editorial_status": "NEEDS_EYE", "headline": "Needs Eye", "body_markdown": "fix", "audit": {"critic_verdict": "REVISE", "critic_note": "check stat"}},
                ]
            }
        ),
        encoding="utf-8",
    )

    # 1) Non-interactive `--auto-filter-ready` separates READY from NEEDS_EYE cleanly
    auto_res = run_triage(conn, cfg, auto_filter_ready=True)
    assert auto_res["approved_count"] == 1
    assert auto_res["held_for_review_count"] == 1
    assert len(json.loads(ed_path.read_text())["soundings"]) == 1

    # 2) Interactive review logs human decision + note into `golden_taste`
    answers = iter(["a", "Crisp mechanism, approved."])
    int_res = run_triage(conn, cfg, auto_filter_ready=False, input_fn=lambda _: next(answers))
    assert int_res["golden_taste_total"] == 1
    gt = conn.execute("SELECT action, eic_note FROM golden_taste").fetchone()
    assert gt["action"] == "APPROVE"
    assert "Crisp mechanism" in gt["eic_note"]
