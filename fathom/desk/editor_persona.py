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
    r"\b(?:a\s+|two\s+|three\s+)?(?:stark|sobering|timely|vivid)?\s*reminders?\s+that\b|"
    r"\btestament\s+to\b|"
    r"\bdouble-edged\s+sword\b|"
    r"\bwatershed\s+moment\b|"
    r"\bparadigm\s+shift\b|"
    r"\bat\s+a\s+crossroads\b|"
    r"\breshaping\s+the\s+landscape\b|"
    r"\bremains\s+to\s+be\s+seen\b|"
    r"\bshare\s+a\s+common\s+(?:signature|root|thread|origin|denominator)\b|"
    r"\bform\s+a\s+single\s+(?:empirical\s+)?pattern\b|"
    r"\bare\s+not\s+separate\s+stories\s+but\b|"
    r"\btells?\s+a\s+different\s+story\b|"
    r"\bcaptures?\s+this\s+(?:contradiction|tension|paradox|dynamic)\b|"
    r"\bthe\s+real\s+admission\s+is\b|"
    r"\bis\s+not\s+(?:just|merely|only)\s+[^.!?\n]{2,45}[—–-]\s*it\s+is\b"
    r")",
    re.I,
)
_MD_LINK_RE = re.compile(r"\[([^\[\]]+)\]\(([^()\s]+)\)")
_BARE_REF_RE = re.compile(r"\[(?:S|D|R|P)\d+\](?!\()")
_STACKED_LINKS_RE = re.compile(r"\]\([^()\s]+\)\s*\[")
_ANCHOR_FIGURE_RE = re.compile(
    r"(?:[$€£₹]\s*\d+(?:\.\d+)?(?:\s*(?:trillion|billion|million|thousand|[tbmkn]))?|"
    r"\b\d+(?:\.\d+)?\s*(?:trillion|billion|million|%|percent|mb/d|gw|mw|tb|gb|pages?|years?|months?)\b)",
    re.I,
)
_ENTITY_STOPWORDS = frozenset(
    {
        "The", "This", "That", "These", "Those", "What", "When", "Where", "Why", "How",
        "Who", "Which", "Meanwhile", "Inside", "After", "Before", "Under", "Over", "From",
        "Into", "With", "Without", "Against", "Between", "Through", "About", "Beyond",
        "New", "Old", "Big", "Small", "First", "Second", "Third", "Last", "Next", "Global",
        "World", "Market", "Markets", "Policy", "Trade", "Economy", "Tech", "Energy",
        "Desk", "Note", "Notes", "Issue", "Edition", "Report", "Study", "Paper", "Court",
        "House", "Senate", "Billion", "Million", "Trillion", "Percent", "Foreign",
    }
)


def _norm_num_token(tok: str) -> str:
    return re.sub(r"\s+", "", tok.lower().replace("percent", "%"))


def find_anchor_mismatches(
    raw_paragraphs: list[str],
    ref_context: dict[str, str],
) -> list[str]:
    """
    Detect obvious link-ref mismatches where an inline link anchor cites a specific
    dollar/numeric figure (e.g. `$2.5 billion`) that does not appear anywhere in the
    target ref's source text. Prevents ref-key mixups like linking `$2.5B diversion`
    to a `$250B DeepSeek IPO` article.
    """
    if not ref_context:
        return []
    mismatches: list[str] = []
    for raw_p in raw_paragraphs:
        for m in _MD_LINK_RE.finditer(str(raw_p or "")):
            anchor = m.group(1).strip()
            ref_key = m.group(2).strip()
            ctx = ref_context.get(ref_key)
            if not ctx:
                continue
            ctx_norm = re.sub(r"\s+", "", ctx.lower().replace("percent", "%"))
            for fm in _ANCHOR_FIGURE_RE.finditer(anchor):
                fig = fm.group(0).strip()
                fig_norm = _norm_num_token(fig)
                # Also accept bare digits + unit prefix (e.g. "$2.5b" vs "2.5 billion")
                num_only = re.search(r"\d+(?:\.\d+)?", fig_norm)
                num_str = num_only.group(0) if num_only else ""
                if fig_norm not in ctx_norm and (not num_str or num_str not in ctx_norm):
                    mismatches.append(f"[{anchor}]({ref_key}) cites '{fig}' not found in {ref_key}")
    return mismatches


