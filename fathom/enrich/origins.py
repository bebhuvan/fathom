"""
Pull-Based Concept, Historical Origin & Primary-Document Enricher
(Wikipedia REST API + Wikisource Primary Text Discovery + Reranker Gate).

Design rule proven in our controlled voice experiment:
  - NEVER force-feed random historical trivia onto plain stories.
  - ONLY look up named concepts, theorems, treaties, or historical regimes (`<= 2` per packet)
    that actually appear in or govern the sources (`Mundell-Fleming trilemma`, `Bretton Woods`,
    `CBAM`, `Jevons paradox`, `Plaza Accord`, `Section 301`, `Smoot-Hawley Tariff Act`).
  - Reject thin stubs (< 150 chars) or low cross-encoder rerank matches so the Writer only
    receives genuinely illuminating, 100% factual origin notes (`[CTX]`).
"""

from __future__ import annotations

import json
import re
import urllib.parse
import urllib.request
from dataclasses import dataclass
from typing import Callable

from fathom.llm.router import NIMRouter

WIKI_SEARCH_URL = "https://en.wikipedia.org/w/api.php"
WIKI_SUMMARY_URL = "https://en.wikipedia.org/api/rest_v1/page/summary"
WIKISOURCE_API_URL = "https://en.wikisource.org/w/api.php"
WIKI_UA = "FathomResearch/0.2 (https://smallweb.blog; mailto:contact@smallweb.blog)"

PRIMARY_DOC_HINTS = re.compile(
    r"\b(?:treaty|accord|act|charter|agreement|convention|constitution|protocol|declaration|section\s+\d+|article\s+[ivx\d]+)\b",
    re.I,
)

JsonFetchFn = Callable[[str, int], dict]


def _default_json_fetch(url: str, timeout: int = 10) -> dict:
    req = urllib.request.Request(url, headers={"User-Agent": WIKI_UA, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


@dataclass
class OriginContextNote:
    query_term: str
    canonical_title: str
    extract: str
    source_url: str
    rerank_logit: float
    primary_doc_url: str = ""
    primary_doc_title: str = ""


def lookup_wikisource_document(term: str, json_fetch: JsonFetchFn = _default_json_fetch) -> tuple[str, str] | None:
    """Resolve primary historical treaties, acts, or charters on English Wikisource when applicable."""
    q = (term or "").strip()
    if not q or not PRIMARY_DOC_HINTS.search(q):
        return None
    try:
        params = urllib.parse.urlencode(
            {"action": "query", "list": "search", "srsearch": q, "srlimit": "1", "format": "json"}
        )
        data = json_fetch(f"{WIKISOURCE_API_URL}?{params}", 8)
        hits = ((data.get("query") or {}).get("search")) or []
        if not hits:
            return None
        title = str(hits[0].get("title") or "").strip()
        if not title or ":" in title:
            return None
        # Require basic token overlap so unrelated literary works don't match
        q_tokens = {w.lower() for w in re.findall(r"[A-Za-z0-9]{3,}", q)}
        t_tokens = {w.lower() for w in re.findall(r"[A-Za-z0-9]{3,}", title)}
        if q_tokens and len(q_tokens & t_tokens) == 0:
            return None
        url = f"https://en.wikisource.org/wiki/{urllib.parse.quote(title.replace(' ', '_'), safe='/()')}"
        return title, url
    except Exception:
        return None


def lookup_wikipedia_summary(term: str, json_fetch: JsonFetchFn = _default_json_fetch) -> tuple[str, str, str] | None:
    """Resolve `term` via Wikipedia search -> REST summary; returns `(title, extract, canonical_url)`."""
    q = (term or "").strip()
    if len(q) < 3:
        return None
    try:
        params = urllib.parse.urlencode(
            {"action": "query", "list": "search", "srsearch": q, "srlimit": "1", "format": "json"}
        )
        s_data = json_fetch(f"{WIKI_SEARCH_URL}?{params}", 10)
        hits = ((s_data.get("query") or {}).get("search")) or []
        page_title = str(hits[0]["title"]) if hits else q

        slug = urllib.parse.quote(page_title.replace(" ", "_"), safe="")
        summary = json_fetch(f"{WIKI_SUMMARY_URL}/{slug}", 10)
        if summary.get("type") == "disambiguation":
            return None
        extract = str(summary.get("extract") or "").strip()
        if len(extract) < 150:
            return None
        page_url = str(((summary.get("content_urls") or {}).get("desktop") or {}).get("page") or "")
        return str(summary.get("title") or page_title), extract[:950], page_url
    except Exception:
        return None


def pull_verified_origin_context(
    candidate_terms: list[str],
    packet_thesis_hint: str,
    router: NIMRouter | None = None,
    *,
    json_fetch: JsonFetchFn = _default_json_fetch,
    min_rerank_logit: float = -3.2,
    max_notes: int = 2,
) -> list[OriginContextNote]:
    """
    Fetch verified Wikipedia origin notes (+ optional Wikisource primary-text link) for `candidate_terms`
    and filter via cross-encoder reranker so only context that genuinely illuminates `packet_thesis_hint` survives.
    """
    candidates: list[tuple[str, str, str, str, str, str]] = []
    seen_titles: set[str] = set()

    for term in candidate_terms[:4]:
        res = lookup_wikipedia_summary(term, json_fetch=json_fetch)
        if not res:
            continue
        title, extract, url = res
        if title.lower() in seen_titles:
            continue
        seen_titles.add(title.lower())
        ws = lookup_wikisource_document(term, json_fetch=json_fetch) if json_fetch is _default_json_fetch else None
        ws_title, ws_url = ws if ws else ("", "")
        candidates.append((term, title, extract, url, ws_title, ws_url))

    if not candidates:
        return []

    if router is not None and router.config.nvidia_api_key:
        passages = [f"{title}: {extract}" for _, title, extract, _, _, _ in candidates]
        ranked = router.rerank(packet_thesis_hint, passages)
    else:
        ranked = [(i, 0.0) for i in range(len(candidates))]

    accepted: list[OriginContextNote] = []
    for orig_idx, logit in ranked:
        if len(accepted) >= max_notes:
            break
        if logit < min_rerank_logit:
            continue
        term, title, extract, url, ws_title, ws_url = candidates[orig_idx]
        accepted.append(
            OriginContextNote(
                query_term=term,
                canonical_title=title,
                extract=extract,
                source_url=url,
                rerank_logit=round(logit, 3),
                primary_doc_url=ws_url,
                primary_doc_title=ws_title,
            )
        )
    return accepted
