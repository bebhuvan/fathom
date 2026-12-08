"""URL canonicalization, academic identifier extraction, and outbound citation link discovery."""

from __future__ import annotations

import html
import re
import urllib.parse

TRACKING_PARAMS = {
    "utm_source",
    "utm_medium",
    "utm_campaign",
    "utm_term",
    "utm_content",
    "utm_id",
    "utm_reader",
    "utm_source_platform",
    "utm_marketing_tactic",
    "utm_pubref",
    "gclid",
    "fbclid",
    "mc_cid",
    "mc_eid",
    "ref",
    "ref_src",
    "source",
    "sourceid",
    "_hsenc",
    "_hsmi",
    "mkt_tok",
    "s",
}

SKIP_OUTBOUND_HOSTS = (
    "substackcdn.com",
    "w3.org",
    "creativecommons.org",
    "twitter.com",
    "x.com",
    "facebook.com",
    "linkedin.com",
    "instagram.com",
    "reddit.com",
    "t.me",
    "telegram.me",
    "wa.me",
    "api.whatsapp.com",
    "pinterest.com",
    "youtu.be",
    "gravatar.com",
    "fonts.gstatic.com",
    "fonts.googleapis.com",
    "gettyimages.com",
    "stripe.com",
    "razorpay.com",
    "google.com/preferences",
    "news.google.com",
    "mailto:",
)

STATIC_ASSET_EXT_RE = re.compile(
    r"\.(?:png|jpe?g|gif|webp|avif|svg|ico|woff2?|ttf|eot|otf|css|js|mp3|mp4|m4a|wav)(?:$|\?)",
    re.I,
)


def normalize_host(url: str) -> str:
    try:
        host = urllib.parse.urlsplit(url).netloc.lower()
        return host[4:] if host.startswith("www.") else host
    except Exception:
        return ""


def canonicalize_url(raw_url: str, base_url: str = "") -> str:
    cleaned = (raw_url or "").strip().rstrip(".,);>")
    if not cleaned:
        return ""
    try:
        resolved = urllib.parse.urljoin(base_url, cleaned) if base_url else cleaned
        parts = urllib.parse.urlsplit(resolved)
        if parts.scheme.lower() not in ("http", "https") or not parts.netloc:
            return cleaned
        qs = [
            (k, v)
            for k, v in urllib.parse.parse_qsl(parts.query, keep_blank_values=False)
            if not k.lower().startswith("utm_") and k.lower() not in TRACKING_PARAMS
        ]
        clean_query = urllib.parse.urlencode(qs)
        path = parts.path.rstrip("/") or "/"
        netloc = parts.netloc.lower()

        # Canonicalize academic working paper URLs so blogs & RSS converge on identical keys
        if "nber.org" in netloc:
            m = re.search(r"/(?:papers|working_papers)/(w\d+)", path, re.I)
            if m:
                return f"https://www.nber.org/papers/{m.group(1).lower()}"
        if "arxiv.org" in netloc:
            m = re.search(r"/(?:abs|pdf)/(\d{4}\.\d{4,5})", path, re.I)
            if m:
                return f"https://arxiv.org/abs/{m.group(1)}"

        return urllib.parse.urlunsplit((parts.scheme.lower(), netloc, path, clean_query, ""))
    except Exception:
        return cleaned


def extract_doi(text_or_url: str) -> str:
    """Extract canonical lowercase DOI (`10.xxxx/...`) if present."""
    m = re.search(r"\b(10\.\d{4,9}/[-._;()/:A-Za-z0-9]+)", text_or_url or "")
    if not m:
        return ""
    return m.group(1).rstrip(".,;)]}>\"'").lower()


def extract_nber_id(url_or_text: str) -> str:
    m = re.search(r"nber\.org/(?:papers|system/files/working_papers)/(w\d{4,6})\b", url_or_text or "", re.I)
    if m:
        return m.group(1).lower()
    m2 = re.search(r"\b10\.3386/(w\d{4,6})\b", url_or_text or "", re.I)
    return m2.group(1).lower() if m2 else ""


def extract_arxiv_id(url_or_text: str) -> str:
    m = re.search(r"arxiv\.org/(?:abs|pdf)/(\d{4}\.\d{4,5})", url_or_text or "", re.I)
    return m.group(1) if m else ""


def extract_outbound_links(raw_html: str, source_url: str) -> list[str]:
    source_host = normalize_host(source_url)
    candidates = re.findall(r'href=["\'](https?://[^"\'\s<>\\{}]+)["\']', raw_html or "", re.I)
    candidates += re.findall(r'(?<![="\'])(https?://[^\s<>"\'\)\]\\{}]+)', raw_html or "", re.I)

    out: list[str] = []
    seen: set[str] = set()
    for raw_u in candidates:
        cleaned_u = html.unescape(raw_u)
        for sep in ('"', "\\", "{", "}"):
            if sep in cleaned_u:
                cleaned_u = cleaned_u.split(sep, 1)[0]
        u = canonicalize_url(cleaned_u)
        if not u:
            continue
        host = normalize_host(u)
        if not host or (source_host and (host == source_host or host.endswith(f".{source_host}"))):
            continue
        if any(skip in host for skip in SKIP_OUTBOUND_HOSTS):
            continue
        if host == "substack.com" or STATIC_ASSET_EXT_RE.search(u):
            continue
        if u not in seen:
            seen.add(u)
            out.append(u)
    return out[:60]
