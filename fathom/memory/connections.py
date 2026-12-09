"""
Adversarial Cross-Family Thread Connection Court (`fathom/memory/connections.py`).

Implements `docs/pipeline-todo.md` Item #4 ("Connections between threads"):
  1. Candidate Proposal:
       - A single multi-source packet scores strongly against TWO distinct Running Threads (`t_a`, `t_b`), OR
       - Two active threads share a converged primary citation / strong semantic bridge (`cos >= 0.40`).
  2. Adversarial Two-Family Court:
       - Proposer (`extractor` / NVIDIA family): Argues for a concrete 1-sentence link (`<= 22 words`)
         naming the shared mechanism, bottleneck, policy spillover, actor, or empirical contradiction —
         or returns `has_tie: false`.
       - Hostile Skeptic (`cross_family_critic` / MiniMax or Poolside, `exclude_family`): Attacks vague
         thematic/keyword analogies ("Both involve China/AI" -> `REJECTED`).
       - Verdicts: `APPROVED` (`approved=1`), `BORDERLINE_EIC` (`approved=0`, queued for human approval),
         or `REJECTED` (discarded).
  3. Strength = `COUNT(*)` of independent approved crossings over time, NEVER model confidence!
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
import time
from pathlib import Path

from fathom.catalogue import (
    CATALOGUE_CLASSES,
    GUIDE_TO_CLASS,
    classify_catalogue_classes,
    provenance_for_pedigree,
)
from fathom.db import unpack_vector_f32
from fathom.llm.decisions import DecisionJudge
from fathom.llm.registry import EMBED_PRIMARY_MODEL
from fathom.llm.router import NIMRouter, cosine_similarity, parse_json_object
from fathom.memory.threads import score_threads_for_packet

VALID_LINK_KINDS = {
    "SHARED_MECHANISM",
    "SHARED_BOTTLENECK",
    "POLICY_SPILLOVER",
    "EMPIRICAL_CONTRADICTION",
    "SHARED_ACTOR",
}

LINK_KIND_LABELS = {
    "SHARED_BOTTLENECK": "Shared bottleneck",
    "POLICY_SPILLOVER": "Policy spillover",
    "SHARED_MECHANISM": "Shared mechanism",
    "EMPIRICAL_CONTRADICTION": "Empirical tension",
    "SHARED_ACTOR": "Shared actor",
}

TIE_PROPOSER_SYSTEM = """You propose strictly earned structural links between two Fathom Ongoing Questions based on concrete evidence.
If the two questions merely share a broad topic or country ("Both mention AI" or "Both mention India") without a specific causal mechanism, physical bottleneck, shared actor, or direct policy spillover in the evidence, return `{"has_tie": false}`!
If a genuine structural tie exists in the evidence, state the real-world causal link directly in ONE plain-English sentence (`<= 22 words`, zero hype).
CRITICAL STYLE RULE: NEVER use internal words like "Thread", "Thread A", "Thread B", "Question A", "drawer", "object", "accession", or "tripwire" — name the actual real-world subjects directly!

Return ONLY valid JSON:
{
  "has_tie": true,
  "link_kind": "SHARED_MECHANISM|SHARED_BOTTLENECK|POLICY_SPILLOVER|EMPIRICAL_CONTRADICTION|SHARED_ACTOR",
  "reason_sentence": "One crisp plain-English sentence stating how the two real-world forces concretely touch"
}"""

TIE_SKEPTIC_SYSTEM = """You are Fathom's Hostile Cross-Family Connection Skeptic.
Your job is to kill forced, vague, or purely thematic thread connections.
Inspect THREAD A, THREAD B, the EVIDENCE, and the PROPOSED 1-SENTENCE TIE:
- `APPROVED`: Concrete, undeniable causal mechanism, physical input bottleneck, policy spillover, or empirical tension directly supported by the evidence.
- `BORDERLINE_EIC`: Plausible structural link, but indirect enough that the human Editor-in-Chief should decide.
- `REJECTED`: Forced analogy, broad topic/country overlap, or unsupported extrapolation.

