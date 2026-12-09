"""
Running Threads ("The Plot") Epistemic State Machine & Stateful Tripwire Evaluator.

Capabilities:
  1. Every Running Thread asks ONE clear question (`question`), maintains `story_so_far`,
     and pins live empirical scoreboard series (`indicators_cache`).
  2. Incoming pieces do NOT blindly append timeline bullets:
       - `CORROBORATED` -> Silent fold: increments `corroborating_count` (zero spine clutter!).
       - `OPENED`       -> Establishes initial `story_so_far` + baseline node.
       - `TWIST`        -> Appends a Plot Twist node when a new bottleneck, lag, or figure lands.
       - `MIND_CHANGED` -> Updates `story_so_far` and records `prior_view -> revised_view`.
  3. Stateful Tripwire Ledger (`tripwires` table):
       - Stores every Glossed Leaf's falsifier (`condition_text` + `watching_metric`).
       - Re-evaluates active `HOLDING`/`STRAINED` tripwires whenever new evidence hits the thread,
         transitioning them to `STRAINED` or `TRIPPED` in public with the item ID that tripped them!
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
import time

from fathom.enrich.indicators import render_tufte_svg, summarize_scoreboard_metric
from fathom.llm.router import NIMRouter, cosine_similarity, parse_json_object

THREAD_JUDGE_SYSTEM = """You maintain a multi-month 'Running Thread' ('The Plot') for Fathom.
Given the Running Thread's GOVERNING QUESTION, its CURRENT STORY SO FAR, and a NEW PIECE, decide how the new piece affects the plot:
- `OPENED`: If CURRENT STORY SO FAR is empty, establish the initial 2-paragraph plain-English catch-up (`updated_story_so_far`, paragraphs separated by `\n\n`, ~90-160 words total: Paragraph 1 sets the baseline & core mechanism, Paragraph 2 states the initial tension or evidence gap) and a crisp 6-10 word node headline.
- `CORROBORATED`: The new piece reinforces what we already know without changing the mechanism or key numbers. (We will fold it silently without cluttering the timeline.)
- `TWIST`: The new piece introduces a concrete new bottleneck, surprise number, policy move, or second-order tension that advances the plot. Rewrite `updated_story_so_far` as 2 crisp paragraphs separated by `\n\n` integrating the twist.
- `MIND_CHANGED`: Hard evidence in the new piece contradicts or reverses a key part of CURRENT STORY SO FAR. Provide both `prior_view` (1 sentence) and `revised_view` (1 sentence), and update `updated_story_so_far` to 2 crisp paragraphs (`\n\n`).

Write in plain, classy, non-stuffy 50-cent words (zero filler).
Return ONLY valid JSON:
{
  "operation": "OPENED|CORROBORATED|TWIST|MIND_CHANGED",
  "node_headline": "6-10 word plain-English twist headline (or empty if CORROBORATED)",
  "body_note": "1-2 crisp sentences on what shifted and why it matters",
  "updated_story_so_far": "2 concise plain-English paragraphs separated by \\n\\n for new readers (~90-160 words total)",
  "prior_view": "Empty unless MIND_CHANGED",
  "revised_view": "Empty unless MIND_CHANGED"
}"""

TRIPWIRE_EVAL_SYSTEM = """You evaluate active Fathom 'Tripwires' (empirical exit conditions set on earlier claims) against NEW VERIFIED EVIDENCE on the same Running Thread.
For each active tripwire:
- `HOLDING`: The new evidence does NOT trigger or undermine the exit condition.
- `STRAINED`: The new evidence moves partially toward the exit condition or introduces mixed pressure, without fully tripping it yet.
- `TRIPPED`: Hard facts or numbers in the new evidence directly satisfy the exit condition and falsify the earlier claim!