def _extract_note_history(recent_notes: list[dict] | None) -> tuple[set[str], set[str], list[dict]]:
    """
    Extract already-linked URLs (from last 5 notes), cooled-down headline entities
    (from last 2 notes), and compact multi-paragraph summaries for deduplication.
    """
    used_urls: set[str] = set()
    cooldown_entities: set[str] = set()
    summaries: list[dict] = []
    for idx, n in enumerate((recent_notes or [])[:5]):
        if not isinstance(n, dict) or not n.get("headline"):
            continue
        paras = n.get("paragraphs") or []
        para_texts: list[str] = []
        for p in paras:
            if not isinstance(p, list):
                continue
            buf: list[str] = []
            for seg in p:
                if not isinstance(seg, dict):
                    continue
                buf.append(str(seg.get("text") or ""))
                url = str(seg.get("url") or "").strip()
                if url:
                    used_urls.add(url)
            if buf:
                para_texts.append("".join(buf).strip())
        headline = _clean_text(n.get("headline"), 140)
        kicker = _clean_text(n.get("kicker"), 40)
        if idx < 2:
            # Capture distinctive proper nouns from headline + first sentence of the last 2 notes
            first_sent = (para_texts[0].split(".")[0] if para_texts else "")
            for tok in re.findall(r"\b[A-Z][a-zA-Z0-9]{2,}\b", f"{headline} {first_sent}"):
                if tok not in _ENTITY_STOPWORDS:
                    cooldown_entities.add(tok.lower())
        summaries.append(
            {
                "edition_slug": str(n.get("edition_slug") or ""),
                "kicker": kicker,
                "headline": headline,
                "summary": _clean_text(" ".join(para_texts), 420),
            }
        )
    return used_urls, cooldown_entities, summaries


def load_item_excerpts(conn, entries: list[dict], *, limit: int = 28, max_chars: int = 700) -> dict[str, str]:
    """Batch-fetch `clean_text` excerpts for lead items of stream entries from SQLite."""
    item_ids: list[str] = []
    seen: set[str] = set()
    for entry in (entries or [])[:limit]:
        lead = entry.get("lead_link") or {}
        iid = str(lead.get("item_id") or "").strip()
        if iid and iid not in seen:
            seen.add(iid)
            item_ids.append(iid)
    if not item_ids or conn is None:
        return {}
    placeholders = ",".join("?" for _ in item_ids)
    try:
        rows = conn.execute(
            f"SELECT id, clean_text FROM items WHERE id IN ({placeholders})",
            item_ids,
        ).fetchall()
    except Exception:
        return {}
    out: dict[str, str] = {}
    for r in rows:
        iid = str(r["id"] if isinstance(r, dict) or hasattr(r, "keys") else r[0])
        txt = r["clean_text"] if isinstance(r, dict) or hasattr(r, "keys") else r[1]
        cleaned = _clean_text(txt, max_chars)
        if cleaned:
            out[iid] = cleaned
    return out


def _summarize_sounding_figures(figures: Any) -> list[str]:
    """Safely extract concise human-readable figure summaries from a sounding's `figures` dict or list."""
    out: list[str] = []
    if isinstance(figures, dict):
        for side in ("left", "right"):
            fig = figures.get(side)
            if not isinstance(fig, dict):
                continue
            title = _clean_text(fig.get("title"), 70)
            unit = str(fig.get("unit") or "").strip()
            pts = [
                f"{p.get('label', '')}={p.get('value', '')}{unit}"
                for p in (fig.get("points") or [])[:4]
                if isinstance(p, dict) and p.get("label") is not None and p.get("value") is not None
            ]
            if title and pts:
                out.append(_clean_text(f"{title} ({', '.join(pts)})", 140))
            elif title:
                out.append(title)
    elif isinstance(figures, list):
        for f in figures[:4]:
            if isinstance(f, dict) and (f.get("label") or f.get("value")):
                out.append(_clean_text(f"{f.get('label', '')}: {f.get('value', '')}", 90))
    return out[:4]


