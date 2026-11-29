"""
Sanctioned PDF Acquisition, Unpaywall + OpenAlex OA Resolution, & 3-Tier Multimodal Extraction Waterfall.

Anti-Hallucination & Crawler-Respect Rules:
  1. Never bypass WAFs, CAPTCHAs, or paywalls. Every downloaded payload MUST start with `%PDF-`.
     HTML login pages / Cloudflare 403 interstitials are rejected cleanly.
  2. Waterfall to find legal PDFs:
       a) Direct institutional open PDF URL (NBER `wXXXXX.pdf`, arXiv, BIS, RBI, ECB, ICRIER, FEDS, enclosure)
       b) OpenAlex green/gold OA repository `candidate_pdf_urls` (university DSpace, SSRN/RePEc, Zenodo)
       c) Unpaywall legal OA repository lookup (`https://api.unpaywall.org/v2/<doi>?email=...`)
       d) If none returns `%PDF-`, degrade honestly to `AccessState.ABSTRACT_ONLY`!
  3. 3-Tier Page Extraction Waterfall on verified `%PDF-` files:
       - Tier 1: Local `/usr/bin/pdftotext -layout` per page (`~25ms`, 0 quota) + section chunker
       - Tier 2: NVIDIA `baidu/paddleocr` (`~1.27s`) via `/usr/bin/pdftoppm` for scanned pages (`<140` chars)
       - Tier 3: Selective finalist VLM table reconstruction (`upgrade_item_pdf_tables_vlm`) via
                 NVIDIA `nemotron-3.5-super-vl-120b-a12b` on dense empirical tables.
"""

from __future__ import annotations

import hashlib
import json
import re
import shutil
import sqlite3
import ssl
import subprocess
import tempfile
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Callable

from fathom.config import FathomConfig
from fathom.ingest.net_guard import UnsafeTargetError, is_safe_public_http_url, safe_urlopen
from fathom.ingest.openalex import OpenAlexClient
from fathom.ingest.urls import extract_arxiv_id, extract_doi, extract_nber_id, normalize_host
from fathom.llm.router import NIMRouter
from fathom.models import DocumentChunk, PDFResolutionResult

PDF_UA = "Mozilla/5.0 (compatible; FathomAcademicReader/0.2; +https://smallweb.blog; mailto:contact@smallweb.blog)"
UNPAYWALL_EMAIL = "contact@smallweb.blog"

PdfBytesFetcher = Callable[[str, int, int], tuple[int, bytes, str]]
UnpaywallLookupFn = Callable[[str], list[str]]


def _default_pdf_fetcher(url: str, timeout: int, max_bytes: int) -> tuple[int, bytes, str]:
    ctx = ssl.create_default_context()
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": PDF_UA,
            "Accept": "application/pdf,application/octet-stream;q=0.9,*/*;q=0.5",
        },
    )
    try:
        with safe_urlopen(req, timeout=timeout, context=ctx) as resp:
            ct = resp.headers.get("Content-Type", "")
            data = resp.read(max_bytes + 1)
            if len(data) > max_bytes:
                return 413, b"", "pdf_exceeds_max_bytes"
            return resp.status, data, ct
    except UnsafeTargetError as exc:
        return 403, b"", f"ssrf_blocked:{exc}"
    except urllib.error.HTTPError as exc:
        return exc.code, b"", f"http_{exc.code}"
    except Exception as exc:
        return -1, b"", f"{type(exc).__name__}"


def lookup_unpaywall_pdf_urls(doi: str, timeout: int = 10) -> list[str]:
    """Query Unpaywall REST API (`v2`) for legal green/gold OA PDF URLs matching `doi`."""
    clean_doi = (doi or "").replace("https://doi.org/", "").strip().lower()
    if not clean_doi or not clean_doi.startswith("10."):
        return []
    url = f"https://api.unpaywall.org/v2/{urllib.parse.quote(clean_doi, safe='/')}?email={UNPAYWALL_EMAIL}"
    req = urllib.request.Request(url, headers={"User-Agent": PDF_UA, "Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8", errors="replace"))
    except Exception:
        return []

    urls: list[str] = []
    seen: set[str] = set()
    best = data.get("best_oa_location") or {}
    for loc in [best] + list(data.get("oa_locations") or []):
        if not isinstance(loc, dict):
            continue
        u = str(loc.get("url_for_pdf") or "").strip()
        if u.startswith(("http://", "https://")) and u not in seen:
            seen.add(u)
            urls.append(u)
    return urls


