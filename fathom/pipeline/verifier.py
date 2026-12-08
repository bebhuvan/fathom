"""
Deterministic Pipeline & Epistemic Integrity Verifier (modeled on `smallweb/scripts/verify-pipeline.js`).

Runs as a hard gate before any site export or CI deploy. If any invariant fails,
`ok` is False so broken/hallucination-prone state never ships to production.
"""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass, field

from fathom.models import AccessState, UIBadgeIcon


@dataclass
class VerificationReport:
    ok: bool
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    metrics: dict[str, int] = field(default_factory=dict)


def verify_database_integrity(conn: sqlite3.Connection, min_healthy_sources: int = 1) -> VerificationReport:
    errors: list[str] = []
    warnings: list[str] = []

    total_sources = conn.execute("SELECT COUNT(*) FROM sources").fetchone()[0]
    active_sources = conn.execute(
        "SELECT COUNT(*) FROM sources WHERE COALESCE(status, 'active') = 'active'"
    ).fetchone()[0]
    inactive_sources = total_sources - active_sources
    healthy_sources = conn.execute(
        "SELECT COUNT(*) FROM sources WHERE COALESCE(status, 'active') = 'active' AND last_status LIKE 'OK%'"
    ).fetchone()[0]
    fast_sources = conn.execute(
        "SELECT COUNT(*) FROM sources WHERE COALESCE(status, 'active') = 'active' AND COALESCE(eligible_speeds_json, '[]') LIKE '%\"fast\"%'"
    ).fetchone()[0]
    slow_read_sources = conn.execute(
        "SELECT COUNT(*) FROM sources WHERE COALESCE(status, 'active') = 'active' AND COALESCE(eligible_speeds_json, '[]') LIKE '%\"slow_read\"%'"
    ).fetchone()[0]
    slow_research_sources = conn.execute(
        "SELECT COUNT(*) FROM sources WHERE COALESCE(status, 'active') = 'active' AND COALESCE(eligible_speeds_json, '[]') LIKE '%\"slow_research\"%'"
    ).fetchone()[0]
    deep_sources = conn.execute(
        "SELECT COUNT(*) FROM sources WHERE COALESCE(status, 'active') = 'active' AND COALESCE(eligible_speeds_json, '[]') LIKE '%\"deep\"%'"
    ).fetchone()[0]
    total_items = conn.execute("SELECT COUNT(*) FROM items").fetchone()[0]
    kept_items = conn.execute(
        """
        SELECT COUNT(*) FROM items i
        JOIN sources s ON s.id = i.source_id
        WHERE i.noise_filtered = 0 AND i.is_satire = 0 AND s.pedigree != 'MICROBLOG_RADAR'
        """
    ).fetchone()[0]

    if total_sources == 0:
        errors.append("sources table is empty")
    if healthy_sources < min_healthy_sources:
        errors.append(f"healthy_sources ({healthy_sources}) < required minimum ({min_healthy_sources})")
    if total_items == 0:
        errors.append("items table is empty")

    # 1. Every `OPEN_FULL_PDF` item MUST have verified extracted chunks in `document_chunks`
    fake_pdfs = conn.execute(
        """
        SELECT i.id, i.title
        FROM items i
        LEFT JOIN document_chunks dc ON dc.item_id = i.id
        WHERE i.access_state = ?
        GROUP BY i.id
        HAVING COUNT(dc.chunk_index) = 0
        """,
        (AccessState.OPEN_FULL_PDF.value,),
    ).fetchall()
    if fake_pdfs:
        errors.append(f"{len(fake_pdfs)} items marked OPEN_FULL_PDF have 0 extracted PDF chunks")

    # 2. Every `has_paywall = 1` item MUST expose `paywall-lock` icon (or `abstract-only` for gated journals)
    missing_lock_icons = conn.execute(
        """
        SELECT COUNT(*) FROM items
        WHERE has_paywall = 1 AND ui_icon NOT IN (?, ?)
        """,
        (UIBadgeIcon.PAYWALL_LOCK.value, UIBadgeIcon.ABSTRACT_ONLY.value),
    ).fetchone()[0]
    if missing_lock_icons > 0:
        errors.append(f"{missing_lock_icons} paywalled items are missing paywall-lock/abstract-only UI icons")

    # 3. Satire items OR Microblog Radar items must never remain in the active factual index (`items_fts`)
    satire_in_fts = conn.execute(
        """
        SELECT COUNT(*) FROM items i
        JOIN items_fts f ON f.id = i.id
        LEFT JOIN sources s ON s.id = i.source_id
        WHERE i.is_satire = 1 OR s.pedigree = 'MICROBLOG_RADAR'
        """
    ).fetchone()[0]
    if satire_in_fts > 0:
        errors.append(f"{satire_in_fts} satirical/fiction or microblog-radar items leaked into factual items_fts index")

    # 4. Valid `access_state` enum values on all rows
    valid_states = tuple(s.value for s in AccessState)
    placeholders = ",".join("?" for _ in valid_states)
    bad_states = conn.execute(
        f"SELECT COUNT(*) FROM items WHERE access_state NOT IN ({placeholders})", valid_states
    ).fetchone()[0]
    if bad_states > 0:
        errors.append(f"{bad_states} items have invalid access_state values")

    # 5. Valid `tripwires` status values & canonical `thread_crossings` ordering (`thread_a < thread_b`)
    bad_tripwires = conn.execute(
        "SELECT COUNT(*) FROM tripwires WHERE status NOT IN ('HOLDING', 'STRAINED', 'TRIPPED')"
    ).fetchone()[0]
    if bad_tripwires > 0:
        errors.append(f"{bad_tripwires} tripwires have invalid status")

    bad_crossings = conn.execute(
        "SELECT COUNT(*) FROM thread_crossings WHERE thread_a >= thread_b"
    ).fetchone()[0]
    if bad_crossings > 0:
        errors.append(f"{bad_crossings} thread_crossings violate canonical thread_a < thread_b ordering")

    pdf_verified_cnt = conn.execute(
        "SELECT COUNT(*) FROM items WHERE access_state = ?", (AccessState.OPEN_FULL_PDF.value,)
    ).fetchone()[0]
    paywall_cnt = conn.execute("SELECT COUNT(*) FROM items WHERE has_paywall = 1").fetchone()[0]
    abstract_cnt = conn.execute(
        "SELECT COUNT(*) FROM items WHERE access_state = ?", (AccessState.ABSTRACT_ONLY.value,)
    ).fetchone()[0]
    tripwires_cnt = conn.execute("SELECT COUNT(*) FROM tripwires").fetchone()[0]
    crossings_cnt = conn.execute("SELECT COUNT(*) FROM thread_crossings WHERE approved = 1").fetchone()[0]

    if active_sources > 10 and healthy_sources / max(1, active_sources) < 0.70:
        warnings.append(f"Only {healthy_sources}/{active_sources} active feeds succeeded on latest check")

    return VerificationReport(
        ok=(len(errors) == 0),
        errors=errors,
        warnings=warnings,
        metrics={
            "total_sources": total_sources,
            "active_sources": active_sources,
            "inactive_sources": inactive_sources,
            "healthy_sources": healthy_sources,
            "fast_sources": fast_sources,
            "slow_read_sources": slow_read_sources,
            "slow_research_sources": slow_research_sources,
            "deep_sources": deep_sources,
            "total_items": total_items,
            "kept_factual_items": kept_items,
            "full_pdf_verified_items": pdf_verified_cnt,
            "abstract_only_items": abstract_cnt,
            "paywalled_items": paywall_cnt,
            "tracked_tripwires": tripwires_cnt,
            "verified_thread_crossings": crossings_cnt,
        },
    )
