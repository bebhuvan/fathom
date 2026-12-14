"""
End-to-End V1 Edition Compiler, Strict `READY`-Only Public Gate, Running Threads + Tripwire +
Connection Court Updater, Search Indexer & Atomic `site_cache` Exporter.

Hardened against adversarial audit finding `C3`:
  - Only verified `READY` soundings (`critic_verdict == 'PASS'` & zero epistemic violations)
    mutate `threads`, `tripwires`, `thread_crossings`, `published_leaves`, or ship in `latest_edition.json`!
  - Any `NEEDS_EYE` draft is quarantined cleanly in `data/site_cache/needs_eye_queue.json` for human review.
"""

from __future__ import annotations

import json
import sqlite3
import sys
import time
from pathlib import Path

from fathom.catalogue import enrich_edition_with_catalogue_metadata
from fathom.config import FathomConfig
from fathom.db import unpack_vector_f32
from fathom.desk.composer import ALLOWED_TWO_SIDED_PAIRS, compose_opening_line, compose_sounding, compose_unheard
from fathom.desk.editor_persona import (
    append_desk_note,
    compose_desk_note,
    load_item_excerpts,
    rank_final_soundings_with_editor,
    select_opening_lines_with_editor,
    select_sounding_packets_with_editor,
    select_unheard_with_editor,
)
from fathom.enrich.indicators import refresh_indicators
from fathom.ingest.rss import refresh_truncated_essay_word_counts
from fathom.llm.registry import EMBED_PRIMARY_MODEL
from fathom.llm.router import NIMRouter, cosine_similarity, parse_json_object
from fathom.memory.connections import (
    discover_and_adjudicate_crossings,
    export_connections_atlas,
    load_connected_threads_for_slug,
)
from fathom.memory.threads import (
    apply_thread_state_transition,
    ensure_thread_centroids,
    evaluate_thread_tripwires,
    load_thread_visual_bundle,
    match_packet_to_thread,
    upsert_sounding_tripwire,
)
from fathom.pipeline.orchestrator import seed_field_guides
from fathom.search.engine import export_client_search_index
from fathom.signals.packets import _title_token_jaccard, assemble_edition_candidates
from fathom.signals.stream import build_and_export_stream_wire, discover_fast_stream_clusters


def verify_edition_bundle(edition: dict, *, require_ready: bool = False) -> tuple[bool, list[str]]:
    errors: list[str] = []
    if not isinstance(edition.get("soundings"), list) or len(edition["soundings"]) == 0:
        errors.append("edition contains 0 soundings")

    for s in edition.get("soundings") or []:
        pid = s.get("packet_id", "unknown")
        if require_ready and s.get("editorial_status", "READY") != "READY":
            errors.append(f"{pid}: unapproved status {s.get('editorial_status')!r} in published bundle")
        if not s.get("headline") or not (s.get("claim") or s.get("body_markdown")):
            errors.append(f"{pid}: missing headline or claim/body_markdown")
        if not s.get("sources") or not s.get("receipts"):
            errors.append(f"{pid}: missing sources or verified receipts")
        for src in s.get("sources") or []:
            if src.get("pedigree") == "MICROBLOG_RADAR":
                errors.append(f"{pid}: MICROBLOG_RADAR item leaked into sounding prose sources")
        for r in s.get("receipts") or []:
            if not r.get("verified"):
                errors.append(f"{pid}: unverified receipt on [{r.get('idx')}]")
            if r.get("has_paywall") and r.get("ui_icon") not in ("paywall-lock", "abstract-only"):
                errors.append(f"{pid}: paywalled receipt missing lock icon")

        cp = s.get("contrast_pair")
        if isinstance(cp, dict) and cp.get("labels"):
            lbls = cp["labels"]
            if len(lbls) >= 2 and lbls[1] is not None and (lbls[0], lbls[1]) not in ALLOWED_TWO_SIDED_PAIRS:
                errors.append(f"{pid}: disallowed contrast_pair labels {lbls}")

        ep_viol = (s.get("audit") or {}).get("epistemic_violations") or []
        if ep_viol:
            errors.append(f"{pid}: unresolved epistemic violations: {ep_viol}")

    return len(errors) == 0, errors


def _atomic_write_json(target: Path, payload: dict) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    tmp.replace(target)