def _note_segments_to_text(note_paras: list[list[dict[str, str]]] | None) -> str:
    if not isinstance(note_paras, list):
        return ""
    out: list[str] = []
    for p in note_paras:
        if isinstance(p, list):
            txt = "".join(str(seg.get("text") or "") for seg in p if isinstance(seg, dict)).strip()
            if txt:
                out.append(txt)
    return "\n\n".join(out)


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
    *,
    max_paragraphs: int = 3,
    ref_context: dict[str, str] | None = None,
    require_deep_ref: bool = False,
    min_links_per_para: int = 1,
) -> list[list[dict[str, str]]]:
    """
    Validate and convert Editor's Note markdown paragraphs `[anchor](S1)` into
    `[[{"text": "..."}, {"text": "anchor", "url": "https://..."}], ...]` segments.
    Returns `[]` if fewer than 2 strong paragraphs or fewer than 2 resolved links exist,
    or if greeting clichés, AI-slop platitudes, retired jargon, or mismatched numeric
    link anchors appear.
    """
    if not isinstance(raw_paragraphs, list) or len(raw_paragraphs) < 2 or not ref_urls:
        return []

    candidate_paras = raw_paragraphs[:max_paragraphs]
    if ref_context and find_anchor_mismatches(candidate_paras, ref_context):
        return []

    parsed_paras: list[list[dict[str, str]]] = []
    total_links = 0
    has_deep_ref = False

    for raw_p in candidate_paras:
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
                if ref_key[:1] in ("D", "R", "P"):
                    has_deep_ref = True
            elif anchor:
                segs.append({"text": anchor})
            pos = m.end()
        if pos < len(p_txt):
            segs.append({"text": p_txt[pos:]})

        if para_links < min_links_per_para:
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
    if require_deep_ref and not has_deep_ref:
        return []
    return parsed_paras[:max_paragraphs]


