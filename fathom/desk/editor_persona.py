"""
Canonical Editor-in-Chief Persona & Slate Selection Gate (`fathom/desk/editor_persona.py`).

Unifies Fathom's editorial taste in one place instead of scattering ad-hoc prompts:
  - `FATHOM_EDITORIAL_CHARTER`: core intellectual voice, positive taste signals,
    and explicit anti-taste rejection patterns.
  - `build_batch_judge_system_prompt()`: Stage-1 per-item rubric used by `DecisionJudge`.
  - `select_*_with_editor()`: pre-composition Editor-in-Chief slate selection across
    all three temporal speeds (`stream`, `opening_lines`, `unheard`, `soundings_packets`)
    routed through `cross_family_critic` (`minimaxai/minimax-m3.1-flash`, fallback Poolside).
  - `rank_final_soundings_with_editor()`: post-composition `#1..#N` homepage lead ordering.
"""

from __future__ import annotations

from collections.abc import Callable
import json
import re

from fathom.desk.text_hygiene import clean_snippet_for_llm
from fathom.llm.router import NIMRouter, parse_json_object

FATHOM_EDITORIAL_CHARTER = """FATHOM EDITORIAL CHARTER:
Fathom is a curiosity-first, multi-speed editorial intelligence engine for a numerate generalist reader.
Each section carries its own distinct mission and curatorial logic, and great developments may legitimately appear in more than one speed when they earn it:
  - Speed 1 (`What's new` — Fast 72h Stream): Consequential developments as they happen across politics, geopolitics, AI, technology, macroeconomics, finance, stock markets, energy/minerals, science, history, law, and philosophy — including frontier AI releases/evals/lab news, major M&A/capex/market/rate moves, legislation/court rulings/elections/sanctions, landmark institutional reports (e.g. OECD, BIS, IMF), and sharp scoops from underrated regional or specialist publications.
  - Speed 2A (`Long reads` — Opening Lines): Durable, voice-driven essays and features with a non-obvious mechanism, historical or philosophical depth, or base-rate correction.
  - Speed 2B (`Research few have noticed` — Unheard): Primary papers, working papers, think-tank reports, central-bank research, and government briefs whose empirical findings matter outside a single specialist subfield and have low mainstream overlap.
  - Speed 3 (`Our stories` — Soundings): Deep multi-source investigations (and landmark solo primary documents) where primary evidence collides with independent analysis and yields a falsifiable tripwire.

POSITIVE TASTE SIGNALS (Reward):
  1. Concrete causal mechanisms, base-rate reality checks, and hard magnitudes (unit costs, lead times, institutional bottlenecks, market moves, biological/physical constraints).
  2. Frame-shifting essays written from first principles or hard-won domain craft rather than summary journalism.
  3. Under-reported primary research, empirical audits, legal/institutional histories, and policy briefs from any subject area or geography purely on merit.
  4. Productive collision between primary evidence (papers, court/regulatory records, datasets) and sharp independent analysis.

MERIT-FIRST PRINCIPLE (No Artificial Quotas or Forced Padding):
  - Judge every candidate strictly on insight, consequence, and intellectual merit. NEVER pad counts, fill category slots, or enforce artificial regional, domain, or outlet quotas just for "representativeness".
  - Regional/domain tags exist for reader filtering, not as selection quotas. Select everything that genuinely clears the section's bar and cut everything that does not.

ANTI-TASTE REJECTION LIST (Cut aggressively across all speeds):
  1. Generic vendor marketing, PR fluff without substance, affiliate listicles, and clickbait SEO mills.
  2. Routine administrative housekeeping (holiday calendars, routine treasury/repo auction notices, ceremonial opening remarks without data or policy substance).
  3. Redundant rewrites repeating the exact same fact without adding a distinct source, mechanism, or hard number.
  4. Trivial `+0.5%` benchmark hype or derivative "everything changed this week" summaries lacking concrete specifics.
  5. Partisan outrage without evidence, link dumps, open threads, podcast promo stubs, or weak filler."""

SPEED_SELECTION_BRIEFS: dict[str, str] = {
    "stream": (
        "SPEED 1 (`STREAM` — What's new / Fast 72h Wire): Curate a crisp, high-signal rolling stream of consequential developments across ALL domains "
        "(AI & computing, politics & geopolitics, economics, finance & stock markets, energy & critical minerals, science, history, law, and philosophy). "
        "Include major frontier AI releases/research/safety/chip moves, consequential market/rate/M&A/capex shifts, major policy/treaty/court/sanctions actions, "
        "landmark institutional releases (e.g. OECD, BIS, IMF, central banks), notable science/history/philosophy dispatches, AND sharp scoops from underrated specialist or regional outlets. "
        "Do NOT apply essay-length bias or punish breaking news, markets, or AI developments for being fast-moving. "
        "Select EVERY genuinely consequential cluster that clears the bar (do NOT pad weak items to hit a quota), ordered strongest/most consequential first. "
        "CUT: duplicate clusters covering the exact same event, trivial product/PR chatter, routine administrative notices, and low-substance filler."
    ),
    "opening_lines": (
        "SPEED 2A (`OPENING LINES` — Worth the time / Long reads): Select essays a curious reader will still remember next month, judged purely on intellectual depth and originality. "
        "Reward original voice, base-rate demolitions, concrete industrial/scientific/historical/philosophical explanations, and durable `lindy` essays. "
        "Select only essays that genuinely earn a reader's ten minutes (do NOT pad weak filler). "
        "CUT: newsletter digests, ephemeral news hot takes, veiled SaaS/founder marketing, and repetitive commentary on the same week's news."
    ),
    "unheard": (
        "SPEED 2B (`UNHEARD` — Worth the time / Research few have noticed): Select papers, working papers, think-tank briefs, and government reports with strong, surprising empirical findings legible outside a specialist niche. "
        "Reward verified full-PDF rigor (`think_tank_brief`, `gov_policy_brief`, `peer_reviewed_journal`, `working_paper`, `central_bank_research`) and genuine real-world stakes. "
        "Select strictly on insight and empirical novelty without padding weak notes. "
        "CUT: incremental benchmark tweaks, ungeneralizable hyper-narrow notes, and dry compliance notices."
    ),
    "soundings_packets": (
        "SPEED 3 (`SOUNDINGS` — Our stories, PRE-COMPOSITION): Choose packet shortlists worth spending full multi-agent writer/critic synthesis on, ranked purely on merit. "
        "Reward: (1) cross-tier/cross-perspective tension where primary evidence meets sharp independent analysis, (2) non-obvious mechanisms with high generalist surprise, "
        "(3) high-convergence live developments in What's New (`stream_converged=true` backed by full-text evidence), and (4) clear empirical stakes. "
        "CUT: loose thematic mashups where paired articles do not genuinely illuminate one problem, bureaucratic updates, and redundant topics."
    ),
    "final_soundings_rank": (
        "FINAL EDITION LEAD ORDER (`SOUNDINGS`): Order these verified `READY` Soundings from #1 (Homepage Lead) to last purely on merit. "
        "Lead #1 should combine high intellectual surprise, crystal-clear empirical stakes, and broad generalist pull—not a narrow trade-group or routine policy update."
    ),
}


