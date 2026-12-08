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

PDF_UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
UNPAYWALL_UA = "FathomAcademicReader/0.2 (+https://fathom.bebhuvan.com; mailto:contact@smallweb.blog)"
UNPAYWALL_EMAIL = "contact@smallweb.blog"

PdfBytesFetcher = Callable[[str, int, int], tuple[int, bytes, str]]
UnpaywallLookupFn = Callable[[str], list[str]]


def _default_pdf_fetcher(url: str, timeout: int, max_bytes: int) -> tuple[int, bytes, str]:
    ctx = ssl.create_default_context()
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": PDF_UA,
            "Accept": "application/pdf,application/octet-stream;q=0.9,text/html;q=0.7,*/*;q=0.5",
        },
    )
    try:
        with safe_urlopen(req, timeout=timeout, context=ctx) as resp:
            ct = resp.headers.get("Content-Type", "")
            final_url = getattr(resp, "url", "") or url
            data = resp.read(max_bytes + 1)
            if len(data) > max_bytes:
                return 413, b"", "pdf_exceeds_max_bytes"
            return resp.status, data, f"{ct}|{final_url}"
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
    req = urllib.request.Request(url, headers={"User-Agent": UNPAYWALL_UA, "Accept": "application/json"})
    try:
        with safe_urlopen(req, timeout=timeout) as resp:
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

    # JMLR diamond-OA papers (`http://jmlr.org/papers/v27/26-1976.html` -> `https://www.jmlr.org/papers/volume27/26-1976/26-1976.pdf`)
    m_jmlr = re.match(r"^https?://(?:www\.)?jmlr\.org/papers/v(\d+)/([A-Za-z0-9_\-]+)\.html$", item_url.split("?")[0], re.I)
    if m_jmlr:
        _push(f"https://www.jmlr.org/papers/volume{m_jmlr.group(1)}/{m_jmlr.group(2)}/{m_jmlr.group(2)}.pdf")

    m_bis = re.match(r"^(https?://www\.bis\.org/(?:publ|review|publications)/[a-z0-9_\-]+?)(?:\.htm)?$", item_url.split("?")[0], re.I)
    if m_bis:
        _push(f"{m_bis.group(1)}.pdf")

    # RePEc NEP working-paper redirector (`https://d.repec.org/n?u=RePEc:...`) + embedded arXiv/NBER handles
    m_repec_arx = re.search(r"RePEc:arx:papers:(\d{4}\.\d{4,5}(?:v\d+)?)", item_url, re.I)
    if m_repec_arx:
        _push(f"https://arxiv.org/pdf/{m_repec_arx.group(1)}.pdf")
    m_repec_nber = re.search(r"RePEc:nbr:nberwo:(\d{4,6})", item_url, re.I)
    if m_repec_nber:
        nid = f"w{m_repec_nber.group(1)}"
        _push(f"https://www.nber.org/system/files/working_papers/{nid}/{nid}.pdf")
    if re.match(r"^https?://d\.repec\.org/n\?", item_url, re.I):
        _push(item_url)

    # Federal Reserve FEDS Notes / Working papers & IFDP (`.../feds/2026/2026012.htm` -> `.pdf`, or slug `.htm` landing probe)
    m_fed = re.match(r"^(https?://www\.federalreserve\.gov/econres/(?:feds|ifdp)/\d{4}/[a-z0-9]+)\.htm$", item_url, re.I)
    if m_fed:
        _push(f"{m_fed.group(1)}.pdf")
    elif re.match(r"^https?://www\.federalreserve\.gov/econres/(?:feds|ifdp)/[a-z0-9_\-/]+\.htm$", item_url.split("?")[0], re.I):
        _push(item_url.split("?")[0])

    # RBI official publication landing pages (`AnnualReportPublications.aspx` / `PublicationsView.aspx` -> `rbidocs.rbi.org.in` PDF)
    if re.match(r"^https?://(?:www\.)?rbi\.org\.in/scripts/(?:AnnualReportPublications|PublicationsView|BS_ViewBulletin)\.aspx\?", item_url, re.I):
        _push(item_url)

    # bioRxiv & medRxiv open preprints (`.../content/10.1101/...` or `10.64898/...` -> `.full.pdf`)
    m_rxiv = re.match(r"^(https?://(?:www\.)?(?:bio|med)rxiv\.org/content/10\.\d{4,9}/[A-Za-z0-9._\-]+?)(?:\.full(?:\.pdf)?)?$", item_url.split("?")[0], re.I)
    if m_rxiv:
        _push(f"{m_rxiv.group(1)}.full.pdf")

    # PLOS OA journals (`.../article?id=10.1371/journal...` -> printable PDF)
    if "journals.plos.org" in item_url.lower() and "id=10.1371/" in item_url.lower():
        m_plos = re.search(r"(https?://journals\.plos\.org/[^/?#]+)/article\?id=(10\.1371/[^&#\s]+)", item_url, re.I)
        if m_plos:
            _push(f"{m_plos.group(1)}/article/file?id={m_plos.group(2)}&type=printable")

    # RSF Journal (`.../cgi/content/short/12/4/1` -> `.../content/rsfjss/12/4/1.full.pdf`)
    m_rsf = re.match(r"^https?://(?:www\.)?rsfjournal\.org/cgi/content/short/([^?#]+)", item_url, re.I)
    if m_rsf:
        _push(f"https://www.rsfjournal.org/content/rsfjss/{m_rsf.group(1).strip('/')}.full.pdf")

    # APS Physical Review X (`http://link.aps.org/doi/10.1103/...` -> `https://journals.aps.org/prx/pdf/10.1103/...`)
    m_aps = re.match(r"^https?://link\.aps\.org/doi/(10\.1103/[^?#]+)$", item_url, re.I)
    if m_aps:
        _push(f"https://journals.aps.org/prx/pdf/{m_aps.group(1)}")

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


