"""
Tolerant 3-layer RSS/Atom/RDF parser, conditional ETag/Last-Modified caching,
XML-entity guard, SSRF-safe HTTP transport, and split-lane Cloudflare-proxied feed fetcher.
"""

from __future__ import annotations

import html
import json
import re
import ssl
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from typing import Callable

import feedparser

from fathom.config import FathomConfig
from fathom.ingest.encoding import repair_double_encoding
from fathom.ingest.net_guard import safe_urlopen
from fathom.ingest.urls import canonicalize_url, extract_doi, extract_outbound_links

BROWSER_UA = (
    "Mozilla/5.0 (compatible; FathomReader/0.2; +https://smallweb.blog) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
)
READER_UA = "Fathom/1.0"

RETRYABLE_PROXY_CODES = {401, 403, 406, 408, 418, 425, 429, 500, 502, 503, 504}
SUBSTACK_HTML_HINTS = re.compile(
    r"(?:substackcdn\.com|substack-post-media|already a paid subscriber\?\s*sign in|substack\.com/app-link)",
    re.I,
)


@dataclass
class RawFeedEntry:
    title: str
    url: str
    canonical_url: str
    raw_published: str
    clean_text: str
    raw_tail_text: str
    outbound_links: list[str]
    pdf_enclosure_url: str = ""
    audio_enclosure_url: str = ""
    doi: str = ""
    is_substack_html: bool = False
    full_char_len: int = 0
    word_count: int = 0


@dataclass
class FeedFetchOutcome:
    source: dict
    ok: bool
    status_label: str
    http_code: int
    used_proxy: bool
    latency_ms: int
    entries: list[RawFeedEntry]
    error: str = ""
    not_modified: bool = False
    etag: str = ""
    last_modified: str = ""


def html_to_text_and_tail(raw_html: str) -> tuple[str, str]:
    """
    Convert feed HTML into clean readable prose while keeping an unstripped `raw_tail_text`
    (last 700 chars BEFORE boilerplate stripping) so the Paywall Classifier sees both
    `Already a paid subscriber?` and trailing `Read more` cliffs.
    """
    # Some publishers send double-encoded text ("â€™" for ’); restore it before anything reads it.
    txt = repair_double_encoding(html.unescape(raw_html or ""))
    txt = re.sub(r"<script[^>]*>[\s\S]*?</script>", " ", txt, flags=re.I)
    txt = re.sub(r"<style[^>]*>[\s\S]*?</style>", " ", txt, flags=re.I)
    txt = re.sub(r"</(?:p|div|li|br|h\d|tr|blockquote)>", "\n", txt, flags=re.I)
    txt = re.sub(r"<[^>]+>", " ", txt)
    txt = re.sub(
        r'\{[^{}]*"(?:profile_image_url|publicationUsers|founding_plan_name|post_preview)"[\s\S]*$',
        " ",
        txt,
    )
    txt = re.sub(r"[ \t\r\f\v]+", " ", txt)
    txt = re.sub(r"\n\s*\n+", "\n\n", txt).strip()

    raw_tail = txt[-700:] if len(txt) > 700 else txt

    clean = re.sub(
        r"(?:Already a paid subscriber\?\s*Sign in|Powered by (?:Stripe|Razorpay)).*?(?:\n|$)",
        " ",
        txt,
        flags=re.I,
    ).strip()
    return clean, raw_tail


def sanitize_broken_xml(raw_txt: str) -> str:
    # Strip DTD / ENTITY declarations to prevent XML entity expansion DoS (Billion Laughs)
    no_dtd = re.sub(r"<!(?:DOCTYPE|ENTITY)\b[^>]*>", "", raw_txt, flags=re.I)
    cleaned = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", no_dtd)
    cleaned = re.sub(r"&(?!(?:[a-zA-Z][a-zA-Z0-9]*|#\d+|#x[0-9a-fA-F]+);)", "&amp;", cleaned)
    return cleaned


def _local_tag(tag: str) -> str:
    return tag.split("}", 1)[-1].lower() if "}" in tag else tag.lower()


def _serialize_element_content(child: ET.Element) -> str:
    """Preserve inner XHTML tags (`<p>`, `<a href>`) on Atom `type='xhtml'` elements instead of flattening via itertext."""
    if len(child) == 0:
        return (child.text or "").strip()
    parts = [child.text or ""]
    for sub in child:
        parts.append(ET.tostring(sub, encoding="unicode"))
    return "".join(parts).strip()