def build_batch_judge_system_prompt() -> str:
    """Return Stage-1 per-item calibrated judging prompt grounded in Fathom's Editorial Charter."""
    return (
        f"{FATHOM_EDITORIAL_CHARTER}\n\n"
        "TASK: Score each item in the input JSON array independently on BOTH analytical depth (`information_gain`) AND fast-stream event significance (`wire_significance`), returning ONLY valid JSON:\n"
        "{\"scores\": {\"<id>\": {\"information_gain\": 0.0-3.0, \"wire_significance\": 0.0-3.0, \"primary_class\": \"EC|GP|AI|EN|SC|HI|SO|VA\", "
        "\"domain_confidence\": 0.0-1.0, \"half_life\": \"pulse|arc|lindy\", \"is_promo_prob\": 0.0-1.0, \"india_prob\": 0.0-1.0, \"is_english\": true|false}}}.\n"
        "Calibration rubric for `information_gain` (analytical depth, causal mechanism, empirical/essay insight for Long Reads / Unheard / Soundings):\n"
        "  - 0.2 to 1.0: Ceremonial speech, routine auction/circular, vendor PR, link roundup, affiliate fluff, or empty teaser.\n"
        "  - 1.1 to 1.65: Competent domain update, routine news coverage, or incremental benchmark/commentary.\n"
        "  - 1.7 to 2.35: Sharp non-obvious causal mechanism, base-rate correction, counter-intuitive empirical finding, or strong synthesis essay.\n"
        "  - 2.4 to 3.0: Landmark primary paper/dataset, definitive technical/historical audit, or frame-shifting work.\n"
        "Calibration rubric for `wire_significance` (fast-stream consequence for What's New — breaking events, markets, policy, AI, science, history, philosophy):\n"
        "  - 0.2 to 1.0: Trivial PR, link dump, routine administrative notice, minor incremental chatter.\n"
        "  - 1.1 to 1.65: Minor beat update or narrow commentary of limited broader consequence.\n"
        "  - 1.7 to 2.35: Consequential event or release (meaningful AI model/eval/chip news, notable market/M&A/rate/macro move, policy/sanctions/court ruling, solid science/history/philosophy dispatch, or strong regional/specialist scoop).\n"
        "  - 2.4 to 3.0: Major inflection point or landmark release (frontier AI breakthrough/incident, systemic market/central-bank shock, major geopolitical escalation/treaty, landmark OECD/BIS/scientific report).\n"
        "Domains: EC (Macro/Markets/Finance/Taxation/Trade), GP (Geopolitics/Statecraft/Politics/Security), AI (AI/Computing/Chips/Crypto), "
        "EN (Energy/Grid/Minerals/Climate), SC (Science/Bio/Medicine/Physics), HI (History/Law/Institutions/Governance), "
        "SO (Society/Demography/Health/Education/Poverty), VA (Varia — Philosophy, literary/cultural, or cross-cutting essays that truly do not fit EC/GP/AI/EN/SC/HI/SO)."
    )


def _clean_text(val: object, limit: int = 240) -> str:
    return re.sub(r"\s+", " ", str(val or "")).strip()[:limit]


def _select_single_batch_with_editor(
    router: NIMRouter,
    *,
    speed_key: str,
    batch: list[dict],
    target_count: int,
    id_key: str,
    item_brief_fn: Callable[[dict], dict],
    allow_empty_selection: bool = False,
) -> tuple[list[dict], dict]:
    brief_rows = [item_brief_fn(item) for item in batch]
    speed_brief = SPEED_SELECTION_BRIEFS.get(speed_key, SPEED_SELECTION_BRIEFS["stream"])

    sys_prompt = (
        f"You are the Editor-in-Chief of Fathom.\n{FATHOM_EDITORIAL_CHARTER}\n\n"
        f"{speed_brief}\n\n"
        f"Select ONLY the candidates that genuinely clear this section's merit bar (at most {target_count} distinct IDs, "
        "ordered strongest first; NEVER pad with weak filler just to reach a number).\n"
        "Use ONLY exact IDs provided in `CANDIDATES`. Return ONLY valid JSON (include up to 10 notable cuts in `dropped`):\n"
        "{\"selected_ids\": [\"...\"], \"dropped\": [{\"id\": \"...\", \"reason\": \"concise 1-clause cut reason\"}], "
        "\"desk_note\": \"1 sentence on this slate's sharpest throughline or cut\"}"
    )

    by_id: dict[str, dict] = {}
    ordered_input_ids: list[str] = []
    for item in batch:
        key_val = str(item.get(id_key) or "").strip()
        if key_val and key_val not in by_id:
            by_id[key_val] = item
            ordered_input_ids.append(key_val)

    raw, spec = router.chat_role(
        "cross_family_critic",
        [
            {"role": "system", "content": sys_prompt},
            {"role": "user", "content": json.dumps({"target_max": target_count, "CANDIDATES": brief_rows}, ensure_ascii=False)},
        ],
        temperature=0.15,
        max_tokens=4096,
        json_mode=True,
    )
    parsed = parse_json_object(raw) or {}
    raw_selected = parsed.get("selected_ids")
    if not isinstance(raw_selected, list):
        raise ValueError("Missing selected_ids list")

    chosen: list[dict] = []
    seen_ids: set[str] = set()
    for rid in raw_selected:
        sid = str(rid).strip()
        if sid in by_id and sid not in seen_ids:
            seen_ids.add(sid)
            chosen.append(by_id[sid])
            if len(chosen) >= target_count:
                break

    topped_up = False
    if len(chosen) == 0 and not allow_empty_selection:
        topped_up = True
        for orig_id in ordered_input_ids:
            if len(chosen) >= target_count:
                break
            if orig_id not in seen_ids:
                seen_ids.add(orig_id)
                chosen.append(by_id[orig_id])

    dropped_clean: list[dict[str, str]] = []
    for d in parsed.get("dropped") or []:
        if isinstance(d, dict):
            did = str(d.get("id") or "").strip()
            if did in by_id and did not in seen_ids:
                dropped_clean.append({"id": did, "reason": _clean_text(d.get("reason"), 140)})

    return chosen, {
        "mode": "editor_topup" if topped_up else "editor_selected",
        "model": spec.model_id,
        "speed": speed_key,
        "input_count": len(batch),
        "selected_count": len(chosen),
        "dropped": dropped_clean[:12],
        "desk_note": _clean_text(parsed.get("desk_note"), 220),
    }