FOOTER_OR_NAV_PDF_RE = re.compile(
    r"(?:Policy-on-Sexual-Harassment|Whistle-Blower-Policy|Utkarsh\d*|Accessibility\d*|"
    r"Code[-_ ]of[-_ ]Professional[-_ ]Conduct|privacy[-_]?policy|cookie[-_]?policy|terms[-_]?of[-_]?use)",
    re.I,
)


def _lookup_dspace7_okr_pdf_urls(item_url: str, timeout: int = 10) -> list[str]:
    """Resolve direct PDF bitstream URLs for World Bank OKR DSpace 7 publication pages."""
    m = re.match(
        r"^https?://openknowledge\.worldbank\.org/entities/publication/([0-9a-f\-]{32,40})/?$",
        (item_url or "").split("?")[0],
        re.I,
    )
    if not m:
        return []
    uuid_val = m.group(1)
    headers = {"User-Agent": UNPAYWALL_UA, "Accept": "application/json"}
    out: list[str] = []
    item_api_url = f"https://openknowledge.worldbank.org/server/api/core/items/{uuid_val}"
    try:
        with safe_urlopen(urllib.request.Request(item_api_url, headers=headers), timeout=timeout) as item_resp:
            idata = json.loads(item_resp.read().decode("utf-8", errors="replace"))
        for entry in (idata.get("metadata") or {}).get("okr.pdfurl") or []:
            u = str(entry.get("value") if isinstance(entry, dict) else "").strip()
            if u and is_safe_public_http_url(u) and u not in out:
                out.append(u)
        if out:
            return out[:2]
    except Exception:
        pass

    bundles_url = f"https://openknowledge.worldbank.org/server/api/core/items/{uuid_val}/bundles"
    try:
        with safe_urlopen(urllib.request.Request(bundles_url, headers=headers), timeout=timeout) as resp:
            bdata = json.loads(resp.read().decode("utf-8", errors="replace"))
        for b in (bdata.get("_embedded") or {}).get("bundles") or []:
            if not isinstance(b, dict) or b.get("name") != "ORIGINAL":
                continue
            bs_href = str(((b.get("_links") or {}).get("bitstreams") or {}).get("href") or "").strip()
            if not bs_href or not is_safe_public_http_url(bs_href):
                continue
            with safe_urlopen(urllib.request.Request(bs_href, headers=headers), timeout=timeout) as r2:
                bs_data = json.loads(r2.read().decode("utf-8", errors="replace"))
            for bs in (bs_data.get("_embedded") or {}).get("bitstreams") or []:
                if not isinstance(bs, dict):
                    continue
                name = str(bs.get("name") or "").lower()
                c_href = str(((bs.get("_links") or {}).get("content") or {}).get("href") or "").strip()
                if name.endswith(".pdf") and c_href and is_safe_public_http_url(c_href) and c_href not in out:
                    out.append(c_href)
            if out:
                return out[:2]
    except Exception:
        return out[:2]
    return out[:2]


