#!/usr/bin/env python3
"""
Live SQLite ingestor for Fathom Edition Zero (`data/fathom.db`).
Fetches:
  - Verified Tier-1 institutional feeds (`data/sources_institutional.json`)
  - Curated starter cohort from `smallweb.blog` (`blogs.json`)
  - High-signal missed Substacks (`data/substacks_candidates.json`)

Extracts clean text, numeric/artifact density, and external outbound URLs,
applies deterministic boilerplate noise filters, and indexes into FTS5.
"""

from __future__ import annotations

import hashlib
import html
import json
import os
import re
import sqlite3
import ssl
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from env_util import ROOT_DIR, load_dotenv

DB_PATH = ROOT_DIR / "data" / "fathom.db"
SMALLWEB_BLOGS = Path("/home/bebhuvan/Documents/Bhuvan/A main projects/smallweb/data/blogs.json")
INST_PATH = ROOT_DIR / "data" / "sources_institutional.json"
SUBSTACK_PATH = ROOT_DIR / "data" / "substacks_candidates.json"

UA = "Mozilla/5.0 (compatible; FathomReader/0.1; +https://smallweb.blog)"

SMALLWEB_COHORT_IDS = {
    "mostlyeconomics",
    "anticipatingtheunintended",
    "dataforindia",
    "xkdr",
    "stockviz",
    "marginalrevolution",
    "highcapacity",
    "interconnects",
    "thezvi",
    "strangeloopcanon",
    "constructionphysics",
    "ageofinvention",
    "experimentalhistory",
    "honestbroker",
    "noahpinion",
    "benedictevans",
    "simonwillison",
    "understandingai",
    "rbaldwin",
    "branko",
    "braddelong",
    "arpitrage",
}

SUBSTACK_COHORT_IDS = {
    "theindiacable",
    "thecore",
    "capitalmind",
    "takshashila-substack",
    "shrutirajagopalan",
    "suyashrai",
    "arvindsubramanian",
    "chartbook",
    "apricitas",
    "theovershoot",
    "netinterest",
    "thediff",
    "fedguy",
    "chinatalk",
    "pekingnology",
    "statecraft",
    "worksinprogress",
    "warontherocks",
    "semianalysis",
    "aheadofai",
    "asimovpress",
    "asteriskmag",
}

NOISE_TITLE_PATTERNS = [
    re.compile(r"certificate of authorisation", re.I),
    re.compile(r"auction of .*?(?:treasury bills|government stocks?|state (?:development loans|government securities))", re.I),
    re.compile(r"government stock\s*[-–:]\s*(?:full )?auction results", re.I),
    re.compile(r"\bauctions?\b", re.I),
    re.compile(r"money market operations as on", re.I),
    re.compile(r"scheduled banks'? statement", re.I),
    re.compile(r"foreign exchange turnover", re.I),
    re.compile(r"weekly statistical supplement", re.I),
    re.compile(r"underwriting auctions", re.I),
    re.compile(r"reference rate for", re.I),
    re.compile(r"result of .* auction", re.I),
    re.compile(r"tenders? invited|corrigendum|cancellation of tender", re.I),
    re.compile(r"working paper series.*table of contents", re.I),
    re.compile(r"^session \d+[a-z]?\s*:", re.I),
    re.compile(r"coming soon\.\.\.|now in store|join us at\b", re.I),
    re.compile(r"newsletter\s*[-–#]?\s*issue\s*\d+", re.I),
    re.compile(r"^(?:top links\s+\d+|reading list\b|assorted links\b|roundup\s*#?\d+)", re.I),
    re.compile(r"\b(?:prison term|murder-rape|plot to kill|convicts)\b", re.I),
]

TRACKING_PARAMS = {"utm_source", "utm_medium", "utm_campaign", "utm_term", "utm_content", "ref", "s"}


