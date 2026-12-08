"""
Contract tests verifying resilience under failure modes (zero external network calls):
  1. NIMRouter circuit-breaker failover when primary model returns 503s.
  2. NIMRouter O(log N) recursive batch bisection when one passage triggers HTTP 422 safety rejection.
  3. RSS fetcher automatic failover to Cloudflare proxy on HTTP 403.
  4. PDF resolver rejecting HTML WAF interstitials (`200 text/html`), succeeding via OpenAlex OA mirror,
     and degrading honestly to `ABSTRACT_ONLY` when all mirrors block.
  5. Database integrity verifier catching fake PDF claims, missing paywall icons, and satire leaks.
"""

from __future__ import annotations

import json
import urllib.error
from pathlib import Path

import pytest

from fathom.config import FathomConfig
from fathom.db import open_db
from fathom.guards.access_classifier import classify_items_access
from fathom.ingest.pdf_waterfall import resolve_and_extract_pdf
from fathom.ingest.rss import fetch_single_feed
from fathom.llm.router import NIMRouter
from fathom.models import AccessState, UIBadgeIcon
from fathom.pipeline.verifier import verify_database_integrity


@pytest.mark.contract
def test_router_circuit_breaker_fails_over_to_cross_family_backup(tmp_path: Path) -> None:
    conn = open_db(tmp_path / "test.db")
    cfg = FathomConfig(db_path=tmp_path / "test.db", nvidia_api_key="nvapi-test", nim_max_retries=0)
    calls: list[str] = []

    def fake_transport(url: str, headers: dict, body: bytes, timeout: int) -> tuple[int, str]:
        payload = json.loads(body.decode("utf-8"))
        mdl = payload["model"]
        calls.append(mdl)
        if mdl == "nvidia/nemotron-3-ultra-550b-a55b":
            return 503, '{"error": "model overloaded"}'
        return 200, json.dumps({"choices": [{"message": {"content": '{"headline": "Backup Succeeded"}'}}]})

    router = NIMRouter(cfg, conn=conn, transport=fake_transport, sleeper=lambda _: None)
    out1, spec1 = router.chat_role("lead_writer", [{"role": "user", "content": "hi"}], use_cache=False)
    out2, spec2 = router.chat_role("lead_writer", [{"role": "user", "content": "hi2"}], use_cache=False)

    assert "Backup Succeeded" in out1
    assert spec1.model_id == "minimaxai/minimax-m3.1-flash"
    assert router.is_circuit_open("nvidia/nemotron-3-ultra-550b-a55b")

    # 3rd call skips tripped Ultra model immediately (0 wasted calls to Ultra!)
    calls.clear()
    _, spec3 = router.chat_role("lead_writer", [{"role": "user", "content": "hi3"}], use_cache=False)
    assert spec3.model_id == "minimaxai/minimax-m3.1-flash"
    assert "nvidia/nemotron-3-ultra-550b-a55b" not in calls


@pytest.mark.contract
def test_embedding_batch_422_bisects_log_n_and_saves_healthy_items(tmp_path: Path) -> None:
    conn = open_db(tmp_path / "test.db")
    cfg = FathomConfig(db_path=tmp_path / "test.db", nvidia_api_key="nvapi-test", nim_max_retries=0)

    def fake_transport(url: str, headers: dict, body: bytes, timeout: int) -> tuple[int, str]:
        inputs = json.loads(body.decode("utf-8"))["input"]
        if any("POISON_SAFETY_TRIGGER" in txt for txt in inputs):
            return 422, '{"error": "content safety rejection"}'
        data = [{"index": idx, "embedding": [0.1, 0.2, float(idx)]} for idx in range(len(inputs))]
        return 200, json.dumps({"data": data})

    router = NIMRouter(cfg, conn=conn, transport=fake_transport, sleeper=lambda _: None)
    batch = [(f"hash-{i}", f"Clean passage {i}" if i != 5 else "POISON_SAFETY_TRIGGER " * 40) for i in range(8)]
    vecs = router.embed_passages(batch, batch_size=8)

    assert len(vecs) == 7
    assert "hash-5" not in vecs
    assert router.call_stats["bisections"] == 3  # 8 -> 4+4 -> 2+2 -> 1+1 = 3 splits

    # Verify reranker contract
    def fake_rerank_transport(url: str, headers: dict, body: bytes, timeout: int) -> tuple[int, str]:
        return 200, json.dumps({"rankings": [{"index": 1, "logit": 2.4}, {"index": 0, "logit": -1.2}]})

    rr_router = NIMRouter(cfg, conn=conn, transport=fake_rerank_transport, sleeper=lambda _: None)
    ranked = rr_router.rerank("query", ["first", "second"])
    assert ranked == [(1, 2.4), (0, -1.2)]


@pytest.mark.contract
def test_direct_rss_403_retries_automatically_via_smallweb_proxy(tmp_path: Path) -> None:
    cfg = FathomConfig(
        db_path=tmp_path / "test.db",
        substack_proxy_url="https://smallweb-rss.pages.dev/api/fetch-rss",
    )
    requested_urls: list[str] = []
    valid_rss = (
        b"<?xml version='1.0'?><rss version='2.0'><channel><item>"
        b"<title>Proxy Rescued</title><link>https://example.org/p/1</link>"
        b"<pubDate>Fri, 27 Nov 2026 08:00:00 GMT</pubDate>"
        b"<description>Full open analytical text with details.</description>"
        b"</item></channel></rss>"
    )

    def fake_get(url: str, timeout: int) -> tuple[int, bytes]:
        requested_urls.append(url)
        if "smallweb-rss.pages.dev" not in url:
            raise urllib.error.HTTPError(url, 403, "Forbidden", None, None)
        return 200, valid_rss

    outcome = fetch_single_feed(
        {"id": "test-src", "name": "Test", "feed_url": "https://example.org/feed", "requires_proxy": False},
        cfg,
        http_get=fake_get,
        sleeper=lambda _: None,
    )
    assert outcome.ok is True
    assert outcome.used_proxy is True
    assert len(outcome.entries) == 1
    assert len(requested_urls) == 2