def _parse_via_et(root: ET.Element, source_url: str, max_items: int, feed_level_substack: bool = False) -> list[RawFeedEntry]:
    candidates = [el for el in root.iter() if _local_tag(el.tag) in ("item", "entry")]
    entries: list[RawFeedEntry] = []

    for el in candidates[:max_items]:
        title = ""
        link = ""
        pub = ""
        pdf_link = ""
        audio_link = ""
        body_parts: list[str] = []

        for child in el:
            ct = _local_tag(child.tag)
            text_val = "".join(child.itertext()).strip()
            if ct == "title" and not title:
                title, _ = html_to_text_and_tail(text_val)
            elif ct == "link":
                href = (child.attrib.get("href") or text_val).strip()
                rel = child.attrib.get("rel", "alternate").lower()
                mime = child.attrib.get("type", "").lower()
                if "pdf" in mime and href:
                    pdf_link = href
                elif ("audio/" in mime or href.lower().endswith((".mp3", ".m4a", ".wav"))) and href and rel == "enclosure":
                    audio_link = href
                elif href and (not link or rel == "alternate"):
                    link = href
            elif ct == "enclosure":
                href = (child.attrib.get("url") or "").strip()
                mime = child.attrib.get("type", "").lower()
                if "pdf" in mime and href:
                    pdf_link = href
                elif ("audio/" in mime or href.lower().endswith((".mp3", ".m4a", ".wav"))) and href:
                    audio_link = href
            elif ct in ("pubdate", "published", "updated", "date") and not pub:
                pub = text_val
            elif ct in ("encoded", "content", "description", "summary"):
                rich_val = _serialize_element_content(child)
                if rich_val:
                    body_parts.append(rich_val)

        if not link:
            continue
        if "vitalik.eth.limo" in (source_url or "").lower() and "://vitalik.ca/" in link:
            link = link.replace("://vitalik.ca/", "://vitalik.eth.limo/")
        body_parts.sort(key=len, reverse=True)
        raw_body = body_parts[0] if body_parts else ""
        clean_text, raw_tail = html_to_text_and_tail(raw_body)
        if not title:
            title = (clean_text[:110].rsplit(" ", 1)[0] + "…") if len(clean_text) > 110 else clean_text[:110]
        if not title:
            continue
        outbound = extract_outbound_links(raw_body, source_url or link)
        doi = extract_doi(f"{link} {raw_body[:1500]}")
        is_sub = feed_level_substack or bool(SUBSTACK_HTML_HINTS.search(raw_body))
        entries.append(
            RawFeedEntry(
                title=title,
                url=link,
                canonical_url=canonicalize_url(link, source_url),
                raw_published=pub,
                clean_text=clean_text[:18000],
                raw_tail_text=raw_tail,
                outbound_links=outbound,
                pdf_enclosure_url=pdf_link,
                audio_enclosure_url=audio_link,
                doi=doi,
                is_substack_html=is_sub,
                full_char_len=len(clean_text),
                word_count=len(clean_text.split()),
            )
        )
    return entries


def _parse_worldbank_wds_json(raw_txt: str, max_items: int = 15) -> list[RawFeedEntry]:
    """Parse World Bank Documents & Reports (`search.worldbank.org/api/v2/wds?format=json`) working papers."""
    try:
        payload = json.loads(raw_txt)
    except Exception:
        return []
    docs = payload.get("documents")
    if not isinstance(docs, dict):
        return []
    entries: list[RawFeedEntry] = []
    for _, doc in docs.items():
        if not isinstance(doc, dict) or not doc.get("display_title"):
            continue
        title = re.sub(r"\s+", " ", str(doc.get("display_title") or "")).strip()
        raw_url = str(doc.get("url") or doc.get("pdfurl") or "").strip().replace("http://", "https://")
        pdf_url = str(doc.get("pdfurl") or "").strip().replace("http://", "https://")
        if not title or not raw_url:
            continue
        abs_obj = doc.get("abstracts")
        raw_abs = str(abs_obj.get("cdata!") or "") if isinstance(abs_obj, dict) else str(abs_obj or "")
        clean_abs = re.sub(r"\s+", " ", raw_abs).strip()
        pub_dt = str(doc.get("docdt") or doc.get("last_modified_date") or "").strip()
        doi = extract_doi(f"{raw_url} {str(doc.get('doi') or '')}")
        entries.append(
            RawFeedEntry(
                title=title,
                url=raw_url,
                canonical_url=canonicalize_url(raw_url, "https://documents.worldbank.org"),
                raw_published=pub_dt,
                clean_text=clean_abs[:18000],
                raw_tail_text=clean_abs[-400:],
                outbound_links=[pdf_url] if pdf_url else [],
                pdf_enclosure_url=pdf_url,
                audio_enclosure_url="",
                doi=doi,
                is_substack_html=False,
                full_char_len=len(clean_abs),
                word_count=len(clean_abs.split()),
            )
        )
        if len(entries) >= max_items:
            break
    return entries