Return ONLY valid JSON:
{
  "verdict": "APPROVED|BORDERLINE_EIC|REJECTED",
  "critique": "1 short sentence explaining why"
}"""


def canonical_thread_pair(slug_1: str, slug_2: str) -> tuple[str, str]:
    return (slug_1, slug_2) if slug_1 < slug_2 else (slug_2, slug_1)


def _sanitize_plain_language_reason(reason: str) -> str:
    """Ensure connection sentences never leak retired pipeline jargon (`thread`, `drawer`, `tripwire`, `object`, `accession`)."""
    import re as _re

    s = (reason or "").strip()
    s = _re.sub(r"\bin\s+Thread\s+[AB]\b", "", s, flags=_re.I)
    s = _re.sub(r"\bThread\s+[AB]\b", "the other question", s, flags=_re.I)
    s = _re.sub(r"\bBoth\s+threads\b", "Both questions", s, flags=_re.I)
    s = _re.sub(r"\bthreads\b", "questions", s, flags=_re.I)
    s = _re.sub(r"\bthread\b", "question", s, flags=_re.I)
    s = _re.sub(r"\btripwires?\b", "tests", s, flags=_re.I)
    s = _re.sub(r"\s{2,}", " ", s).strip(" ,;.")
    return f"{s}." if s and not s.endswith((".", "!", "?")) else s


def adjudicate_thread_crossing(
    conn: sqlite3.Connection,
    thread_a_info: dict,
    thread_b_info: dict,
    evidence_summary: str,
    source_item_ids: list[str],
    crossing_key: str,
    router: NIMRouter,
) -> dict | None:
    """Run the 2-family Proposer -> Hostile Skeptic court on a candidate `(thread_a, thread_b)` crossing."""
    slug_a, slug_b = canonical_thread_pair(thread_a_info["slug"], thread_b_info["slug"])
    if slug_a == slug_b:
        return None
    if thread_a_info["slug"] != slug_a:
        thread_a_info, thread_b_info = thread_b_info, thread_a_info

    today = time.strftime("%Y-%m-%d", time.gmtime())
    evidence_basis = "|".join(sorted(source_item_ids)) if source_item_ids else f"{today}:{crossing_key}"
    crossing_id = hashlib.sha256(f"{slug_a}|{slug_b}|{evidence_basis}".encode("utf-8")).hexdigest()[:16]
    existing = conn.execute("SELECT id, skeptic_verdict, approved, reason_sentence FROM thread_crossings WHERE id = ?", (crossing_id,)).fetchone()
    if existing:
        return {
            "id": str(existing["id"]),
            "thread_a": slug_a,
            "thread_b": slug_b,
            "verdict": str(existing["skeptic_verdict"]),
            "approved": bool(existing["approved"]),
            "reason_sentence": str(existing["reason_sentence"]),
        }

    if not router.config.nvidia_api_key:
        return None

    context_blob = (
        f"THREAD A ({slug_a}): {thread_a_info['question']}\n"
        f"Story A so far: {thread_a_info.get('story_so_far') or '(opening)'}\n\n"
        f"THREAD B ({slug_b}): {thread_b_info['question']}\n"
        f"Story B so far: {thread_b_info.get('story_so_far') or '(opening)'}\n\n"
        f"BRIDGING EVIDENCE:\n{evidence_summary}"
    )

    try:
        prop_raw, prop_spec = router.chat_role(
            "extractor",
            [
                {"role": "system", "content": TIE_PROPOSER_SYSTEM},
                {"role": "user", "content": context_blob},
            ],
            temperature=0.1,
            max_tokens=1200,
            json_mode=True,
        )
        prop = parse_json_object(prop_raw) or {}
    except Exception:
        return None

    if not prop.get("has_tie") or not str(prop.get("reason_sentence") or "").strip():
        return None

    link_kind = str(prop.get("link_kind") or "SHARED_MECHANISM").upper()
    if link_kind not in VALID_LINK_KINDS:
        link_kind = "SHARED_MECHANISM"
    reason_sentence = _sanitize_plain_language_reason(str(prop["reason_sentence"]).strip()[:220])

    # Hostile Skeptic from a DIFFERENT model family!
    skeptic_user = f"{context_blob}\n\nPROPOSED TIE ({link_kind}): {reason_sentence}"
    try:
        skep_raw, skep_spec = router.chat_role(
            "cross_family_critic",
            [
                {"role": "system", "content": TIE_SKEPTIC_SYSTEM},
                {"role": "user", "content": skeptic_user},
            ],
            temperature=0.0,
            max_tokens=1200,
            json_mode=True,
            exclude_family=prop_spec.family,
        )
        skep = parse_json_object(skep_raw) or {}
    except Exception:
        return None

    verdict = str(skep.get("verdict") or "REJECTED").upper()
    if verdict not in ("APPROVED", "BORDERLINE_EIC", "REJECTED"):
        verdict = "REJECTED"
    if verdict == "REJECTED":
        return None

    # Layer System-1 calibrated probability check when `gemini-decision-1` is enabled
    if verdict == "APPROVED":
        cal_ok, _ = DecisionJudge(conn, router=router).calibrate_crossing_tie(context_blob, reason_sentence)
        if not cal_ok:
            verdict = "BORDERLINE_EIC"

    approved_int = 1 if verdict == "APPROVED" else 0
    now_iso = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    conn.execute(
        """
        INSERT OR REPLACE INTO thread_crossings(
            id, thread_a, thread_b, crossing_date, link_kind, reason_sentence,
            source_item_ids_json, proposer_model, skeptic_model, skeptic_verdict, approved, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            crossing_id,
            slug_a,
            slug_b,
            today,
            link_kind,
            reason_sentence,
            json.dumps(source_item_ids[:6]),
            prop_spec.model_id,
            skep_spec.model_id,
            verdict,
            approved_int,
            now_iso,
        ),
    )
    conn.commit()
    return {
        "id": crossing_id,
        "thread_a": slug_a,
        "thread_b": slug_b,
        "link_kind": link_kind,
        "reason_sentence": reason_sentence,
        "verdict": verdict,
        "approved": bool(approved_int),
        "proposer_model": prop_spec.model_id,
        "skeptic_model": skep_spec.model_id,
    }