@pytest.mark.contract
def test_pdf_waterfall_rejects_waf_html_uses_openalex_mirror_and_locks_when_unavailable(tmp_path: Path) -> None:
    sample_pdf = Path(__file__).resolve().parents[2] / "data/raw/sample_paper.pdf"
    if not sample_pdf.exists():
        pytest.skip("sample_paper.pdf fixture missing")
    real_pdf_bytes = sample_pdf.read_bytes()

    cfg = FathomConfig(db_path=tmp_path / "test.db", pdf_cache_dir=tmp_path / "pdfs")

    # Case A: Publisher URL returns 200 HTML Cloudflare interstitial (NOT `%PDF-`), OpenAlex mirror returns real PDF
    def fetcher_with_oa_mirror(url: str, timeout: int, max_b: int) -> tuple[int, bytes, str]:
        if "publisher-walled.org" in url:
            return 200, b"<html><body>Just a moment... Enable JavaScript</body></html>", "text/html"
        if "dash.harvard.edu" in url:
            return 200, real_pdf_bytes, "application/pdf"
        return 404, b"", "not_found"

    res_ok = resolve_and_extract_pdf(
        "itemA",
        "Sample Paper",
        "https://publisher-walled.org/paper.pdf",
        cfg,
        openalex_pdf_urls=["https://dash.harvard.edu/oa_mirror.pdf"],
        pdf_fetcher=fetcher_with_oa_mirror,
    )
    assert res_ok.resolved is True
    assert res_ok.resolution_source == "openalex_oa"
    assert res_ok.page_count >= 1
    assert len(res_ok.chunks) >= 2

    # Case B: All mirrors return 403 -> honest `ABSTRACT_ONLY` lock
    res_blocked = resolve_and_extract_pdf(
        "itemB",
        "Closed Paper",
        "https://gated-journal.org/article/99",
        cfg,
        pdf_enclosure_url="https://gated-journal.org/article/99.pdf",
        pdf_fetcher=lambda u, t, m: (403, b"Forbidden", "http_403"),
    )
    assert res_blocked.resolved is False
    assert "403" in res_blocked.failure_reason

    verdicts = classify_items_access(
        [
            {
                "id": "itemB",
                "title": "Closed Journal Paper on Semiconductor Controls",
                "clean_text": "Abstract: This article studies export controls across four foundry tiers between 2022 and 2026." * 3,
                "tier": 1,
                "pedigree": "ACADEMIC_JOURNAL",
                "expects_pdf": True,
                "pdf_resolved": False,
                "pdf_status": res_blocked.failure_reason,
                "content_hash": "h-itemB",
            }
        ],
        router=None,
    )
    assert verdicts["itemB"].access_state == AccessState.ABSTRACT_ONLY


@pytest.mark.contract
def test_verifier_catches_fake_pdf_missing_paywall_icon_and_satire_fts_leak(tmp_path: Path) -> None:
    conn = open_db(tmp_path / "verify.db")
    conn.execute(
        "INSERT INTO sources(id, name, tier, pedigree, region, beat, feed_url, last_status) "
        "VALUES ('s1', 'Test Source', 1, 'WORKING_PAPER', 'global', 'macro', 'https://ex.org/rss', 'OK 200')"
    )
    # 1) Item claiming OPEN_FULL_PDF with 0 chunks, 2) Paywall missing lock icon, 3) Satire leaked into items_fts
    conn.execute(
        """
        INSERT INTO items(
            id, source_id, title, url, canonical_url, published_at, clean_text, char_len,
            numeric_density, outbound_links_json, content_hash, access_state, has_paywall, ui_icon, is_satire
        ) VALUES
            ('bad_pdf', 's1', 'Fake PDF', 'https://ex.org/1', 'https://ex.org/1', '2026-11-28T00:00:00Z', 'txt', 100, 1.0, '[]', 'h1', 'OPEN_FULL_PDF', 0, 'pdf-verified', 0),
            ('bad_pw', 's1', 'Paywalled', 'https://ex.org/2', 'https://ex.org/2', '2026-11-28T00:00:00Z', 'txt', 100, 1.0, '[]', 'h2', 'PAYWALLED_PREVIEW', 1, 'open-article', 0),
            ('bad_sat', 's1', 'Satire', 'https://ex.org/3', 'https://ex.org/3', '2026-11-28T00:00:00Z', 'txt', 100, 1.0, '[]', 'h3', 'OPEN_FULL_TEXT', 0, 'open-article', 1)
        """
    )
    conn.execute("INSERT INTO items_fts(id, source_id, title, clean_text) VALUES ('bad_sat', 's1', 'Satire', 'txt')")
    conn.commit()

    rep = verify_database_integrity(conn, min_healthy_sources=1)
    assert rep.ok is False
    assert len(rep.errors) == 3