def init_db(conn: sqlite3.Connection) -> None:
    conn.executescript(
        """
        PRAGMA journal_mode=WAL;
        CREATE TABLE IF NOT EXISTS sources (
            id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            tier INTEGER NOT NULL,
            pedigree TEXT NOT NULL,
            region TEXT NOT NULL,
            beat TEXT NOT NULL,
            feed_url TEXT NOT NULL,
            last_status TEXT,
            item_count INTEGER DEFAULT 0,
            updated_at TEXT
        );
        CREATE TABLE IF NOT EXISTS items (
            id TEXT PRIMARY KEY,
            source_id TEXT NOT NULL,
            title TEXT NOT NULL,
            url TEXT NOT NULL,
            canonical_url TEXT NOT NULL,
            published_at TEXT NOT NULL,
            clean_text TEXT NOT NULL,
            char_len INTEGER NOT NULL,
            numeric_density REAL NOT NULL,
            outbound_links_json TEXT NOT NULL,
            content_hash TEXT NOT NULL,
            noise_filtered INTEGER NOT NULL DEFAULT 0,
            noise_reason TEXT DEFAULT '',
            FOREIGN KEY (source_id) REFERENCES sources(id)
        );
        CREATE VIRTUAL TABLE IF NOT EXISTS items_fts USING fts5(
            id UNINDEXED,
            source_id UNINDEXED,
            title,
            clean_text
        );
        CREATE TABLE IF NOT EXISTS embeddings_cache (
            content_hash TEXT NOT NULL,
            model TEXT NOT NULL,
            dim INTEGER NOT NULL,
            vector_json TEXT NOT NULL,
            PRIMARY KEY (content_hash, model)
        );
        CREATE TABLE IF NOT EXISTS llm_cache (
            cache_key TEXT PRIMARY KEY,
            model TEXT NOT NULL,
            response_text TEXT NOT NULL,
            created_at TEXT NOT NULL
        );
        """
    )


def canonicalize_url(url: str) -> str:
    url = url.strip().rstrip(".,);")
    if not url:
        return ""
    try:
        parts = urllib.parse.urlsplit(url)
        qs = [
            (k, v)
            for k, v in urllib.parse.parse_qsl(parts.query, keep_blank_values=False)
            if k.lower() not in TRACKING_PARAMS
        ]
        clean_q = urllib.parse.urlencode(qs)
        path = parts.path.rstrip("/") or "/"
        # Canonicalize NBER / arXiv paper URLs for stronger outbound convergence
        netloc = parts.netloc.lower()
        if "nber.org" in netloc:
            m = re.search(r"/papers/(w\d+)", path, re.I)
            if m:
                return f"https://www.nber.org/papers/{m.group(1).lower()}"
        if "arxiv.org" in netloc:
            m = re.search(r"/(?:abs|pdf)/(\d{4}\.\d{4,5})", path, re.I)
            if m:
                return f"https://arxiv.org/abs/{m.group(1)}"
        return urllib.parse.urlunsplit((parts.scheme.lower(), netloc, path, clean_q, ""))
    except Exception:
        return url


def extract_outbound_links(raw_html: str, source_host: str) -> list[str]:
    links: list[str] = []
    seen: set[str] = set()
    raw_candidates = re.findall(r'href=["\'](https?://[^"\'\s>]+)["\']', raw_html, re.I)
    raw_candidates += re.findall(r'(?<![="\'])(https?://[^\s<>"\'\)]+)', raw_html, re.I)
    for raw_u in raw_candidates:
        u = canonicalize_url(html.unescape(raw_u))
        if not u:
            continue
        host = urllib.parse.urlsplit(u).netloc.lower().lstrip("www.")
        if not host or host == source_host:
            continue
        if any(skip in host for skip in ("substackcdn.com", "w3.org", "creativecommons.org", "twitter.com", "x.com", "facebook.com", "linkedin.com", "instagram.com", "youtu.be", "gravatar.com", "stripe.com", "razorpay.com")):
            continue
        if u not in seen:
            seen.add(u)
            links.append(u)
    return links[:50]