def _parse_worldbank_okr_json(raw_txt: str, max_items: int = 15) -> list[RawFeedEntry]:
    """Parse World Bank Open Knowledge Repository (DSpace 7 HAL+JSON search response)."""
    try:
        payload = json.loads(raw_txt)
    except Exception:
        return []
    objs = (((payload.get("_embedded") or {}).get("searchResult") or {}).get("_embedded") or {}).get("objects")
    if not isinstance(objs, list):
        return []
    entries: list[RawFeedEntry] = []
    for row in objs:
        idx_obj = ((row.get("_embedded") or {}).get("indexableObject") or {}) if isinstance(row, dict) else {}
        if not isinstance(idx_obj, dict):
            continue
        uuid_val = str(idx_obj.get("uuid") or idx_obj.get("id") or "").strip()
        md = idx_obj.get("metadata") or {}
        titles = md.get("dc.title") or []
        title = re.sub(
            r"\s+",
            " ",
            str((titles[0].get("value") if titles and isinstance(titles[0], dict) else idx_obj.get("name")) or ""),
        ).strip()
        if not title or not uuid_val:
            continue
        abs_list = md.get("dc.description.abstract") or []
        raw_abs = str(abs_list[0].get("value") if abs_list and isinstance(abs_list[0], dict) else "").strip()
        clean_abs = re.sub(r"\s+", " ", raw_abs).strip()
        date_list = md.get("dc.date.issued") or []
        pub_dt = str(date_list[0].get("value") if date_list and isinstance(date_list[0], dict) else "").strip()
        doi_list = md.get("dc.identifier.doi") or md.get("okr.identifier.doi") or []
        doi_raw = str(doi_list[0].get("value") if doi_list and isinstance(doi_list[0], dict) else "").strip()
        pdf_list = md.get("okr.pdfurl") or []
        okr_pdf_url = str(pdf_list[0].get("value") if pdf_list and isinstance(pdf_list[0], dict) else "").strip()
        if okr_pdf_url and not okr_pdf_url.startswith(("http://", "https://")):
            okr_pdf_url = ""
        pub_url = f"https://openknowledge.worldbank.org/entities/publication/{uuid_val}"
        doi = extract_doi(f"{pub_url} {doi_raw}")
        entries.append(
            RawFeedEntry(
                title=title,
                url=pub_url,
                canonical_url=canonicalize_url(pub_url, "https://openknowledge.worldbank.org"),
                raw_published=pub_dt,
                clean_text=clean_abs[:18000],
                raw_tail_text=clean_abs[-400:],
                outbound_links=[],
                pdf_enclosure_url=okr_pdf_url,
                audio_enclosure_url="",
                doi=doi,
                is_substack_html=False,
                full_char_len=len(clean_abs),
                word_count=len(clean_abs.split()),
            )
        )
        if len(entries) >= max_items:
            break
    return entries


def _parse_wp_v2_json(raw_txt: str, source_url: str = "", max_items: int = 15) -> list[RawFeedEntry]:
    """Parse WordPress REST API v2 JSON arrays (`wp-json/wp/v2/...`, e.g. SF Fed Economic Letter)."""
    try:
        posts = json.loads(raw_txt)
    except Exception:
        return []
    if not isinstance(posts, list):
        return []
    out: list[RawFeedEntry] = []
    for p in posts[:max_items]:
        if not isinstance(p, dict):
            continue
        link = str(p.get("link") or "").strip()
        t_obj = p.get("title") or {}
        raw_title = str(t_obj.get("rendered") if isinstance(t_obj, dict) else t_obj or "").strip()
        title, _ = html_to_text_and_tail(raw_title)
        c_obj = p.get("content") or {}
        e_obj = p.get("excerpt") or {}
        raw_html = str(
            (c_obj.get("rendered") if isinstance(c_obj, dict) else "")
            or (e_obj.get("rendered") if isinstance(e_obj, dict) else "")
        )
        clean_text, raw_tail = html_to_text_and_tail(raw_html)
        if not link or not title:
            continue
        out.append(
            RawFeedEntry(
                title=title,
                url=link,
                canonical_url=canonicalize_url(link, source_url or link),
                raw_published=str(p.get("date_gmt") or p.get("date") or ""),
                clean_text=clean_text[:18000],
                raw_tail_text=raw_tail,
                outbound_links=extract_outbound_links(raw_html, source_url or link),
                doi=extract_doi(f"{link} {raw_html[:1500]}"),
                is_substack_html=False,
                full_char_len=len(clean_text),
                word_count=len(clean_text.split()),
            )
        )
    return out