def select_slate_with_editor(
    router: NIMRouter | None,
    *,
    speed_key: str,
    candidates: list[dict],
    target_count: int,
    id_key: str,
    item_brief_fn: Callable[[dict], dict],
) -> tuple[list[dict], dict]:
    """
    Have MiniMax Editor-in-Chief (`cross_family_critic`) select, order, and justify a final slate on merit.

    Never invents IDs (invalid/duplicate IDs are stripped) and never pads weak items to meet an
    arbitrary count—only falls back deterministically when offline (`nvidia_api_key == ""`) or
    when all batches fail or return zero valid IDs. Evaluates large candidate pools (> 48)
    in multiple batches (up to 132 candidates) and round-robins across batch priority ranks
    so later batches' top picks are never truncated behind an earlier batch's weakest picks.
    """
    if target_count <= 0 or not candidates:
        return [], {"mode": "empty", "speed": speed_key, "input_count": len(candidates), "selected_count": 0}

    max_pool = 132 if len(candidates) > 48 else 48
    pool_input = list(candidates[:max_pool])
    if router is None or not router.config.nvidia_api_key or len(pool_input) <= 1:
        chosen = pool_input[:target_count]
        return chosen, {
            "mode": "deterministic_fallback",
            "speed": speed_key,
            "input_count": len(candidates),
            "selected_count": len(chosen),
            "dropped": [],
            "desk_note": "",
        }

    if len(pool_input) <= 48:
        try:
            return _select_single_batch_with_editor(
                router,
                speed_key=speed_key,
                batch=pool_input,
                target_count=target_count,
                id_key=id_key,
                item_brief_fn=item_brief_fn,
                allow_empty_selection=False,
            )
        except Exception as exc:
            chosen = pool_input[:target_count]
            return chosen, {
                "mode": "error_fallback",
                "error": f"{type(exc).__name__}: {str(exc)[:100]}",
                "speed": speed_key,
                "input_count": len(pool_input),
                "selected_count": len(chosen),
                "dropped": [],
                "desk_note": "",
            }

    batch_size = 44
    batches = [pool_input[start : start + batch_size] for start in range(0, len(pool_input), batch_size)][:3]
    per_batch_results: list[list[dict]] = []
    dropped_all: list[dict[str, str]] = []
    desk_notes: list[str] = []
    model_used = ""
    errors: list[str] = []

    for batch in batches:
        try:
            b_chosen, b_meta = _select_single_batch_with_editor(
                router,
                speed_key=speed_key,
                batch=batch,
                target_count=min(target_count, len(batch)),
                id_key=id_key,
                item_brief_fn=item_brief_fn,
                allow_empty_selection=True,
            )
            model_used = str(b_meta.get("model") or model_used)
            if b_meta.get("desk_note"):
                desk_notes.append(str(b_meta["desk_note"]))
            dropped_all.extend(b_meta.get("dropped") or [])
            per_batch_results.append(b_chosen)
        except Exception as exc:
            errors.append(f"{type(exc).__name__}: {str(exc)[:80]}")
            per_batch_results.append([])

    # Merge across batches by rank-within-batch so later batches' strongest picks outrank earlier batches' weakest picks
    chosen_all: list[dict] = []
    seen_ids: set[str] = set()
    max_len = max((len(r) for r in per_batch_results), default=0)
    for rank_i in range(max_len):
        for b_res in per_batch_results:
            if rank_i >= len(b_res):
                continue
            item = b_res[rank_i]
            key_val = str(item.get(id_key) or "").strip()
            if key_val and key_val not in seen_ids:
                seen_ids.add(key_val)
                chosen_all.append(item)
                if len(chosen_all) >= target_count:
                    break
        if len(chosen_all) >= target_count:
            break

    if not chosen_all:
        # Honor intentional `selected_ids: []` cuts in curated Slow sections (`opening_lines`/`unheard`) when all batches succeeded
        if not errors and speed_key in ("opening_lines", "unheard"):
            return [], {
                "mode": "editor_selected",
                "model": model_used,
                "speed": speed_key,
                "input_count": len(pool_input),
                "batches": len(batches),
                "selected_count": 0,
                "dropped": dropped_all[:12],
                "desk_note": _clean_text(" | ".join(desk_notes), 220),
            }
        chosen_final = pool_input[:target_count]
        return chosen_final, {
            "mode": "error_fallback" if len(errors) == len(batches) else "editor_topup",
            "error": "; ".join(errors)[:140] if errors else "",
            "model": model_used,
            "speed": speed_key,
            "input_count": len(pool_input),
            "batches": len(batches),
            "selected_count": len(chosen_final),
            "dropped": dropped_all[:12],
            "desk_note": _clean_text(" | ".join(desk_notes), 220),
        }

    return chosen_all[:target_count], {
        "mode": "editor_selected",
        "model": model_used,
        "speed": speed_key,
        "input_count": len(pool_input),
        "batches": len(batches),
        "selected_count": len(chosen_all[:target_count]),
        "dropped": dropped_all[:12],
        "desk_note": _clean_text(" | ".join(desk_notes), 220),
        **({"partial_errors": errors} if errors else {}),
    }


