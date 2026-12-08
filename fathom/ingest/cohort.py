"""
Declarative Three-Speed Source Registry Loader, Rubric Validator, & SQLite Sync (`fathom/ingest/cohort.py`).

Single source of truth: `data/sources.json` (schema_version = 2).
Replaces hardcoded Python lists and external `smallweb/data/blogs.json` runtime coupling.
"""

from __future__ import annotations

import json
import re
import sqlite3
import time
from pathlib import Path

from fathom.catalogue import CATALOGUE_CLASSES, provenance_for_pedigree
from fathom.config import FathomConfig
from fathom.models import IngestKind, SourceFormatKind, SourceSpeed, SourceStatus

VALID_REGIONS = {"india", "china-asia", "us-eu", "global"}
VALID_PAYWALL_MODES = {"always_open", "freemium", "hard_paywall", "auto"}
VALID_PEDIGREES = {
    "CENTRAL_BANK",
    "PUBLIC_INSTITUTION",
    "STATISTICAL_AGENCY",
    "ACADEMIC_JOURNAL",
    "WORKING_PAPER",
    "THINK_TANK",
    "ANALYST_DESK",
    "NEWS_WIRE",
    "INDIE_BLOG",
    "INDIE_ESSAY",
    "MICROBLOG_RADAR",
}
VALID_WEB_PROVENANCE_KINDS = {"institution", "research", "analyst", "writer", "essayist"}
SOURCE_ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]*$")


def _registry_path(config: FathomConfig | None = None) -> Path:
    cfg = config or FathomConfig()
    return cfg.sources_registry_path


def load_source_registry(
    config: FathomConfig | None = None,
    *,
    include_inactive: bool = False,
) -> list[dict]:
    """Load sources from `data/sources.json`, defaulting to `status == 'active'` only."""
    path = _registry_path(config)
    if not path.exists():
        return []
    payload = json.loads(path.read_text(encoding="utf-8"))
    raw_sources = payload.get("sources") or []
    out: list[dict] = []
    for raw in raw_sources:
        if not isinstance(raw, dict):
            continue
        status = str(raw.get("status") or SourceStatus.ACTIVE.value).lower()
        if not include_inactive and status != SourceStatus.ACTIVE.value:
            continue
        item = dict(raw)
        item["status"] = status
        item.setdefault("ingest_kind", IngestKind.RSS.value)
        item.setdefault("primary_speed", SourceSpeed.SLOW_READ.value)
        item.setdefault("eligible_speeds", [item["primary_speed"]])
        item.setdefault("format_kind", SourceFormatKind.ANALYST_DISPATCH.value)
        item.setdefault("default_domain", "VA")
        item.setdefault("requires_proxy", False)
        item.setdefault("expects_pdf", False)
        item.setdefault("known_paywall_mode", "auto")
        item.setdefault("status_reason", "")
        item.setdefault("verified_at", "")
        out.append(item)
    return out