def parse_feed_bytes(xml_bytes: bytes, source_url: str = "", max_items: int = 15) -> list[RawFeedEntry]:
    """
    3-stage tolerant feed parser:
      1. DTD-safe XML decode (respecting XML encoding header when ISO-8859-1 / windows-1252) + `ET.fromstring`
      2. Sanitized XML (`sanitize_broken_xml`) + `ET.fromstring`
      3. `feedparser.parse(xml_bytes)` raw-bytes tolerant recovery (plus World Bank WDS JSON working-paper support)
    """
    if not xml_bytes:
        return []

    head_ascii = xml_bytes[:250].decode("ascii", errors="ignore")
    enc_m = re.search(r'encoding=["\']([A-Za-z0-9._-]+)["\']', head_ascii, re.I)
    declared_enc = enc_m.group(1) if enc_m else "utf-8"
    try:
        raw_txt = xml_bytes.decode(declared_enc, errors="replace").lstrip("\ufeff \t\r\n")
    except LookupError:
        raw_txt = xml_bytes.decode("utf-8", errors="replace").lstrip("\ufeff \t\r\n")

    if not raw_txt:
        return []

    if raw_txt.startswith("["):
        wp_entries = _parse_wp_v2_json(raw_txt, source_url=source_url, max_items=max_items)
        if wp_entries:
            return wp_entries
    if raw_txt.startswith("{") and '"documents"' in raw_txt[:1200]:
        wb_entries = _parse_worldbank_wds_json(raw_txt, max_items=max_items)
        if wb_entries:
            return wb_entries
    if raw_txt.startswith("{") and '"searchResult"' in raw_txt[:2400]:
        okr_entries = _parse_worldbank_okr_json(raw_txt, max_items=max_items)
        if okr_entries:
            return okr_entries

    feed_level_substack = bool(
        re.search(r"<generator[^>]*>Substack</generator>", raw_txt[:2500], re.I)
        or "substackcdn.com" in raw_txt[:4000].lower()
    )

    # Always strip `<!ENTITY` / `<!DOCTYPE` before stdlib ElementTree
    safe_raw = re.sub(r"<!(?:DOCTYPE|ENTITY)\b[^>]*>", "", raw_txt, flags=re.I)
    for attempt_txt in (safe_raw, sanitize_broken_xml(safe_raw)):
        try:
            root = ET.fromstring(attempt_txt)
            parsed = _parse_via_et(root, source_url, max_items, feed_level_substack=feed_level_substack)
            if parsed:
                return parsed
        except ET.ParseError:
            continue

    fp = feedparser.parse(xml_bytes)
    entries: list[RawFeedEntry] = []
    for item in (fp.entries or [])[:max_items]:
        title_raw = str(item.get("title") or "").strip()
        title, _ = html_to_text_and_tail(title_raw)
        link = str(item.get("link") or item.get("id") or "").strip()
        if not link:
            continue

        bodies: list[str] = []
        for c in item.get("content") or []:
            if isinstance(c, dict) and c.get("value"):
                bodies.append(str(c["value"]))
        if item.get("summary"):
            bodies.append(str(item["summary"]))
        if item.get("description"):
            bodies.append(str(item["description"]))
        bodies.sort(key=len, reverse=True)
        raw_body = bodies[0] if bodies else ""

        pdf_link = ""
        audio_link = ""
        for lnk in item.get("links") or []:
            if isinstance(lnk, dict):
                ltype = str(lnk.get("type", "")).lower()
                lhref = str(lnk.get("href") or "")
                if "pdf" in ltype and lhref:
                    pdf_link = lhref
                elif "audio/" in ltype and lhref:
                    audio_link = lhref

        clean_text, raw_tail = html_to_text_and_tail(raw_body)
        if not title:
            title = (clean_text[:110].rsplit(" ", 1)[0] + "…") if len(clean_text) > 110 else clean_text[:110]
        if not title:
            continue
        outbound = extract_outbound_links(raw_body, source_url or link)
        pub = str(item.get("published") or item.get("updated") or item.get("created") or "")
        doi = extract_doi(f"{link} {raw_body[:1500]}")
        is_sub = feed_level_substack or bool(SUBSTACK_HTML_HINTS.search(raw_body))
        entries.append(
            RawFeedEntry(
                title=title,
                url=link,
                canonical_url=canonicalize_url(link, source_url),
                raw_published=pub,
                clean_text=clean_text[:18000],
                raw_tail_text=raw_tail,
                outbound_links=outbound,
                pdf_enclosure_url=pdf_link,
                audio_enclosure_url=audio_link,
                doi=doi,
                is_substack_html=is_sub,
                full_char_len=len(clean_text),
                word_count=len(clean_text.split()),
            )
        )
    return entries


def build_proxied_url(proxy_endpoint: str, feed_url: str) -> str:
    sep = "&" if "?" in proxy_endpoint else "?"
    return f"{proxy_endpoint}{sep}url={urllib.parse.quote(feed_url, safe='')}"


HttpGetFn = Callable[[str, int], tuple[int, bytes]]

SKIP_ARTICLE_RESCUE_URL_RE = re.compile(
    r"(?:/videos?/|/podcasts?/|/audio/|BS_ViewBulletin\.aspx|\.pdf(?:\?|$)|youtube\.com|spotify\.com)",
    re.I,
)


