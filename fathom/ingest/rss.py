"""
Tolerant 3-layer RSS/Atom/RDF parser, conditional ETag/Last-Modified caching,
XML-entity guard, SSRF-safe HTTP transport, and split-lane Cloudflare-proxied feed fetcher.
"""

from __future__ import annotations

import html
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

RETRYABLE_PROXY_CODES = {401, 403, 408, 425, 429, 500, 502, 503, 504}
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
            )
        )
    return entries


def parse_feed_bytes(xml_bytes: bytes, source_url: str = "", max_items: int = 15) -> list[RawFeedEntry]:
    """
    3-stage tolerant feed parser:
      1. DTD-safe XML decode (respecting XML encoding header when ISO-8859-1 / windows-1252) + `ET.fromstring`
      2. Sanitized XML (`sanitize_broken_xml`) + `ET.fromstring`
      3. `feedparser.parse(xml_bytes)` raw-bytes tolerant recovery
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
            )
        )
    return entries


def build_proxied_url(proxy_endpoint: str, feed_url: str) -> str:
    sep = "&" if "?" in proxy_endpoint else "?"
    return f"{proxy_endpoint}{sep}url={urllib.parse.quote(feed_url, safe='')}"


HttpGetFn = Callable[[str, int], tuple[int, bytes]]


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
                if via_proxy and exc.code in (403, 429) and attempt < retries:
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