def discover_and_adjudicate_crossings(
    conn: sqlite3.Connection,
    packets_with_soundings: list[tuple[dict, dict]],
    router: NIMRouter,
    *,
    stream_entries: list[dict] | None = None,
    max_pairs_per_run: int = 8,
) -> list[dict]:
    """
    Propose & adjudicate strictly earned crossings from three real evidence channels:
      1. Edition Soundings that score strongly against >=2 distinct Running Threads.
      2. Cross-Domain Stream Clusters (`thread_hook` + `secondary_thread_hook` across distinct Field Guides/Classes).
      3. Active Running Threads with strong centroid bridges (`cos >= 0.42`) and non-empty `story_so_far`.
    """
    recorded: list[dict] = []
    tried_pairs: set[tuple[str, str]] = set()

    # 1. Packet-driven multi-thread bridges
    for pkt, sounding in packets_with_soundings:
        if len(recorded) >= max_pairs_per_run:
            break
        scored = score_threads_for_packet(conn, pkt, min_cosine=0.33)
        if len(scored) < 2:
            continue
        t1 = scored[0][1]
        for sc2, t2 in scored[1:3]:
            if sc2 < 0.34:
                continue
            pair = canonical_thread_pair(t1["slug"], t2["slug"])
            if pair in tried_pairs:
                continue
            tried_pairs.add(pair)
            ev_txt = (
                f"Headline: {sounding.get('headline', '')}\n"
                f"Claim: {sounding.get('claim') or sounding.get('body_markdown', '')}\n"
                f"Mechanism: {sounding.get('mechanism', '')}"
            )
            src_ids = [s["item_id"] for s in (sounding.get("sources") or []) if s.get("item_id")]
            res = adjudicate_thread_crossing(
                conn,
                t1,
                t2,
                ev_txt,
                src_ids,
                crossing_key=str(sounding.get("packet_id") or "pkt"),
                router=router,
            )
            if res:
                recorded.append(res)
                if len(recorded) >= max_pairs_per_run:
                    break

    # 2. Cross-Guide Stream Wire Clusters (prioritizing cross-Guide / cross-Class bridges!)
    if stream_entries and len(recorded) < max_pairs_per_run:
        thread_lookup = {
            str(r["slug"]): dict(r)
            for r in conn.execute("SELECT slug, guide_slug, question, story_so_far FROM threads").fetchall()
        }
        bridge_streams = [
            e
            for e in stream_entries
            if e.get("thread_hook")
            and e.get("secondary_thread_hook")
            and e["thread_hook"]["guide_slug"] != e["secondary_thread_hook"]["guide_slug"]
        ]
        for e in bridge_streams:
            if len(recorded) >= max_pairs_per_run:
                break
            s_a = e["thread_hook"]["slug"]
            s_b = e["secondary_thread_hook"]["slug"]
            pair = canonical_thread_pair(s_a, s_b)
            if pair in tried_pairs or s_a not in thread_lookup or s_b not in thread_lookup:
                continue
            tried_pairs.add(pair)
            lead = e["lead_link"]
            rel_titles = "; ".join(f"{r['source_name']}: {r['title']}" for r in (e.get("related_links") or [])[:3])
            lead_row = conn.execute("SELECT clean_text FROM items WHERE id = ?", (lead["item_id"],)).fetchone()
            snippet = str(lead_row["clean_text"])[:900] if lead_row else ""
            ev_txt = (
                f"Stream Dispatch ({e['accession_id']}): {e['delta_line']}\n"
                f"Lead Source ({lead['source_name']}): {lead['title']}\n"
                f"Supporting Links: {rel_titles}\n"
                f"Excerpt: {snippet}"
            )
            src_ids = [lead["item_id"], *[r["item_id"] for r in (e.get("related_links") or [])[:3]]]
            res = adjudicate_thread_crossing(
                conn,
                thread_lookup[s_a],
                thread_lookup[s_b],
                ev_txt,
                src_ids,
                crossing_key=e["cluster_id"],
                router=router,
            )
            if res:
                recorded.append(res)

    # 2b. Cross-Guide Corpus Item Bridges (real embedded factual items bridging two distinct Field Guides)
    if len(recorded) < max_pairs_per_run:
        t_rows = conn.execute(
            "SELECT slug, guide_slug, question, story_so_far, centroid_vector_json FROM threads WHERE centroid_vector_json != ''"
        ).fetchall()
        thread_vecs = []
        thread_map = {}
        for tr in t_rows:
            try:
                tv = json.loads(tr["centroid_vector_json"])
                td = dict(tr)
                thread_vecs.append((td["slug"], td["guide_slug"], tv))
                thread_map[td["slug"]] = td
            except Exception:
                continue

        if len(thread_vecs) >= 2:
            existing_pairs = {
                canonical_thread_pair(str(r[0]), str(r[1]))
                for r in conn.execute("SELECT thread_a, thread_b FROM thread_crossings").fetchall()
            }
            item_rows = conn.execute(
                """
                SELECT i.id, i.title, i.clean_text, s.name AS source_name, e.vector_blob
                FROM items i
                JOIN sources s ON s.id = i.source_id
                JOIN embeddings_cache e ON e.content_hash = i.content_hash AND e.model = ?
                WHERE i.noise_filtered = 0 AND i.is_satire = 0
                  AND s.pedigree != 'MICROBLOG_RADAR'
                  AND i.access_state IN ('OPEN_FULL_PDF', 'OPEN_FULL_TEXT')
                  AND e.vector_blob IS NOT NULL
                  AND (
                    EXISTS (SELECT 1 FROM stream_entries se WHERE se.lead_item_id = i.id)
                    OR EXISTS (SELECT 1 FROM accession_ledger al WHERE al.object_key = i.id AND al.object_kind IN ('UNHEARD', 'OPENING_LINE'))
                    OR EXISTS (
                        SELECT 1 FROM decision_scores ds
                        WHERE ds.item_id = i.id AND ds.information_gain >= 2.05 AND ds.is_promo_or_roundup_prob < 0.35
                    )
                  )
                ORDER BY i.published_ts DESC
                LIMIT 650
                """,
                (EMBED_PRIMARY_MODEL,),
            ).fetchall()

            best_by_pair: dict[tuple[str, str], tuple[float, sqlite3.Row]] = {}
            for ir in item_rows:
                iv = list(unpack_vector_f32(bytes(ir["vector_blob"])))
                sims = sorted([(cosine_similarity(iv, tv), slug, g) for slug, g, tv in thread_vecs], reverse=True)
                top1 = sims[0]
                if top1[0] < 0.35:
                    continue
                top_cross = next((x for x in sims[1:] if x[2] != top1[2] and x[0] >= 0.31), None)
                if not top_cross:
                    continue
                pair = canonical_thread_pair(top1[1], top_cross[1])
                if pair in tried_pairs or pair in existing_pairs:
                    continue
                bridge_score = top1[0] + top_cross[0]
                if pair not in best_by_pair or bridge_score > best_by_pair[pair][0]:
                    best_by_pair[pair] = (bridge_score, ir)

            for pair, (_, ir) in sorted(best_by_pair.items(), key=lambda kv: -kv[1][0]):
                if len(recorded) >= max_pairs_per_run:
                    break
                tried_pairs.add(pair)
                ev_txt = (
                    f"Source ({ir['source_name']}): {ir['title']}\n"
                    f"Excerpt: {str(ir['clean_text'])[:1200]}"
                )
                res = adjudicate_thread_crossing(
                    conn,
                    thread_map[pair[0]],
                    thread_map[pair[1]],
                    ev_txt,
                    [str(ir["id"])],
                    crossing_key=str(ir["id"]),
                    router=router,
                )
                if res:
                    recorded.append(res)

    # 3. Active thread-to-thread structural bridges (only among opened threads with real `story_so_far`)
    if len(recorded) < max_pairs_per_run:
        active_threads = conn.execute(
            "SELECT slug, guide_slug, question, story_so_far, centroid_vector_json "
            "FROM threads WHERE story_so_far != '' AND centroid_vector_json != ''"
        ).fetchall()
        parsed_threads = []
        for r in active_threads:
            try:
                vec = json.loads(r["centroid_vector_json"])
                parsed_threads.append((dict(r), vec))
            except Exception:
                continue

        cand_bridges: list[tuple[float, dict, dict]] = []
        for i in range(len(parsed_threads)):
            for j in range(i + 1, len(parsed_threads)):
                ta, va = parsed_threads[i]
                tb, vb = parsed_threads[j]
                pair = canonical_thread_pair(ta["slug"], tb["slug"])
                if pair in tried_pairs:
                    continue
                cos = cosine_similarity(va, vb)
                if cos >= 0.42:
                    cand_bridges.append((cos, ta, tb))
        cand_bridges.sort(key=lambda x: x[0], reverse=True)

        for _, ta, tb in cand_bridges[: max_pairs_per_run - len(recorded)]:
            pair = canonical_thread_pair(ta["slug"], tb["slug"])
            tried_pairs.add(pair)
            ev_txt = f"Thread A story: {ta['story_so_far']}\nThread B story: {tb['story_so_far']}"
            res = adjudicate_thread_crossing(
                conn,
                ta,
                tb,
                ev_txt,
                source_item_ids=[],
                crossing_key="thread_state_bridge",
                router=router,
            )
            if res:
                recorded.append(res)

    return recorded