def html_to_clean_text(raw: str) -> str:
    txt = html.unescape(raw or "")
    txt = re.sub(r"<script[^>]*>[\s\S]*?</script>", " ", txt, flags=re.I)
    txt = re.sub(r"<style[^>]*>[\s\S]*?</style>", " ", txt, flags=re.I)
    txt = re.sub(r"</(?:p|div|li|br|h\d|tr|blockquote)>", "\n", txt, flags=re.I)
    txt = re.sub(r"<[^>]+>", " ", txt)
    # Strip embedded Substack/X JSON metadata blobs & subscription boilerplate
    txt = re.sub(r'\{[^{}]*"(?:profile_image_url|publicationUsers|founding_plan_name|post_preview)"[\s\S]*$', " ", txt)
    txt = re.sub(r"(?:Subscribe now|Already a paid subscriber\?|To read the full|Razorpay|Stripe).*?(?:\n|$)", " ", txt, flags=re.I)
    txt = re.sub(r"[ \t\r\f\v]+", " ", txt)
    txt = re.sub(r"\n\s*\n+", "\n\n", txt)
    return txt.strip()


def local_tag(tag: str) -> str:
    return tag.split("}", 1)[-1].lower() if "}" in tag else tag.lower()


def parse_feed_items(xml_bytes: bytes, source_host: str) -> list[dict]:
    raw_txt = xml_bytes.decode("utf-8", errors="replace").lstrip("\ufeff \t\r\n")
    root = ET.fromstring(raw_txt)
    parsed: list[dict] = []

    # Support RSS 2.0, RSS 1.0/RDF, and Atom
    candidates = []
    for elem in root.iter():
        lt = local_tag(elem.tag)
        if lt in ("item", "entry"):
            candidates.append(elem)

    for entry in candidates[:10]:
        title = ""
        link = ""
        pub = ""
        body_parts: list[str] = []

        for child in entry:
            ct = local_tag(child.tag)
            text_val = "".join(child.itertext()).strip()
            if ct == "title" and not title:
                title = html_to_clean_text(text_val)
            elif ct == "link":
                href = child.attrib.get("href") or text_val
                rel = child.attrib.get("rel", "alternate")
                if href and (not link or rel == "alternate"):
                    link = href.strip()
            elif ct in ("pubdate", "published", "updated", "date") and not pub:
                pub = text_val
            elif ct in ("encoded", "content", "description", "summary"):
                raw_inner = ET.tostring(child, encoding="unicode", method="xml")
                # Also grab text_val in case inner HTML was escaped as entity text
                if text_val:
                    body_parts.append(text_val)
                elif raw_inner:
                    body_parts.append(raw_inner)

        raw_body = "\n".join(body_parts)
        clean_text = html_to_clean_text(raw_body)
        if not title or not link:
            continue
        outbound = extract_outbound_links(raw_body, source_host)
        parsed.append(
            {
                "title": title,
                "url": link,
                "canonical_url": canonicalize_url(link),
                "published_at": pub or "recent",
                "clean_text": clean_text[:12000],
                "outbound_links": outbound,
            }
        )
    return parsed


def check_noise(title: str, clean_text: str, tier: int = 3) -> tuple[int, str]:
    for pat in NOISE_TITLE_PATTERNS:
        if pat.search(title):
            return 1, f"boilerplate_title:{pat.pattern[:30]}"
    min_chars = 300 if tier == 1 else 450
    if len(clean_text) < min_chars:
        return 1, f"too_short:{len(clean_text)}<{min_chars}"
    return 0, ""


def compute_numeric_density(text: str) -> float:
    nums = len(re.findall(r"\b\d+(?:\.\d+)?%?", text))
    words = max(1, len(text.split()))
    return round(nums / (words / 100.0), 3)