def select_stream_clusters_with_editor(
    router: NIMRouter | None,
    clusters: list[dict],
    *,
    target_count: int,
) -> tuple[list[dict], dict]:
    """Select the crispest Speed-1 Stream clusters before headline generation."""
    return select_slate_with_editor(
        router,
        speed_key="stream",
        candidates=clusters,
        target_count=target_count,
        id_key="cluster_id",
        item_brief_fn=lambda cl: {
            "id": str(cl.get("cluster_id") or ""),
            "domain": str(cl.get("primary_class") or ""),
            "region": str(cl.get("region_lens") or "global"),
            "badge": str(cl.get("badge") or ""),
            "info_gain": float(cl.get("information_gain") or 0.0),
            "wire_sig": float(cl.get("wire_significance") or cl.get("information_gain") or 0.0),
            "published_at": str((cl.get("lead") or {}).get("published_at") or ""),
            "lead_source": str((cl.get("lead") or {}).get("source_name") or ""),
            "pedigree": str((cl.get("lead") or {}).get("pedigree") or ""),
            "format_kind": str((cl.get("lead") or {}).get("format_kind") or ""),
            "title": _clean_text((cl.get("lead") or {}).get("title"), 160),
            "snippet": clean_snippet_for_llm(str((cl.get("lead") or {}).get("clean_text") or ""), str((cl.get("lead") or {}).get("title") or ""), 280),
            "member_count": len(cl.get("members") or []),
        },
    )


def select_opening_lines_with_editor(
    router: NIMRouter | None,
    essays: list[dict],
    *,
    target_count: int,
) -> tuple[list[dict], dict]:
    """Select Speed-2A Opening Lines (`Worth the time / Long reads`) from a 2x candidate shortlist."""
    return select_slate_with_editor(
        router,
        speed_key="opening_lines",
        candidates=essays,
        target_count=target_count,
        id_key="item_id",
        item_brief_fn=lambda it: {
            "id": str(it.get("item_id") or ""),
            "source": str(it.get("source_name") or ""),
            "pedigree": str(it.get("pedigree") or ""),
            "format_kind": str(it.get("format_kind") or ""),
            "region": str(it.get("region") or "global"),
            "beat": str(it.get("beat") or ""),
            "domain": str(it.get("catalogue_class") or ""),
            "word_count": int(it.get("word_count") or 0),
            "char_len": int(it.get("full_char_len") or it.get("char_len") or 0),
            "title": _clean_text(it.get("title"), 160),
            "excerpt": clean_snippet_for_llm(str(it.get("clean_text") or ""), str(it.get("title") or ""), 360),
        },
    )


def select_unheard_with_editor(
    router: NIMRouter | None,
    papers: list[dict],
    *,
    target_count: int,
) -> tuple[list[dict], dict]:
    """Select Speed-2B Unheard (`Research nobody covered`) from ~2x ranked research candidates."""
    return select_slate_with_editor(
        router,
        speed_key="unheard",
        candidates=papers,
        target_count=target_count,
        id_key="item_id",
        item_brief_fn=lambda p: {
            "id": str(p.get("item_id") or ""),
            "source": str(p.get("source_name") or ""),
            "pedigree": str(p.get("pedigree") or ""),
            "format_kind": str(p.get("format_kind") or ""),
            "access_state": str(p.get("access_state") or ""),
            "silence_score": float(p.get("silence_score") or 0.0),
            "region": str(p.get("region") or "global"),
            "beat": str(p.get("beat") or ""),
            "domain": str(p.get("catalogue_class") or ""),
            "title": _clean_text(p.get("title"), 160),
            "excerpt": clean_snippet_for_llm(str(p.get("clean_text") or ""), str(p.get("title") or ""), 360),
        },
    )


def select_sounding_packets_with_editor(
    router: NIMRouter | None,
    packets: list[dict],
    *,
    target_count: int,
) -> tuple[list[dict], dict]:
    """Pre-composition Editor-in-Chief packet gate before `ultra_writer` drafts Soundings."""
    return select_slate_with_editor(
        router,
        speed_key="soundings_packets",
        candidates=packets,
        target_count=target_count,
        id_key="packet_id",
        item_brief_fn=lambda pkt: {
            "id": str(pkt.get("packet_id") or ""),
            "kind": str(pkt.get("kind") or ""),
            "beat": str(pkt.get("beat") or ""),
            "india_linked": bool(pkt.get("india_linked")),
            "cross_tier": bool(pkt.get("cross_tier")),
            "stream_converged": bool(pkt.get("stream_converged")),
            "stream_outlets": int(pkt.get("stream_source_count") or 0),
            "top_rerank_logit": float(pkt.get("top_rerank_logit") or 0.0),
            "anchor_title": _clean_text(pkt.get("anchor_title"), 160),
            "sources": [
                {
                    "source": str(s.get("source_name") or ""),
                    "pedigree": str(s.get("pedigree") or ""),
                    "format_kind": str(s.get("format_kind") or ""),
                    "tier": int(s.get("tier") or 3),
                    "access_state": str(s.get("access_state") or ""),
                    "title": _clean_text(s.get("title"), 120),
                    "snippet": clean_snippet_for_llm(str(s.get("clean_text") or ""), str(s.get("title") or ""), 180),
                }
                for s in (pkt.get("sources") or [])[:4]
            ],
        },
    )


