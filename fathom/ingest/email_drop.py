"""
Sanctioned Email-to-JSON Dropzone Ingestor (`data/email_drop/*.json`) + Remote Worker Pull/Ack Client.

Security guarantees:
  - Enforces `email-` namespace prefix on every `source_id` so drops can never overwrite `rbi-press` / `nber-new`.
  - Validates `url` and `pdf_url` via `is_safe_public_http_url` (blocking loopback/private/metadata SSRF).
  - Optionally drains Cloudflare R2 via `/pull` + `/ack` when `FATHOM_EMAIL_WORKER_URL` & `FATHOM_INGEST_TOKEN` are set.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import urllib.request
from pathlib import Path

from fathom.config import FathomConfig
from fathom.ingest.net_guard import is_safe_public_http_url, safe_urlopen
from fathom.ingest.rss import html_to_text_and_tail
from fathom.ingest.urls import canonicalize_url, extract_doi, extract_outbound_links


def sync_remote_email_worker_drops(config: FathomConfig) -> int:
    """Pull queued newsletter JSON drops from `workers/email_ingest` if configured in environment."""
    worker_url = (os.environ.get("FATHOM_EMAIL_WORKER_URL") or "").strip().rstrip("/")
    token = (os.environ.get("FATHOM_INGEST_TOKEN") or "").strip()
    if not worker_url or not token or not is_safe_public_http_url(worker_url):
        return 0

    drop_dir = config.root_dir / "data" / "email_drop"
    drop_dir.mkdir(parents=True, exist_ok=True)
    headers = {"Authorization": f"Bearer {token}", "Accept": "application/json"}
    try:
        req = urllib.request.Request(f"{worker_url}/pull", headers=headers, method="GET")
        with safe_urlopen(req, timeout=20) as resp:
            data = json.loads(resp.read(5_000_000).decode("utf-8"))
    except Exception:
        return 0

    drops = data.get("drops") if isinstance(data, dict) else []
    if not isinstance(drops, list) or not drops:
        return 0

    acked_keys: list[str] = []
    for item in drops:
        if not isinstance(item, dict) or not item.get("key") or not isinstance(item.get("payload"), dict):
            continue
        safe_name = re.sub(r"[^A-Za-z0-9._-]", "_", str(item["key"]))
        (drop_dir / safe_name).write_text(json.dumps(item["payload"]), encoding="utf-8")
        acked_keys.append(str(item["key"]))

    if acked_keys:
        try:
            ack_req = urllib.request.Request(
                f"{worker_url}/ack",
                data=json.dumps({"keys": acked_keys}).encode("utf-8"),
                headers={**headers, "Content-Type": "application/json"},
                method="POST",
            )
            with safe_urlopen(ack_req, timeout=15):
                pass
        except Exception:
            pass
    return len(acked_keys)


def load_email_drop_entries(config: FathomConfig, archive_processed: bool = True) -> list[dict]:
    """Scan `data/email_drop/*.json` and return sanitized, `email-*`-namespaced source+entry records."""
    sync_remote_email_worker_drops(config)
    drop_dir = config.root_dir / "data" / "email_drop"
    if not drop_dir.exists():
        return []

    processed_dir = drop_dir / "processed"
    records: list[dict] = []

    for jf in sorted(drop_dir.glob("*.json")):
        try:
            payload = json.loads(jf.read_text(encoding="utf-8"))
        except Exception:
            continue
        items = payload.get("items") if isinstance(payload, dict) else None
        if items is None and isinstance(payload, dict) and payload.get("url") and payload.get("title"):
            items = [payload]
        if not isinstance(items, list):
            continue

        for raw in items:
            if not isinstance(raw, dict):
                continue
            url = str(raw.get("url") or "").strip()
            title = str(raw.get("title") or "").strip()
            if not url or not title or not is_safe_public_http_url(url):
                continue

            raw_sid = re.sub(r"[^a-z0-9_-]", "", str(raw.get("source_id") or "thinktank").lower()) or "thinktank"
            source_id = raw_sid if raw_sid.startswith("email-") else f"email-{raw_sid}"
            source_name = str(raw.get("source_name") or "Institutional Newsletter").strip()[:80]
            raw_html = str(raw.get("html") or raw.get("text") or "")
            clean_text, raw_tail = html_to_text_and_tail(raw_html)
            outbound = extract_outbound_links(raw_html, url)
            doi = str(raw.get("doi") or extract_doi(f"{url} {raw_html[:1500]}"))

            raw_pdf = str(raw.get("pdf_url") or "").strip()
            pdf_url = raw_pdf if is_safe_public_http_url(raw_pdf) else ""

            records.append(
                {
                    "source": {
                        "id": source_id,
                        "name": source_name,
                        "tier": min(3, max(1, int(raw.get("tier", 1)))),
                        "pedigree": str(raw.get("pedigree") or "THINK_TANK"),
                        "region": str(raw.get("region") or "global"),
                        "beat": str(raw.get("beat") or "econ-policy"),
                        "feed_url": f"email:{source_id}",
                        "site_url": str(raw.get("site_url") or url),
                        "requires_proxy": False,
                        "expects_pdf": bool(raw.get("expects_pdf", bool(pdf_url))),
                        "known_paywall_mode": str(raw.get("known_paywall_mode") or "always_open"),
                    },
                    "title": title,
                    "url": url,
                    "canonical_url": canonicalize_url(url),
                    "doi": doi,
                    "raw_published": str(raw.get("published_at") or ""),
                    "clean_text": clean_text[:18000],
                    "raw_tail_text": raw_tail,
                    "outbound_links": outbound,
                    "pdf_enclosure_url": pdf_url,
                }
            )

        if archive_processed:
            processed_dir.mkdir(parents=True, exist_ok=True)
            shutil.move(str(jf), str(processed_dir / jf.name))

    return records