def build_source_cohort() -> list[dict]:
    cohort: list[dict] = []

    # 1. Verified Tier-1 Institutional feeds
    inst_sources = [
        ("nber-new", "NBER Working Papers", 1, "WORKING_PAPER", "global", "macro-econ", "https://back.nber.org/rss/new.xml", False),
        ("rbi-bulletin", "RBI Monthly Bulletin", 1, "CENTRAL_BANK", "india", "india-macro", "https://rbi.org.in/Bulletin_rss.xml", False),
        ("rbi-speeches", "RBI Speeches", 1, "CENTRAL_BANK", "india", "india-macro", "https://rbi.org.in/speeches_rss.xml", False),
        ("rbi-press", "RBI Press Releases", 1, "CENTRAL_BANK", "india", "india-policy", "https://rbi.org.in/pressreleases_rss.xml", False),
        ("ecb-research", "ECB Research Bulletin", 1, "CENTRAL_BANK", "global", "central-banks", "https://www.ecb.europa.eu/rss/rbu.html", False),
        ("ecb-blog", "ECB Blog", 1, "CENTRAL_BANK", "global", "central-banks", "https://www.ecb.europa.eu/rss/blog.html", False),
        ("cepr-voxeu", "CEPR / VoxEU", 1, "THINK_TANK", "global", "econ-policy", "https://cepr.org/rss/vox-content", False),
        ("bis-wp", "BIS Working Papers", 1, "CENTRAL_BANK", "global", "central-banks", "https://www.bis.org/doclist/wppubls.rss", False),
        ("bis-speeches", "BIS Speeches", 1, "CENTRAL_BANK", "global", "central-banks", "https://www.bis.org/doclist/cbspeeches.rss", False),
        ("bruegel", "Bruegel", 1, "THINK_TANK", "global", "econ-policy", "https://www.bruegel.org/rss.xml", False),
        ("icrier", "ICRIER", 1, "THINK_TANK", "india", "india-policy", "https://icrier.org/feed/", False),
        ("repec-nep-dev", "RePEc Development (NEP-DEV)", 1, "WORKING_PAPER", "global", "development", "https://nep.repec.org/rss/nep-dev.rss.xml", False),
        ("repec-nep-int", "RePEc International Trade (NEP-INT)", 1, "WORKING_PAPER", "global", "trade", "https://nep.repec.org/rss/nep-int.rss.xml", False),
        ("repec-nep-cba", "RePEc Central Banking (NEP-CBA)", 1, "WORKING_PAPER", "global", "central-banks", "https://nep.repec.org/rss/nep-cba.rss.xml", False),
    ]
    for sid, name, tier, ped, reg, beat, url, proxy in inst_sources:
        cohort.append({
            "id": sid, "name": name, "tier": tier, "pedigree": ped,
            "region": reg, "beat": beat, "feed_url": url, "requires_proxy": proxy,
        })

    # 2. Smallweb curated starter cohort
    if SMALLWEB_BLOGS.exists():
        sw = json.loads(SMALLWEB_BLOGS.read_text(encoding="utf-8")).get("blogs", [])
        for b in sw:
            if b["id"] in SMALLWEB_COHORT_IDS:
                cats = b.get("categories", ["culture"])
                reg = "india" if b["id"] in {"mostlyeconomics", "anticipatingtheunintended", "dataforindia", "xkdr", "stockviz"} else "global"
                cohort.append({
                    "id": f"sw-{b['id']}",
                    "name": b["name"],
                    "tier": 3,
                    "pedigree": "INDIE_BLOG",
                    "region": reg,
                    "beat": cats[0],
                    "feed_url": b["feed"],
                    "requires_proxy": bool(b.get("proxy")) or ("substack.com" in b.get("feed", "")),
                })

    # 3. Missed high-signal Substacks cohort
    if SUBSTACK_PATH.exists():
        cands = json.loads(SUBSTACK_PATH.read_text(encoding="utf-8")).get("candidates", [])
        for c in cands:
            if c["id"] in SUBSTACK_COHORT_IDS:
                reg = "india" if c["beat"].startswith("india") else "global"
                tier = 2 if c["id"] in {"thecore", "semianalysis", "apricitas", "theovershoot", "chinatalk", "pekingnology", "warontherocks", "worksinprogress", "statecraft"} else 3
                ped = "ANALYST_DESK" if tier == 2 else "INDIE_ESSAY"
                cohort.append({
                    "id": f"sub-{c['id']}",
                    "name": c["name"],
                    "tier": tier,
                    "pedigree": ped,
                    "region": reg,
                    "beat": c["beat"],
                    "feed_url": c["feed"],
                    "requires_proxy": bool(c.get("requires_proxy")),
                })

    return cohort


