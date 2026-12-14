from __future__ import annotations

import json
from pathlib import Path

import pytest

from fathom.config import FathomConfig
from fathom.desk.editor_persona import (
    compose_desk_note,
    compose_stream_editor_note,
    find_anchor_mismatches,
    find_editor_note_slop,
    parse_editor_note_paragraphs,
)
from fathom.llm.router import NIMRouter


@pytest.mark.unit
def test_anchor_mismatch_catches_cross_wired_figures() -> None:
    ref_context = {
        "S1": "Chinese AI champion DeepSeek said to target US$250 billion valuation in Shanghai IPO",
        "S2": "US charges three men with diverting $2.5 billion of Nvidia GPU servers to Megaspeed",
    }
    bad_paras = [
        "Jensen Huang appeared before Congress in the middle of [a $2.5 billion diversion case](S1) while regulators subpoenaed Taiwan deliveries."
    ]
    errs = find_anchor_mismatches(bad_paras, ref_context)
    assert len(errs) == 1
    assert "S1" in errs[0]

    good_paras = [
        "Jensen Huang appeared before Congress in the middle of [a $2.5 billion diversion case](S2) while DeepSeek prepared [a $250 billion Shanghai IPO](S1)."
    ]
    assert find_anchor_mismatches(good_paras, ref_context) == []


@pytest.mark.unit
def test_slop_filter_blocks_paraphrased_llm_crutches() -> None:
    samples = [
        "The filing delay and the hearing share a common root in governance failure.",
        "Brent fell below $85, yet physical shipping in Hormuz tells a different story.",
        "The IEA outlook captures this contradiction across energy markets.",
        "Belgium and Spain offer two reminders that European politics stay fractured.",
        "The containment problem is not just geographic — it is architectural.",
    ]
    for s in samples:
        assert find_editor_note_slop([s]), f"Expected slop hit for: {s}"


@pytest.mark.unit
def test_desk_note_dedupes_urls_cools_down_entities_and_requires_deep_ref(tmp_path: Path) -> None:
    captured_payloads: list[dict] = []

    def fake_transport(url, headers, body, timeout):
        req = json.loads(body.decode("utf-8"))
        user_msg = req["messages"][-1]["content"]
        if user_msg.startswith("{"):
            captured_payloads.append(json.loads(user_msg))
        reply = {
            "headline": "Grid Queues Decide Where European Factories Survive",
            "kicker": "Grid & Capital",
            "paragraphs": [
                "A new working paper [mapping 420 GW of delayed European grid interconnects](P1) shows that transmission bottlenecks, not generation costs, now set industrial power prices across northern Germany and the Netherlands.",
                "That bottleneck explains why chemical producers are [shifting capital toward Gulf refining complexes](D1) where captive gas turbines bypass municipal permitting queues altogether.",
                "Even with [sovereign green bond spreads tightening 18 bps](S1), capital cannot clear projects stuck five years behind transformer deliveries, leaving grid operators as the de facto industrial planners.",
                "Until regulators tie interconnection slots to posted collateral rather than first-come queues, [the paper's queueing model](P1) implies 60% of announced electrolyzer capacity will never reach final investment decision.",
            ],
        }
        return 200, json.dumps({"choices": [{"message": {"content": json.dumps(reply)}}]})

    cfg = FathomConfig(db_path=tmp_path / "dn.db", nvidia_api_key="test-key", gemini_api_key="")
    router = NIMRouter(cfg, transport=fake_transport, sleeper=lambda _: None)

    recent_notes = [
        {
            "edition_slug": "edition-2026-12-12-am",
            "kicker": "AI & Computing",
            "headline": "Nvidia's Landlord Model for AI Chips",
            "paragraphs": [
                [
                    {"text": "Nvidia plans to retain ownership of systems "},
                    {"text": "per France24", "url": "https://example.org/nvidia-old"},
                ]
            ],
        }
    ]
    stream_entries = [
        {
            "lead_link": {"item_id": "i1", "url": "https://example.org/nvidia-old", "title": "Nvidia retains ownership", "source_name": "France24"},
            "delta_line": "Old Nvidia story already used in recent note.",
            "domain_name": "AI & Computing",
        },
        {
            "lead_link": {"item_id": "i2", "url": "https://example.org/nvidia-new", "title": "Nvidia faces new Senate questions", "source_name": "Lawfare"},
            "delta_line": "Another Nvidia angle that should be cooled down.",
            "domain_name": "AI & Computing",
        },
        {
            "lead_link": {"item_id": "i3", "url": "https://example.org/green-bonds", "title": "European green bond spreads tighten 18 bps", "source_name": "FT"},
            "delta_line": "Sovereign green spreads compressed 18 bps despite grid delays.",
            "domain_name": "Macro",
        },
    ]
    unheard = [
        {
            "url": "https://example.org/grid-paper",
            "source_name": "CEPR",
            "title": "420 GW in the Queue: European Transmission Bottlenecks",
            "finding": "420 GW of projects are stalled behind transformer and permitting queues, leaving 60% of electrolyzer plans unbuilt.",
            "why_it_matters": "Grid operators now allocate industrial survival.",
        }
    ]
    soundings = [
        {
            "accession_id": "EN·014·01",
            "domain_name": "Energy",
            "headline": "European Chemicals Move Toward Captive Gulf Power",
            "claim": "Chemical producers are shifting capex toward Gulf refining complexes with captive turbines.",
            "mechanism": "Bypassing 5-year municipal permitting queues saves 40% in time-to-power.",
        }
    ]

    note = compose_desk_note(
        router,
        edition_slug="edition-2026-12-14-am",
        edition_no=14,
        published_at="2026-12-14T06:00:00Z",
        stream_entries=stream_entries,
        soundings=soundings,
        unheard=unheard,
        recent_notes=recent_notes,
        item_excerpts={"i3": "Green bond spreads tightened 18 bps in Q4 even as transformer lead times hit 180 weeks."},
    )
    assert note is not None
    assert len(note["paragraphs"]) == 4  # 4th paragraph preserved (not truncated to 3!)
    assert captured_payloads
    sent = captured_payloads[0]
    # Already-used URL was stripped; fresh non-Nvidia item is S1 with excerpt
    assert sent["ITEMS"][0]["title"] == "European green bond spreads tighten 18 bps"
    assert "180 weeks" in sent["ITEMS"][0]["excerpt"]
    assert all("nvidia-old" not in json.dumps(sent) for _ in [0])