def is_valid_pdf_bytes(data: bytes) -> bool:
    """Verify genuine PDF magic header (`%PDF-`) so HTML WAF/login pages never masquerade as PDFs."""
    if not data or len(data) < 256:
        return False
    head = data[:1024].lstrip()
    return head.startswith(b"%PDF-")


def derive_direct_pdf_candidates(item_url: str, pdf_enclosure_url: str = "", outbound_links: list[str] | None = None) -> list[str]:
    candidates: list[str] = []
    seen: set[str] = set()

    def _push(u: str) -> None:
        u = (u or "").strip()
        if is_safe_public_http_url(u) and u not in seen:
            seen.add(u)
            candidates.append(u)

    if pdf_enclosure_url:
        _push(pdf_enclosure_url)
    if item_url.lower().endswith(".pdf"):
        _push(item_url)

    nber_id = extract_nber_id(item_url)
    if nber_id:
        _push(f"https://www.nber.org/system/files/working_papers/{nber_id}/{nber_id}.pdf")

    arxiv_id = extract_arxiv_id(item_url)
    if arxiv_id:
        _push(f"https://arxiv.org/pdf/{arxiv_id}.pdf")

    m_bis = re.match(r"^(https?://www\.bis\.org/(?:publ|review)/[a-z0-9_]+)\.htm$", item_url, re.I)
    if m_bis:
        _push(f"{m_bis.group(1)}.pdf")

    # Federal Reserve FEDS Notes / Working papers (`.../feds/2026/2026012.htm` -> `.pdf`)
    m_fed = re.match(r"^(https?://www\.federalreserve\.gov/econres/feds/\d{4}/[a-z0-9]+)\.htm$", item_url, re.I)
    if m_fed:
        _push(f"{m_fed.group(1)}.pdf")

    item_host = normalize_host(item_url)
    allowed_doc_hosts = {item_host}
    if item_host.endswith("rbi.org.in"):
        allowed_doc_hosts.add("rbidocs.rbi.org.in")
    for out_u in outbound_links or []:
        if out_u.lower().endswith(".pdf"):
            out_host = normalize_host(out_u)
            if out_host and any(out_host == h or out_host.endswith(f".{h}") for h in allowed_doc_hosts if h):
                _push(out_u)

    return candidates


def has_garbled_encoding(text: str) -> bool:
    if not text:
        return False
    bad = sum(1 for ch in text if ch == "\ufffd" or ord(ch) < 9)
    return (bad / max(1, len(text))) > 0.04


def looks_like_dense_empirical_table(page_text: str) -> bool:
    if not re.search(r"\b(?:Table\s+[1-9IVX]+|Appendix\s+Table|Panel\s+[A-C])\b", page_text, re.I):
        return False
    numbers = len(re.findall(r"[-−]?\d+\.\d+|\(\d+\.\d+\)", page_text))
    return numbers >= 14


def classify_page_section(page_idx: int, total_pages: int, page_text: str) -> str:
    head = page_text[:350].lower()
    if page_idx == 1 or "abstract" in head:
        return "abstract"
    if re.search(r"\b(?:conclusion|concluding remarks|discussion and policy|limitations)\b", head):
        return "conclusion"
    if re.search(r"\b(?:table\s+\d+|empirical results|main results|estimation results)\b", head):
        return "findings"
    if page_idx <= 3:
        return "intro"
    if page_idx >= max(4, total_pages - 4):
        return "conclusion"
    return "findings"