def fetch_one_feed(src: dict, proxy_url: str) -> tuple[dict, str, list[dict]]:
    ctx = ssl.create_default_context()
    target = src["feed_url"]
    if proxy_url and src.get("requires_proxy"):
        sep = "&" if "?" in proxy_url else "?"
        target = f"{proxy_url.rstrip('/')}/fetch-rss{sep}url={urllib.parse.quote(src['feed_url'], safe='')}"

    req = urllib.request.Request(
        target,
        headers={
            "User-Agent": UA,
            "Accept": "application/rss+xml, application/atom+xml, application/xml, text/xml;q=0.9, */*;q=0.5",
        },
    )
    host = urllib.parse.urlsplit(src["feed_url"]).netloc.lower().lstrip("www.")
    try:
        with urllib.request.urlopen(req, timeout=14, context=ctx) as resp:
            raw = resp.read(1_500_000)
            items = parse_feed_items(raw, host)
            return src, f"OK {resp.status} ({len(items)} items)", items
    except urllib.error.HTTPError as exc:
        return src, f"HTTP {exc.code}", []
    except Exception as exc:
        return src, f"ERR {type(exc).__name__}: {str(exc)[:60]}", []


def main() -> int:
    load_dotenv()
    proxy_url = os.environ.get("SUBSTACK_PROXY_URL", "").strip()
    cohort = build_source_cohort()

    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    init_db(conn)

    # Clear FTS and refresh items cleanly for Edition Zero snapshot while preserving caches
    conn.execute("DELETE FROM items_fts")
    conn.execute("DELETE FROM items")

    print(f"Ingesting {len(cohort)} curated feeds (proxy={'ON' if proxy_url else 'direct'}) ...")
    ok_feeds = 0
    total_items = 0
    kept_items = 0
    now_iso = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())

    with ThreadPoolExecutor(max_workers=8) as pool:
        futs = [pool.submit(fetch_one_feed, src, proxy_url) for src in cohort]
        for fut in as_completed(futs):
            src, status, items = fut.result()
            if status.startswith("OK") and items:
                ok_feeds += 1
            conn.execute(
                """
                INSERT OR REPLACE INTO sources(id, name, tier, pedigree, region, beat, feed_url, last_status, item_count, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (src["id"], src["name"], src["tier"], src["pedigree"], src["region"], src["beat"], src["feed_url"], status, len(items), now_iso),
            )
            for it in items:
                total_items += 1
                item_id = hashlib.sha256(f"{src['id']}|{it['canonical_url']}".encode()).hexdigest()[:16]
                content_hash = hashlib.sha256(f"{it['title']}\n{it['clean_text'][:4000]}".encode()).hexdigest()
                noise, reason = check_noise(it["title"], it["clean_text"], src["tier"])
                if not noise:
                    kept_items += 1
                num_dens = compute_numeric_density(it["clean_text"])
                conn.execute(
                    """
                    INSERT OR REPLACE INTO items(
                        id, source_id, title, url, canonical_url, published_at, clean_text,
                        char_len, numeric_density, outbound_links_json, content_hash, noise_filtered, noise_reason
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        item_id,
                        src["id"],
                        it["title"],
                        it["url"],
                        it["canonical_url"],
                        it["published_at"],
                        it["clean_text"],
                        len(it["clean_text"]),
                        num_dens,
                        json.dumps(it["outbound_links"]),
                        content_hash,
                        noise,
                        reason,
                    ),
                )
                if not noise:
                    conn.execute(
                        "INSERT INTO items_fts(id, source_id, title, clean_text) VALUES (?, ?, ?, ?)",
                        (item_id, src["id"], it["title"], it["clean_text"]),
                    )
            if not status.startswith("OK"):
                print(f"  [WARN] {src['id']}: {status}")

    conn.commit()
    print(f"Ingest complete: {ok_feeds}/{len(cohort)} feeds yielded items | total={total_items} | kept_non_noise={kept_items} | DB={DB_PATH}")
    return 0 if ok_feeds >= 15 else 1


if __name__ == "__main__":
    sys.exit(main())
