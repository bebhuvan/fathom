"""
Editor-in-Chief 10-Minute Triage CLI & Golden Taste Logger (`fathom triage`).

Hardened against adversarial audit finding `C3`:
  - Writes `edition["soundings"] = approved` UNCONDITIONALLY (even when `approved == []`), so killing or holding
    every sounding never leaves stale/unapproved soundings live in `latest_edition.json`!
  - Purges killed/unapproved `packet_id`s from `published_leaves`, `published_leaves_fts`, and `tripwires`,
    recomputes `tripwire_ledger` and `telemetry`, and refreshes `search_index.json`.
"""

from __future__ import annotations

import json
import sqlite3
import time
from typing import Callable

from fathom.config import FathomConfig
from fathom.pipeline.edition_builder import compute_edition_telemetry, index_published_leaves
from fathom.search.engine import export_client_search_index


def log_golden_taste(
    conn: sqlite3.Connection,
    packet_id: str,
    action: str,
    critic_verdict_before: str,
    headline: str,
    eic_note: str,
    snapshot: dict,
) -> None:
    now_iso = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    conn.execute(
        """
        INSERT INTO golden_taste(created_at, packet_or_item_id, action, critic_verdict_before, headline, eic_note, snapshot_json)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (now_iso, packet_id, action, critic_verdict_before, headline, eic_note, json.dumps(snapshot)),
    )
    conn.commit()


def run_triage(
    conn: sqlite3.Connection,
    config: FathomConfig,
    *,
    auto_filter_ready: bool = False,
    include_held: bool = False,
    input_fn: Callable[[str], str] = input,
) -> dict:
    edition_path = config.site_cache_dir / "latest_edition.json"
    if not edition_path.exists():
        raise FileNotFoundError(f"No edition found at {edition_path}; run `fathom compose` first.")

    queue_path = config.site_cache_dir / "needs_eye_queue.json"
    existing_held: list[dict] = []
    if queue_path.exists():
        try:
            existing_held = json.loads(queue_path.read_text(encoding="utf-8")).get("held_soundings") or []
        except Exception:
            existing_held = []

    edition = json.loads(edition_path.read_text(encoding="utf-8"))
    soundings = list(edition.get("soundings") or [])
    if include_held and not auto_filter_ready:
        seen_pids = {s.get("packet_id") for s in soundings}
        soundings.extend(h for h in existing_held if h.get("packet_id") not in seen_pids)

    approved: list[dict] = []
    held_queue: list[dict] = []
    removed_pids: list[str] = []
    crossings_approved = 0

    if auto_filter_ready:
        for s in soundings:
            if s.get("editorial_status") == "READY":
                approved.append(s)
            else:
                held_queue.append(s)
                if s.get("packet_id"):
                    removed_pids.append(str(s["packet_id"]))
        # Preserve previously held items not already in `held_queue`
        held_ids = {h.get("packet_id") for h in held_queue}
        held_queue.extend(h for h in existing_held if h.get("packet_id") not in held_ids)
    else:
        for idx, s in enumerate(soundings, 1):
            status = s.get("editorial_status", "READY")
            audit = s.get("audit") or {}
            print(f"\n=== [{idx}/{len(soundings)}] ({status}) {s.get('headline')} ===")
            print(s.get("body_markdown") or f"{s.get('claim', '')}\n\n{s.get('mechanism', '')}")
            tw = s.get("tripwire") or {}
            if tw.get("condition"):
                print(f"\n  [Tripwire]: {tw['condition']} (Watching: {tw.get('watching', '')})")
            if audit.get("critic_note"):
                print(f"\n  [Critic Note ({audit.get('critic_verdict')})]: {audit['critic_note']}")
            choice = input_fn("Action — [a]pprove / [k]ill / [h]old for later (default=a): ").strip().lower() or "a"
            note = ""
            if choice in ("a", "k"):
                note = input_fn("Optional 1-line taste note (Enter to skip): ").strip()
            if choice == "k":
                log_golden_taste(conn, s["packet_id"], "KILL", str(audit.get("critic_verdict", "")), s["headline"], note, s)
                removed_pids.append(str(s["packet_id"]))
            elif choice == "h":
                held_queue.append(s)
                removed_pids.append(str(s["packet_id"]))
            else:
                s["editorial_status"] = "READY"
                approved.append(s)
                log_golden_taste(conn, s["packet_id"], "APPROVE", str(audit.get("critic_verdict", "")), s["headline"], note, s)

        borderline = conn.execute(
            "SELECT id, thread_a, thread_b, reason_sentence FROM thread_crossings WHERE approved = 0 AND skeptic_verdict = 'BORDERLINE_EIC'"
        ).fetchall()
        for b in borderline:
            print(f"\n=== Borderline Thread Tie: {b['thread_a']} × {b['thread_b']} ===")
            print(f"  Proposed tie: {b['reason_sentence']}")
            c_tie = input_fn("Approve connection? [y]es / [n]o / [s]kip (default=s): ").strip().lower() or "s"
            if c_tie == "y":
                conn.execute("UPDATE thread_crossings SET approved = 1, skeptic_verdict = 'APPROVED_EIC' WHERE id = ?", (b["id"],))
                crossings_approved += 1
            elif c_tie == "n":
                conn.execute("DELETE FROM thread_crossings WHERE id = ?", (b["id"],))
        if borderline:
            conn.commit()

    # Purge any killed/held packet_ids from `published_leaves`, `published_leaves_fts`, and `tripwires`
    for pid in removed_pids:
        conn.execute("DELETE FROM published_leaves WHERE packet_id = ?", (pid,))
        conn.execute("DELETE FROM published_leaves_fts WHERE packet_id = ?", (pid,))
        conn.execute("DELETE FROM tripwires WHERE packet_id = ?", (pid,))
    conn.commit()

    now_iso = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    ed_slug = str(edition.get("edition_slug") or time.strftime("edition-%Y-%m-%d", time.gmtime()))
    if approved:
        index_published_leaves(conn, ed_slug, approved, now_iso)

    # Unconditionally update `edition["soundings"]` (even when `approved == []`!) + recompute ledger & telemetry
    approved_pids = {s.get("packet_id") for s in approved}
    edition["soundings"] = approved
    edition["tripwire_ledger"] = [
        tw for tw in (edition.get("tripwire_ledger") or []) if tw.get("packet_id") in approved_pids
    ]
    edition["telemetry"] = compute_edition_telemetry(conn, approved)

    tmp = edition_path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(edition, indent=2), encoding="utf-8")
    tmp.replace(edition_path)

    queue_tmp = queue_path.with_suffix(".json.tmp")
    queue_tmp.write_text(json.dumps({"updated_at": now_iso, "held_soundings": held_queue}, indent=2), encoding="utf-8")
    queue_tmp.replace(queue_path)

    if (config.site_cache_dir / "search_index.json").exists():
        export_client_search_index(conn, config.site_cache_dir / "search_index.json")

    return {
        "approved_count": len(approved),
        "held_for_review_count": len(held_queue),
        "crossings_approved": crossings_approved,
        "golden_taste_total": conn.execute("SELECT COUNT(*) FROM golden_taste").fetchone()[0],
    }