def _pdf_page_count(pdf_path: Path) -> int:
    if shutil.which("pdfinfo"):
        try:
            out = subprocess.check_output(["pdfinfo", str(pdf_path)], text=True, errors="replace", timeout=10)
            m = re.search(r"^Pages:\s+(\d+)", out, re.M)
            if m:
                return int(m.group(1))
        except Exception:
            pass
    if shutil.which("pdftotext"):
        try:
            txt = subprocess.check_output(["pdftotext", str(pdf_path), "-"], text=True, errors="replace", timeout=20)
            return max(1, txt.count("\f"))
        except Exception:
            pass
    return 0


def _render_page_jpeg(pdf_path: Path, page_num: int, dpi: int = 150) -> bytes | None:
    if not shutil.which("pdftoppm"):
        return None
    with tempfile.TemporaryDirectory() as tmp:
        out_prefix = Path(tmp) / "p"
        try:
            subprocess.run(
                [
                    "pdftoppm",
                    "-jpeg",
                    "-r",
                    str(dpi),
                    "-f",
                    str(page_num),
                    "-l",
                    str(page_num),
                    "-singlefile",
                    str(pdf_path),
                    str(out_prefix),
                ],
                check=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=20,
            )
            jpg = Path(f"{out_prefix}.jpg")
            return jpg.read_bytes() if jpg.exists() else None
        except Exception:
            return None


def extract_pdf_multimodal(
    item_id: str,
    pdf_path: Path,
    config: FathomConfig,
    router: NIMRouter | None = None,
    enable_vlm_tables: bool = False,
) -> tuple[int, list[DocumentChunk], int, int]:
    """
    Extract structured chunks across an entire research PDF:
      - Abstract & Introduction (Pages 1-3)
      - Core Empirical Findings & Tables (Middle pages with highest numeric/table density)
      - Conclusion & Explicit Caveats/Limitations (Final prose pages before References)
    """
    total_pages = _pdf_page_count(pdf_path)
    if total_pages <= 0 or not shutil.which("pdftotext"):
        return 0, [], 0, 0

    cap_pages = min(total_pages, 65)
    page_records: list[tuple[int, str, str]] = []
    ocr_used = 0
    vlm_used = 0

    for pno in range(1, cap_pages + 1):
        try:
            txt = subprocess.check_output(
                ["pdftotext", "-layout", "-f", str(pno), "-l", str(pno), str(pdf_path), "-"],
                text=True,
                errors="replace",
                timeout=12,
            ).strip()
        except Exception:
            txt = ""

        method = "pdftotext"
        if (len(txt) < 140 or has_garbled_encoding(txt)) and router is not None and ocr_used < config.max_ocr_pages_per_pdf:
            img = _render_page_jpeg(pdf_path, pno)
            if img:
                try:
                    ocr_txt = router.ocr_image_paddle(img)
                    if len(ocr_txt) > len(txt):
                        txt = ocr_txt
                        method = "paddleocr"
                        ocr_used += 1
                except Exception:
                    pass

        if txt:
            page_records.append((pno, method, txt))

    if not page_records:
        return total_pages, [], ocr_used, vlm_used

    chunks: list[DocumentChunk] = []
    selected_pages: dict[int, tuple[str, str, str]] = {}

    for pno, method, txt in page_records:
        sec = classify_page_section(pno, total_pages, txt)
        if pno <= 3 or sec == "conclusion":
            selected_pages[pno] = (sec, method, txt)

    middle = []
    for pno, method, txt in page_records:
        if pno in selected_pages:
            continue
        if re.match(r"^\s*(?:references|bibliography)\b", txt[:180], re.I):
            continue
        nums = len(re.findall(r"\b\d+(?:\.\d+)?%?", txt))
        tbl_bonus = 25 if looks_like_dense_empirical_table(txt) else 0
        middle.append((nums + tbl_bonus, pno, method, txt))
    middle.sort(key=lambda x: x[0], reverse=True)

    for _, pno, method, txt in middle[:6]:
        selected_pages[pno] = ("findings", method, txt)

    for pno in sorted(selected_pages.keys()):
        sec, method, txt = selected_pages[pno]
        chunks.append(
            DocumentChunk(
                item_id=item_id,
                chunk_index=len(chunks),
                section_kind=sec,
                page_start=pno,
                page_end=pno,
                extraction_method=method,
                text=txt[:6000],
            )
        )
        if (
            enable_vlm_tables
            and router is not None
            and vlm_used < config.max_vlm_table_pages_per_pdf
            and looks_like_dense_empirical_table(txt)
        ):
            img = _render_page_jpeg(pdf_path, pno, dpi=160)
            if img:
                try:
                    md_tbl = router.transcribe_page_vlm(img, mode="table")
                    if md_tbl:
                        vlm_used += 1
                        chunks.append(
                            DocumentChunk(
                                item_id=item_id,
                                chunk_index=len(chunks),
                                section_kind="table_md",
                                page_start=pno,
                                page_end=pno,
                                extraction_method="super_vl_vlm",
                                text=md_tbl[:6000],
                            )
                        )
                except Exception:
                    pass

    return total_pages, chunks, ocr_used, vlm_used