def _extract_readable_article_html(raw_html: str) -> str:
    """Isolate the longest `<article>` or `<main>` prose block from full webpage HTML, stripping chrome/navigation."""
    strip_re = re.compile(
        r"<(?:nav|header|footer|aside|form|noscript|svg|button|iframe)\b[^>]*>[\s\S]*?</(?:nav|header|footer|aside|form|noscript|svg|button|iframe)>",
        flags=re.I,
    )
    best_frag = ""
    best_len = 0

    for pat in (
        r"<article\b[^>]*>([\s\S]*?)</article>",
        r"<main\b[^>]*>([\s\S]*?)</main>",
    ):
        for m in re.finditer(pat, raw_html, re.I):
            cand = strip_re.sub(" ", m.group(1))
            text_len = len(re.sub(r"<[^>]+>", " ", cand).strip())
            if text_len > best_len:
                best_len = text_len
                best_frag = cand

    if best_len >= 420:
        return best_frag

    # Fallback when `<article>` / `<main>` wraps only a teaser or header (e.g., Lowy Interpreter):
    # strip global chrome from the full document and let html_to_text_and_tail extract the article body.
    fallback = strip_re.sub(" ", raw_html)
    return fallback


def enrich_short_open_entries_html(
    entries: list[RawFeedEntry],
    src: dict,
    *,
    timeout: int = 10,
    max_fetches: int = 15,
) -> int:
    """
    Upgrade summary-only open RSS entries (`ecb-blog`, `owid`, `aeon`, `asteriskmag`, `fed-speeches`,
    `icrier`, `ceew-india`, `rbi-*`, etc.) by fetching clean `<article>`/`<main>` prose via SSRF-safe `safe_urlopen`,
    and discover `.pdf` links on 0-char institutional landing pages (`expects_pdf=1`).
    Never runs on `hard_paywall` or `MICROBLOG_RADAR` feeds.
    """
    if (
        not entries
        or src.get("known_paywall_mode") == "hard_paywall"
        or src.get("pedigree") == "MICROBLOG_RADAR"
    ):
        return 0

    is_pdf_src = bool(src.get("expects_pdf")) and src.get("id") != "everycrsreport"
    eff_max_fetches = min(max_fetches, 8) if is_pdf_src else max_fetches

    ctx = ssl.create_default_context()
    site_url = src.get("site_url") or src.get("feed_url", "")
    per_fetch_timeout = min(int(timeout), 6)
    upgraded = 0
    attempted = 0
    consec_failures = 0
    prefer_reader_ua = False

    def _fetch_html(target_u: str, ua: str) -> tuple[str, str]:
        req = urllib.request.Request(
            target_u,
            headers={
                "User-Agent": ua,
                "Accept": "text/html,application/xhtml+xml;q=0.9,*/*;q=0.5",
                "Accept-Language": "en-US,en;q=0.9",
            },
        )
        with safe_urlopen(req, timeout=per_fetch_timeout, context=ctx) as resp:
            ctype = (resp.headers.get("Content-Type") or "").lower()
            if "html" not in ctype and "xml" not in ctype:
                return "", ""
            return resp.read(1_600_000).decode("utf-8", errors="replace"), ctype

    for entry in entries:
        if attempted >= eff_max_fetches or consec_failures >= 2:
            break
        if is_pdf_src:
            if len(entry.clean_text) >= 240 or entry.pdf_enclosure_url or entry.url.lower().endswith(".pdf"):
                continue
        elif len(entry.clean_text) >= 420:
            continue
        if not entry.url.startswith(("http://", "https://")) or SKIP_ARTICLE_RESCUE_URL_RE.search(entry.url):
            continue
        # Fix accidental double-slashes in institutional URLs (e.g. ECB `europa.eu//press/...`)
        parts = urllib.parse.urlsplit(entry.url)
        norm_path = re.sub(r"/{2,}", "/", parts.path)
        fetch_url = urllib.parse.urlunsplit((parts.scheme, parts.netloc, norm_path, parts.query, ""))
        attempted += 1
        try:
            ua_to_use = READER_UA if prefer_reader_ua else BROWSER_UA
            try:
                raw_page, _ = _fetch_html(fetch_url, ua_to_use)
            except TimeoutError:
                if not prefer_reader_ua:
                    raw_page, _ = _fetch_html(fetch_url, READER_UA)
                    prefer_reader_ua = True
                else:
                    raise
            if not raw_page:
                consec_failures += 1
                continue
            consec_failures = 0
            page_links = extract_outbound_links(raw_page, site_url or fetch_url)
            if is_pdf_src and not entry.pdf_enclosure_url:
                from fathom.ingest.pdf_waterfall import extract_landing_page_pdf_urls

                discovered_pdfs = extract_landing_page_pdf_urls(
                    fetch_url, raw_page.encode("utf-8", errors="replace")
                )
                if discovered_pdfs:
                    entry.pdf_enclosure_url = discovered_pdfs[0]
            frag = _extract_readable_article_html(raw_page)
            clean_txt, raw_tail = html_to_text_and_tail(frag)
            clean_txt = clean_txt.lstrip("\ufeff \t\r\n")
            frag_links = extract_outbound_links(frag, site_url or fetch_url)
            new_links = list(dict.fromkeys([*entry.outbound_links, *frag_links, *page_links]))
            if new_links:
                entry.outbound_links = new_links[:60]
            if not entry.doi:
                entry.doi = extract_doi(f"{fetch_url} {frag[:2000]}")
            min_accept = 180 if len(entry.clean_text) < 160 else max(420, len(entry.clean_text) + 250)
            if len(clean_txt) >= min_accept and len(clean_txt) > len(entry.clean_text):
                entry.clean_text = clean_txt[:18000]
                entry.full_char_len = len(clean_txt)
                entry.word_count = len(clean_txt.split())
                entry.raw_tail_text = raw_tail
                upgraded += 1
        except Exception:
            consec_failures += 1
            continue

    return upgraded


