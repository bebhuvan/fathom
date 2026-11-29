"""Unit tests for undoing double-encoded publisher text (seen on RePEc NEP feeds, 29 Nov 2026)."""

from __future__ import annotations

import pytest

from fathom.ingest.encoding import repair_double_encoding
from fathom.ingest.rss import html_to_text_and_tail


@pytest.mark.unit
def test_real_repec_title_is_restored() -> None:
    garbled = "Job Seekersâ€™ Beliefs and Preferences over Wages and Benefits"
    assert repair_double_encoding(garbled) == "Job Seekers’ Beliefs and Preferences over Wages and Benefits"


@pytest.mark.unit
@pytest.mark.parametrize(
    ("original"),
    [
        "café au lait",
        "“quoted” – and an em dash —",
        "₹ 1,200 crore",
        "Malthusian epoch, São Paulo, Gdańsk, 北京",
        "1°C warmer, 5× more",
    ],
)
def test_round_trip_any_text_double_encoded_once(original: str) -> None:
    garbled = _misread(original)
    assert repair_double_encoding(garbled) == original


def _misread(text: str) -> str:
    """Simulate a publisher reading UTF-8 bytes as Windows-1252 (undefined bytes kept as Latin-1)."""
    out = []
    for b in text.encode("utf-8"):
        try:
            out.append(bytes([b]).decode("cp1252"))
        except UnicodeDecodeError:
            out.append(chr(b))
    return "".join(out)


@pytest.mark.unit
@pytest.mark.parametrize(
    "correct",
    [
        "",
        "plain ASCII text",
        "naïve café—résumé",
        "École, Ångström, Øresund, señor",
        "é— an accent before a dash",
        "Price: £100 ± 5%",
    ],
)
def test_correct_text_is_left_alone(correct: str) -> None:
    assert repair_double_encoding(correct) == correct


@pytest.mark.unit
def test_feed_reader_repairs_titles_and_text() -> None:
    clean, tail = html_to_text_and_tail("<p>Workersâ€™ wages rose â€“ a lot</p>")
    assert clean == "Workers’ wages rose – a lot"
    assert tail == clean
