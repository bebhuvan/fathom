"""
Historical Techmeme & Hacker News source discovery script for Fathom.

Mines:
1. Techmeme's current RSS feed (`https://www.techmeme.com/feed.xml`) plus historical
   HTML archive snapshots (`https://www.techmeme.com/YYMMDD/h1800`) across ~28 dates
   over the last 8 months.
2. Hacker News high-signal stories (`points > 250` over the last 18 months via Algolia API)
   plus `https://hnrss.org/best`.

Filters out domains already present in `data/sources.json` (across all statuses) and
generic platforms/mega-wires, auto-discovers RSS/Atom feed URLs for top novel candidates,
and writes a ranked report to `data/radar_discovery_report.json`.
"""

from __future__ import annotations

import concurrent.futures
import json
import re
import ssl
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urljoin, urlparse

ROOT = Path(__file__).resolve().parent.parent
SOURCES_PATH = ROOT / "data" / "sources.json"
REPORT_PATH = ROOT / "data" / "radar_discovery_report.json"

USER_AGENT = "FathomReader/0.2 (+https://fathom.bebhuvan.com)"
TIMEOUT_SEC = 6
SSL_CTX = ssl.create_default_context()

GENERIC_OR_MEGA_DOMAINS = {
    "github.com",
    "gist.github.com",
    "raw.githubusercontent.com",
    "youtube.com",
    "youtu.be",
    "twitter.com",
    "x.com",
    "reddit.com",
    "old.reddit.com",
    "en.wikipedia.org",
    "wikipedia.org",
    "arxiv.org",
    "news.ycombinator.com",
    "bloomberg.com",
    "reuters.com",
    "nytimes.com",
    "wsj.com",
    "ft.com",
    "theguardian.com",
    "washingtonpost.com",
    "bbc.com",
    "bbc.co.uk",
    "cnbc.com",
    "theverge.com",
    "techcrunch.com",
    "arstechnica.com",
    "wired.com",
    "theregister.com",
    "forbes.com",
    "businessinsider.com",
    "cnn.com",
    "apnews.com",
    "npr.org",
    "nbcnews.com",
    "axios.com",
    "semafor.com",
    "politico.com",
    "engadget.com",
    "zdnet.com",
    "cnet.com",
    "mashable.com",
    "venturebeat.com",
    "fortune.com",
    "time.com",
    "medium.com",
    "substack.com",
    "archive.is",
    "archive.ph",
    "archive.org",
    "web.archive.org",
    "huggingface.co",
    "docs.google.com",
    "drive.google.com",
    "bsky.app",
    "mastodon.social",
    "linkedin.com",
    "threads.net",
    "instagram.com",
    "facebook.com",
    "tiktok.com",
    "theatlantic.com",
    "newyorker.com",
    "economist.com",
    "nature.com",
    "science.org",
    "technologyreview.com",
    "404media.co",
    "lwn.net",
    "stratechery.com",
    "simonwillison.net",
    "jvns.ca",
    "antirez.com",
    "danluu.com",
    "paulgraham.com",
    "pluralistic.net",
    "blog.cloudflare.com",
    "tailscale.com",
    "fly.io",
    "duckdb.org",
    "signal.org",
    "schneier.com",
    "righto.com",
    "techmeme.com",
    "mediagazer.com",
    "memeorandum.com",
    "feeds.feedburner.com",
    "examplepost.com",
    "apple.com",
    "apps.apple.com",
    "play.google.com",
    "store.steampowered.com",
    "amazon.com",
    "wsj.net",
    "t.co",
    "bit.ly",
    "youtu.be",
    "en.m.wikipedia.org",
    "w3.org",
    "purl.org",
    "schema.org",
}


def norm_domain(url: str) -> str:
    try:
        host = urlparse(url).netloc.lower()
    except Exception:
        return ""
    host = host.split(":", 1)[0]
    if host.startswith("www."):
        host = host[4:]
    return host


def fetch_text(url: str, timeout: int = TIMEOUT_SEC) -> tuple[int, str, str]:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=SSL_CTX) as resp:
            raw = resp.read(1_500_000)
            return resp.status, raw.decode("utf-8", "ignore"), resp.geturl()
    except urllib.error.HTTPError as exc:
        return exc.code, "", url
    except Exception:
        return 0, "", url