def refresh_truncated_essay_word_counts(
    conn: object,
    items: list[dict],
    *,
    timeout: int = 6,
) -> int:
    """
    Recompute exact pre-truncation `word_count` and `full_char_len` for non-paywalled
    chosen `Opening Lines` essays whose RSS body hit the `18,000`-char cap without saved word count.
    """
    candidates = [
        it
        for it in items
        if not it.get("has_paywall")
        and int(it.get("word_count") or 0) <= 0
        and int(it.get("char_len") or 0) >= 17500
        and str(it.get("url") or "").startswith(("http://", "https://"))
    ]
    if not candidates:
        return 0

    ctx = ssl.create_default_context()
    updated = 0
    for it in candidates[:8]:
        url = str(it["url"])
        try:
            req = urllib.request.Request(
                url,
                headers={
                    "User-Agent": BROWSER_UA,
                    "Accept": "text/html,application/xhtml+xml;q=0.9,*/*;q=0.5",
                },
            )
            with safe_urlopen(req, timeout=timeout, context=ctx) as resp:
                ctype = (resp.headers.get("Content-Type") or "").lower()
                if "html" not in ctype and "xml" not in ctype:
                    continue
                raw_page = resp.read(2_000_000).decode("utf-8", errors="replace")
            frag = _extract_readable_article_html(raw_page)
            clean_txt, _ = html_to_text_and_tail(frag)
            clean_txt = clean_txt.lstrip("\ufeff \t\r\n")
            wc = len(clean_txt.split())
            fc = len(clean_txt)
            if fc > int(it.get("char_len") or 0) and wc > 2000:
                it["full_char_len"] = fc
                it["word_count"] = wc
                if hasattr(conn, "execute"):
                    conn.execute(
                        "UPDATE items SET full_char_len = ?, word_count = ? WHERE id = ?",
                        (fc, wc, str(it.get("item_id") or it.get("id") or "")),
                    )
                updated += 1
        except Exception:
            continue
    if updated and hasattr(conn, "commit"):
        conn.commit()
    return updated


def _try_wordpress_rest_entries(
    site_url: str,
    feed_url: str,
    timeout: int,
    max_items: int,
) -> list[RawFeedEntry]:
    """
    Sanctioned Automattic WordPress.com (`public-api.wordpress.com`) and self-hosted WP REST
    (`/wp-json/wp/v2/posts`) fallback when WordPress RSS endpoints return HTTP 403 to feed readers.
    """
    import json as _json

    host = urllib.parse.urlsplit(site_url or feed_url).netloc.lower()
    if host.startswith("www."):
        host = host[4:]
    if not host or "." not in host or "substack.com" in host:
        return []

    ctx = ssl.create_default_context()
    headers = {"User-Agent": "FathomReader/0.2 (+https://fathom.bebhuvan.com)", "Accept": "application/json"}

    # 1. WordPress.com / Automattic VIP public API
    wpcom_url = f"https://public-api.wordpress.com/rest/v1.1/sites/{urllib.parse.quote(host)}/posts/?number={max_items}"
    try:
        req = urllib.request.Request(wpcom_url, headers=headers)
        with safe_urlopen(req, timeout=min(timeout, 12), context=ctx) as resp:
            payload = _json.loads(resp.read(2_500_000).decode("utf-8", errors="replace"))
        posts = payload.get("posts") if isinstance(payload, dict) else None
        if isinstance(posts, list) and posts:
            out: list[RawFeedEntry] = []
            for p in posts[:max_items]:
                if not isinstance(p, dict):
                    continue
                link = str(p.get("URL") or "").strip()
                raw_title = str(p.get("title") or "").strip()
                title, _ = html_to_text_and_tail(raw_title)
                raw_html = str(p.get("content") or p.get("excerpt") or "")
                clean_text, raw_tail = html_to_text_and_tail(raw_html)
                if not link or not title:
                    continue
                out.append(
                    RawFeedEntry(
                        title=title,
                        url=link,
                        canonical_url=canonicalize_url(link, site_url or link),
                        raw_published=str(p.get("date") or ""),
                        clean_text=clean_text[:18000],
                        raw_tail_text=raw_tail,
                        outbound_links=extract_outbound_links(raw_html, site_url or link),
                        doi=extract_doi(f"{link} {raw_html[:1500]}"),
                        is_substack_html=False,
                        full_char_len=len(clean_text),
                        word_count=len(clean_text.split()),
                    )
                )
            if out:
                return out
    except Exception:
        pass

    # 2. Standard WordPress REST v2 endpoint (`/wp-json/wp/v2/posts`)
    wpv2_url = f"https://{host}/wp-json/wp/v2/posts?per_page={max_items}"
    try:
        req = urllib.request.Request(wpv2_url, headers=headers)
        with safe_urlopen(req, timeout=min(timeout, 12), context=ctx) as resp:
            posts = _json.loads(resp.read(2_500_000).decode("utf-8", errors="replace"))
        if isinstance(posts, list) and posts:
            out = []
            for p in posts[:max_items]:
                if not isinstance(p, dict):
                    continue
                link = str(p.get("link") or "").strip()
                t_obj = p.get("title") or {}
                raw_title = str(t_obj.get("rendered") if isinstance(t_obj, dict) else t_obj or "").strip()
                title, _ = html_to_text_and_tail(raw_title)
                c_obj = p.get("content") or {}
                e_obj = p.get("excerpt") or {}
                raw_html = str(
                    (c_obj.get("rendered") if isinstance(c_obj, dict) else "")
                    or (e_obj.get("rendered") if isinstance(e_obj, dict) else "")
                )
                clean_text, raw_tail = html_to_text_and_tail(raw_html)
                if not link or not title:
                    continue
                out.append(
                    RawFeedEntry(
                        title=title,
                        url=link,
                        canonical_url=canonicalize_url(link, site_url or link),
                        raw_published=str(p.get("date_gmt") or p.get("date") or ""),
                        clean_text=clean_text[:18000],
                        raw_tail_text=raw_tail,
                        outbound_links=extract_outbound_links(raw_html, site_url or link),
                        doi=extract_doi(f"{link} {raw_html[:1500]}"),
                        is_substack_html=False,
                        full_char_len=len(clean_text),
                        word_count=len(clean_text.split()),
                    )
                )
            if out:
                return out
    except Exception:
        pass

    return []