def rank_final_soundings_with_editor(router: NIMRouter | None, soundings: list[dict]) -> list[dict]:
    """
    Post-composition Editor-in-Chief homepage lead ranking of verified `READY` Soundings (`#1..#N`).
    """
    if router is None or not router.config.nvidia_api_key or len(soundings) < 2:
        return soundings

    brief = []
    for s in soundings:
        cp = s.get("contrast_pair") or {}
        lbls = cp.get("labels") or []
        has_two_sided = bool(
            isinstance(cp, dict)
            and len(lbls) >= 2
            and lbls[1] is not None
            and (cp.get("left_points") or [])
            and (cp.get("right_points") or [])
        )
        brief.append(
            {
                "packet_id": str(s.get("packet_id")),
                "headline": _clean_text(s.get("headline"), 160),
                "claim": _clean_text(s.get("claim"), 320),
                "sources": [
                    f"{src.get('source_name')} ({src.get('pedigree')}, tier={src.get('tier')})"
                    for src in (s.get("sources") or [])
                ],
                "has_two_sided_contrast": has_two_sided,
                "has_figure": bool(
                    (s.get("figures") or {}).get("left") or (s.get("figures") or {}).get("right")
                ),
            }
        )
    sys_prompt = (
        f"You are the Editor-in-Chief of Fathom.\n{FATHOM_EDITORIAL_CHARTER}\n\n"
        f"{SPEED_SELECTION_BRIEFS['final_soundings_rank']}\n"
        "Return ONLY valid JSON: {\"ordered_packet_ids\": [\"pkt-...\", ...]}."
    )
    try:
        raw, _ = router.chat_role(
            "cross_family_critic",
            [
                {"role": "system", "content": sys_prompt},
                {"role": "user", "content": json.dumps(brief, ensure_ascii=False)},
            ],
            json_mode=True,
            max_tokens=2048,
        )
        parsed = parse_json_object(raw) or {}
        ordered_ids = parsed.get("ordered_packet_ids")
        if not isinstance(ordered_ids, list):
            return soundings
        by_pid = {str(s["packet_id"]): s for s in soundings}
        ranked: list[dict] = []
        seen: set[str] = set()
        for pid in ordered_ids:
            spid = str(pid)
            if spid in by_pid and spid not in seen:
                seen.add(spid)
                ranked.append(by_pid[spid])
        for s in soundings:
            spid = str(s["packet_id"])
            if spid not in seen:
                ranked.append(s)
        return ranked
    except Exception:
        return soundings


_EDITOR_NOTE_GREETING_RE = re.compile(
    r"(?:^(?:good\s+(?:morning|afternoon|evening)|welcome\s+(?:to|back)|today'?s\s+(?:stream|issue|edition|wire)\b|"
    r"happy\s+\w+day|dear\s+readers)|in\s+(?:a|an)\s+(?:rapidly|fast)[-\s](?:changing|shifting|evolving)\s+(?:world|landscape))",
    re.I,
)
_EDITOR_NOTE_RETIRED_RE = re.compile(
    r"\b(?:drawers?|accessions?|tripwires?|colophons?|soundings?|unheard\s+papers?|opening\s+lines?)\b",
    re.I,
)
_EDITOR_NOTE_SLOP_RE = re.compile(
    r"(?:"
    r"\b(?:the\s+day'?s|today'?s)\s+most\s+(?:consequential|important|notable|significant)\b|"
    r"\bdevelopments?\s+center\s+on\b|"
    r"\bin\s+a\s+quieter\s+(?:but|yet)\b|"
    r"\bon\s+the\s+[a-z-]+\s+front\b|"
    r"\bin\s+the\s+realm\s+of\b|"
    r"\bmeanwhile,\s+in\s+(?:the\s+)?(?:world|realm|field|arena)\s+of\b|"
    r"\bunderscore(?:s|d)?\s+the\s+(?:high\s+stakes|importance|urgency|growing|fact|need)\b|"
    r"\bhighlight(?:s|ed)?\s+the\s+(?:dual\s+nature|importance|tension|broader|growing)\b|"
    r"\bpush(?:es|ing)?\s+the\s+boundaries\s+of\s+what\s+is\s+possible\b|"
    r"\bcould\s+revolutionize\b|"
    r"\ba\s+milestone\s+that\s+could\b|"
    r"\bintense\s+scrutiny\b|"
    r"\b(?:a\s+)?(?:stark|sobering)\s+reminder\b|"
    r"\btestament\s+to\b|"
    r"\bdouble-edged\s+sword\b|"
    r"\bwatershed\s+moment\b|"
    r"\bparadigm\s+shift\b|"
    r"\bat\s+a\s+crossroads\b|"
    r"\breshaping\s+the\s+landscape\b|"
    r"\bremains\s+to\s+be\s+seen\b|"
    r"\bshare\s+a\s+common\s+signature\b|"
    r"\bform\s+a\s+single\s+(?:empirical\s+)?pattern\b|"
    r"\bare\s+not\s+separate\s+stories\s+but\b"
    r")",
    re.I,
)
_MD_LINK_RE = re.compile(r"\[([^\[\]]+)\]\(([^()\s]+)\)")
_BARE_REF_RE = re.compile(r"\[(?:S|D)\d+\](?!\()")
_STACKED_LINKS_RE = re.compile(r"\]\([^()\s]+\)\s*\[")


def find_editor_note_slop(raw_paragraphs: list[str]) -> list[str]:
    """Return distinct banned cliché matches found in candidate editor-note paragraphs."""
    hits: list[str] = []
    seen: set[str] = set()
    for raw_p in raw_paragraphs:
        p_txt = str(raw_p or "")
        for pat in (_EDITOR_NOTE_GREETING_RE, _EDITOR_NOTE_RETIRED_RE, _EDITOR_NOTE_SLOP_RE):
            for m in pat.finditer(p_txt):
                val = m.group(0).strip()
                key = val.lower()
                if val and key not in seen:
                    seen.add(key)
                    hits.append(val)
    return hits


def parse_editor_note_paragraphs(
    raw_paragraphs: list[str],
    ref_urls: dict[str, str],
) -> list[list[dict[str, str]]]:
    """
    Validate and convert Editor's Note markdown paragraphs `[anchor](S1)` into
    `[[{"text": "..."}, {"text": "anchor", "url": "https://..."}], ...]` segments.
    Returns `[]` if fewer than 2 strong paragraphs or fewer than 2 resolved links exist,
    or if greeting clichés, AI-slop platitudes, or retired internal vocabulary appear.
    """
    if not isinstance(raw_paragraphs, list) or len(raw_paragraphs) < 2 or not ref_urls:
        return []

    parsed_paras: list[list[dict[str, str]]] = []
    total_links = 0

    for raw_p in raw_paragraphs[:3]:
        p_txt = re.sub(r"\s+", " ", str(raw_p or "")).strip()
        p_txt = re.sub(r"\*{1,2}([^*\n]+)\*{1,2}", r"\1", p_txt)
        if (
            len(p_txt) < 110
            or _EDITOR_NOTE_GREETING_RE.search(p_txt)
            or _EDITOR_NOTE_RETIRED_RE.search(p_txt)
            or _EDITOR_NOTE_SLOP_RE.search(p_txt)
            or _BARE_REF_RE.search(p_txt)
            or _STACKED_LINKS_RE.search(p_txt)
        ):
            continue

        segs: list[dict[str, str]] = []
        para_links = 0
        pos = 0
        for m in _MD_LINK_RE.finditer(p_txt):
            if m.start() > pos:
                segs.append({"text": p_txt[pos : m.start()]})
            anchor = m.group(1).strip()
            ref_key = m.group(2).strip()
            resolved_url = ref_urls.get(ref_key, "")
            if anchor and resolved_url:
                segs.append({"text": anchor, "url": resolved_url})
                para_links += 1
                total_links += 1
            elif anchor:
                segs.append({"text": anchor})
            pos = m.end()
        if pos < len(p_txt):
            segs.append({"text": p_txt[pos:]})

        if para_links < 1:
            continue

        # Collapse adjacent plain-text segments
        merged: list[dict[str, str]] = []
        for seg in segs:
            if not seg.get("text"):
                continue
            if not seg.get("url") and merged and not merged[-1].get("url"):
                merged[-1]["text"] += seg["text"]
            else:
                merged.append(seg)
        if merged:
            parsed_paras.append(merged)

    if len(parsed_paras) < 2 or total_links < 2:
        return []
    return parsed_paras[:3]


