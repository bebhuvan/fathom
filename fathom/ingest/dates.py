"""
Resilient publication date resolution ported & extended from `smallweb/scripts/lib/fetch/dates.js`.

Defends against three common RSS bugs:
  1. Archive posts re-emitted with today's feed rebuild date -> overridden by URL-slug date (`/2024/05/12/`).
  2. Future-dated broken timestamps (`> max_future_days`) -> falls back to inferred or existing DB date.
  3. Diverse date strings (RFC-2822, ISO-8601, YYYY-MM-DD, RDF `dc:date`).
"""

from __future__ import annotations

import email.utils
import re
from datetime import datetime, timezone

from fathom.ingest.urls import normalize_host


def parse_any_datetime(raw: str | None) -> datetime | None:
    val = (raw or "").strip()
    if not val:
        return None

    # 1. Try ISO-8601 variants
    iso_cand = val.replace("Z", "+00:00")
    try:
        dt = datetime.fromisoformat(iso_cand)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except ValueError:
        pass

    # 2. Try RFC-2822 (standard RSS pubDate, including GMT/UT/+0000 or tz-naive)
    try:
        dt = email.utils.parsedate_to_datetime(val)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except Exception:
        pass

    # 3. Try common date-only prefix `YYYY-MM-DD` or `DD Mon YYYY`
    m = re.match(r"^(\d{4})-(\d{1,2})-(\d{1,2})", val)
    if m:
        try:
            return datetime(int(m.group(1)), int(m.group(2)), int(m.group(3)), tzinfo=timezone.utc)
        except ValueError:
            return None
    return None


def infer_date_from_url(url: str) -> datetime | None:
    if not url:
        return None
    m = re.search(r"/((?:19|20)\d{2})[/-](0[1-9]|1[0-2])[/-](0[1-9]|[12]\d|3[01])(?:/|-|\.|$)", url)
    if m:
        try:
            return datetime(int(m.group(1)), int(m.group(2)), int(m.group(3)), tzinfo=timezone.utc)
        except ValueError:
            return None
    return None


def _hosts_match(a: str, b: str) -> bool:
    if not a or not b:
        return False
    return a == b or a.endswith(f".{b}") or b.endswith(f".{a}")


def resolve_item_date(
    raw_pub_date: str | None,
    item_url: str,
    source_url: str,
    *,
    existing_iso: str | None = None,
    now_dt: datetime | None = None,
    max_future_days: int = 2,
    recent_primary_days: int = 7,
    inferred_diff_days: int = 30,
) -> tuple[str, int]:
    """Return `(utc_iso_8601, unix_epoch_seconds)`."""
    now = now_dt or datetime.now(timezone.utc)
    max_future_sec = max_future_days * 86400

    primary_dt = parse_any_datetime(raw_pub_date)
    existing_dt = parse_any_datetime(existing_iso)

    inferred_dt = None
    if _hosts_match(normalize_host(source_url), normalize_host(item_url)) or not source_url:
        inferred_dt = infer_date_from_url(item_url)

    def _valid(d: datetime | None) -> bool:
        return d is not None and (d.timestamp() - now.timestamp()) <= max_future_sec

    primary_ok = _valid(primary_dt)
    inferred_ok = _valid(inferred_dt)
    existing_ok = _valid(existing_dt)

    # Override recent primary rebuild timestamp if URL clearly points to an older archive post
    if primary_ok and inferred_ok and primary_dt and inferred_dt:
        if inferred_dt < primary_dt:
            diff_d = (primary_dt - inferred_dt).total_seconds() / 86400.0
            age_d = abs((now - primary_dt).total_seconds()) / 86400.0
            if diff_d >= inferred_diff_days and age_d <= recent_primary_days:
                return inferred_dt.strftime("%Y-%m-%dT%H:%M:%SZ"), int(inferred_dt.timestamp())

    chosen = (
        (primary_dt if primary_ok else None)
        or (inferred_dt if inferred_ok else None)
        or (existing_dt if existing_ok else None)
        or now
    )
    return chosen.strftime("%Y-%m-%dT%H:%M:%SZ"), int(chosen.timestamp())