def compute_edition_telemetry(conn: sqlite3.Connection, soundings: list[dict]) -> dict:
    feeds_checked = conn.execute("SELECT COUNT(*) FROM sources WHERE last_status IS NOT NULL AND last_status != ''").fetchone()[0]
    items_kept = conn.execute(
        """
        SELECT COUNT(*) FROM items i
        JOIN sources s ON s.id = i.source_id
        WHERE i.noise_filtered = 0 AND i.is_satire = 0 AND s.pedigree != 'MICROBLOG_RADAR'
        """
    ).fetchone()[0]
    noise_filtered = conn.execute("SELECT COUNT(*) FROM items WHERE noise_filtered = 1 OR is_satire = 1").fetchone()[0]
    quotes_verified = sum(len(s.get("receipts") or []) for s in soundings)
    return {
        "feeds_checked": feeds_checked,
        "items_kept": items_kept,
        "noise_filtered": noise_filtered,
        "stories_drafted": len(soundings),
        "cross_family_challenged": len(soundings),
        "quotes_verified": quotes_verified,
    }


def export_memory_snapshots(conn: sqlite3.Connection, config: FathomConfig) -> dict:
    guides_rows = conn.execute(
        "SELECT slug, title, subtitle, lens_summary, overview_markdown, sort_order FROM field_guides WHERE active = 1 ORDER BY sort_order ASC"
    ).fetchall()
    threads_rows = conn.execute(
        "SELECT slug, guide_slug, question, story_so_far, status, corroborating_count, started_at, updated_at FROM threads ORDER BY updated_at DESC"
    ).fetchall()

    threads_out: list[dict] = []
    threads_by_guide: dict[str, list[dict]] = {}

    for tr in threads_rows:
        tslug = str(tr["slug"])
        gslug = str(tr["guide_slug"])
        nodes = [
            {
                "id": str(n["id"]),
                "event_date": str(n["event_date"]),
                "transition_type": str(n["transition_type"]),
                "headline": str(n["headline"]),
                "body_note": str(n["body_note"]),
                "prior_view": str(n["prior_view"] or ""),
                "revised_view": str(n["revised_view"] or ""),
                "source_item_ids": json.loads(n["source_item_ids_json"] or "[]"),
            }
            for n in conn.execute(
                "SELECT id, event_date, transition_type, headline, body_note, prior_view, revised_view, source_item_ids_json "
                "FROM thread_nodes WHERE thread_slug = ? ORDER BY created_at DESC",
                (tslug,),
            ).fetchall()
        ]
        tw_rows = [
            {
                "id": str(tw["id"]),
                "packet_id": str(tw["packet_id"]),
                "claim_headline": str(tw["claim_headline"]),
                "condition": str(tw["condition_text"]),
                "watching": str(tw["watching_metric"]),
                "status": str(tw["status"]),
                "status_reason": str(tw["status_reason"] or ""),
                "triggered_by_item_id": str(tw["triggered_by_item_id"] or ""),
                "last_checked_at": str(tw["last_checked_at"]),
            }
            for tw in conn.execute(
                "SELECT id, packet_id, claim_headline, condition_text, watching_metric, status, status_reason, triggered_by_item_id, last_checked_at "
                "FROM tripwires WHERE thread_slug = ? ORDER BY created_at DESC",
                (tslug,),
            ).fetchall()
        ]
        visual = load_thread_visual_bundle(conn, tslug, gslug)
        connected = load_connected_threads_for_slug(conn, tslug)
        t_obj = {
            "slug": tslug,
            "guide_slug": gslug,
            "question": str(tr["question"]),
            "story_so_far": str(tr["story_so_far"] or ""),
            "status": str(tr["status"]),
            "corroborating_count": int(tr["corroborating_count"]),
            "started_at": str(tr["started_at"] or (nodes[-1]["event_date"] if nodes else tr["updated_at"][:10])),
            "updated_at": str(tr["updated_at"]),
            "knot_count": len(nodes),
            "visual": visual,
            "tripwires": tw_rows,
            "connected_threads": connected,
            "nodes": nodes,
        }
        threads_out.append(t_obj)
        threads_by_guide.setdefault(gslug, []).append(t_obj)

    guides_out = []
    for gr in guides_rows:
        gslug = str(gr["slug"])
        g_visuals = []
        vis = load_thread_visual_bundle(conn, "__none__", gslug)
        if vis:
            g_visuals.append(vis)
        guides_out.append(
            {
                "slug": gslug,
                "title": str(gr["title"]),
                "subtitle": str(gr["subtitle"]),
                "lens_summary": str(gr["lens_summary"]),
                "overview_markdown": str(gr["overview_markdown"] or ""),
                "visuals": g_visuals,
                "threads": threads_by_guide.get(gslug, []),
            }
        )

    now_iso = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    _atomic_write_json(config.site_cache_dir / "field_guides.json", {"updated_at": now_iso, "field_guides": guides_out})
    _atomic_write_json(config.site_cache_dir / "threads.json", {"updated_at": now_iso, "threads": threads_out})
    atlas_stats = export_connections_atlas(conn, config.site_cache_dir / "connections.json")
    return {"field_guides": len(guides_out), "threads": len(threads_out), **atlas_stats}