def compose_stream_editor_note(
    router: NIMRouter | None,
    selected_entries: list[dict],
    *,
    soundings: list[dict] | None = None,
) -> list[list[dict[str, str]]]:
    """
    Have Nemotron Ultra (`lead_writer`) compose a contextual, link-grounded 2-to-3 paragraph
    editor's note at the top of `What's new`, bridging fast-feed items, ongoing questions,
    and Pry's own deep stories without LLM throat-clearing or wrap-up clichés.
    """
    if router is None or not router.config.nvidia_api_key or len(selected_entries) < 5:
        return []

    ref_urls: dict[str, str] = {}
    stream_briefs: list[dict] = []
    for idx, entry in enumerate(selected_entries[:18], 1):
        ref_key = f"S{idx}"
        lead = entry.get("lead_link") or {}
        url = str(lead.get("url") or lead.get("article_url") or "").strip()
        if not url.startswith(("http://", "https://")):
            continue
        ref_urls[ref_key] = url
        related_sources = [
            str(r.get("source_name") or "").strip()
            for r in (entry.get("related_links") or [])[:4]
            if str(r.get("source_name") or "").strip()
        ]
        hook = entry.get("thread_hook") or {}
        brief_item: dict = {
            "ref": ref_key,
            "domain": str(entry.get("domain_name") or entry.get("catalogue_class") or entry.get("domain_code") or ""),
            "region": str(entry.get("region_lens") or ""),
            "badge": str(entry.get("cluster_badge") or ""),
            "source_count": int(entry.get("source_count") or 1),
            "source": str(lead.get("source_name") or ""),
            "title": _clean_text(lead.get("title"), 160),
            "delta": _clean_text(entry.get("delta_line"), 280),
        }
        if related_sources:
            brief_item["also_covered_by"] = related_sources
        if isinstance(hook, dict) and hook.get("question"):
            brief_item["ongoing_question"] = _clean_text(hook.get("question"), 180)
        stream_briefs.append(brief_item)

    sounding_briefs: list[dict] = []
    for idx, s in enumerate((soundings or [])[:6], 1):
        acc = str(s.get("accession_id") or "").strip()
        if not acc:
            continue
        story_id = acc.lower().replace("·", "-")
        ref_key = f"D{idx}"
        ref_urls[ref_key] = f"/stories/{story_id}/"
        rt = s.get("running_thread") or {}
        s_brief: dict = {
            "ref": ref_key,
            "domain": str(s.get("domain_name") or s.get("catalogue_class") or ""),
            "headline": _clean_text(s.get("headline"), 140),
            "claim": _clean_text(s.get("claim"), 260),
            "mechanism": _clean_text(s.get("mechanism"), 260),
        }
        if isinstance(rt, dict) and rt.get("question"):
            s_brief["ongoing_question"] = _clean_text(rt.get("question"), 180)
        sounding_briefs.append(s_brief)

    if len(stream_briefs) < 5:
        return []

    sys_prompt = (
        f"You are the Editor-in-Chief of Pry.\n{FATHOM_EDITORIAL_CHARTER}\n\n"
        "TASK: Write a contextual, stylish 2-to-3 paragraph editor's note to sit at the top of `What's new`.\n"
        "Voice & craft:\n"
        "- Write like an FT Lex column or The Economist's Buttonwood/Bagehot at its sharpest: dry, concrete, historically and structurally aware, trusting an intelligent reader.\n"
        "- Start cold on a concrete actor, number, ruling, or contradiction. NEVER open with throat-clearing ('The day's most consequential developments...', 'Today in...', 'Good morning', 'Welcome to', 'In a rapidly changing world').\n"
        "- Give real context, not a paraphrase of headlines: explain the incentive, bottleneck, policy contradiction, or second-order consequence that makes two or three items illuminate each other.\n"
        "- Write 2 or 3 substantial paragraphs (roughly 70 to 115 words each; 180 to 300 words total). Vary sentence length and paragraph structure; let concrete details carry the weight instead of adjectives.\n"
        "- LINKING FORMAT (CRITICAL): Every link anchor MUST be a natural grammatical phrase woven INSIDE the sentence—never tacked onto the end of a sentence as a footnote or stacked back-to-back.\n"
        "  GOOD: \"House committees released [a 253-page transcript of Jensen Huang's testimony](S1) the same week prosecutors [charged three men with smuggling Nvidia GPUs](S10).\"\n"
        "  BAD (NEVER DO THIS): \"House committees released a 253-page transcript... [Huang's testimony](S1)[US charges three men](S10).\" or \"...in China [S1][S10].\"\n"
        "- Keep attribution strictly accurate: never merge two separate items into one clause so that one source appears to report another source's facts.\n"
        "- NEVER use the repetitive 'X, Y, and Z share a common signature / form a single pattern / are not separate stories' wrap-up formula, and NEVER force unrelated items under a fake umbrella thesis.\n"
        "- When shifting to a different beat in paragraph 2 or 3, pivot directly on the subject itself. NEVER write 'On the scientific front...', 'Meanwhile, in the realm of...', 'Meanwhile, the physical substrate...', or 'In a quieter but equally significant move...'.\n"
        "- NEVER end with a moralizing or airy wrap-up sentence ('These advances highlight the dual nature...', 'push the boundaries of what is possible', 'underscore the high stakes', 'remains to be seen', 'could revolutionize', 'a stark reminder'). End on a concrete fact, ironic contrast, or open empirical question.\n"
        "- EVERY paragraph MUST include 2 to 4 natural inline markdown links using ONLY exact ref keys from `ITEMS` / `STORIES`. When `STORIES` is non-empty, weave in at least one `D#` story where it genuinely deepens the context. NEVER write raw URLs or invent ref keys.\n"
        "- State ONLY facts, names, and numbers present in `ITEMS` / `STORIES` (plus plain structural context). NEVER use retired internal jargon ('drawer', 'accession', 'tripwire', 'sounding', 'colophon', 'unheard paper', 'opening line').\n\n"
        'Return ONLY valid JSON: {"paragraphs": ["First paragraph with [inline link](S1)...", "Second paragraph with [inline link](S4) and [our story](D1)..."]}'
    )

    user_payload = json.dumps(
        {"ITEMS": stream_briefs, "STORIES": sounding_briefs},
        ensure_ascii=False,
    )

    for role_name in ("lead_writer", "cross_family_critic"):
        messages = [
            {"role": "system", "content": sys_prompt},
            {"role": "user", "content": user_payload},
        ]
        for attempt in range(2):
            try:
                raw, _ = router.chat_role(
                    role_name,
                    messages,
                    temperature=0.45,
                    max_tokens=2400,
                    json_mode=True,
                )
                parsed = parse_json_object(raw) or {}
                raw_paras = parsed.get("paragraphs") or []
                segs = parse_editor_note_paragraphs(raw_paras, ref_urls)
                if segs:
                    return segs
                if attempt == 0 and isinstance(raw_paras, list) and raw_paras:
                    slop_hits = find_editor_note_slop(raw_paras)
                    has_bare_refs = any(_BARE_REF_RE.search(str(p or "")) for p in raw_paras)
                    has_stacked_links = any(_STACKED_LINKS_RE.search(str(p or "")) for p in raw_paras)
                    if slop_hits:
                        feedback = (
                            f"Your draft tripped the anti-slop filter on: {slop_hits}. "
                            "Rewrite without those clichés, throat-clearing, or wrap-up platitudes; "
                            "keep 2-3 concrete paragraphs with 2-4 exact markdown links [anchor](S#/D#) per paragraph."
                        )
                    elif has_bare_refs or has_stacked_links:
                        feedback = (
                            "Your draft used bare [S1] tags or stacked links back-to-back at the end of a sentence. "
                            "Weave each [natural grammatical phrase](S1) directly INSIDE the sentence (never stacked together or tacked on at the end)."
                        )
                    else:
                        feedback = "Your draft had fewer than 2 valid linked paragraphs. Return 2-3 substantial paragraphs, each with at least 2 exact markdown links [anchor](S#/D#) from ITEMS/STORIES."
                    messages = messages + [
                        {"role": "assistant", "content": raw},
                        {"role": "user", "content": feedback},
                    ]
                    continue
            except Exception:
                break
    return []


