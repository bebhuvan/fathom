"""
Sanctioned OpenAlex Academic & Think-Tank Client (`https://api.openalex.org`).

Solves three hard problems without scraping bot-gated websites:
  1. Ingests journals & working-paper series (*MIT International Security*, *IMF Working Papers*,
     *Journal of Economic Perspectives*, *Brookings Papers on Economic Activity*, AEI/PIIE OA outputs).
  2. Reconstructs full abstracts cleanly from OpenAlex's `abstract_inverted_index`.
  3. Discovers legal Open-Access PDF mirrors (`best_oa_location` + green-OA university repositories in
     `locations[]`) when primary publisher pages return HTTP 403 or require subscriptions.
"""

from __future__ import annotations

import json
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from typing import Callable

OPENALEX_BASE = "https://api.openalex.org"
POLITE_UA = "FathomResearch/0.1 (https://smallweb.blog; mailto:contact@smallweb.blog)"


@dataclass
class OpenAlexWork:
    work_id: str
    title: str
    doi: str
    landing_url: str
    published_date: str
    venue_name: str
    authors: list[str]
    abstract_text: str
    is_oa: bool
    candidate_pdf_urls: list[str] = field(default_factory=list)
    referenced_work_ids: list[str] = field(default_factory=list)


def reconstruct_abstract(inverted_index: dict | None) -> str:
    """Reassemble OpenAlex `abstract_inverted_index` (`{"word": [pos1, pos2]}`) into clean prose."""
    if not inverted_index or not isinstance(inverted_index, dict):
        return ""
    pos_map: dict[int, str] = {}
    for token, positions in inverted_index.items():
        if not isinstance(positions, list):
            continue
        for p in positions:
            if isinstance(p, int) and p >= 0:
                pos_map[p] = str(token)
    if not pos_map:
        return ""
    ordered = [pos_map[idx] for idx in sorted(pos_map.keys())]
    return " ".join(ordered).strip()


def _extract_candidate_pdfs(work: dict) -> list[str]:
    urls: list[str] = []
    seen: set[str] = set()

    def _add(u: str | None) -> None:
        val = (u or "").strip()
        if val.startswith(("http://", "https://")) and val not in seen:
            seen.add(val)
            urls.append(val)

    best = work.get("best_oa_location") or {}
    _add(best.get("pdf_url"))
    for loc in work.get("locations") or []:
        if isinstance(loc, dict) and loc.get("is_oa"):
            _add(loc.get("pdf_url"))
    oa = work.get("open_access") or {}
    if oa.get("is_oa"):
        oa_u = str(oa.get("oa_url") or "")
        # Prefer direct PDFs before DOI landing redirects
        if oa_u.lower().endswith(".pdf") or "pdf" in oa_u.lower():
            _add(oa_u)
    return urls


def parse_openalex_work(raw: dict) -> OpenAlexWork:
    wid = str(raw.get("id") or "").rsplit("/", 1)[-1]
    doi_raw = str(raw.get("doi") or "")
    doi = doi_raw.replace("https://doi.org/", "").strip().lower()
    prim = raw.get("primary_location") or {}
    src_obj = prim.get("source") or {}
    venue = str(src_obj.get("display_name") or "")
    landing = str(prim.get("landing_page_url") or doi_raw or raw.get("id") or "")

    authors = []
    for auth in (raw.get("authorships") or [])[:6]:
        name = ((auth.get("author") or {}).get("display_name") or "").strip()
        if name:
            authors.append(name)

    return OpenAlexWork(
        work_id=wid,
        title=str(raw.get("title") or raw.get("display_name") or "").strip(),
        doi=doi,
        landing_url=landing,
        published_date=str(raw.get("publication_date") or ""),
        venue_name=venue,
        authors=authors,
        abstract_text=reconstruct_abstract(raw.get("abstract_inverted_index")),
        is_oa=bool((raw.get("open_access") or {}).get("is_oa")),
        candidate_pdf_urls=_extract_candidate_pdfs(raw),
        referenced_work_ids=[
            str(r).rsplit("/", 1)[-1] for r in (raw.get("referenced_works") or [])[:15]
        ],
    )


JsonGetFn = Callable[[str, int], dict]


def _default_json_get(url: str, timeout: int = 15) -> dict:
    req = urllib.request.Request(url, headers={"User-Agent": POLITE_UA, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


class OpenAlexClient:
    def __init__(self, json_get: JsonGetFn = _default_json_get) -> None:
        self.json_get = json_get

    def fetch_feed_works(self, filter_expr: str, per_page: int = 10) -> list[OpenAlexWork]:
        params = urllib.parse.urlencode(
            {
                "filter": filter_expr,
                "sort": "publication_date:desc",
                "per-page": str(per_page),
            }
        )
        data = self.json_get(f"{OPENALEX_BASE}/works?{params}", 18)
        out = []
        for raw in data.get("results") or []:
            w = parse_openalex_work(raw)
            if w.title and w.landing_url:
                out.append(w)
        return out

    def resolve_work(self, *, doi: str = "", title: str = "", expected_year: int | None = None) -> OpenAlexWork | None:
        try:
            if doi:
                clean_doi = doi.replace("https://doi.org/", "").strip()
                raw = self.json_get(
                    f"{OPENALEX_BASE}/works/https://doi.org/{urllib.parse.quote(clean_doi)}", 12
                )
                if raw and raw.get("id"):
                    return parse_openalex_work(raw)
            if title and len(title) >= 16:
                stop = {
                    "what", "does", "when", "where", "which", "from", "with", "into", "over",
                    "under", "about", "their", "there", "these", "those", "have", "been", "were",
                    "need", "know", "more", "than", "some", "after", "before", "between", "through",
                    "working", "paper", "evidence", "analysis", "study", "policy", "economic",
                }
                import re as _re
                clean_head = _re.split(r"\s+--\s+by\s+", title, maxsplit=1, flags=_re.I)[0]
                t_words = {w for w in _re.findall(r"[a-z0-9]{4,}", clean_head.lower()) if w not in stop}
                if len(t_words) < 3:
                    return None
                params = urllib.parse.urlencode({"search": clean_head[:160], "per-page": "3"})
                data = self.json_get(f"{OPENALEX_BASE}/works?{params}", 12)
                for res_item in data.get("results") or []:
                    cand = parse_openalex_work(res_item)
                    c_words = {w for w in _re.findall(r"[a-z0-9]{4,}", cand.title.lower()) if w not in stop}
                    if not c_words:
                        continue
                    jaccard = len(t_words & c_words) / max(1, len(t_words | c_words))
                    recall = len(t_words & c_words) / len(t_words)
                    if recall < 0.80 or jaccard < 0.65:
                        continue
                    if expected_year and cand.published_date[:4].isdigit():
                        if abs(int(cand.published_date[:4]) - expected_year) > 2:
                            continue
                    return cand
        except Exception:
            return None
        return None
