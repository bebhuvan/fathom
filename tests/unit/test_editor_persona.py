"""Unit tests for Fathom's Canonical Editor-in-Chief Persona & Pre-Composition Slate Selection."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from fathom.config import FathomConfig
from fathom.db import open_db
from fathom.desk.editor_persona import (
    FATHOM_EDITORIAL_CHARTER,
    SPEED_SELECTION_BRIEFS,
    build_batch_judge_system_prompt,
    select_opening_lines_with_editor,
    select_slate_with_editor,
    select_sounding_packets_with_editor,
    select_stream_clusters_with_editor,
    select_unheard_with_editor,
)
from fathom.llm.router import NIMRouter
from fathom.pipeline.edition_builder import rank_soundings_with_minimax


@pytest.mark.unit
def test_editor_charter_and_speed_prompts_cover_taste_and_anti_patterns() -> None:
    batch_prompt = build_batch_judge_system_prompt()
    assert "ANTI-TASTE REJECTION LIST" in FATHOM_EDITORIAL_CHARTER
    assert "MERIT-FIRST PRINCIPLE" in FATHOM_EDITORIAL_CHARTER
    assert "representativeness" in FATHOM_EDITORIAL_CHARTER
    assert "base-rate" in batch_prompt
    assert "information_gain" in batch_prompt
    # Preserve compatibility with existing MiniMax batch-judge tests matching `"Editor-in-Chief"`
    assert "Editor-in-Chief" not in batch_prompt

    for speed_key in ("stream", "opening_lines", "unheard", "soundings_packets", "final_soundings_rank"):
        assert speed_key in SPEED_SELECTION_BRIEFS
        assert len(SPEED_SELECTION_BRIEFS[speed_key]) >= 100


@pytest.mark.unit
def test_select_slate_with_editor_orders_cuts_dedups_and_blocks_hallucinated_ids(tmp_path: Path) -> None:
    db_p = tmp_path / "ed.db"
    conn = open_db(db_p)
    cfg = FathomConfig(root_dir=tmp_path, db_path=db_p, nvidia_api_key="nvapi-test", gemini_api_key="")

    candidates = [
        {"item_id": "a1", "source_name": "Routine Desk", "title": "Weekly PR Note", "clean_text": "Promo release."},
        {"item_id": "a2", "source_name": "Andy Masley", "title": "The AI Water Issue Reality", "clean_text": "Base rates."},
        {"item_id": "a3", "source_name": "Blundercheck", "title": "The Problem with Perfect Rules", "clean_text": "Protocol design."},
        {"item_id": "a4", "source_name": "Dynomight", "title": "Measuring Thermal Leaks", "clean_text": "Empirical audit."},
    ]

    def mock_transport(url: str, headers: dict, body: bytes, timeout: int) -> tuple[int, str]:
        req = json.loads(body.decode("utf-8"))
        sys_msg = (req.get("messages") or [{}])[0].get("content", "")
        assert "Editor-in-Chief" in sys_msg
        return 200, json.dumps(
            {
                "choices": [
                    {
                        "message": {
                            "content": json.dumps(
                                {
                                    "selected_ids": ["hallucinated-id", "a3", "a2", "a3"],
                                    "dropped": [{"id": "a1", "reason": "Routine PR churn"}, {"id": "ghost", "reason": "fake"}],
                                    "desk_note": "Picked concrete base-rate & systems essays.",
                                }
                            )
                        }
                    }
                ]
            }
        )

    router = NIMRouter(cfg, conn=conn, transport=mock_transport, sleeper=lambda _: None)
    chosen, meta = select_opening_lines_with_editor(router, candidates, target_count=3)

    assert [c["item_id"] for c in chosen] == ["a3", "a2"]
    assert meta["mode"] == "editor_selected"
    assert meta["dropped"] == [{"id": "a1", "reason": "Routine PR churn"}]
    assert "base-rate" in meta["desk_note"]


@pytest.mark.unit
def test_select_slate_with_editor_safety_floor_and_offline_fallback(tmp_path: Path) -> None:
    db_p = tmp_path / "floor.db"
    conn = open_db(db_p)

    # 1. Malformed / empty model JSON triggers safe top-up up to target_count
    cfg_live = FathomConfig(root_dir=tmp_path, db_path=db_p, nvidia_api_key="nvapi-test", gemini_api_key="")
    cands = [{"id": f"c{i}", "title": f"Item {i}"} for i in range(1, 6)]

    def bad_json_transport(url: str, headers: dict, body: bytes, timeout: int) -> tuple[int, str]:
        return 200, json.dumps({"choices": [{"message": {"content": '{"selected_ids": []}'}}]})

    router_live = NIMRouter(cfg_live, conn=conn, transport=bad_json_transport, sleeper=lambda _: None)
    chosen, meta = select_slate_with_editor(
        router_live,
        speed_key="unheard",
        candidates=cands,
        target_count=4,
        id_key="id",
        item_brief_fn=lambda x: x,
    )
    assert [c["id"] for c in chosen] == ["c1", "c2", "c3", "c4"]
    assert meta["mode"] == "editor_topup"

    # 2. Offline (`nvidia_api_key == ""`) uses deterministic slice with zero API calls
    cfg_off = FathomConfig(root_dir=tmp_path, db_path=db_p, nvidia_api_key="", gemini_api_key="")
    router_off = NIMRouter(cfg_off, conn=conn, sleeper=lambda _: None)
    off_chosen, off_meta = select_slate_with_editor(
        router_off,
        speed_key="stream",
        candidates=cands,
        target_count=3,
        id_key="id",
        item_brief_fn=lambda x: x,
    )
    assert [c["id"] for c in off_chosen] == ["c1", "c2", "c3"]
    assert off_meta["mode"] == "deterministic_fallback"
    assert router_off.call_stats["api_calls"] == 0


@pytest.mark.unit
def test_editor_speed_wrappers_and_sounding_ranker(tmp_path: Path) -> None:
    db_p = tmp_path / "wraps.db"
    conn = open_db(db_p)
    cfg = FathomConfig(root_dir=tmp_path, db_path=db_p, nvidia_api_key="nvapi-test", gemini_api_key="")

    def wrap_transport(url: str, headers: dict, body: bytes, timeout: int) -> tuple[int, str]:
        req = json.loads(body.decode("utf-8"))
        sys_txt = (req.get("messages") or [{}])[0].get("content", "")
        if "ordered_packet_ids" in sys_txt:
            return 200, json.dumps({"choices": [{"message": {"content": '{"ordered_packet_ids": ["p2", "p1"]}'}}]})
        user_obj = json.loads((req.get("messages") or [{}, {}])[1].get("content", "{}"))
        cands = user_obj.get("CANDIDATES") or []
        ids = [c["id"] for c in reversed(cands)]
        return 200, json.dumps({"choices": [{"message": {"content": json.dumps({"selected_ids": ids, "dropped": [], "desk_note": "Reversed"})}}]})

    router = NIMRouter(cfg, conn=conn, transport=wrap_transport, sleeper=lambda _: None)

    stm_out, _ = select_stream_clusters_with_editor(
        router,
        [
            {"cluster_id": "s1", "lead": {"title": "First"}, "members": [{}]},
            {"cluster_id": "s2", "lead": {"title": "Second"}, "members": [{}]},
        ],
        target_count=2,
    )
    assert [s["cluster_id"] for s in stm_out] == ["s2", "s1"]

    unh_out, _ = select_unheard_with_editor(
        router,
        [{"item_id": "u1", "title": "Paper 1"}, {"item_id": "u2", "title": "Paper 2"}],
        target_count=2,
    )
    assert [u["item_id"] for u in unh_out] == ["u2", "u1"]

    pkt_out, _ = select_sounding_packets_with_editor(
        router,
        [{"packet_id": "p1", "anchor_title": "Pkt 1", "sources": []}, {"packet_id": "p2", "anchor_title": "Pkt 2", "sources": []}],
        target_count=2,
    )
    assert [p["packet_id"] for p in pkt_out] == ["p2", "p1"]

    ranked = rank_soundings_with_minimax(
        router,
        [{"packet_id": "p1", "headline": "One", "claim": "A"}, {"packet_id": "p2", "headline": "Two", "claim": "B"}],
    )
    assert [r["packet_id"] for r in ranked] == ["p2", "p1"]