def upgrade_item_pdf_tables_vlm(
    conn: sqlite3.Connection,
    item_id: str,
    config: FathomConfig,
    router: NIMRouter | None,
) -> int:
    """
    On-demand VLM Markdown table extraction (`nemotron-3.5-super-vl-120b-a12b`) for finalist PDFs
    selected into an Edition Sounding or Unheard brief. Zero wasted VLM calls on unselected papers!
    """
    if router is None or not router.config.nvidia_api_key:
        return 0
    existing_vlm = conn.execute(
        "SELECT COUNT(*) FROM document_chunks WHERE item_id = ? AND section_kind = 'table_md'",
        (item_id,),
    ).fetchone()[0]
    if existing_vlm > 0:
        return 0

    item_row = conn.execute(
        "SELECT pdf_local_path FROM items WHERE id = ? AND access_state = 'OPEN_FULL_PDF'",
        (item_id,),
    ).fetchone()
    if not item_row or not item_row["pdf_local_path"]:
        return 0
    pdf_path = Path(str(item_row["pdf_local_path"]))
    if not pdf_path.exists():
        return 0

    chunk_rows = conn.execute(
        "SELECT chunk_index, page_start, text FROM document_chunks WHERE item_id = ? ORDER BY chunk_index ASC",
        (item_id,),
    ).fetchall()
    max_idx = max((int(r["chunk_index"]) for r in chunk_rows), default=-1)

    added = 0
    for r in chunk_rows:
        if added >= config.max_vlm_table_pages_per_pdf:
            break
        pno = r["page_start"]
        if not pno or not looks_like_dense_empirical_table(str(r["text"])):
            continue
        img = _render_page_jpeg(pdf_path, int(pno), dpi=160)
        if not img:
            continue
        try:
            md_tbl = router.transcribe_page_vlm(img, mode="table")
            if md_tbl and len(md_tbl.strip()) >= 80:
                max_idx += 1
                added += 1
                clean_md = md_tbl[:6000]
                conn.execute(
                    """
                    INSERT INTO document_chunks(item_id, chunk_index, section_kind, page_start, page_end, extraction_method, text)
                    VALUES (?, ?, 'table_md', ?, ?, 'super_vl_vlm', ?)
                    """,
                    (item_id, max_idx, int(pno), int(pno), clean_md),
                )
                conn.execute(
                    """
                    INSERT INTO document_chunks_fts(item_id, chunk_index, section_kind, page_start, text)
                    VALUES (?, ?, 'table_md', ?, ?)
                    """,
                    (item_id, max_idx, int(pno), clean_md),
                )
        except Exception:
            continue

    if added > 0:
        conn.commit()
    return added