def extract_landing_page_pdf_urls(landing_url: str, html_bytes: bytes) -> list[str]:
    """
    Extract sanctioned open PDF links from an academic/institutional HTML landing page:
      1. HighWire `<meta name="citation_pdf_url" content="...">`
      2. Same-institution (or `rbidocs.rbi.org.in`) `<a href="...pdf">` links
    Never follows unrelated third-party footnote links.
    """
    if not html_bytes or is_valid_pdf_bytes(html_bytes):
        return []
    head_txt = html_bytes[:350_000].decode("utf-8", errors="replace")
    found: list[str] = []
    seen: set[str] = set()

    base_host = normalize_host(landing_url)
    allowed_hosts = {base_host}
    if base_host.endswith("rbi.org.in"):
        allowed_hosts.add("rbidocs.rbi.org.in")

    def _add(raw_u: str, allow_cross_repo: bool = False) -> None:
        cleaned_raw = (raw_u or "").strip()
        if cleaned_raw.startswith("www.") and "://" not in cleaned_raw:
            cleaned_raw = f"https://{cleaned_raw}"
        resolved = urllib.parse.urljoin(landing_url, cleaned_raw)
        if not is_safe_public_http_url(resolved) or resolved in seen or resolved == landing_url:
            return
        if FOOTER_OR_NAV_PDF_RE.search(resolved):
            return
        cand_host = normalize_host(resolved)
        if not allow_cross_repo:
            if not cand_host or not any(cand_host == h or cand_host.endswith(f".{h}") for h in allowed_hosts if h):
                return
        seen.add(resolved)
        found.append(resolved)

    for m in re.finditer(
        r'<meta\b[^>]*name=["\']citation_pdf_url["\'][^>]*content=["\']([^"\']+)["\']'
        r'|<meta\b[^>]*content=["\']([^"\']+)["\'][^>]*name=["\']citation_pdf_url["\']',
        head_txt,
        re.I,
    ):
        _add(m.group(1) or m.group(2) or "", allow_cross_repo=True)

    for m in re.finditer(r'href=["\']([^"\'#]+\.pdf(?:\?[^"\'#]*)?)["\']', head_txt, re.I):
        _add(m.group(1), allow_cross_repo=(base_host == "d.repec.org"))
        if len(found) >= 8:
            break

    return found[:8]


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

    try:
        bulk_txt = subprocess.check_output(
            ["pdftotext", "-layout", "-f", "1", "-l", str(cap_pages), str(pdf_path), "-"],
            text=True,
            errors="replace",
            timeout=25,
        )
        raw_pages = bulk_txt.split("\f")[:cap_pages]
    except Exception:
        raw_pages = []

    if len(raw_pages) < cap_pages:
        raw_pages.extend([""] * (cap_pages - len(raw_pages)))

    for pno in range(1, cap_pages + 1):
        txt = raw_pages[pno - 1].strip()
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

    if pdf_fetcher is _default_pdf_fetcher and "openknowledge.worldbank.org/entities/publication/" in (item_url or "").lower():
        for okr_u in _lookup_dspace7_okr_pdf_urls(item_url):
            if all(okr_u != existing_u for existing_u, _ in tried):
                tried.append((okr_u, "direct_institutional"))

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

    if not tried and is_safe_public_http_url(item_url):
        tried.append((item_url, "landing_page"))

    if not tried:
        return PDFResolutionResult(resolved=False, failure_reason="no_pdf_candidate_url")

    config.pdf_cache_dir.mkdir(parents=True, exist_ok=True)
    last_reason = "no_valid_pdf"
    idx = 0

    while idx < len(tried) and idx < 12:
        cand_url, source_tag = tried[idx]
        idx += 1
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
                    eff_landing = meta.split("|", 1)[1] if "|" in str(meta) else cand_url
                    discovered = extract_landing_page_pdf_urls(eff_landing or cand_url, raw_bytes)
                    for disc_u in discovered:
                        if all(disc_u != existing_u for existing_u, _ in tried):
                            tried.append((disc_u, "landing_citation_pdf"))
                    last_reason = "html_interstitial_not_pdf"
                else:
                    last_reason = f"fetch_failed_{str(meta).split('|', 1)[0]}"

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