def index_published_leaves(conn: sqlite3.Connection, edition_slug: str, soundings: list[dict], published_at: str) -> None:
    conn.execute("DELETE FROM published_leaves WHERE edition_slug = ?", (edition_slug,))
    conn.execute("DELETE FROM published_leaves_fts WHERE edition_slug = ?", (edition_slug,))
    for s in soundings:
        pid = str(s["packet_id"])
        tslug = str((s.get("running_thread") or {}).get("slug") or "")
        tw = s.get("tripwire") or {}
        cond = str(tw.get("condition") or s.get("what_changes_the_story") or "")
        watch = str(tw.get("watching") or "")
        claim = str(s.get("claim") or s.get("headline") or "")
        mech = str(s.get("mechanism") or s.get("body_markdown") or "")
        conn.execute(
            """
            INSERT OR REPLACE INTO published_leaves(
                packet_id, edition_slug, thread_slug, headline, claim, mechanism,
                tripwire_condition, watching_metric, leaf_json, published_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (pid, edition_slug, tslug, s["headline"], claim, mech, cond, watch, json.dumps(s), published_at),
        )
        conn.execute("DELETE FROM published_leaves_fts WHERE packet_id = ?", (pid,))
        conn.execute(
            """
            INSERT INTO published_leaves_fts(packet_id, edition_slug, headline, claim, mechanism, tripwire_condition)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (pid, edition_slug, s["headline"], claim, mech, cond),
        )
    conn.commit()


def rank_soundings_with_minimax(router: NIMRouter | None, soundings: list[dict]) -> list[dict]:
    """Post-composition Editor-in-Chief lead ranking via `fathom.desk.editor_persona`."""
    return rank_final_soundings_with_editor(router, soundings)


def _recompute_centroid_for_sources(conn: sqlite3.Connection, sources: list[dict], fallback: list[float] | None = None) -> list[float] | None:
    vecs: list[list[float]] = []
    for src in sources or []:
        iid = src.get("item_id")
        if not iid:
            continue
        row = conn.execute(
            """
            SELECT e.vector_blob, e.vector_json
            FROM items i
            JOIN embeddings_cache e ON e.content_hash = i.content_hash AND e.model = ?
            WHERE i.id = ?
            """,
            (EMBED_PRIMARY_MODEL, str(iid)),
        ).fetchone()
        if row:
            if row["vector_blob"]:
                vecs.append(list(unpack_vector_f32(bytes(row["vector_blob"]))))
            elif row["vector_json"]:
                vecs.append(json.loads(row["vector_json"]))
    if not vecs:
        return fallback
    dim = len(vecs[0])
    return [sum(v[d] for v in vecs) / len(vecs) for d in range(dim)]


