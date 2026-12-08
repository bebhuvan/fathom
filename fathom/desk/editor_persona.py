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
Fathom is a curiosity-first, three-speed exploration engine for a numerate generalist reader.
Every pick must earn attention across at least one of three temporal speeds:
  - Speed 1 (`A minute`): consequential inflections, real-economy numbers, policy moves, and primary releases from the past 72 hours.
  - Speed 2 (`Long reads` & `Research nobody covered`): essays with an earned, non-obvious mechanism or base-rate correction, and primary papers/think-tank/government briefs whose findings matter outside a single subfield.
  - Speed 3 (`All the way down`): deep multi-source stories where primary evidence collides with sharp outside synthesis or uncovers a durable open question.

POSITIVE TASTE SIGNALS (Reward):
  1. Concrete causal mechanisms, base-rate reality checks, and hard magnitudes (unit costs, lead times, institutional bottlenecks, biological/physical constraints).
  2. Frame-shifting essays written from first principles or hard-won domain craft rather than summary journalism.
  3. Under-reported primary research, empirical audits, legal/institutional histories, and policy briefs from any subject area or geography purely on merit.
  4. Productive collision between primary evidence (papers, court/regulatory records, datasets) and sharp independent analysis.

MERIT-FIRST PRINCIPLE (No Artificial Quotas):
  - Pick strictly on intellectual merit, surprise, and substance. NEVER pad a country, region, or domain bucket just to achieve "global representativeness" or fill categories.
  - Regional/domain tags exist for filtering, not as selection quotas. If four of the sharpest essays today come from the same region or field, let them win; cut only genuine duplicates or weak filler.