@pytest.mark.unit
def test_stream_editor_note_passes_previous_note_and_excerpts(tmp_path: Path) -> None:
    captured: list[dict] = []

    def fake_transport(url, headers, body, timeout):
        req = json.loads(body.decode("utf-8"))
        user_msg = req["messages"][-1]["content"]
        if user_msg.startswith("{"):
            captured.append(json.loads(user_msg))
        reply = {
            "paragraphs": [
                "European power grids face [a 420 GW interconnection backlog](S1) even as sovereign issuers saw [green bond spreads tighten 18 bps](S2), showing that physical transformer supply rather than financing cost now rations industrial expansion.",
                "That financing-versus-hardware gap mirrors [our investigation into Gulf chemical relocations](D1), where captive gas turbines let plants bypass five-year municipal permitting queues entirely.",
            ]
        }
        return 200, json.dumps({"choices": [{"message": {"content": json.dumps(reply)}}]})

    cfg = FathomConfig(db_path=tmp_path / "st.db", nvidia_api_key="test-key", gemini_api_key="")
    router = NIMRouter(cfg, transport=fake_transport, sleeper=lambda _: None)

    entries = [
        {
            "lead_link": {"item_id": f"it-{i}", "url": f"https://example.org/{i}", "title": f"Story {i} with 420 GW and 18 bps", "source_name": "FT"},
            "delta_line": f"Concrete delta {i} covering 420 GW and 18 bps spreads.",
            "domain_name": "Energy",
        }
        for i in range(1, 7)
    ]
    soundings = [
        {
            "accession_id": "EN·014·01",
            "headline": "Gulf chemical relocations",
            "claim": "Captive gas turbines bypass five-year queues.",
            "mechanism": "Permitting arbitrage.",
            "origin_context": "Post-2022 European gas repricing.",
        }
    ]
    prev = [[{"text": "Nvidia previously dominated the morning wire."}]]

    segs = compose_stream_editor_note(
        router,
        entries,
        soundings=soundings,
        item_excerpts={"it-1": "Transformer lead times reached 180 weeks across EU utilities."},
        prev_editor_note=prev,
    )
    assert len(segs) == 2
    assert captured
    assert "PREVIOUS_NOTE" in captured[0]
    assert "Nvidia previously dominated" in captured[0]["PREVIOUS_NOTE"]
    assert "180 weeks" in captured[0]["ITEMS"][0]["excerpt"]
    assert captured[0]["STORIES"][0]["structural_context"] == "Post-2022 European gas repricing."