def build_and_export_edition(
    conn: sqlite3.Connection,
    config: FathomConfig,
    router: NIMRouter,
    *,
    max_packets: int = 7,
    max_papers: int = 12,
    max_indies: int = 8,
    max_stream: int = 80,
    refresh_open_data: bool = True,
    edition_slot: str | None = None,
) -> dict:
    seed_field_guides(conn, config)
    if refresh_open_data:
        refresh_indicators(conn, config)
    ensure_thread_centroids(conn, router)

    slot = (edition_slot or "").strip().lower()
    if slot and slot not in ("am", "pm"):
        raise ValueError(f"Unsupported edition_slot={edition_slot!r}; expected 'am' or 'pm'")
    base_slug = time.strftime("edition-%Y-%m-%d", time.gmtime())
    edition_slug = f"{base_slug}-{slot}" if slot else base_slug
    print(f"[compose] discovering fast-stream clusters for {edition_slug}", file=sys.stderr, flush=True)
    fast_clusters, fast_vecs, _, _ = discover_fast_stream_clusters(conn, config, router)
    print(f"[compose] assembling candidates for {edition_slug} (fast_clusters={len(fast_clusters)})", file=sys.stderr, flush=True)
    candidates = assemble_edition_candidates(
        conn,
        config,
        router,
        max_packets=max_packets + 6,
        edition_slug=edition_slug,
        fast_clusters=fast_clusters,
    )
    print(
        f"[compose] assembled packets={len(candidates['packets'])} unheard={len(candidates['paper_to_pulse'])} openings={len(candidates['indie_long_reads'])}",
        file=sys.stderr,
        flush=True,
    )

    chosen_packets, pkt_editor_meta = select_sounding_packets_with_editor(
        router, candidates["packets"], target_count=max_packets + 4
    )
    print(f"[compose] composing {len(chosen_packets)} soundings", file=sys.stderr, flush=True)

    ready_soundings: list[dict] = []
    needs_eye_soundings: list[dict] = []
    ready_packets_with_soundings: list[tuple[dict, dict]] = []
    thread_updates: list[dict] = []
    tripwire_updates: list[dict] = []
    tripwire_ledger: list[dict] = []

    for pkt in chosen_packets:
        if len(ready_soundings) >= max_packets:
            break
        t_match = match_packet_to_thread(conn, pkt, router=router)
        composed = compose_sounding(conn, config, router, pkt, thread_match=t_match)
        if not composed:
            continue

        # Gate DB mutations & public promotion strictly to `READY` (`PASS` + 0 epistemic violations)!
        if composed.get("editorial_status") != "READY":
            composed["running_thread"] = None
            needs_eye_soundings.append(composed)
            continue

        # Re-match thread strictly against coherent surviving sources WITH recomputed centroid!
        surviving_centroid = _recompute_centroid_for_sources(
            conn, composed.get("sources") or [], fallback=pkt.get("centroid")
        )
        pkt["centroid"] = surviving_centroid
        if len(composed.get("sources") or []) < len(pkt.get("sources") or []) or t_match is None:
            t_match = match_packet_to_thread(
                conn,
                {
                    "anchor_title": f"{composed['headline']}. {composed.get('claim', '')}",
                    "centroid": surviving_centroid,
                    "sources": composed["sources"],
                },
                router=router,
            )

        tslug = t_match["slug"] if t_match else ""
        if t_match:
            t_upd = apply_thread_state_transition(conn, t_match, composed, router=router)
            tw_evals = evaluate_thread_tripwires(conn, tslug, composed, router=router)
            tripwire_updates.extend(tw_evals)

            visual = load_thread_visual_bundle(conn, tslug, "")
            node_dates = [
                str(r["event_date"])
                for r in conn.execute(
                    "SELECT event_date FROM thread_nodes WHERE thread_slug = ? ORDER BY created_at ASC",
                    (tslug,),
                ).fetchall()
            ]
            composed["running_thread"] = {
                "slug": tslug,
                "guide_slug": t_match["guide_slug"],
                "guide_title": t_match["guide_title"],
                "question": t_match["question"],
                "operation": t_upd["operation"],
                "moved": t_upd.get("node_headline") or composed["headline"],
                "since": node_dates[0] if node_dates else time.strftime("%Y-%m-%d", time.gmtime()),
                "knot_count": max(1, len(node_dates)),
                "node_dates": node_dates,
                "visual": visual,
                "connected_threads": [],
            }
            thread_updates.append(t_upd)
        else:
            composed["running_thread"] = None

        tw_saved = upsert_sounding_tripwire(
            conn,
            packet_id=composed["packet_id"],
            thread_slug=tslug,
            headline=composed["headline"],
            condition_text=(composed.get("tripwire") or {}).get("condition") or composed.get("what_changes_the_story", ""),
            watching_metric=(composed.get("tripwire") or {}).get("watching") or "Subsequent primary releases",
        )
        if tw_saved:
            composed["tripwire"] = {
                "id": tw_saved["id"],
                "condition": tw_saved["condition"],
                "watching": tw_saved["watching"],
                "status": tw_saved["status"],
                "status_reason": tw_saved["status_reason"],
            }
            tripwire_ledger.append(tw_saved)

        ready_soundings.append(composed)
        ready_packets_with_soundings.append((pkt, composed))

    if not ready_soundings and not needs_eye_soundings:
        raise RuntimeError("Edition compilation produced 0 candidate soundings (site_cache untouched)")

    if len(ready_soundings) >= 2:
        ready_soundings = rank_soundings_with_minimax(router, ready_soundings)

    ensure_thread_centroids(conn, router)

    # Filter Unheard & Opening Lines thoughtfully against Ready Soundings (while permitting cross-speed co-presence where appropriate)
    ready_sounding_item_ids: set[str] = set()
    ready_sounding_lead_ids: set[str] = set()
    ready_sounding_centroids: list[list[float]] = []
    ready_sounding_titles: list[str] = []
    ready_sounding_lead_titles: list[str] = []
    for pkt, s in ready_packets_with_soundings:
        if pkt.get("centroid"):
            ready_sounding_centroids.append(pkt["centroid"])
        s_hl = str(s.get("headline") or "")
        ready_sounding_titles.append(s_hl)
        ready_sounding_lead_titles.append(s_hl)
        srcs = s.get("sources") or []
        if srcs:
            if srcs[0].get("item_id"):
                ready_sounding_lead_ids.add(str(srcs[0]["item_id"]))
            if srcs[0].get("title"):
                ready_sounding_lead_titles.append(str(srcs[0]["title"]))
        for src in srcs:
            if src.get("item_id"):
                ready_sounding_item_ids.add(str(src["item_id"]))
            if src.get("title"):
                ready_sounding_titles.append(str(src["title"]))

    def _overlaps_ready_sounding_unheard(item: dict) -> bool:
        iid = str(item.get("item_id") or "")
        if iid in ready_sounding_item_ids:
            return True
        it_title = str(item.get("title") or "")
        if any(_title_token_jaccard(it_title, rt) >= 0.72 for rt in ready_sounding_titles):
            return True
        iv = _recompute_centroid_for_sources(conn, [item], fallback=None)
        if iv and ready_sounding_centroids:
            if max(cosine_similarity(iv, rc) for rc in ready_sounding_centroids) >= 0.78:
                return True
        return False

    def _overlaps_ready_sounding_opening(item: dict) -> bool:
        iid = str(item.get("item_id") or "")
        if iid in ready_sounding_lead_ids:
            return True
        it_title = str(item.get("title") or "")
        return any(_title_token_jaccard(it_title, rt) >= 0.80 for rt in ready_sounding_lead_titles)

    filtered_unheard_pool = [p for p in candidates["paper_to_pulse"] if not _overlaps_ready_sounding_unheard(p)]
    chosen_unheard, unheard_editor_meta = select_unheard_with_editor(
        router, filtered_unheard_pool or candidates["paper_to_pulse"], target_count=max_papers
    )
    unheard_item_ids = {str(p.get("item_id") or "") for p in chosen_unheard}

    filtered_opening_pool = [
        o for o in candidates["indie_long_reads"]
        if str(o.get("item_id") or "") not in unheard_item_ids and not _overlaps_ready_sounding_opening(o)
    ]
    chosen_openings, opening_editor_meta = select_opening_lines_with_editor(
        router, filtered_opening_pool or candidates["indie_long_reads"], target_count=max_indies
    )
    if router and router.config.nvidia_api_key:
        refresh_truncated_essay_word_counts(conn, chosen_openings)

    unheard_list = [compose_unheard(conn, config, router, p) for p in chosen_unheard]
    opening_lines = [compose_opening_line(router, it) for it in chosen_openings]
    print(
        f"[compose] ready_soundings={len(ready_soundings)} held={len(needs_eye_soundings)} unheard={len(unheard_list)} openings={len(opening_lines)}",
        file=sys.stderr,
        flush=True,
    )

    now_iso = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())

    # Assign permanent v16 Catalogue drawer, classes (`EC`/`GP`/`AI`/`EN`/`SC`/`HI`/`SO`/`VA`), accession IDs, and glyphs
    catalogue_meta = enrich_edition_with_catalogue_metadata(
        conn,
        edition_slug,
        ready_soundings,
        unheard_list,
        opening_lines,
        held_soundings=needs_eye_soundings,
    )

    # Compile Techmeme-style fast Stream wire (`data/site_cache/stream.json`), allowing cross-speed co-presence with `Our story` bridges
    stream_bundle = build_and_export_stream_wire(
        conn,
        config,
        router,
        edition_slug=edition_slug,
        soundings=ready_soundings,
        exclude_item_ids=None,
        exclude_centroids=None,
        all_factual_pool=candidates.get("all_factual"),
        radar_pool=candidates.get("radar_items"),
        precomputed_discovery=(fast_clusters, fast_vecs),
        max_entries=max_stream,
    )
    print(f"[compose] stream={stream_bundle['total_entries']} entries; adjudicating crossings", file=sys.stderr, flush=True)

    # Adjudicate earned cross-domain connections across BOTH Soundings and Stream clusters
    new_crossings = discover_and_adjudicate_crossings(
        conn,
        ready_packets_with_soundings,
        router=router,
        stream_entries=stream_bundle["entries"],
    )
    for s in ready_soundings:
        rt = s.get("running_thread")
        if rt and rt.get("slug"):
            rt["connected_threads"] = load_connected_threads_for_slug(conn, rt["slug"])

    telemetry = compute_edition_telemetry(conn, ready_soundings)

    edition_bundle = {
        "edition_slug": edition_slug,
        "generated_at": now_iso,
        "catalogue": catalogue_meta,
        "telemetry": telemetry,
        "tripwire_ledger": tripwire_ledger,
        "soundings": ready_soundings,
        "unheard": unheard_list,
        "paper_to_pulse": unheard_list,
        "opening_lines": opening_lines,
        "slow_desk": opening_lines,
        "stream_summary": {
            "total_entries": stream_bundle["total_entries"],
            "class_breakdown": stream_bundle["class_breakdown"],
            "badge_breakdown": stream_bundle["badge_breakdown"],
        },
        "outbound_convergence": candidates["outbound_convergence"],
        "thread_updates": thread_updates,
        "tripwire_updates": tripwire_updates,
        "new_crossings": new_crossings,
        "editor_desk": {
            "packets": pkt_editor_meta,
            "unheard": unheard_editor_meta,
            "opening_lines": opening_editor_meta,
        },
        "router_stats": dict(router.call_stats),
    }

    if ready_soundings:
        ok, errors = verify_edition_bundle(edition_bundle, require_ready=True)
        if not ok:
            raise RuntimeError(f"Edition verification failed (site_cache untouched): {errors}")
        index_published_leaves(conn, edition_slug, ready_soundings, now_iso)
        _atomic_write_json(config.site_cache_dir / "latest_edition.json", edition_bundle)
        _atomic_write_json(config.site_cache_dir / "editions" / f"{edition_slug}.json", edition_bundle)
        try:
            notes_path = config.site_cache_dir / "notes.json"
            recent_notes: list[dict] = []
            if notes_path.exists():
                recent_notes = (json.loads(notes_path.read_text(encoding="utf-8")).get("notes") or [])[:5]
            stream_entries = stream_bundle.get("entries") or []
            desk_excerpts = load_item_excerpts(conn, stream_entries, limit=28, max_chars=700)
            desk_note = compose_desk_note(
                router,
                edition_slug=edition_slug,
                edition_no=int(catalogue_meta["drawer_no"]),
                published_at=now_iso,
                stream_entries=stream_entries,
                soundings=ready_soundings,
                opening_lines=opening_lines,
                unheard=unheard_list,
                recent_notes=recent_notes,
                item_excerpts=desk_excerpts,
            )
            if desk_note:
                append_desk_note(notes_path, desk_note)
                print(
                    f"[compose] desk_note published: {desk_note.get('headline')!r} ({len(desk_note.get('paragraphs') or [])} paras)",
                    file=sys.stderr,
                    flush=True,
                )
            else:
                print(
                    f"[compose] desk_note returned None for {edition_slug}",
                    file=sys.stderr,
                    flush=True,
                )
        except Exception as exc:
            print(f"[compose] desk_note skipped: {exc}", file=sys.stderr, flush=True)
    elif not (config.site_cache_dir / "latest_edition.json").exists():
        # Cold-start fallback when all drafts are held in NEEDS_EYE: never publish unapproved soundings!
        _atomic_write_json(config.site_cache_dir / "latest_edition.json", edition_bundle)

    _atomic_write_json(
        config.site_cache_dir / "needs_eye_queue.json",
        {"updated_at": now_iso, "held_soundings": needs_eye_soundings},
    )
    mem_stats = export_memory_snapshots(conn, config)
    search_stats = export_client_search_index(conn, config.site_cache_dir / "search_index.json")

    return {
        "edition_slug": edition_slug,
        "soundings_ready": len(ready_soundings),
        "soundings_needs_eye": len(needs_eye_soundings),
        "stream_entries": stream_bundle["total_entries"],
        "unheard": len(unheard_list),
        "paper_to_pulse": len(unheard_list),
        "opening_lines": len(opening_lines),
        "slow_desk": len(opening_lines),
        "thread_updates": thread_updates,
        "tripwire_updates_count": len(tripwire_updates),
        "new_crossings_count": len(new_crossings),
        "search_index_items": search_stats["items"],
        **mem_stats,
    }
