"""Unit tests for config, URL canonicalization, date inference, tolerant XML, and OpenAlex helpers."""

from __future__ import annotations

from datetime import datetime, timezone

import pytest

from fathom.config import DEFAULT_PROXY_URL, normalize_proxy_endpoint
from fathom.guards.access_classifier import _fallback_structural_verdict
from fathom.ingest.dates import resolve_item_date
from fathom.ingest.openalex import parse_openalex_work, reconstruct_abstract
from fathom.ingest.pdf_waterfall import derive_direct_pdf_candidates
from fathom.ingest.rss import build_proxied_url, parse_feed_bytes
from fathom.ingest.urls import canonicalize_url, extract_arxiv_id, extract_doi, extract_nber_id


@pytest.mark.unit
def test_pdf_candidates_reject_external_domain_footnote_pdfs_and_allow_same_institution() -> None:
    # A 2026 BIS speech citing a 1996 Brookings PDF in footnotes must NOT treat Brookings PDF as its own!
    bis_cands = derive_direct_pdf_candidates(
        "https://www.bis.org/speeches/20261126-monetary-policy",
        outbound_links=["https://www.brookings.edu/wp-content/uploads/1996/leeper.pdf"],
    )
    assert bis_cands == []

    # Official RBI docs CDN (`rbidocs.rbi.org.in`) IS allowed for `rbi.org.in` items
    rbi_cands = derive_direct_pdf_candidates(
        "https://www.rbi.org.in/scripts/BS_PressReleaseDisplay.aspx?prid=64062",
        outbound_links=["https://rbidocs.rbi.org.in/rdocs/notification/PDFs/circular123.pdf"],
    )
    assert rbi_cands == ["https://rbidocs.rbi.org.in/rdocs/notification/PDFs/circular123.pdf"]


@pytest.mark.unit
def test_free_non_substack_read_more_not_marked_paywalled_while_substack_is() -> None:
    free_dfi = _fallback_structural_verdict(
        {
            "id": "dfi-1",
            "source_id": "sw-dataforindia",
            "url": "https://www.dataforindia.com/warming/",
            "requires_proxy": False,
            "clean_text": "India is warming less than the global average. Read more",
            "raw_tail_text": "India is warming less than the global average. Read more",
        }
    )
    assert free_dfi.has_paywall is False

    paid_sub = _fallback_structural_verdict(
        {
            "id": "sin-1",
            "source_id": "sub-sinocism",
            "url": "https://sinocism.com/p/issue-1",
            "requires_proxy": True,
            "clean_text": "A 2,200-char intro ending at the subscriber cliff.\n\nRead more",
            "raw_tail_text": "A 2,200-char intro ending at the subscriber cliff.\n\nRead more",
        }
    )
    assert paid_sub.has_paywall is True


@pytest.mark.unit
def test_proxy_url_normalization_prevents_double_fetch_rss() -> None:
    assert normalize_proxy_endpoint("https://smallweb-rss.pages.dev/api/fetch-rss") == (
        "https://smallweb-rss.pages.dev/api/fetch-rss"
    )
    assert normalize_proxy_endpoint("https://my-proxy.workers.dev/") == "https://my-proxy.workers.dev/fetch-rss"
    assert normalize_proxy_endpoint("") == DEFAULT_PROXY_URL
    proxied = build_proxied_url(
        normalize_proxy_endpoint("https://smallweb-rss.pages.dev/api/fetch-rss"),
        "https://adamtooze.substack.com/feed",
    )
    assert proxied == "https://smallweb-rss.pages.dev/api/fetch-rss?url=https%3A%2F%2Fadamtooze.substack.com%2Ffeed"
    assert "/fetch-rss/fetch-rss" not in proxied


@pytest.mark.unit
def test_canonical_urls_and_academic_identifiers() -> None:
    assert (
        canonicalize_url("https://www.nber.org/system/files/working_papers/w36038/w36038.pdf?utm_source=rss")
        == "https://www.nber.org/papers/w36038"
    )
    assert canonicalize_url("https://arxiv.org/pdf/2511.01234?ref=tw") == "https://arxiv.org/abs/2511.01234"
    assert extract_nber_id("https://doi.org/10.3386/w35989") == "w35989"
    assert extract_arxiv_id("https://arxiv.org/abs/2604.09876") == "2604.09876"
    assert extract_doi("See https://doi.org/10.1162/isec_a_00354.") == "10.1162/isec_a_00354"


@pytest.mark.unit
def test_date_resolver_overrides_rebuild_timestamp_and_rejects_future() -> None:
    now = datetime(2026, 11, 28, 12, 0, tzinfo=timezone.utc)

    # Archive URL from 2025-12-15 falsely stamped with yesterday's rebuild date
    iso, _ = resolve_item_date(
        "Fri, 27 Nov 2026 10:00:00 GMT",
        "https://example.com/2025/12/15/older-essay",
        "https://example.com",
        now_dt=now,
    )
    assert iso == "2025-12-15T00:00:00Z"

    # Future date (>2 days ahead) falls back to existing SQLite date
    iso_fut, _ = resolve_item_date(
        "2026-12-25T00:00:00Z",
        "https://example.com/p/post",
        "https://example.com",
        existing_iso="2026-11-20T08:30:00Z",
        now_dt=now,
    )
    assert iso_fut == "2026-11-20T08:30:00Z"


@pytest.mark.unit
def test_tolerant_xml_parser_recovers_unescaped_entities_and_keeps_paywall_tail() -> None:
    malformed_xml = (
        b'<?xml version="1.0" encoding="UTF-8"?>\n'
        b"<rss version='2.0'><channel><item>"
        b"<title>R&D & Chips \x0c Report</title>"
        b"<link>https://semianalysis.com/p/cowos-bottleneck?utm_source=substack</link>"
        b"<pubDate>Thu, 26 Nov 2026 09:00:00 GMT</pubDate>"
        b"<description><![CDATA[<p>CoWoS capacity tightens.</p><p>Subscribe to SemiAnalysis Institutional to unlock full model.</p>]]></description>"
        b"</item></channel></rss>"
    )
    entries = parse_feed_bytes(malformed_xml, "https://semianalysis.com")
    assert len(entries) == 1
    assert entries[0].title == "R&D & Chips Report"
    assert entries[0].canonical_url == "https://semianalysis.com/p/cowos-bottleneck"
    assert "Subscribe to SemiAnalysis Institutional" in entries[0].raw_tail_text


@pytest.mark.unit
def test_openalex_inverted_abstract_and_green_oa_locations() -> None:
    inv = {"Weaponized": [0], "interdependence": [1], "reshapes": [2], "global": [3], "networks.": [4]}
    assert reconstruct_abstract(inv) == "Weaponized interdependence reshapes global networks."

    work = parse_openalex_work(
        {
            "id": "https://openalex.org/W123",
            "title": "Weaponized Interdependence",
            "doi": "https://doi.org/10.1162/isec_a_00351",
            "publication_date": "2019-07-01",
            "abstract_inverted_index": inv,
            "open_access": {"is_oa": True, "oa_url": "https://dash.harvard.edu/bitstream/paper.pdf"},
            "primary_location": {
                "landing_page_url": "https://direct.mit.edu/isec/article/44/1/42",
                "source": {"display_name": "International Security"},
            },
            "locations": [
                {"is_oa": False, "pdf_url": None},
                {"is_oa": True, "pdf_url": "https://dash.harvard.edu/bitstream/paper.pdf"},
            ],
        }
    )
    assert work.doi == "10.1162/isec_a_00351"
    assert work.candidate_pdf_urls == ["https://dash.harvard.edu/bitstream/paper.pdf"]