def load_existing_domains() -> set[str]:
    data = json.loads(SOURCES_PATH.read_text(encoding="utf-8"))
    domains: set[str] = set()
    for src in data.get("sources", []):
        for key in ("site_url", "feed_url"):
            u = str(src.get(key) or "")
            if u.startswith("http"):
                d = norm_domain(u)
                if d:
                    domains.add(d)
    return domains


def mine_techmeme() -> tuple[Counter[str], dict[str, list[dict]]]:
    counts: Counter[str] = Counter()
    examples: dict[str, list[dict]] = defaultdict(list)

    # 1. Current Techmeme RSS
    status, rss_xml, _ = fetch_text("https://www.techmeme.com/feed.xml")
    if status == 200 and rss_xml:
        for href, title in re.findall(
            r'<a[^>]+href="(https?://[^"]+)"[^>]*>([^<]{4,120})</a>',
            rss_xml,
            re.I,
        ):
            d = norm_domain(href)
            if not d or "techmeme.com" in d or d in GENERIC_OR_MEGA_DOMAINS:
                continue
            counts[d] += 1
            if len(examples[d]) < 3:
                examples[d].append({"title": title.strip()[:100], "url": href, "source": "techmeme_rss"})

    # 2. Historical snapshots across the last ~8.5 months (every 9 days)
    now = datetime.now(timezone.utc)
    dates: list[str] = []
    for days_ago in range(2, 265, 9):
        dt = now - timedelta(days=days_ago)
        dates.append(dt.strftime("%y%m%d"))

    def _fetch_snap(dt_str: str) -> tuple[str, str]:
        url = f"https://www.techmeme.com/{dt_str}/h1800"
        st, body, _ = fetch_text(url)
        return dt_str, body if st == 200 else ""

    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        for dt_str, body in pool.map(_fetch_snap, dates):
            if not body:
                continue
            # Match main headline links (class="ourh") and discussion/related links
            seen_on_page: set[str] = set()
            matches = re.findall(
                r'<a\b[^>]*href="(https?://[^"]+)"[^>]*>([^<]{6,120})</a>',
                body,
                re.I,
            )
            for href, title in matches:
                d = norm_domain(href)
                if not d or "techmeme.com" in d or "mediagazer.com" in d or "memeorandum.com" in d:
                    continue
                if any(bad in href for bad in ("/intent/", "examplepost.com", "feedburner.com")):
                    continue
                if d in GENERIC_OR_MEGA_DOMAINS:
                    continue
                key = f"{dt_str}:{href}"
                if key in seen_on_page:
                    continue
                seen_on_page.add(key)
                counts[d] += 1
                if len(examples[d]) < 3:
                    examples[d].append({"title": title.strip()[:100], "url": href, "date": dt_str})

    return counts, examples


def mine_hacker_news() -> tuple[Counter[str], dict[str, list[dict]]]:
    counts: Counter[str] = Counter()
    examples: dict[str, list[dict]] = defaultdict(list)
    seen_urls: set[str] = set()

    since_ts = int(time.time()) - 540 * 86400

    def _fetch_algolia(page: int) -> list[dict]:
        url = (
            "https://hn.algolia.com/api/v1/search"
            f"?tags=story&numericFilters=points>250,created_at_i>{since_ts}&hitsPerPage=100&page={page}"
        )
        st, body, _ = fetch_text(url, timeout=8)
        if st != 200 or not body:
            return []
        try:
            return json.loads(body).get("hits", [])
        except Exception:
            return []

    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        for hits in pool.map(_fetch_algolia, range(12)):
            for h in hits:
                u = str(h.get("url") or "")
                if not u.startswith("http") or u in seen_urls:
                    continue
                seen_urls.add(u)
                d = norm_domain(u)
                if not d or d in GENERIC_OR_MEGA_DOMAINS:
                    continue
                counts[d] += 1
                if len(examples[d]) < 3:
                    examples[d].append(
                        {
                            "title": str(h.get("title") or "")[:100],
                            "url": u,
                            "points": int(h.get("points") or 0),
                        }
                    )

    # Also check hnrss.org/best
    st, best_xml, _ = fetch_text("https://hnrss.org/best")
    if st == 200 and best_xml:
        for link in re.findall(r"<link>(https?://[^<]+)</link>", best_xml):
            if "news.ycombinator.com" in link or "hnrss.org" in link or link in seen_urls:
                continue
            seen_urls.add(link)
            d = norm_domain(link)
            if not d or d in GENERIC_OR_MEGA_DOMAINS:
                continue
            counts[d] += 1
            if len(examples[d]) < 3:
                examples[d].append({"title": "(hnrss best)", "url": link, "points": 0})

    return counts, examples