def validate_source_registry(sources: list[dict]) -> tuple[bool, list[str], list[str]]:
    """
    Validate a list of source entries against Fathom's Three-Speed Source Governance Rubric.
    Returns `(ok, errors, warnings)`.
    """
    errors: list[str] = []
    warnings: list[str] = []
    seen_ids: set[str] = set()
    seen_active_feeds: dict[str, str] = {}

    valid_statuses = {s.value for s in SourceStatus}
    valid_speeds = {s.value for s in SourceSpeed}
    valid_formats = {f.value for f in SourceFormatKind}
    valid_ingest = {k.value for k in IngestKind}

    for idx, src in enumerate(sources):
        sid = str(src.get("id") or "").strip()
        prefix = f"sources[{idx}] ({sid or 'missing-id'})"
        if not sid or not SOURCE_ID_RE.match(sid):
            errors.append(f"{prefix}: invalid id (expected lowercase slug)")
        elif sid in seen_ids:
            errors.append(f"{prefix}: duplicate id {sid!r}")
        seen_ids.add(sid)

        if not str(src.get("name") or "").strip():
            errors.append(f"{prefix}: missing name")

        status = str(src.get("status") or "").lower()
        if status not in valid_statuses:
            errors.append(f"{prefix}: invalid status {status!r}")

        ingest_kind = str(src.get("ingest_kind") or "")
        if ingest_kind not in valid_ingest:
            errors.append(f"{prefix}: invalid ingest_kind {ingest_kind!r}")

        p_speed = str(src.get("primary_speed") or "")
        if p_speed not in valid_speeds:
            errors.append(f"{prefix}: invalid primary_speed {p_speed!r}")

        e_speeds = src.get("eligible_speeds")
        if not isinstance(e_speeds, list) or not e_speeds:
            errors.append(f"{prefix}: eligible_speeds must be a non-empty list")
            e_speeds = []
        else:
            bad_sp = [sp for sp in e_speeds if sp not in valid_speeds]
            if bad_sp:
                errors.append(f"{prefix}: invalid eligible_speeds {bad_sp}")
            if p_speed in valid_speeds and p_speed not in e_speeds:
                errors.append(f"{prefix}: primary_speed {p_speed!r} must appear in eligible_speeds")

        fmt = str(src.get("format_kind") or "")
        if fmt not in valid_formats:
            errors.append(f"{prefix}: invalid format_kind {fmt!r}")

        tier = src.get("tier")
        if tier not in (1, 2, 3):
            errors.append(f"{prefix}: tier must be 1, 2, or 3 (got {tier!r})")

        ped = str(src.get("pedigree") or "")
        if ped not in VALID_PEDIGREES:
            errors.append(f"{prefix}: invalid pedigree {ped!r}")
        else:
            prov_kind = provenance_for_pedigree(ped, tier if isinstance(tier, int) else 3)["kind"]
            if prov_kind not in VALID_WEB_PROVENANCE_KINDS:
                errors.append(f"{prefix}: provenance_kind {prov_kind!r} breaks web/ schema")

        reg = str(src.get("region") or "")
        if reg not in VALID_REGIONS:
            errors.append(f"{prefix}: invalid region {reg!r}")

        dom = str(src.get("default_domain") or "")
        if dom not in CATALOGUE_CLASSES:
            errors.append(f"{prefix}: invalid default_domain {dom!r}")

        pw = str(src.get("known_paywall_mode") or "")
        if pw not in VALID_PAYWALL_MODES:
            errors.append(f"{prefix}: invalid known_paywall_mode {pw!r}")

        # Cross-field governance invariants
        if ped == "MICROBLOG_RADAR":
            if p_speed != SourceSpeed.RADAR.value or e_speeds != [SourceSpeed.RADAR.value] or fmt != SourceFormatKind.RADAR.value:
                errors.append(f"{prefix}: MICROBLOG_RADAR must have primary_speed='radar', eligible_speeds=['radar'], format_kind='radar'")
        else:
            if SourceSpeed.RADAR.value in e_speeds or p_speed == SourceSpeed.RADAR.value:
                errors.append(f"{prefix}: non-radar source cannot declare radar speed")

        if ped == "NEWS_WIRE":
            if SourceSpeed.SLOW_READ.value in e_speeds or SourceSpeed.SLOW_RESEARCH.value in e_speeds:
                errors.append(f"{prefix}: NEWS_WIRE cannot target slow_read or slow_research")
            if bool(src.get("expects_pdf")):
                errors.append(f"{prefix}: NEWS_WIRE cannot set expects_pdf=true")

        if fmt == SourceFormatKind.PREPRINT.value and SourceSpeed.FAST.value in e_speeds:
            errors.append(f"{prefix}: unreviewed preprints cannot declare fast in eligible_speeds")

        if bool(src.get("expects_pdf")) and pw == "hard_paywall":
            errors.append(f"{prefix}: expects_pdf=true is incompatible with known_paywall_mode='hard_paywall'")

        feed_u = str(src.get("feed_url") or "").strip()
        oa_flt = str(src.get("openalex_filter") or "").strip()
        if ingest_kind == IngestKind.OPENALEX.value:
            if not oa_flt:
                errors.append(f"{prefix}: ingest_kind='openalex' requires openalex_filter")
            if not feed_u:
                feed_u = f"openalex:{oa_flt}"
        elif ingest_kind != IngestKind.EMAIL_DROP.value and not feed_u.startswith(("http://", "https://")):
            errors.append(f"{prefix}: feed_url must be an http(s) URL (got {feed_u!r})")

        if status == SourceStatus.ACTIVE.value:
            norm_f = feed_u.lower()
            if norm_f in seen_active_feeds:
                errors.append(f"{prefix}: duplicate active feed_url also used by {seen_active_feeds[norm_f]!r}")
            else:
                seen_active_feeds[norm_f] = sid
            if not str(src.get("verified_at") or "").strip():
                warnings.append(f"{prefix}: active source missing verified_at date")
            if not str(src.get("site_url") or "").strip():
                warnings.append(f"{prefix}: active source missing site_url")

    return len(errors) == 0, errors, warnings