def _conditional_http_get(
    url: str,
    timeout: int,
    etag: str = "",
    last_modified: str = "",
) -> tuple[int, bytes, str, str]:
    ctx = ssl.create_default_context()
    headers = {
        "User-Agent": BROWSER_UA,
        "Accept": "application/rss+xml, application/atom+xml, application/xml, text/xml;q=0.9, */*;q=0.5",
        "Accept-Language": "en-US,en;q=0.9",
    }
    if etag:
        headers["If-None-Match"] = etag
    if last_modified:
        headers["If-Modified-Since"] = last_modified
    req = urllib.request.Request(url, headers=headers)
    try:
        with safe_urlopen(req, timeout=timeout, context=ctx) as resp:
            resp_etag = resp.headers.get("ETag", "") or ""
            resp_lm = resp.headers.get("Last-Modified", "") or ""
            return resp.status, resp.read(2_500_000), resp_etag, resp_lm
    except urllib.error.HTTPError as exc:
        if exc.code == 304:
            resp_etag = (exc.headers.get("ETag", "") if exc.headers else "") or etag
            resp_lm = (exc.headers.get("Last-Modified", "") if exc.headers else "") or last_modified
            return 304, b"", resp_etag, resp_lm
        raise


def fetch_single_feed(
    src: dict,
    config: FathomConfig,
    *,
    force_proxy: bool = False,
    http_get: HttpGetFn | None = None,
    sleeper: Callable[[float], None] = time.sleep,
) -> FeedFetchOutcome:
    t0 = time.perf_counter()
    feed_url = src["feed_url"]
    site_url = src.get("site_url") or feed_url
    use_proxy = force_proxy or bool(src.get("requires_proxy")) or ("substack.com" in feed_url.lower())
    prev_etag = str(src.get("etag") or "")
    prev_lm = str(src.get("last_modified") or "")

    def _try_fetch(via_proxy: bool) -> tuple[int, bytes, str, str]:
        target = build_proxied_url(config.substack_proxy_url, feed_url) if via_proxy else feed_url
        retries = 3 if via_proxy else 1
        for attempt in range(1, retries + 1):
            try:
                if http_get is not None:
                    st, b = http_get(target, config.feed_timeout_sec)
                    return st, b, "", ""
                return _conditional_http_get(
                    target,
                    config.feed_timeout_sec,
                    etag="" if via_proxy else prev_etag,
                    last_modified="" if via_proxy else prev_lm,
                )
            except urllib.error.HTTPError as exc:
                if exc.code == 304:
                    return 304, b"", prev_etag, prev_lm
                if via_proxy and exc.code in (403, 418, 429, 503) and attempt < retries:
                    sleeper(attempt * 4.0)
                    continue
                raise
            except TimeoutError:
                if attempt < retries:
                    sleeper(2.0)
                    continue
                raise
        raise RuntimeError("unreachable")

    used_proxy = use_proxy
    try:
        try:
            status_code, raw_bytes, new_etag, new_lm = _try_fetch(use_proxy)
        except urllib.error.HTTPError as exc:
            if not use_proxy and exc.code in RETRYABLE_PROXY_CODES and config.substack_proxy_url:
                used_proxy = True
                status_code, raw_bytes, new_etag, new_lm = _try_fetch(True)
            elif use_proxy and exc.code in RETRYABLE_PROXY_CODES:
                used_proxy = False
                status_code, raw_bytes, new_etag, new_lm = _try_fetch(False)
            else:
                raise
        except Exception:
            if not use_proxy and config.substack_proxy_url:
                used_proxy = True
                status_code, raw_bytes, new_etag, new_lm = _try_fetch(True)
            elif use_proxy:
                used_proxy = False
                status_code, raw_bytes, new_etag, new_lm = _try_fetch(False)
            else:
                raise

        lat_ms = int((time.perf_counter() - t0) * 1000)
        if status_code == 304:
            return FeedFetchOutcome(
                source=src,
                ok=True,
                status_label="OK 304 (unchanged)",
                http_code=304,
                used_proxy=used_proxy,
                latency_ms=lat_ms,
                entries=[],
                not_modified=True,
                etag=new_etag or prev_etag,
                last_modified=new_lm or prev_lm,
            )

        entries = parse_feed_bytes(raw_bytes, site_url, max_items=config.max_items_per_feed)
        if http_get is None and entries:
            enrich_short_open_entries_html(entries, src, timeout=min(10, config.feed_timeout_sec), max_fetches=15)
        return FeedFetchOutcome(
            source=src,
            ok=True,
            status_label=f"OK {status_code} ({len(entries)} items){' [proxy]' if used_proxy else ''}",
            http_code=status_code,
            used_proxy=used_proxy,
            latency_ms=lat_ms,
            entries=entries,
            etag=new_etag or prev_etag,
            last_modified=new_lm or prev_lm,
        )
    except urllib.error.HTTPError as exc:
        if http_get is None and exc.code in (401, 403, 406, 418, 429):
            wp_entries = _try_wordpress_rest_entries(site_url, feed_url, config.feed_timeout_sec, config.max_items_per_feed)
            if wp_entries:
                enrich_short_open_entries_html(wp_entries, src, timeout=min(10, config.feed_timeout_sec), max_fetches=4)
                lat_ms = int((time.perf_counter() - t0) * 1000)
                return FeedFetchOutcome(
                    source=src,
                    ok=True,
                    status_label=f"OK 200 ({len(wp_entries)} items) [wp-api]",
                    http_code=200,
                    used_proxy=False,
                    latency_ms=lat_ms,
                    entries=wp_entries,
                )
        lat_ms = int((time.perf_counter() - t0) * 1000)
        return FeedFetchOutcome(
            source=src,
            ok=False,
            status_label=f"HTTP {exc.code}",
            http_code=exc.code,
            used_proxy=used_proxy,
            latency_ms=lat_ms,
            entries=[],
            error=f"HTTP {exc.code}: {exc.reason}",
        )
    except Exception as exc:
        lat_ms = int((time.perf_counter() - t0) * 1000)
        return FeedFetchOutcome(
            source=src,
            ok=False,
            status_label=f"ERR {type(exc).__name__}",
            http_code=0,
            used_proxy=used_proxy,
            latency_ms=lat_ms,
            entries=[],
            error=f"{type(exc).__name__}: {str(exc)[:140]}",
        )