Be conservative: only mark `TRIPPED` when concrete evidence in NEW PIECE literally satisfies the tripwire condition.
Return ONLY valid JSON:
{
  "evaluations": [
    {"id": "tripwire_id", "status": "HOLDING|STRAINED|TRIPPED", "reason": "1 concise sentence citing the new evidence"}
  ]
}"""


def ensure_thread_centroids(conn: sqlite3.Connection, router: NIMRouter) -> dict[str, list[float]]:
    rows = conn.execute(
        """
        SELECT t.slug, t.question, t.story_so_far, t.centroid_vector_json,
               g.title AS guide_title, g.lens_summary AS guide_lens
        FROM threads t
        LEFT JOIN field_guides g ON g.slug = t.guide_slug
        """
    ).fetchall()
    vecs: dict[str, list[float]] = {}
    to_embed: list[tuple[str, str]] = []
    slug_by_hash: dict[str, str] = {}

    for r in rows:
        slug = str(r["slug"])
        if r["centroid_vector_json"]:
            try:
                vecs[slug] = json.loads(r["centroid_vector_json"])
                continue
            except Exception:
                pass
        story_txt = str(r["story_so_far"] or "").strip()
        if story_txt:
            text = f"{r['question']}\n{story_txt}".strip()
        else:
            guide_hdr = f"{r['guide_title']}: " if r["guide_title"] else ""
            lens_part = f"\n{r['guide_lens']}" if r["guide_lens"] else ""
            text = f"{guide_hdr}{r['question']}{lens_part}".strip()
        chash = hashlib.sha256(f"thread:{slug}:{text}".encode("utf-8")).hexdigest()
        slug_by_hash[chash] = slug
        to_embed.append((chash, text))

    if to_embed and router.config.nvidia_api_key:
        embedded = router.embed_passages(to_embed, input_type="query")
        for chash, vec in embedded.items():
            slug = slug_by_hash[chash]
            vecs[slug] = vec
            conn.execute(
                "UPDATE threads SET centroid_vector_json = ? WHERE slug = ?",
                (json.dumps(vec), slug),
            )
        conn.commit()
    return vecs


def score_threads_for_packet(
    conn: sqlite3.Connection,
    packet: dict,
    min_cosine: float = 0.34,
) -> list[tuple[float, dict]]:
    """Return sorted `(score, thread_dict)` candidates matching `packet`."""
    rows = conn.execute(
        "SELECT t.slug, t.guide_slug, t.question, t.story_so_far, t.status, t.corroborating_count, "
        "t.started_at, t.centroid_vector_json, g.title AS guide_title "
        "FROM threads t JOIN field_guides g ON t.guide_slug = g.slug"
    ).fetchall()
    if not rows:
        return []

    pkt_vec = packet.get("centroid")
    pkt_text = f"{packet.get('anchor_title', '')}. " + " ".join(
        s.get("title", "") for s in (packet.get("sources") or [])[:3]
    )
    stop = {"how", "can", "the", "and", "for", "with", "while", "from", "that", "this", "into", "will", "are", "does"}
    p_words = {w.lower().strip("?.,:") for w in pkt_text.split() if len(w) >= 3} - stop

    scored: list[tuple[float, dict]] = []
    for r in rows:
        sim = 0.0
        if pkt_vec and r["centroid_vector_json"]:
            try:
                t_vec = json.loads(r["centroid_vector_json"])
                if len(t_vec) == len(pkt_vec):
                    sim = cosine_similarity(pkt_vec, t_vec)
            except Exception:
                sim = 0.0
        raw_q = f"{r['slug'].replace('-', ' ')} {r['question']}"
        q_words = {w.lower().strip("?.,:") for w in raw_q.split() if len(w) >= 3} - stop
        overlap_ratio = len(q_words & p_words) / max(1, len(q_words))
        best = max(sim, overlap_ratio * 0.65)
        if sim >= min_cosine or overlap_ratio >= 0.18:
            scored.append(
                (
                    best,
                    {
                        "slug": str(r["slug"]),
                        "guide_slug": str(r["guide_slug"]),
                        "guide_title": str(r["guide_title"]),
                        "question": str(r["question"]),
                        "story_so_far": str(r["story_so_far"] or ""),
                        "status": str(r["status"]),
                        "corroborating_count": int(r["corroborating_count"]),
                        "started_at": str(r["started_at"] or ""),
                    },
                )
            )
    scored.sort(key=lambda x: x[0], reverse=True)
    return scored


def match_packet_to_thread(
    conn: sqlite3.Connection,
    packet: dict,
    router: NIMRouter | None = None,
    min_cosine: float = 0.28,
) -> dict | None:
    """Find the strongest matching Running Thread (`threads` row) for `packet`, if any."""
    scored = score_threads_for_packet(conn, packet, min_cosine=min_cosine)
    if not scored:
        return None

    pkt_text = f"{packet.get('anchor_title', '')}. " + " ".join(
        s.get("title", "") for s in (packet.get("sources") or [])[:3]
    )

    if router is not None and router.config.nvidia_api_key:
        top_cands = [t for _, t in scored[:5]]
        passages = [f"{t['guide_title']}: {t['question']} {t['story_so_far'] or ''}" for t in top_cands]
        reranked = router.rerank(pkt_text, passages)
        if reranked:
            best_idx, best_logit = reranked[0]
            best_sim = scored[best_idx][0]
            if best_logit > -3.4 or (best_sim >= 0.35 and best_logit > -4.2):
                return top_cands[best_idx]
            return None
    return scored[0][1]


def load_thread_visual_bundle(conn: sqlite3.Connection, thread_slug: str, guide_slug: str = "") -> dict | None:
    """Attach cached OWID / World Bank scoreboard metrics + inline Tufte SVG for a Thread or Field Guide."""
    row = None
    if thread_slug and thread_slug != "__none__":
        row = conn.execute(
            "SELECT indicator_id, provider, title, unit, source_url, series_json FROM indicators_cache WHERE thread_slug = ? ORDER BY indicator_id ASC LIMIT 1",
            (thread_slug,),
        ).fetchone()
    if not row and guide_slug:
        row = conn.execute(
            "SELECT indicator_id, provider, title, unit, source_url, series_json FROM indicators_cache WHERE guide_slug = ? AND (thread_slug = '' OR thread_slug IS NULL) ORDER BY indicator_id ASC LIMIT 1",
            (guide_slug,),
        ).fetchone()
        if not row:
            row = conn.execute(
                "SELECT indicator_id, provider, title, unit, source_url, series_json FROM indicators_cache WHERE guide_slug = ? ORDER BY indicator_id ASC LIMIT 1",
                (guide_slug,),
            ).fetchone()
    if not row:
        return None
    series = json.loads(row["series_json"] or "{}")
    if not series:
        return None
    return {
        "indicator_id": str(row["indicator_id"]),
        "provider": str(row["provider"]),
        "title": str(row["title"]),
        "unit": str(row["unit"]),
        "source_url": str(row["source_url"]),
        "scoreboard": summarize_scoreboard_metric(str(row["title"]), str(row["unit"]), series),
        "svg": render_tufte_svg(str(row["title"]), str(row["unit"]), series, str(row["source_url"])),
    }


def apply_thread_state_transition(
    conn: sqlite3.Connection,
    thread_info: dict,
    composed_piece: dict,
    router: NIMRouter | None = None,
) -> dict:
    """Evaluate and persist a Running Thread state update (`OPENED`, `CORROBORATED`, `TWIST`, `MIND_CHANGED`)."""
    slug = thread_info["slug"]
    prior_story = thread_info.get("story_so_far") or ""
    now_iso = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    event_date = now_iso[:10]
    src_ids = [s["item_id"] for s in composed_piece.get("sources") or []]

    decision: dict | None = None
    if router is not None and router.config.nvidia_api_key:
        user_msg = (
            f"GOVERNING QUESTION: {thread_info['question']}\n"
            f"CURRENT STORY SO FAR: {prior_story or '(Empty — thread not yet opened)'}\n\n"
            f"NEW PIECE HEADLINE: {composed_piece.get('headline', '')}\n"
            f"NEW PIECE BODY:\n{composed_piece.get('body_markdown', '')}\n"
        )
        try:
            raw, _ = router.chat_role(
                "extractor",
                [
                    {"role": "system", "content": THREAD_JUDGE_SYSTEM},
                    {"role": "user", "content": user_msg},
                ],
                temperature=0.1,
                max_tokens=1600,
                json_mode=True,
            )
            decision = parse_json_object(raw)
        except Exception:
            decision = None

    if not decision:
        op = "OPENED" if not prior_story else "TWIST"
        decision = {
            "operation": op,
            "node_headline": composed_piece.get("headline", "New development"),
            "body_note": (composed_piece.get("what_changes_the_story") or "")[:240],
            "updated_story_so_far": prior_story or (composed_piece.get("body_markdown") or "")[:360],
            "prior_view": "",
            "revised_view": "",
        }

    op = str(decision.get("operation") or "TWIST").upper()
    if op not in ("OPENED", "CORROBORATED", "TWIST", "MIND_CHANGED"):
        op = "TWIST"
    if not prior_story and op == "CORROBORATED":
        op = "OPENED"

    if op == "CORROBORATED":
        conn.execute(
            "UPDATE threads SET corroborating_count = corroborating_count + 1, updated_at = ? WHERE slug = ?",
            (now_iso, slug),
        )
        conn.commit()
        return {"thread_slug": slug, "operation": "CORROBORATED", "node_added": False, "node_headline": ""}

    dedup_basis = "|".join(sorted(src_ids)) if src_ids else f"{event_date}|{composed_piece.get('packet_id', '')}"
    node_id = hashlib.sha256(f"{slug}|{op}|{dedup_basis}".encode("utf-8")).hexdigest()[:14]
    new_story = str(decision.get("updated_story_so_far") or prior_story).strip()
    new_status = "REVISED" if op == "MIND_CHANGED" else ("INFLECTING" if op == "TWIST" else "OPEN")
    node_headline = str(decision.get("node_headline") or composed_piece.get("headline") or "")
    body_note = str(decision.get("body_note") or "")
    prior_v = str(decision.get("prior_view") or "")
    revised_v = str(decision.get("revised_view") or "")

    conn.execute(
        """
        INSERT OR REPLACE INTO thread_nodes(
            id, thread_slug, event_date, transition_type, headline, body_note,
            prior_view, revised_view, source_item_ids_json, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (node_id, slug, event_date, op, node_headline, body_note, prior_v, revised_v, json.dumps(sorted(src_ids)), now_iso),
    )
    conn.execute("DELETE FROM thread_nodes_fts WHERE id = ?", (node_id,))
    conn.execute(
        "INSERT INTO thread_nodes_fts(id, thread_slug, headline, body_note, prior_view, revised_view) VALUES (?, ?, ?, ?, ?, ?)",
        (node_id, slug, node_headline, body_note, prior_v, revised_v),
    )
    conn.execute(
        """
        UPDATE threads
        SET story_so_far = ?,
            status = ?,
            centroid_vector_json = CASE WHEN story_so_far != ? THEN '' ELSE centroid_vector_json END,
            started_at = CASE WHEN COALESCE(started_at, '') = '' THEN ? ELSE started_at END,
            updated_at = ?
        WHERE slug = ?
        """,
        (new_story, new_status, new_story, event_date, now_iso, slug),
    )
    conn.commit()
    return {
        "thread_slug": slug,
        "operation": op,
        "node_added": True,
        "node_id": node_id,
        "node_headline": node_headline,
    }