def build_radar_cohort(config: FathomConfig | None = None) -> list[dict]:
    """Return active `MICROBLOG_RADAR` feeds from `data/sources.json`."""
    return [
        s
        for s in load_source_registry(config, include_inactive=False)
        if s.get("pedigree") == "MICROBLOG_RADAR"
    ]


def load_openalex_sources(config: FathomConfig | None = None) -> list[dict]:
    """Return active `ingest_kind == 'openalex'` sources from `data/sources.json`."""
    return [
        s
        for s in load_source_registry(config, include_inactive=False)
        if s.get("ingest_kind") == IngestKind.OPENALEX.value
    ]


def build_rss_cohort(config: FathomConfig | None = None, *, include_radar: bool = True) -> list[dict]:
    """Return active non-OpenAlex feed sources (RSS, WP-JSON, World Bank OKR/WDS, optional Radar)."""
    out: list[dict] = []
    for s in load_source_registry(config, include_inactive=False):
        if s.get("ingest_kind") in (IngestKind.OPENALEX.value, IngestKind.EMAIL_DROP.value):
            continue
        if not include_radar and s.get("pedigree") == "MICROBLOG_RADAR":
            continue
        out.append(s)
    return out


def sync_sources_to_db(conn: sqlite3.Connection, config: FathomConfig | None = None) -> dict[str, int]:
    """
    Non-destructively synchronize all sources from `data/sources.json` (including `dormant`/`retired`)
    into SQLite `sources`, preserving historical `items`, `etag`, `last_modified`, `last_status`, and `item_count`.
    """
    sources = load_source_registry(config, include_inactive=True)
    now_iso = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    counts: dict[str, int] = {"total": 0, "active": 0, "degraded": 0, "dormant": 0, "retired": 0}
    for src in sources:
        st = str(src.get("status") or "active")
        counts["total"] += 1
        if st in counts:
            counts[st] += 1
        feed_url = str(src.get("feed_url") or "")
        if src.get("ingest_kind") == IngestKind.OPENALEX.value and not feed_url:
            feed_url = f"openalex:{src.get('openalex_filter', '')}"
        conn.execute(
            """
            INSERT INTO sources(
                id, name, tier, pedigree, region, beat, feed_url, site_url,
                requires_proxy, expects_pdf, known_paywall_mode,
                ingest_kind, primary_speed, eligible_speeds_json, format_kind,
                status, status_reason, verified_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
                name=excluded.name,
                tier=excluded.tier,
                pedigree=excluded.pedigree,
                region=excluded.region,
                beat=excluded.beat,
                feed_url=excluded.feed_url,
                site_url=excluded.site_url,
                requires_proxy=excluded.requires_proxy,
                expects_pdf=excluded.expects_pdf,
                known_paywall_mode=excluded.known_paywall_mode,
                ingest_kind=excluded.ingest_kind,
                primary_speed=excluded.primary_speed,
                eligible_speeds_json=excluded.eligible_speeds_json,
                format_kind=excluded.format_kind,
                status=excluded.status,
                status_reason=excluded.status_reason,
                verified_at=excluded.verified_at,
                updated_at=excluded.updated_at
            """,
            (
                src["id"],
                src["name"],
                int(src["tier"]),
                src["pedigree"],
                src["region"],
                src["beat"],
                feed_url,
                str(src.get("site_url") or ""),
                int(bool(src.get("requires_proxy"))),
                int(bool(src.get("expects_pdf"))),
                str(src.get("known_paywall_mode") or "auto"),
                str(src.get("ingest_kind") or "rss"),
                str(src.get("primary_speed") or "slow_read"),
                json.dumps(src.get("eligible_speeds") or ["fast", "deep"]),
                str(src.get("format_kind") or "analyst_dispatch"),
                st,
                str(src.get("status_reason") or ""),
                str(src.get("verified_at") or ""),
                now_iso,
            ),
        )
    conn.commit()
    return counts


OPENALEX_SOURCES: list[dict] = load_openalex_sources()