def fetch_feed_cohort(
    sources: list[dict],
    config: FathomConfig,
    *,
    http_get: HttpGetFn | None = None,
    sleeper: Callable[[float], None] = time.sleep,
) -> list[FeedFetchOutcome]:
    proxied = [s for s in sources if s.get("requires_proxy") or "substack.com" in s["feed_url"].lower()]
    direct = [s for s in sources if s not in proxied]

    outcomes: list[FeedFetchOutcome] = []

    if direct:
        with ThreadPoolExecutor(max_workers=config.feed_concurrency) as pool:
            futs = [pool.submit(fetch_single_feed, s, config, http_get=http_get, sleeper=sleeper) for s in direct]
            for fut in as_completed(futs):
                outcomes.append(fut.result())

    bs = config.substack_batch_size
    for idx in range(0, len(proxied), bs):
        batch = proxied[idx : idx + bs]
        with ThreadPoolExecutor(max_workers=len(batch)) as pool:
            futs = [
                pool.submit(fetch_single_feed, s, config, force_proxy=True, http_get=http_get, sleeper=sleeper)
                for s in batch
            ]
            for fut in as_completed(futs):
                outcomes.append(fut.result())
        if idx + bs < len(proxied) and config.substack_batch_delay_sec > 0:
            sleeper(config.substack_batch_delay_sec)

    return outcomes