def resolve_and_extract_pdf(
    item_id: str,
    title: str,
    item_url: str,
    config: FathomConfig,
    *,
    doi: str = "",
    published_year: int | None = None,
    allow_title_oa_search: bool = True,
    pdf_enclosure_url: str = "",
    outbound_links: list[str] | None = None,
    openalex_pdf_urls: list[str] | None = None,
    openalex_client: OpenAlexClient | None = None,
    unpaywall_lookup: UnpaywallLookupFn | None = None,
    router: NIMRouter | None = None,
    pdf_fetcher: PdfBytesFetcher = _default_pdf_fetcher,
    enable_vlm_tables: bool = False,
) -> PDFResolutionResult:
    """
    End-to-end sanctioned PDF resolver + multimodal extractor (`Direct -> OpenAlex -> Unpaywall`).
    Never guesses when blocked: returns `resolved=False` with exact `failure_reason`
    so caller locks item to `ABSTRACT_ONLY`.
    """
    direct_urls = derive_direct_pdf_candidates(item_url, pdf_enclosure_url, outbound_links)
    tried: list[tuple[str, str]] = [(u, "direct_institutional") for u in direct_urls]

    for oa_u in openalex_pdf_urls or []:
        if all(oa_u != existing_u for existing_u, _ in tried):
            tried.append((oa_u, "openalex_oa"))

    resolved_doi = doi or extract_doi(item_url)
    if openalex_client is not None and not openalex_pdf_urls and (resolved_doi or allow_title_oa_search):
        oa_work = openalex_client.resolve_work(
            doi=resolved_doi,
            title=title if allow_title_oa_search else "",
            expected_year=published_year,
        )
        if oa_work:
            if not resolved_doi and oa_work.doi:
                resolved_doi = oa_work.doi
            for oa_u in oa_work.candidate_pdf_urls:
                if is_safe_public_http_url(oa_u) and all(oa_u != existing_u for existing_u, _ in tried):
                    tried.append((oa_u, "openalex_oa"))

    # Legal Unpaywall green/gold OA fallback when DOI is known and live lookups are enabled
    if resolved_doi and (unpaywall_lookup is not None or openalex_client is not None):
        uw_fn = unpaywall_lookup or lookup_unpaywall_pdf_urls
        for uw_u in uw_fn(resolved_doi):
            if is_safe_public_http_url(uw_u) and all(uw_u != existing_u for existing_u, _ in tried):
                tried.append((uw_u, "unpaywall"))

    if not tried:
        return PDFResolutionResult(resolved=False, failure_reason="no_pdf_candidate_url")

    config.pdf_cache_dir.mkdir(parents=True, exist_ok=True)
    last_reason = "no_valid_pdf"

    for cand_url, source_tag in tried:
        file_hash = hashlib.sha256(cand_url.encode("utf-8")).hexdigest()[:20]
        cached_pdf = config.pdf_cache_dir / f"{item_id}_{file_hash}.pdf"

        if cached_pdf.exists() and is_valid_pdf_bytes(cached_pdf.read_bytes()[:1024]):
            pdf_bytes_ok = True
        else:
            status, raw_bytes, meta = pdf_fetcher(cand_url, config.pdf_download_timeout_sec, config.pdf_max_bytes)
            if status == 200 and is_valid_pdf_bytes(raw_bytes):
                cached_pdf.write_bytes(raw_bytes)
                pdf_bytes_ok = True
            else:
                pdf_bytes_ok = False
                if status in (401, 403):
                    last_reason = f"waf_or_auth_{status}"
                elif status == 200:
                    last_reason = "html_interstitial_not_pdf"
                else:
                    last_reason = f"fetch_failed_{meta}"

        if pdf_bytes_ok:
            pages, chunks, ocr_n, vlm_n = extract_pdf_multimodal(
                item_id, cached_pdf, config, router=router, enable_vlm_tables=enable_vlm_tables
            )
            total_chars = sum(len(c.text) for c in chunks)
            if total_chars >= 400:
                return PDFResolutionResult(
                    resolved=True,
                    pdf_url=cand_url,
                    local_pdf_path=str(cached_pdf),
                    resolution_source=source_tag,
                    page_count=pages,
                    extracted_chars=total_chars,
                    ocr_pages_used=ocr_n,
                    vlm_table_pages_used=vlm_n,
                    chunks=chunks,
                )
            last_reason = f"pdf_too_sparse_{total_chars}_chars"

    return PDFResolutionResult(resolved=False, failure_reason=last_reason)