def compose_stream_editor_note(
    router: NIMRouter | None,
    selected_entries: list[dict],
    *,
    soundings: list[dict] | None = None,
    item_excerpts: dict[str, str] | None = None,
    prev_editor_note: list[list[dict[str, str]]] | None = None,
) -> list[list[dict[str, str]]]:
    """
    Have Nemotron Ultra (`lead_writer`) compose a rich, deeply contextual 2-to-3 paragraph
    editor's note at the top of `What's new`, grounded in primary excerpts, ongoing
    questions, and Pry's deep stories, with memory of the previous note so it advances
    the analysis rather than repeating yesterday's lead.
    """
    if router is None or not router.config.nvidia_api_key or len(selected_entries) < 5:
        return []

    excerpts_map = item_excerpts or {}
    ref_urls: dict[str, str] = {}
    ref_context: dict[str, str] = {}
    stream_briefs: list[dict] = []
    for idx, entry in enumerate(selected_entries[:14], 1):
        ref_key = f"S{idx}"
        lead = entry.get("lead_link") or {}
        url = str(lead.get("url") or lead.get("article_url") or "").strip()
        if not url.startswith(("http://", "https://")):
            continue
        ref_urls[ref_key] = url
        lead_id = str(lead.get("item_id") or "").strip()
        excerpt = _clean_text(excerpts_map.get(lead_id), 620) if lead_id else ""
        related_angles = [
            f"{str(r.get('source_name') or '').strip()}: {_clean_text(r.get('title'), 110)}"
            for r in (entry.get("related_links") or [])[:3]
            if str(r.get("source_name") or "").strip() and str(r.get("title") or "").strip()
        ]
        hook = entry.get("thread_hook") or {}
        title = _clean_text(lead.get("title"), 160)
        delta = _clean_text(entry.get("delta_line"), 320)
        brief_item: dict = {
            "ref": ref_key,
            "domain": str(entry.get("domain_name") or entry.get("catalogue_class") or entry.get("domain_code") or ""),
            "region": str(entry.get("region_lens") or ""),
            "badge": str(entry.get("cluster_badge") or ""),
            "source_count": int(entry.get("source_count") or 1),
            "source": str(lead.get("source_name") or ""),
            "title": title,
            "delta": delta,
        }
        if excerpt:
            brief_item["excerpt"] = excerpt
        if related_angles:
            brief_item["related_coverage"] = related_angles
        if isinstance(hook, dict) and hook.get("question"):
            brief_item["ongoing_question"] = _clean_text(hook.get("question"), 180)
        stream_briefs.append(brief_item)
        ref_context[ref_key] = " ".join([title, delta, excerpt, " ".join(related_angles)])

    sounding_briefs: list[dict] = []
    for idx, s in enumerate((soundings or [])[:6], 1):
        acc = str(s.get("accession_id") or "").strip()
        if not acc:
            continue
        story_id = acc.lower().replace("·", "-")
        ref_key = f"D{idx}"
        ref_urls[ref_key] = f"/stories/{story_id}/"
        rt = s.get("running_thread") or {}
        headline = _clean_text(s.get("headline"), 140)
        claim = _clean_text(s.get("claim"), 300)
        mechanism = _clean_text(s.get("mechanism"), 360)
        origin = _clean_text(s.get("origin_context"), 260)
        contrast = _clean_text(s.get("contrast_pair"), 220)
        what_changes = _clean_text(s.get("what_changes_the_story"), 220)
        figures = _summarize_sounding_figures(s.get("figures"))
        s_brief: dict = {
            "ref": ref_key,
            "domain": str(s.get("domain_name") or s.get("catalogue_class") or ""),
            "headline": headline,
            "claim": claim,
            "mechanism": mechanism,
        }
        if origin:
            s_brief["structural_context"] = origin
        if contrast:
            s_brief["tension"] = contrast
        if figures:
            s_brief["key_figures"] = figures
        if what_changes:
            s_brief["falsifiable_test"] = what_changes
        if isinstance(rt, dict) and rt.get("question"):
            s_brief["ongoing_question"] = _clean_text(rt.get("question"), 180)
        sounding_briefs.append(s_brief)
        ref_context[ref_key] = " ".join([headline, claim, mechanism, origin, contrast, " ".join(figures)])

    if len(stream_briefs) < 5:
        return []

    prev_note_txt = _clean_text(_note_segments_to_text(prev_editor_note), 1200)

    sys_prompt = (
        f"You are the Editor-in-Chief of Pry.\n{FATHOM_EDITORIAL_CHARTER}\n\n"
        "TASK: Write a rich, deeply contextual 2-to-3 paragraph editor's note to sit at the top of `What's new`.\n"
        "Benchmark: FT Lex, The Economist's Buttonwood/Bagehot, or an institutional research desk memo at its sharpest.\n"
        "Depth & craft rules:\n"
        "- ONE coherent causal thread, incentive conflict, or structural contradiction per paragraph. NEVER staple 3 or 4 unrelated world-news headlines into a 'meanwhile around the world' paragraph.\n"
        "- Seep every paragraph in real context: use the concrete numbers, institutional mechanics, historical/structural background (`excerpt`, `structural_context`, `key_figures`, `ongoing_question`) to explain WHY this happened, WHO bears the cost or holds the leverage, and WHAT constraint actually binds.\n"
        "- DELTA DISCIPLINE: Check `PREVIOUS_NOTE` (if provided). Do NOT re-open with the same actor or thesis you already led with unless a genuinely new filing, number, ruling, or reversal changed the picture — and if you revisit it, advance the analysis rather than rehashing the setup.\n"
        "- Start cold on a concrete actor, number, ruling, or contradiction. NEVER open with throat-clearing ('The day's most consequential developments...', 'Today in...', 'Good morning', 'Welcome to').\n"
        "- Write 2 or 3 substantial paragraphs (roughly 80 to 120 words each; 200 to 340 words total). Every single sentence must add a fact, mechanism, incentive, or falsifiable implication — zero filler transitions or puffery.\n"
        "- LINKING FORMAT (CRITICAL): Every paragraph MUST include 2 to 3 natural inline markdown links using ONLY exact ref keys from `ITEMS` / `STORIES`, woven grammatically INSIDE sentences (never bare `[S1]` tags or stacked links). Double-check that every figure or claim inside `[anchor](REF)` actually belongs to THAT exact `REF` — never cross-wire ref keys.\n"
        "  GOOD: \"House committees released [a 253-page transcript of Jensen Huang's testimony](S1) the same week prosecutors [charged three men with smuggling Nvidia GPUs](S10).\"\n"
        "- When `STORIES` is non-empty, weave in at least one `D#` story where it genuinely deepens the structural context.\n"
        "- ANTI-FORMULA RULES: NEVER write 'share a common root/signature', 'tells a different story', 'captures this contradiction', 'two reminders that', 'the real admission is', or the repetitive 'is not just X — it is Y' / 'A is a speed bump; B is a highway' aphorism crutch. End on a concrete fact, binding constraint, or open empirical question.\n"
        "- State ONLY facts, names, and numbers present in `ITEMS` / `STORIES` (plus plain structural reasoning). NEVER use retired internal jargon ('drawer', 'accession', 'tripwire', 'sounding', 'colophon', 'unheard paper', 'opening line').\n\n"
        'Return ONLY valid JSON: {"paragraphs": ["First paragraph with [inline link](S1)...", "Second paragraph with [inline link](S4) and [our story](D1)..."]}'
    )

    payload_obj: dict = {"ITEMS": stream_briefs, "STORIES": sounding_briefs}
    if prev_note_txt:
        payload_obj["PREVIOUS_NOTE"] = prev_note_txt
    user_payload = json.dumps(payload_obj, ensure_ascii=False)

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
                    temperature=0.4,
                    max_tokens=2600,
                    json_mode=True,
                )
                parsed = parse_json_object(raw) or {}
                raw_paras = parsed.get("paragraphs") or []
                segs = parse_editor_note_paragraphs(
                    raw_paras,
                    ref_urls,
                    max_paragraphs=3,
                    ref_context=ref_context,
                )
                if segs:
                    return segs
                if attempt == 0 and isinstance(raw_paras, list) and raw_paras:
                    slop_hits = find_editor_note_slop(raw_paras)
                    anchor_errs = find_anchor_mismatches(raw_paras[:3], ref_context)
                    has_bare_refs = any(_BARE_REF_RE.search(str(p or "")) for p in raw_paras)
                    has_stacked_links = any(_STACKED_LINKS_RE.search(str(p or "")) for p in raw_paras)
                    if anchor_errs:
                        feedback = (
                            f"Your draft cross-wired link refs: {anchor_errs[:3]}. "
                            "Fix the ref keys so every figure/fact in `[anchor](REF)` comes from that exact `REF`."
                        )
                    elif slop_hits:
                        feedback = (
                            f"Your draft tripped the anti-slop filter on: {slop_hits}. "
                            "Rewrite without those clichés, throat-clearing, or formulaic epigrams; "
                            "keep 2-3 deeply contextual paragraphs with 2-3 exact markdown links [anchor](S#/D#) per paragraph."
                        )
                    elif has_bare_refs or has_stacked_links:
                        feedback = (
                            "Your draft used bare [S1] tags or stacked links back-to-back at the end of a sentence. "
                            "Weave each [natural grammatical phrase](S1) directly INSIDE the sentence."
                        )
                    else:
                        feedback = "Your draft had fewer than 2 valid linked paragraphs. Return 2-3 substantial paragraphs, each focused on one coherent tension with 2-3 exact markdown links [anchor](S#/D#)."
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
    item_excerpts: dict[str, str] | None = None,
) -> dict | None:
    """
    Have Nemotron Ultra (`lead_writer`) write a dated, deeply contextual analytical essay
    for `/notes/` anchored in research papers, long reads, and Pry's deep stories — with
    code-enforced deduplication against recent notes and anchor-to-source verification.
    Returns a validated note dict ready for `data/site_cache/notes.json`, or `None`.
    """
    if router is None or not router.config.nvidia_api_key:
        return None

    excerpts_map = item_excerpts or {}
    used_urls, cooldown_entities, prior_brief = _extract_note_history(recent_notes)

    def _is_cooled_down(text: str) -> bool:
        if not cooldown_entities:
            return False
        low = text.lower()
        return any(re.search(rf"\b{re.escape(ent)}\b", low) for ent in cooldown_entities)

    ref_urls: dict[str, str] = {}
    ref_context: dict[str, str] = {}

    # 1. Deep material FIRST: Research papers (P#), Long Reads (R#), Pry Stories (D#)
    papers_brief: list[dict] = []
    for p in (unheard or [])[:8]:
        url = str(p.get("url") or p.get("pdf_url") or "").strip()
        if not url.startswith(("http://", "https://")) or url in used_urls:
            continue
        ref_key = f"P{len(papers_brief) + 1}"
        ref_urls[ref_key] = url
        title = _clean_text(p.get("title"), 160)
        question = _clean_text(p.get("question"), 220)
        finding = _clean_text(p.get("finding"), 340)
        why = _clean_text(p.get("why_it_matters"), 300)
        quote = _clean_text(p.get("verbatim_quote") or p.get("verbatim_excerpt"), 360)
        p_brief: dict = {
            "ref": ref_key,
            "domain": str(p.get("domain_name") or p.get("catalogue_class") or ""),
            "source": str(p.get("source_name") or ""),
            "title": title,
            "finding": finding or why,
        }
        if question:
            p_brief["research_question"] = question
        if why and why != p_brief["finding"]:
            p_brief["why_it_matters"] = why
        if quote:
            p_brief["verbatim_quote"] = quote
        papers_brief.append(p_brief)
        ref_context[ref_key] = " ".join([title, question, finding, why, quote])
        if len(papers_brief) >= 5:
            break

    reads_brief: list[dict] = []
    for r in (opening_lines or [])[:8]:
        url = str(r.get("url") or "").strip()
        if not url.startswith(("http://", "https://")) or url in used_urls:
            continue
        ref_key = f"R{len(reads_brief) + 1}"
        ref_urls[ref_key] = url
        title = _clean_text(r.get("title"), 160)
        opening = _clean_text(r.get("opening_line"), 260)
        quote = _clean_text(r.get("verbatim_quote"), 320)
        hook = _clean_text(r.get("hook"), 240)
        r_brief: dict = {
            "ref": ref_key,
            "domain": str(r.get("domain_name") or r.get("catalogue_class") or ""),
            "source": str(r.get("source_name") or ""),
            "title": title,
            "opening": opening,
        }
        if quote:
            r_brief["verbatim_quote"] = quote
        if hook:
            r_brief["hook"] = hook
        reads_brief.append(r_brief)
        ref_context[ref_key] = " ".join([title, opening, quote, hook])
        if len(reads_brief) >= 5:
            break

    stories_brief: list[dict] = []
    # Prefer stories not repeating the last 2 notes' lead actors; fall back if all match
    candidate_soundings = list(soundings or [])
    fresh_soundings = [
        s for s in candidate_soundings
        if f"/stories/{str(s.get('accession_id') or '').strip().lower().replace('·', '-')}/" not in used_urls
        and not _is_cooled_down(f"{s.get('headline', '')} {s.get('claim', '')}")
    ]
    ordered_soundings = fresh_soundings + [s for s in candidate_soundings if s not in fresh_soundings]
    for s in ordered_soundings[:6]:
        acc = str(s.get("accession_id") or "").strip()
        if not acc:
            continue
        url = f"/stories/{acc.lower().replace('·', '-')}/"
        if url in used_urls:
            continue
        ref_key = f"D{len(stories_brief) + 1}"
        ref_urls[ref_key] = url
        headline = _clean_text(s.get("headline"), 150)
        claim = _clean_text(s.get("claim"), 320)
        mechanism = _clean_text(s.get("mechanism"), 380)
        origin = _clean_text(s.get("origin_context"), 280)
        contrast = _clean_text(s.get("contrast_pair"), 240)
        what_changes = _clean_text(s.get("what_changes_the_story"), 220)
        figures = _summarize_sounding_figures(s.get("figures"))
        s_brief: dict = {
            "ref": ref_key,
            "domain": str(s.get("domain_name") or s.get("catalogue_class") or ""),
            "headline": headline,
            "claim": claim,
            "mechanism": mechanism,
        }
        if origin:
            s_brief["structural_context"] = origin
        if contrast:
            s_brief["tension"] = contrast
        if figures:
            s_brief["key_figures"] = figures
        if what_changes:
            s_brief["falsifiable_test"] = what_changes
        stories_brief.append(s_brief)
        ref_context[ref_key] = " ".join([headline, claim, mechanism, origin, contrast, " ".join(figures)])

    # 2. Fresh stream items (S#): exclude already-used URLs AND cooled-down headline actors
    items_brief: list[dict] = []
    fallback_items: list[dict] = []
    for entry in stream_entries[:28]:
        lead = entry.get("lead_link") or {}
        url = str(lead.get("url") or lead.get("article_url") or "").strip()
        if not url.startswith(("http://", "https://")) or url in used_urls:
            continue
        title = _clean_text(lead.get("title"), 160)
        delta = _clean_text(entry.get("delta_line"), 300)
        lead_id = str(lead.get("item_id") or "").strip()
        excerpt = _clean_text(excerpts_map.get(lead_id), 620) if lead_id else ""
        item_obj = {
            "url": url,
            "region": str(entry.get("region_lens") or "global"),
            "domain": str(entry.get("domain_name") or entry.get("catalogue_class") or ""),
            "source": str(lead.get("source_name") or ""),
            "title": title,
            "delta": delta,
            "excerpt": excerpt,
        }
        if _is_cooled_down(f"{title} {delta}"):
            fallback_items.append(item_obj)
        else:
            items_brief.append(item_obj)
        if len(items_brief) >= 10:
            break
    if len(items_brief) < 4:
        items_brief.extend(fallback_items[: max(0, 6 - len(items_brief))])

    numbered_items: list[dict] = []
    for idx, it in enumerate(items_brief[:10], 1):
        ref_key = f"S{idx}"
        ref_urls[ref_key] = it["url"]
        clean_it = {k: v for k, v in it.items() if k != "url" and v}
        clean_it["ref"] = ref_key
        numbered_items.append(clean_it)
        ref_context[ref_key] = " ".join([it["title"], it["delta"], it["excerpt"]])

    has_deep_pool = bool(papers_brief or reads_brief or stories_brief)
    if len(numbered_items) + len(stories_brief) + len(papers_brief) + len(reads_brief) < 3:
        return None

    sys_prompt = (
        f"You are the lead essayist of Pry's Desk Notes — a running editorial notebook.\n{FATHOM_EDITORIAL_CHARTER}\n\n"
        "TASK: Write ONE rich, deeply insightful analytical essay (280 to 440 words, 3 to 4 paragraphs) that develops "
        "a genuine structural argument, uncovers a non-obvious mechanism, or connects a primary research finding/long read "
        "to a live shift in markets, policy, science, or geopolitics.\n"
        "Benchmark: Matt Levine when dissecting a filing, Adam Tooze on macro-structural plumbing, or FT Lex at its deepest — "
        "zero fluff, zero generic takes, zero formulaic aphorisms.\n"
        "Craft rules:\n"
        "- THIS IS NOT A NEWS ROUNDUP. Pick ONE substantive thesis and actually work through the mechanism, incentives, numbers, and second-order consequences across 3 to 4 tightly linked paragraphs.\n"
        "- DEEP ANCHORING: When `RESEARCH` (`P#`), `LONG_READS` (`R#`), or `STORIES` (`D#`) are provided, you MUST anchor your essay on at least one `P#`, `R#`, or `D#` piece (not just breaking-news `S#` items). Use their `finding`, `mechanism`, `structural_context`, `key_figures`, and `verbatim_quote` so the essay is genuinely seeped in context.\n"
        "- TOPIC FRESHNESS: Check `RECENT_NOTES` carefully. NEVER revisit the same lead actor, metaphor, or thesis from recent notes — pick a genuinely different beat or angle.\n"
        "- Headline: 4 to 11 words, concrete and specific (never 'Today in Tech' or punny movie-title clichés).\n"
        "- Kicker: 1 to 3 plain words naming the beat or structural theme (e.g. 'Grid & Capital', 'India Macro', 'Shipping & Law', 'AI & Proof').\n"
        "- Start cold on a concrete number, institutional constraint, empirical finding, or contradiction. NEVER open with throat-clearing or close with a moralizing platitude.\n"
        "- ANTI-FORMULA RULES: NEVER end paragraphs with repetitive antithetical epigrams ('X is a speed bump; Y is a highway', 'is not just X — it is Y', 'the real admission is', 'share a common root', 'tells a different story', 'captures this contradiction'). Let the empirical evidence and structural logic carry the punch.\n"
        "- LINKING FORMAT (CRITICAL — READ CAREFULLY): Embed 3 to 6 inline markdown links across the essay using exact ref keys (`P#`, `R#`, `D#`, `S#`) as natural grammatical phrases INSIDE sentences. NEVER use bare `[P1]`/`[S1]` tags and NEVER omit links.\n"
        "  GOOD: \"A new working paper [mapping 420 GW of delayed grid interconnects](P1) explains why producers are [shifting capital toward Gulf complexes](D1).\"\n"
        "  BAD (REJECTED): \"A new working paper [P1] explains why producers are shifting capital [D1].\"\n"
        "  Verify every figure or fact inside `[anchor](REF)` comes from THAT exact `REF`.\n"
        "- State ONLY facts, names, and numbers present in the input JSON (plus plain structural reasoning). Plain prose only (no markdown italics/bold). NEVER use retired internal jargon ('drawer', 'accession', 'tripwire', 'sounding', 'colophon', 'unheard paper', 'opening line').\n\n"
        'Return ONLY valid JSON: {"headline": "...", "kicker": "...", "paragraphs": ["First paragraph with [inline link](P1)...", "Second paragraph...", "Third paragraph..."]}'
    )

    user_payload = json.dumps(
        {
            "EDITION": {"slug": edition_slug, "number": edition_no},
            "RECENT_NOTES": prior_brief,
            "RESEARCH": papers_brief,
            "LONG_READS": reads_brief,
            "STORIES": stories_brief,
            "ITEMS": numbered_items,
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
                    temperature=0.5,
                    max_tokens=3000,
                    json_mode=True,
                )
                parsed = parse_json_object(raw) or {}
                headline = re.sub(r"\s+", " ", str(parsed.get("headline") or "")).strip().strip('"')
                kicker = re.sub(r"\s+", " ", str(parsed.get("kicker") or "Desk Note")).strip()[:40] or "Desk Note"
                raw_paras = parsed.get("paragraphs") or []
                segs = parse_editor_note_paragraphs(
                    raw_paras if isinstance(raw_paras, list) else [],
                    ref_urls,
                    max_paragraphs=4,
                    ref_context=ref_context,
                    require_deep_ref=has_deep_pool,
                    min_links_per_para=0,
                )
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
                    anchor_errs = find_anchor_mismatches(raw_paras[:4], ref_context)
                    has_bare_refs = any(_BARE_REF_RE.search(str(p or "")) for p in raw_paras)
                    has_stacked = any(_STACKED_LINKS_RE.search(str(p or "")) for p in raw_paras)
                    has_deep = any(
                        m.group(2).strip()[:1] in ("P", "R", "D")
                        for p in raw_paras[:4]
                        for m in _MD_LINK_RE.finditer(str(p or ""))
                    )
                    if anchor_errs:
                        fb = (
                            f"Your draft cross-wired link refs: {anchor_errs[:3]}. "
                            "Fix the ref keys so every figure/fact in `[anchor](REF)` comes from that exact `REF`."
                        )
                    elif slop_hits:
                        fb = f"Your draft tripped the anti-slop filter on: {slop_hits}. Rewrite cleanly without clichés or formulaic aphorisms."
                    elif has_deep_pool and not has_deep:
                        fb = "Anchor the essay on at least one `RESEARCH` (P#), `LONG_READS` (R#), or `STORIES` (D#) ref rather than only breaking-news S# items."
                    elif has_bare_refs or has_stacked:
                        fb = (
                            "You used bare `[P1]`/`[S1]` tags or stacked links. "
                            "Convert EVERY citation into a natural inline markdown link like `[the working paper's queue model](P1)` — NEVER bare `[P1]`."
                        )
                    else:
                        fb = (
                            "Your draft had fewer than 2 valid inline markdown links. "
                            "Embed 3 to 5 links using exact `[natural phrase](P1)` / `[our story](D1)` / `[report](S1)` syntax (parentheses around the ref key, NEVER bare `[P1]`)."
                        )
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