def load_connected_threads_for_slug(conn: sqlite3.Connection, thread_slug: str, limit: int = 4) -> list[dict]:
    if not thread_slug:
        return []
    rows = conn.execute(
        """
        SELECT
            CASE WHEN tc.thread_a = ? THEN tc.thread_b ELSE tc.thread_a END AS peer_slug,
            COUNT(*) AS crossings_count,
            MAX(tc.reason_sentence) AS reason_sentence,
            MAX(tc.link_kind) AS link_kind,
            t.guide_slug,
            t.question
        FROM thread_crossings tc
        JOIN threads t ON t.slug = (CASE WHEN tc.thread_a = ? THEN tc.thread_b ELSE tc.thread_a END)
        WHERE tc.approved = 1 AND (tc.thread_a = ? OR tc.thread_b = ?)
        GROUP BY peer_slug
        ORDER BY crossings_count DESC, MAX(tc.created_at) DESC
        LIMIT ?
        """,
        (thread_slug, thread_slug, thread_slug, thread_slug, limit),
    ).fetchall()
    return [
        {
            "slug": str(r["peer_slug"]),
            "guide_slug": str(r["guide_slug"]),
            "question": str(r["question"]),
            "crossings_count": int(r["crossings_count"]),
            "link_kind": str(r["link_kind"]),
            "reason_sentence": str(r["reason_sentence"]),
        }
        for r in rows
    ]