def upsert_sounding_tripwire(
    conn: sqlite3.Connection,
    *,
    packet_id: str,
    thread_slug: str,
    headline: str,
    condition_text: str,
    watching_metric: str,
) -> dict | None:
    """Persist a Glossed Leaf's empirical falsifier into `tripwires`."""
    cond = (condition_text or "").strip()
    if not cond:
        return None
    tw_id = hashlib.sha256(f"tw:{packet_id}:{cond[:80]}".encode("utf-8")).hexdigest()[:14]
    now_iso = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    existing = conn.execute("SELECT status, status_reason, triggered_by_item_id, created_at FROM tripwires WHERE id = ?", (tw_id,)).fetchone()
    status = str(existing["status"]) if existing else "HOLDING"
    reason = str(existing["status_reason"]) if existing else "Holding · set today"
    trig_item = str(existing["triggered_by_item_id"]) if existing else ""
    created_at = str(existing["created_at"]) if existing else now_iso

    conn.execute(
        """
        INSERT OR REPLACE INTO tripwires(
            id, packet_id, thread_slug, claim_headline, condition_text, watching_metric,
            status, status_reason, triggered_by_item_id, created_at, last_checked_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            tw_id,
            packet_id,
            thread_slug or "",
            headline,
            cond,
            watching_metric or "Subsequent primary releases",
            status,
            reason,
            trig_item,
            created_at,
            now_iso,
        ),
    )
    conn.commit()
    return {
        "id": tw_id,
        "packet_id": packet_id,
        "thread_slug": thread_slug or "",
        "claim_headline": headline,
        "condition": cond,
        "watching": watching_metric or "Subsequent primary releases",
        "status": status,
        "status_reason": reason,
        "triggered_by_item_id": trig_item,
    }


def evaluate_thread_tripwires(
    conn: sqlite3.Connection,
    thread_slug: str,
    composed_piece: dict,
    router: NIMRouter | None = None,
) -> list[dict]:
    """
    Re-evaluate pre-existing `HOLDING` / `STRAINED` tripwires on `thread_slug` against `composed_piece`.
    When a tripwire flips to `TRIPPED`, logs a public `SURPRISE_TRIGGERED` node on the thread!
    """
    if not thread_slug:
        return []
    current_pid = str(composed_piece.get("packet_id") or "")
    active_rows = conn.execute(
        """
        SELECT id, packet_id, claim_headline, condition_text, watching_metric, status
        FROM tripwires
        WHERE thread_slug = ? AND packet_id != ? AND status IN ('HOLDING', 'STRAINED')
        ORDER BY created_at DESC
        LIMIT 6
        """,
        (thread_slug, current_pid),
    ).fetchall()
    if not active_rows:
        return []

    now_iso = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    src_ids = [s["item_id"] for s in (composed_piece.get("sources") or []) if s.get("item_id")]
    lead_item_id = src_ids[0] if src_ids else ""

    if router is None or not router.config.nvidia_api_key:
        conn.executemany(
            "UPDATE tripwires SET last_checked_at = ? WHERE id = ?",
            [(now_iso, str(r["id"])) for r in active_rows],
        )
        conn.commit()
        return []

    tw_digest = "\n".join(
        f"- ID={r['id']} | Prior Claim: {r['claim_headline']} | Exit Condition: {r['condition_text']} | Current={r['status']}"
        for r in active_rows
    )
    user_msg = (
        f"ACTIVE TRIPWIRES ON THREAD '{thread_slug}':\n{tw_digest}\n\n"
        f"NEW VERIFIED EVIDENCE ({composed_piece.get('headline', '')}):\n"
        f"{composed_piece.get('claim', '')}\n{composed_piece.get('mechanism', '') or composed_piece.get('body_markdown', '')}"
    )
    try:
        raw, _ = router.chat_role(
            "extractor",
            [
                {"role": "system", "content": TRIPWIRE_EVAL_SYSTEM},
                {"role": "user", "content": user_msg},
            ],
            temperature=0.0,
            max_tokens=1600,
            json_mode=True,
        )
        parsed = parse_json_object(raw) or {}
        evals = parsed.get("evaluations") if isinstance(parsed.get("evaluations"), list) else []
    except Exception:
        evals = []

    by_id = {str(r["id"]): r for r in active_rows}
    updates: list[dict] = []

    for ev in evals:
        if not isinstance(ev, dict):
            continue
        tid = str(ev.get("id") or "")
        if tid not in by_id:
            continue
        new_st = str(ev.get("status") or "HOLDING").upper()
        if new_st not in ("HOLDING", "STRAINED", "TRIPPED"):
            new_st = "HOLDING"
        reason = str(ev.get("reason") or "").strip()[:200]
        old_st = str(by_id[tid]["status"])
        trig_id = lead_item_id if new_st in ("STRAINED", "TRIPPED") else ""

        conn.execute(
            """
            UPDATE tripwires
            SET status = ?, status_reason = ?, triggered_by_item_id = ?, last_checked_at = ?
            WHERE id = ?
            """,
            (new_st, reason or f"{new_st.title()} · checked {now_iso[:10]}", trig_id, now_iso, tid),
        )
        if new_st == "TRIPPED" and old_st != "TRIPPED":
            node_id = hashlib.sha256(f"tripped|{tid}|{now_iso[:10]}".encode("utf-8")).hexdigest()[:14]
            headline = f"Tripwire tripped: {by_id[tid]['claim_headline'][:60]}"
            conn.execute(
                """
                INSERT OR REPLACE INTO thread_nodes(
                    id, thread_slug, event_date, transition_type, headline, body_note,
                    prior_view, revised_view, source_item_ids_json, created_at
                ) VALUES (?, ?, ?, 'SURPRISE_TRIGGERED', ?, ?, ?, ?, ?, ?)
                """,
                (
                    node_id,
                    thread_slug,
                    now_iso[:10],
                    headline,
                    reason or by_id[tid]["condition_text"],
                    by_id[tid]["claim_headline"],
                    composed_piece.get("claim") or composed_piece.get("headline", ""),
                    json.dumps(src_ids),
                    now_iso,
                ),
            )
            conn.execute("DELETE FROM thread_nodes_fts WHERE id = ?", (node_id,))
            conn.execute(
                "INSERT INTO thread_nodes_fts(id, thread_slug, headline, body_note, prior_view, revised_view) VALUES (?, ?, ?, ?, ?, ?)",
                (
                    node_id,
                    thread_slug,
                    headline,
                    reason or by_id[tid]["condition_text"],
                    by_id[tid]["claim_headline"],
                    composed_piece.get("claim") or "",
                ),
            )
        updates.append({"tripwire_id": tid, "old_status": old_st, "new_status": new_st, "reason": reason})

    conn.commit()
    return updates