def upgrade_candidate_item_pdf(
    conn: sqlite3.Connection,
    item: dict,
    config: FathomConfig,
    *,
    openalex_client: OpenAlexClient | None = None,
    router: NIMRouter | None = None,
) -> bool:
    """
    Lazily resolve & extract full PDF chunks for a shortlisted `ABSTRACT_ONLY` Tier-1 candidate
    (`arXiv`, `NBER`, `bioRxiv`, `medRxiv`, `PLOS`, `Fed`, `BIS`, `OpenAlex`, `RePEc`),
    updating `items`, `document_chunks`, and `item` in-place when verified `%PDF-` succeeds.
    """
    if item.get("access_state") != "ABSTRACT_ONLY":
        return False
    prev_status = str(item.get("pdf_status") or "")
    if prev_status.startswith(("waf_or_auth_", "pdf_too_sparse")):
        return False

    oa = openalex_client or OpenAlexClient()
    pub_at = str(item.get("published_at") or "")
    pub_yr = int(pub_at[:4]) if len(pub_at) >= 4 and pub_at[:4].isdigit() else None
    allow_title_oa = str(item.get("pedigree") or "") in ("WORKING_PAPER", "ACADEMIC_JOURNAL")

    res = resolve_and_extract_pdf(
        str(item["id"]),
        str(item.get("title") or ""),
        str(item.get("url") or ""),
        config,
        doi=str(item.get("doi") or ""),
        published_year=pub_yr,
        allow_title_oa_search=allow_title_oa,
        outbound_links=item.get("outbound_links") or [],
        openalex_client=oa,
        router=router,
    )
    if not res.resolved or not res.chunks:
        conn.execute(
            "UPDATE items SET pdf_status = ? WHERE id = ?",
            (res.failure_reason or "unresolved", str(item["id"])),
        )
        conn.commit()
        item["pdf_status"] = res.failure_reason or "unresolved"
        return False

    merged_sections = "\n\n".join(c.text for c in res.chunks if c.text)
    base_txt = str(item.get("clean_text") or "").strip()
    new_clean = f"{base_txt}\n\n{merged_sections}"[:24000] if base_txt else merged_sections[:24000]
    new_hash = hashlib.sha256(f"{item.get('title', '')}\n{new_clean[:5000]}\nTrue".encode("utf-8")).hexdigest()
    words = max(1, len(new_clean.split()))
    nums = len(re.findall(r"\b\d+(?:\.\d+)?%?", new_clean))
    num_dens = round(nums / (words / 100.0), 3)

    iid = str(item["id"])
    conn.execute("DELETE FROM document_chunks WHERE item_id = ?", (iid,))
    conn.execute("DELETE FROM document_chunks_fts WHERE item_id = ?", (iid,))
    for ch in res.chunks:
        conn.execute(
            """
            INSERT INTO document_chunks(item_id, chunk_index, section_kind, page_start, page_end, extraction_method, text)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (iid, ch.chunk_index, ch.section_kind, ch.page_start, ch.page_end, ch.extraction_method, ch.text),
        )
        conn.execute(
            """
            INSERT INTO document_chunks_fts(item_id, chunk_index, section_kind, page_start, text)
            VALUES (?, ?, ?, ?, ?)
            """,
            (iid, ch.chunk_index, ch.section_kind, ch.page_start or 1, ch.text),
        )

    conn.execute(
        """
        UPDATE items
        SET clean_text = ?,
            char_len = ?,
            numeric_density = ?,
            content_hash = ?,
            pdf_url = ?,
            pdf_local_path = ?,
            pdf_status = ?,
            pdf_page_count = ?,
            access_state = 'OPEN_FULL_PDF',
            evidence_depth = 'FULL_DOCUMENT',
            has_paywall = 0,
            paywall_prob = 0.0,
            ui_icon = 'pdf-verified'
        WHERE id = ?
        """,
        (
            new_clean,
            len(new_clean),
            num_dens,
            new_hash,
            res.pdf_url,
            res.local_pdf_path,
            f"ok:{res.resolution_source}",
            res.page_count,
            iid,
        ),
    )
    conn.execute("DELETE FROM items_fts WHERE id = ?", (iid,))
    conn.execute(
        "INSERT INTO items_fts(id, source_id, title, clean_text) VALUES (?, ?, ?, ?)",
        (iid, str(item["source_id"]), str(item.get("title") or ""), new_clean),
    )
    conn.commit()

    item["clean_text"] = new_clean
    item["char_len"] = len(new_clean)
    item["numeric_density"] = num_dens
    item["content_hash"] = new_hash
    item["pdf_url"] = res.pdf_url
    item["pdf_page_count"] = res.page_count
    item["pdf_status"] = f"ok:{res.resolution_source}"
    item["access_state"] = "OPEN_FULL_PDF"
    item["evidence_depth"] = "FULL_DOCUMENT"
    item["has_paywall"] = False
    item["paywall_prob"] = 0.0
    item["ui_icon"] = "pdf-verified"
    return True