def compose_desk_note(
    router: NIMRouter | None,
    *,
    edition_slug: str,
    edition_no: int,
    published_at: str,
    stream_entries: list[dict],
    soundings: list[dict] | None = None,
    opening_lines: list[dict] | None = None,
    unheard: list[dict] | None = None,
    recent_notes: list[dict] | None = None,
) -> dict | None:
    """
    Have Nemotron Ultra (`lead_writer`) write a dated mini-essay / desk note with a genuine
    point of view, unexpected connection, or overlooked detail for `/notes/`.
    Returns a validated note dict ready for `data/site_cache/notes.json`, or `None`.
    """
    if router is None or not router.config.nvidia_api_key:
        return None

    ref_urls: dict[str, str] = {}
    items_brief: list[dict] = []
    for idx, entry in enumerate(stream_entries[:20], 1):
        lead = entry.get("lead_link") or {}
        url = str(lead.get("url") or lead.get("article_url") or "").strip()
        if not url.startswith(("http://", "https://")):
            continue
        ref_key = f"S{idx}"
        ref_urls[ref_key] = url
        items_brief.append(
            {
                "ref": ref_key,
                "region": str(entry.get("region_lens") or "global"),
                "domain": str(entry.get("domain_name") or entry.get("catalogue_class") or ""),
                "source": str(lead.get("source_name") or ""),
                "title": _clean_text(lead.get("title"), 150),
                "delta": _clean_text(entry.get("delta_line"), 260),
            }
        )

    stories_brief: list[dict] = []
    for idx, s in enumerate((soundings or [])[:6], 1):
        acc = str(s.get("accession_id") or "").strip()
        if not acc:
            continue
        ref_key = f"D{idx}"
        ref_urls[ref_key] = f"/stories/{acc.lower().replace('·', '-')}/"
        stories_brief.append(
            {
                "ref": ref_key,
                "domain": str(s.get("domain_name") or s.get("catalogue_class") or ""),
                "headline": _clean_text(s.get("headline"), 140),
                "claim": _clean_text(s.get("claim"), 260),
                "mechanism": _clean_text(s.get("mechanism"), 260),
            }
        )

    reads_brief: list[dict] = []
    for idx, r in enumerate((opening_lines or [])[:5], 1):
        url = str(r.get("url") or "").strip()
        if not url.startswith(("http://", "https://")):
            continue
        ref_key = f"R{idx}"
        ref_urls[ref_key] = url
        reads_brief.append(
            {
                "ref": ref_key,
                "source": str(r.get("source_name") or ""),
                "title": _clean_text(r.get("title"), 140),
                "opening": _clean_text(r.get("opening_line"), 200),
            }
        )

    papers_brief: list[dict] = []
    for idx, p in enumerate((unheard or [])[:5], 1):
        url = str(p.get("url") or p.get("pdf_url") or "").strip()
        if not url.startswith(("http://", "https://")):
            continue
        ref_key = f"P{idx}"
        ref_urls[ref_key] = url
        papers_brief.append(
            {
                "ref": ref_key,
                "source": str(p.get("source_name") or ""),
                "title": _clean_text(p.get("title"), 140),
                "finding": _clean_text(p.get("finding") or p.get("why_it_matters"), 220),
            }
        )

    if len(items_brief) + len(stories_brief) < 3:
        return None

    prior_brief = [
        {
            "edition_slug": str(n.get("edition_slug") or ""),
            "headline": _clean_text(n.get("headline"), 120),
            "opening": _clean_text(
                "".join(seg.get("text", "") for seg in (n.get("paragraphs") or [[]])[0]),
                180,
            ),
        }
        for n in (recent_notes or [])[:5]
        if isinstance(n, dict) and n.get("headline")
    ]

    sys_prompt = (
        f"You are the lead writer of Pry's Desk Notes — a running editorial notebook.\n{FATHOM_EDITORIAL_CHARTER}\n\n"
        "TASK: Write ONE short, memorable mini-essay (180 to 320 words, 2 to 4 paragraphs) with a real point of view, "
        "an unexpected cross-domain connection, or an overlooked structural detail from this issue.\n"
        "Craft rules:\n"
        "- This is NOT a news roundup. Pick ONE sharp angle, contradiction, or rhyme (2 to 5 linked pieces that illuminate each other) and actually argue a point.\n"
        "- Voice: think Matt Levine, Marginal Revolution, or FT Lex — dry, concrete, curious, slightly wry, zero pomp.\n"
        "- Headline: 4 to 11 words, specific and intriguing (never 'Today in Tech' or 'Weekly Roundup').\n"
        "- Kicker: 1 to 3 plain words naming the beat or theme (e.g. 'Export Controls', 'India Macro', 'AI & Proof', 'Courts & Markets').\n"
        "- Start cold on a concrete fact, number, or irony. NEVER open with throat-clearing or close with a moralizing platitude.\n"
        "- Check RECENT_NOTES so you NEVER repeat the same angle or headline; if an earlier note set up today's development, a brief callback is welcome.\n"
        "- LINKING FORMAT (CRITICAL): Embed 2 to 4 inline markdown links per essay using exact ref keys (`S#`, `D#`, `R#`, `P#`) as natural grammatical phrases INSIDE sentences—NEVER bare `[S1]` tags or stacked links at the end of a sentence.\n"
        "  GOOD: \"House committees released [a 253-page transcript](S1) the same week prosecutors [charged three men](S10).\"\n"
        "- Use ONLY facts, names, and numbers present in the input JSON. Plain prose only (no markdown italics/bold).\n"
        "- NEVER use retired internal jargon ('drawer', 'accession', 'tripwire', 'sounding', 'colophon', 'unheard paper', 'opening line').\n\n"
        'Return ONLY valid JSON: {"headline": "...", "kicker": "...", "paragraphs": ["First paragraph with [inline link](S1)...", "Second paragraph..."]}'
    )

    user_payload = json.dumps(
        {
            "EDITION": {"slug": edition_slug, "number": edition_no},
            "RECENT_NOTES": prior_brief,
            "ITEMS": items_brief,
            "STORIES": stories_brief,
            "LONG_READS": reads_brief,
            "RESEARCH": papers_brief,
        },
        ensure_ascii=False,
    )

    for role_name in ("lead_writer", "cross_family_critic"):
        messages = [
            {"role": "system", "content": sys_prompt},
            {"role": "user", "content": user_payload},
        ]
        for attempt in range(2):
            try:
                raw, _ = router.chat_role(
                    role_name,
                    messages,
                    temperature=0.55,
                    max_tokens=2600,
                    json_mode=True,
                )
                parsed = parse_json_object(raw) or {}
                headline = re.sub(r"\s+", " ", str(parsed.get("headline") or "")).strip().strip('"')
                kicker = re.sub(r"\s+", " ", str(parsed.get("kicker") or "Desk Note")).strip()[:40] or "Desk Note"
                raw_paras = parsed.get("paragraphs") or []
                segs = parse_editor_note_paragraphs(raw_paras[:4] if isinstance(raw_paras, list) else [], ref_urls)
                if segs and len(headline) >= 8 and not _EDITOR_NOTE_RETIRED_RE.search(headline):
                    return {
                        "id": f"note-{edition_slug.removeprefix('edition-')}",
                        "edition_slug": edition_slug,
                        "edition_no": int(edition_no),
                        "published_at": published_at,
                        "kicker": kicker,
                        "headline": headline,
                        "paragraphs": segs,
                    }
                if attempt == 0 and isinstance(raw_paras, list) and raw_paras:
                    slop_hits = find_editor_note_slop(raw_paras)
                    has_bare_refs = any(_BARE_REF_RE.search(str(p or "")) for p in raw_paras)
                    has_stacked = any(_STACKED_LINKS_RE.search(str(p or "")) for p in raw_paras)
                    if slop_hits:
                        fb = f"Your draft tripped the anti-slop filter on: {slop_hits}. Rewrite cleanly without clichés."
                    elif has_bare_refs or has_stacked:
                        fb = "Weave each [natural phrase](S1) inline inside the sentence; zero bare [S1] tags or stacked links."
                    else:
                        fb = "Provide a specific headline (8+ chars) and 2-4 concrete paragraphs with inline [anchor](S#/D#/R#/P#) links."
                    messages = messages + [
                        {"role": "assistant", "content": raw},
                        {"role": "user", "content": fb},
                    ]
                    continue
            except Exception:
                break
    return None


def append_desk_note(notes_path, note: dict, *, max_notes: int = 120) -> dict:
    """Prepend (or replace by edition_slug) a Desk Note in `data/site_cache/notes.json` atomically."""
    from pathlib import Path

    p = Path(notes_path)
    existing: list[dict] = []
    if p.exists():
        try:
            old = json.loads(p.read_text(encoding="utf-8"))
            if isinstance(old, dict) and isinstance(old.get("notes"), list):
                existing = [n for n in old["notes"] if isinstance(n, dict)]
        except Exception:
            existing = []
    slug = str(note.get("edition_slug") or "")
    filtered = [n for n in existing if str(n.get("edition_slug") or "") != slug]
    notes = [note, *filtered][:max_notes]
    payload = {
        "updated_at": str(note.get("published_at") or ""),
        "notes": notes,
    }
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(p)
    return payload