def _resolve_item_receipts(conn: sqlite3.Connection, item_ids: list[str]) -> list[dict]:
    if not item_ids:
        return []
    ph = ",".join("?" for _ in item_ids)
    rows = conn.execute(
        f"""
        SELECT i.id, i.title, i.url, i.pdf_url, i.published_at, i.access_state, i.ui_icon, i.has_paywall,
               s.name AS source_name, s.tier, s.pedigree, s.region, s.beat
        FROM items i
        JOIN sources s ON s.id = i.source_id
        WHERE i.id IN ({ph})
        """,
        tuple(item_ids),
    ).fetchall()
    by_id = {str(r["id"]): r for r in rows}
    out: list[dict] = []
    for iid in item_ids:
        r = by_id.get(str(iid))
        if not r:
            continue
        prov = provenance_for_pedigree(str(r["pedigree"]), int(r["tier"]))
        p_cls, _, _ = classify_catalogue_classes(
            region=str(r["region"]),
            beat=str(r["beat"]),
            title=str(r["title"]),
            text="",
        )
        out.append(
            {
                "item_id": str(r["id"]),
                "title": str(r["title"]),
                "url": str(r["pdf_url"] or r["url"]) if str(r["access_state"]) == "OPEN_FULL_PDF" else str(r["url"]),
                "source_name": str(r["source_name"]),
                "published_at": str(r["published_at"]),
                "catalogue_class": p_cls,
                "provenance_kind": prov["kind"],
                "provenance_wash": prov["wash"],
                "provenance_glyph": prov["glyph"],
                "ui_icon": str(r["ui_icon"]),
                "has_paywall": bool(r["has_paywall"]),
            }
        )
    return out