def discover_feed(domain: str) -> str:
    base = f"https://{domain}"
    st, body, final_url = fetch_text(base, timeout=6)
    if st == 200 and body:
        # Look for <link rel="alternate" type="application/rss+xml|atom+xml">
        for tag in re.findall(r"<link\b[^>]+>", body, re.I):
            if re.search(r'rel=["\']?alternate', tag, re.I) and re.search(
                r'application/(?:rss|atom)\+xml', tag, re.I
            ):
                m = re.search(r'href=["\']([^"\']+)["\']', tag, re.I)
                if m:
                    cand = urljoin(final_url or base, m.group(1).strip())
                    cst, cbody, _ = fetch_text(cand, timeout=6)
                    if cst == 200 and any(t in cbody.lower() for t in ("<rss", "<feed", "<rdf", "<channel")):
                        return cand

    for path in ("/feed", "/feed/", "/rss.xml", "/atom.xml", "/index.xml", "/feed.xml", "/blog/rss.xml", "/blog/feed"):
        cand = urljoin(base, path)
        cst, cbody, _ = fetch_text(cand, timeout=5)
        if cst == 200 and any(t in cbody.lower() for t in ("<rss", "<feed", "<rdf", "<channel")):
            return cand

    return ""


def main() -> int:
    existing = load_existing_domains()
    print(f"Loaded {len(existing)} existing domains from {SOURCES_PATH}")

    tm_counts, tm_examples = mine_techmeme()
    print(f"Techmeme mined: {len(tm_counts)} distinct non-mega domains")

    hn_counts, hn_examples = mine_hacker_news()
    print(f"Hacker News mined: {len(hn_counts)} distinct non-mega domains")

    # Combine novel domains (not already in data/sources.json)
    novel_tm = [(d, c) for d, c in tm_counts.most_common() if d not in existing and c >= 2][:40]
    novel_hn = [(d, c) for d, c in hn_counts.most_common() if d not in existing and c >= 2][:50]

    # Probe RSS feeds for the top novel domains from both lists
    probe_domains = list(dict.fromkeys([d for d, _ in novel_tm[:30]] + [d for d, _ in novel_hn[:35]]))
    print(f"Auto-discovering RSS/Atom feeds for {len(probe_domains)} top novel domains...")

    discovered_feeds: dict[str, str] = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
        future_map = {pool.submit(discover_feed, d): d for d in probe_domains}
        for fut in concurrent.futures.as_completed(future_map):
            d = future_map[fut]
            try:
                discovered_feeds[d] = fut.result()
            except Exception:
                discovered_feeds[d] = ""

    report = {
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "existing_domain_count": len(existing),
        "techmeme_novel": [
            {
                "domain": d,
                "hits": c,
                "feed_url": discovered_feeds.get(d, ""),
                "examples": tm_examples[d],
            }
            for d, c in novel_tm
        ],
        "hn_novel": [
            {
                "domain": d,
                "hits": c,
                "feed_url": discovered_feeds.get(d, ""),
                "examples": hn_examples[d],
            }
            for d, c in novel_hn
        ],
    }

    REPORT_PATH.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Wrote {REPORT_PATH}")

    print("\n=== TOP NOVEL TECHMEME DOMAINS WITH DISCOVERED FEEDS ===")
    for row in report["techmeme_novel"]:
        if row["feed_url"]:
            print(f"  {row['hits']:3d} | {row['domain']:34s} | {row['feed_url']}")

    print("\n=== TOP NOVEL HN DOMAINS WITH DISCOVERED FEEDS ===")
    for row in report["hn_novel"]:
        if row["feed_url"]:
            print(f"  {row['hits']:3d} | {row['domain']:34s} | {row['feed_url']}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