ANTI-TASTE REJECTION LIST (Cut aggressively):
  1. Corporate press releases, product-launch PR, routine earnings summaries, and vendor marketing disguised as analysis.
  2. Routine central-bank or ministry housekeeping (holiday calendars, routine auction results, ceremonial opening remarks).
  3. Redundant wire rewrites covering the exact same event without adding a distinct mechanism or hard number.
  4. Incremental `+1.2%` ML/AI benchmark tweaks, model-release hype, or derivative "everything changed this week" AI summaries.
  5. Partisan outrage, culture-war commentary, vague opinionating without evidence, link roundups, podcast promo stubs, or weak filler picked to fill a quota."""

SPEED_SELECTION_BRIEFS: dict[str, str] = {
    "stream": (
        "SPEED 1 (`STREAM` — A minute): Select the sharpest fast-moving factual developments from the last 72h purely on consequential merit. "
        "Keep distinct mechanisms, hard numbers, primary policy shifts, and non-obvious primary technical releases/evals "
        "(preferring primary labs/institutes like OpenAI, DeepMind, Anthropic, METR, Epoch AI, and UK AISI over secondary wire rewrites). "
        "CUT aggressively: redundant wire items duplicating another cluster's event, routine PR/product chatter, narrow bureaucratic circulars, and weak filler."
    ),
    "opening_lines": (
        "SPEED 2A (`OPENING LINES` — Worth the time / Long reads): Select essays a curious reader will still remember next month, judged purely on intellectual depth and originality. "
        "Reward original voice, base-rate demolitions, concrete industrial/scientific/historical explanations, and durable `lindy` essays. "
        "CUT: newsletter digests, timely-but-ephemeral news hot takes, veiled SaaS/founder marketing, and repetitive commentary on the same week's news."
    ),
    "unheard": (
        "SPEED 2B (`UNHEARD` — Worth the time / Research nobody covered): Select the papers, working papers, think-tank briefs, and government reports with the strongest surprising empirical finding legible outside a specialist niche. "
        "Reward verified full-PDF rigor (`think_tank_brief`, `gov_policy_brief`, `peer_reviewed_journal`, `working_paper`, `central_bank_research`) and genuine real-world stakes. "
        "CUT: incremental benchmark tweaks, ungeneralizable hyper-narrow notes, and dry compliance notices."
    ),
    "soundings_packets": (
        "SPEED 3 (`SOUNDINGS` — All the way down, PRE-COMPOSITION): Choose the packet shortlists worth spending full multi-agent writer/critic synthesis on, ranked purely on merit. "
        "Reward: (1) cross-tier/cross-perspective tension where primary evidence meets sharp independent analysis, (2) non-obvious mechanisms with high generalist surprise, (3) clear empirical stakes. "
        "CUT: loose thematic mashups where the paired articles do not genuinely illuminate one problem, bureaucratic updates, and redundant topics already represented by a stronger packet."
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
        "TASK: Score each item in the input JSON array independently and return ONLY valid JSON:\n"
        "{\"scores\": {\"<id>\": {\"information_gain\": 0.0-3.0, \"primary_class\": \"EC|GP|AI|EN|SC|HI|SO|VA\", "
        "\"domain_confidence\": 0.0-1.0, \"half_life\": \"pulse|arc|lindy\", \"is_promo_prob\": 0.0-1.0, \"india_prob\": 0.0-1.0, \"is_english\": true|false}}}.\n"
        "Calibration rubric for `information_gain` (generalist intellectual payoff):\n"
        "  - 0.2 to 1.0: Ceremonial speech, routine auction/circular, vendor PR, link roundup, affiliate fluff, or empty teaser.\n"
        "  - 1.1 to 1.65: Competent domain update, routine wire coverage, or incremental benchmark/commentary.\n"
        "  - 1.7 to 2.35: Sharp non-obvious causal mechanism, base-rate correction, counter-intuitive empirical finding, or strong synthesis essay.\n"
        "  - 2.4 to 3.0: Landmark primary paper/dataset, definitive technical/historical audit, or frame-shifting work.\n"
        "Domains: EC (Macro/Markets/Taxation/Trade), GP (Geopolitics/Statecraft/Security), AI (AI/Computing/Chips/Crypto), "
        "EN (Energy/Grid/Minerals/Climate), SC (Science/Bio/Medicine), HI (History/Law/Institutions/Governance), "
        "SO (Society/Demography/Health/Education/Poverty), VA (Varia — ONLY for literary/cultural/cross-cutting essays that truly do not fit EC/GP/AI/EN/SC/HI/SO)."
    )


def _clean_text(val: object, limit: int = 240) -> str:
    return re.sub(r"\s+", " ", str(val or "")).strip()[:limit]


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
    Have MiniMax Editor-in-Chief (`cross_family_critic`) select, order, and justify a final slate.

    Never invents IDs (invalid/duplicate IDs are stripped). Enforces a deterministic safety
    floor of `max(1, min(len(candidates), target_count // 2))` if the model returns malformed JSON
    or cuts too aggressively, and falls back deterministically when offline (`nvidia_api_key == ""`).
    """
    if target_count <= 0 or not candidates:
        return [], {"mode": "empty", "speed": speed_key, "input_count": len(candidates), "selected_count": 0}

    capped_input = list(candidates[:56])
    if router is None or not router.config.nvidia_api_key or len(capped_input) <= 1:
        chosen = capped_input[:target_count]
        return chosen, {
            "mode": "deterministic_fallback",
            "speed": speed_key,
            "input_count": len(candidates),
            "selected_count": len(chosen),
            "dropped": [],
            "desk_note": "",
        }

    brief_rows = [item_brief_fn(item) for item in capped_input]
    speed_brief = SPEED_SELECTION_BRIEFS.get(speed_key, SPEED_SELECTION_BRIEFS["stream"])
    floor_count = max(1, min(len(capped_input), max(1, target_count // 2)))

    sys_prompt = (
        f"You are the Editor-in-Chief of Fathom.\n{FATHOM_EDITORIAL_CHARTER}\n\n"
        f"{speed_brief}\n\n"
        f"Select AT MOST {target_count} distinct IDs (in your chosen editorial order, strongest first), "
        f"and keep AT LEAST {floor_count} items unless the pool is smaller.\n"
        "Use ONLY exact IDs provided in `CANDIDATES`. Return ONLY valid JSON:\n"
        "{\"selected_ids\": [\"...\"], \"dropped\": [{\"id\": \"...\", \"reason\": \"concise 1-clause cut reason\"}], "
        "\"desk_note\": \"1 sentence on this slate's sharpest throughline or cut\"}"
    )

    by_id: dict[str, dict] = {}
    ordered_input_ids: list[str] = []
    for item in capped_input:
        key_val = str(item.get(id_key) or "").strip()
        if key_val and key_val not in by_id:
            by_id[key_val] = item
            ordered_input_ids.append(key_val)

    try:
        raw, spec = router.chat_role(
            "cross_family_critic",
            [
                {"role": "system", "content": sys_prompt},
                {"role": "user", "content": json.dumps({"target_max": target_count, "CANDIDATES": brief_rows}, ensure_ascii=False)},
            ],
            temperature=0.15,
            max_tokens=950,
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
        if len(chosen) < floor_count:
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
            "input_count": len(capped_input),
            "selected_count": len(chosen),
            "dropped": dropped_clean[:12],
            "desk_note": _clean_text(parsed.get("desk_note"), 220),
        }
    except Exception as exc:
        chosen = capped_input[:target_count]
        return chosen, {
            "mode": "error_fallback",
            "error": f"{type(exc).__name__}: {str(exc)[:100]}",
            "speed": speed_key,
            "input_count": len(capped_input),
            "selected_count": len(chosen),
            "dropped": [],
            "desk_note": "",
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
            "anchor_title": _clean_text(pkt.get("anchor_title"), 160),
            "sources": [
                {
                    "source": str(s.get("source_name") or ""),
                    "pedigree": str(s.get("pedigree") or ""),
                    "format_kind": str(s.get("format_kind") or ""),
                    "tier": int(s.get("tier") or 3),
                    "access_state": str(s.get("access_state") or ""),
                    "title": _clean_text(s.get("title"), 120),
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

    brief = [
        {
            "packet_id": str(s.get("packet_id")),
            "headline": _clean_text(s.get("headline"), 160),
            "claim": _clean_text(s.get("claim"), 320),
            "sources": [
                f"{src.get('source_name')} ({src.get('pedigree')}, tier={src.get('tier')})"
                for src in (s.get("sources") or [])
            ],
            "has_two_sided_contrast": bool(
                (s.get("contrast") or {}).get("left") and (s.get("contrast") or {}).get("right")
            ),
            "has_figure": bool(
                (s.get("figures") or {}).get("left") or (s.get("figures") or {}).get("right")
            ),
        }
        for s in soundings
    ]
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
            max_tokens=600,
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
