"""Unit tests for OWID/World Bank parsers, Tufte inline SVG rendering, and Wikipedia stub filtering."""

from __future__ import annotations

import json

import pytest

from fathom.enrich.indicators import (
    parse_owid_csv,
    parse_worldbank_json,
    render_tufte_svg,
    summarize_scoreboard_metric,
)
from fathom.enrich.origins import lookup_wikipedia_summary, pull_verified_origin_context


@pytest.mark.unit
def test_owid_csv_and_worldbank_parsers_and_tufte_svg() -> None:
    csv_sample = (
        "Entity,Code,Year,Solar PV module cost\n"
        "World,OWID_WRL,1990,8.50\n"
        "World,OWID_WRL,2010,2.10\n"
        "World,OWID_WRL,2025,0.14\n"
        "Mars,MRS,2025,99.0\n"
    )
    owid_series = parse_owid_csv(csv_sample, ["World"], value_col_index=3, min_year=2000)
    assert owid_series == {"World": [(2010, 2.1), (2025, 0.14)]}

    cards = summarize_scoreboard_metric("Solar PV Cost", "$/W", owid_series)
    assert len(cards) == 1
    assert "0.14 $/W (2025)" in cards[0]["latest"]

    svg = render_tufte_svg("Solar PV Cost", "$/W", owid_series, "https://ourworldindata.org")
    assert svg.startswith("<svg ") and svg.endswith("</svg>")
    assert "var(--accent" in svg
    assert "World 0.14" in svg

    wb_sample = json.dumps(
        [
            {"page": 1},
            [
                {"country": {"value": "India"}, "date": "2024", "value": 640_000_000_000},
                {"country": {"value": "India"}, "date": "2015", "value": 350_000_000_000},
            ],
        ]
    )
    wb_series = parse_worldbank_json(wb_sample, scale=1e-9, min_year=2012)
    assert wb_series == {"India": [(2015, 350.0), (2024, 640.0)]}


@pytest.mark.unit
def test_wikipedia_origin_lookup_rejects_thin_stubs_and_disambiguation() -> None:
    def fake_wiki(url: str, timeout: int) -> dict:
        if "api.php" in url:
            return {"query": {"search": [{"title": "Thin Stub"}]}}
        if "Thin_Stub" in url:
            return {"title": "Thin Stub", "type": "standard", "extract": "Too short bio stub."}
        return {
            "title": "Impossible trinity",
            "type": "standard",
            "extract": (
                "In international economics, the impossible trinity (also known as the Mundell-Fleming trilemma) "
                "states that an economy cannot simultaneously maintain a fixed exchange rate, free capital movement, "
                "and an independent monetary policy."
            ),
            "content_urls": {"desktop": {"page": "https://en.wikipedia.org/wiki/Impossible_trinity"}},
        }

    assert lookup_wikipedia_summary("Thin Stub", json_fetch=fake_wiki) is None

    def fake_wiki_good(url: str, timeout: int) -> dict:
        if "api.php" in url:
            return {"query": {"search": [{"title": "Impossible trinity"}]}}
        return fake_wiki(url, timeout)

    notes = pull_verified_origin_context(
        ["Mundell-Fleming trilemma"],
        "RBI FX intervention vs domestic monetary policy",
        router=None,
        json_fetch=fake_wiki_good,
    )
    assert len(notes) == 1
    assert notes[0].canonical_title == "Impossible trinity"