def build_connections_atlas_payload(conn: sqlite3.Connection) -> dict:
    """
    Build live network nodes, verified causal edges (with resolved source receipts),
    domain-to-domain summary matrix, and multi-class story bridges for `connections.json` & `network.json`.
    """
    nodes_rows = conn.execute(
        """
        SELECT t.slug, t.guide_slug, g.title AS guide_title, t.question, t.story_so_far,
               t.status, t.corroborating_count,
               (SELECT COUNT(*) FROM thread_nodes tn WHERE tn.thread_slug = t.slug) AS knot_count,
               (SELECT COUNT(*) FROM tripwires tw WHERE tw.thread_slug = t.slug AND tw.status IN ('STRAINED', 'TRIPPED')) AS alert_tripwires,
               (SELECT COUNT(*) FROM stream_entries se WHERE se.thread_slug = t.slug) AS stream_count
        FROM threads t
        JOIN field_guides g ON g.slug = t.guide_slug
        ORDER BY g.sort_order ASC, t.slug ASC
        """
    ).fetchall()

    thread_meta: dict[str, dict] = {}
    nodes_out: list[dict] = []
    for r in nodes_rows:
        slug = str(r["slug"])
        g_slug = str(r["guide_slug"])
        cls_code = GUIDE_TO_CLASS.get(g_slug, "EC")
        dom_info = CATALOGUE_CLASSES[cls_code]
        reg_lens = "india" if g_slug == "india-in-the-world" else "global"
        node_obj = {
            "slug": slug,
            "guide_slug": g_slug,
            "guide_title": str(r["guide_title"]),
            "domain_code": cls_code,
            "domain_slug": dom_info["slug"],
            "domain_name": dom_info["name"],
            "palette_family": dom_info["palette_family"],
            "region_lens": reg_lens,
            "catalogue_class": cls_code,
            "catalogue_class_name": dom_info["name"],
            "question": str(r["question"]),
            "story_so_far": str(r["story_so_far"] or ""),
            "status": str(r["status"]),
            "knot_count": int(r["knot_count"]),
            "corroborating_count": int(r["corroborating_count"]),
            "stream_count": int(r["stream_count"]),
            "tripwire_alert": int(r["alert_tripwires"]) > 0,
            "weight": max(1, int(r["knot_count"]) + int(r["corroborating_count"]) + int(r["stream_count"])),
        }
        thread_meta[slug] = node_obj
        nodes_out.append(node_obj)

    raw_crossings = conn.execute(
        """
        SELECT id, thread_a, thread_b, crossing_date, link_kind, reason_sentence, source_item_ids_json
        FROM thread_crossings
        WHERE approved = 1
        ORDER BY created_at DESC
        """
    ).fetchall()

    grouped_edges: dict[tuple[str, str], dict] = {}
    domain_pair_counts: dict[tuple[str, str], dict] = {}

    for rc in raw_crossings:
        ta, tb = str(rc["thread_a"]), str(rc["thread_b"])
        pair = (ta, tb)
        item_ids = json.loads(rc["source_item_ids_json"] or "[]")
        if pair not in grouped_edges:
            ma = thread_meta.get(ta, {})
            mb = thread_meta.get(tb, {})
            lk = str(rc["link_kind"])
            grouped_edges[pair] = {
                "thread_a": ta,
                "thread_b": tb,
                "guide_a": ma.get("guide_slug", ""),
                "guide_b": mb.get("guide_slug", ""),
                "domain_a": ma.get("domain_code", "EC"),
                "domain_b": mb.get("domain_code", "EC"),
                "class_a": ma.get("domain_code", "EC"),
                "class_b": mb.get("domain_code", "EC"),
                "is_cross_guide": ma.get("guide_slug") != mb.get("guide_slug"),
                "is_cross_class": ma.get("domain_code") != mb.get("domain_code"),
                "weight": 0,
                "link_kind": lk,
                "verb_label": LINK_KIND_LABELS.get(lk, "Structural link"),
                "reason_sentence": _sanitize_plain_language_reason(str(rc["reason_sentence"])),
                "last_crossed_at": str(rc["crossing_date"]),
                "_item_ids": [],
                "crossings_history": [],
            }
        ge = grouped_edges[pair]
        ge["weight"] += 1
        for iid in item_ids:
            if iid not in ge["_item_ids"]:
                ge["_item_ids"].append(iid)
        ge["crossings_history"].append(
            {
                "id": str(rc["id"]),
                "date": str(rc["crossing_date"]),
                "link_kind": str(rc["link_kind"]),
                "reason_sentence": _sanitize_plain_language_reason(str(rc["reason_sentence"])),
            }
        )

        ga, gb = ge["guide_a"], ge["guide_b"]
        if ga and gb and ga != gb:
            dp = (ga, gb) if ga < gb else (gb, ga)
            if dp not in domain_pair_counts:
                domain_pair_counts[dp] = {
                    "guide_a": dp[0],
                    "guide_b": dp[1],
                    "class_a": GUIDE_TO_CLASS.get(dp[0], "EC"),
                    "class_b": GUIDE_TO_CLASS.get(dp[1], "EC"),
                    "verified_crossings": 0,
                    "latest_reason": str(rc["reason_sentence"]),
                    "link_kind": str(rc["link_kind"]),
                }
            domain_pair_counts[dp]["verified_crossings"] += 1

    edges_out: list[dict] = []
    for ge in sorted(grouped_edges.values(), key=lambda x: (-x["weight"], x["thread_a"])):
        item_ids = ge.pop("_item_ids")[:6]
        ge["receipts"] = _resolve_item_receipts(conn, item_ids)
        edges_out.append(ge)

    # Cross-domain & cross-theme live story bridges from Stream & Published Soundings
    story_bridges: list[dict] = []
    for sr in conn.execute(
        "SELECT accession_id, primary_class, region_lens, secondary_classes_json, delta_line, entry_json FROM stream_entries ORDER BY published_ts DESC LIMIT 35"
    ).fetchall():
        secs = json.loads(sr["secondary_classes_json"] or "[]")
        e_obj = json.loads(sr["entry_json"] or "{}")
        themes = e_obj.get("themes") or []
        if not secs and len(themes) < 2:
            continue
        lead = e_obj.get("lead_link") or {}
        p_code = str(sr["primary_class"]) if str(sr["primary_class"]) in CATALOGUE_CLASSES else "VA"
        story_bridges.append(
            {
                "accession_id": str(sr["accession_id"]),
                "kind": "stream",
                "domain_code": p_code,
                "domain_name": CATALOGUE_CLASSES[p_code]["name"],
                "secondary_domains": secs,
                "region_lens": str(sr["region_lens"] or "global"),
                "primary_class": p_code,
                "secondary_classes": secs,
                "themes": themes,
                "headline": str(sr["delta_line"]),
                "url": lead.get("url", ""),
                "source_name": lead.get("source_name", ""),
                "provenance_glyph": lead.get("provenance_glyph", "●"),
                "thread_slug": (e_obj.get("thread_hook") or {}).get("slug", ""),
                "secondary_thread_slug": (e_obj.get("secondary_thread_hook") or {}).get("slug", ""),
            }
        )

    borderline_rows = conn.execute(
        """
        SELECT id, thread_a, thread_b, link_kind, reason_sentence, crossing_date
        FROM thread_crossings
        WHERE approved = 0 AND skeptic_verdict = 'BORDERLINE_EIC'
        ORDER BY created_at DESC
        LIMIT 20
        """
    ).fetchall()

    guides_rows = conn.execute(
        "SELECT slug, title, subtitle FROM field_guides WHERE active = 1 ORDER BY sort_order ASC"
    ).fetchall()
    domains_out = [
        {
            "guide_slug": str(g["slug"]),
            "title": str(g["title"]),
            "subtitle": str(g["subtitle"]),
            "domain_code": GUIDE_TO_CLASS.get(str(g["slug"]), "EC"),
            "catalogue_class": GUIDE_TO_CLASS.get(str(g["slug"]), "EC"),
            "palette_family": CATALOGUE_CLASSES[GUIDE_TO_CLASS.get(str(g["slug"]), "EC")]["palette_family"],
            "thread_count": sum(1 for n in nodes_out if n["guide_slug"] == str(g["slug"])),
        }
        for g in guides_rows
    ]

    return {
        "updated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "classes": CATALOGUE_CLASSES,
        "domains": domains_out,
        "domain_bridges": sorted(domain_pair_counts.values(), key=lambda x: -x["verified_crossings"]),
        "nodes": nodes_out,
        "edges": edges_out,
        "story_bridges": story_bridges[:20],
        "borderline_eic_queue": [dict(r) for r in borderline_rows],
    }


def export_connections_atlas(conn: sqlite3.Connection, target_path: Path) -> dict:
    payload = build_connections_atlas_payload(conn)
    target_path.parent.mkdir(parents=True, exist_ok=True)
    for out_path in (target_path, target_path.parent / "network.json"):
        tmp = out_path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        tmp.replace(out_path)
    return {
        "atlas_nodes": len(payload["nodes"]),
        "atlas_edges": len(payload["edges"]),
        "story_bridges": len(payload["story_bridges"]),
    }
