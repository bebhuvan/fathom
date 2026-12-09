"""
Glossed-Leaf Editorial Desk Composer + Epistemic Modality Gate + Hostile Cross-Family Critic.

Hardened against adversarial audit findings (`H2`, `H3`, `C1`, `L1`):
  - Enforces multi-source synthesis on non-institutional writers (`tier in (2, 3)` cannot solo a Sounding).
  - Updates `writer_spec` on every Polish pass so cross-family failover never self-grades.
  - Audits `[1, 3]` multi-citations and auxiliary fields (`headline`, `tripwire`, `open_note`) for dangling indices.
  - Fallback quotes never append synthetic `"…"`, respect `<= 15%` indie proportionality caps, and undergo substring verification.
  - Recomputes `india_linked` strictly from surviving `kept_sources`.
  - Strips academic bylines and ceremonial central-bank speech salutations from `Opening Lines` and `Unheard`.
"""

from __future__ import annotations

import json
import re
import sqlite3

from fathom.config import FathomConfig
from fathom.desk.text_hygiene import strip_leading_editorial_chrome
from fathom.enrich.figures import verify_and_render_figure
from fathom.enrich.literature import enrich_literature_trail
from fathom.enrich.origins import OriginContextNote, pull_verified_origin_context
from fathom.guards.epistemic_guard import (
    audit_draft_epistemics,
    extract_citation_indices,
    format_source_with_provenance,
    normalize_for_grounding,
    validate_packet_eligibility,
)
from fathom.ingest.pdf_waterfall import upgrade_item_pdf_tables_vlm
from fathom.llm.router import NIMRouter, parse_json_object
from fathom.models import AccessState, DocumentChunk

ALLOWED_TWO_SIDED_PAIRS: set[tuple[str, str]] = {
    ("Headline", "Context"),
    ("Today", "History"),
    ("Surface", "Depth"),
    ("Gain", "Cost"),
    ("Promise", "Practice"),
    ("Claim", "Catch"),
}
ALLOWED_SINGLE_LEFT_LABELS: set[str] = {"Headline", "Today", "Surface", "Gain", "Promise", "Claim"}

ANALYST_SYSTEM = """You are Fathom's Senior Beat Analyst preparing a factual brief before prose drafting.
Inspect the numbered sources carefully:
1. EPISTEMIC MODALITY (`modalities`): Classify each source `"1"`, `"2"`, ... as one of:
   - `PRIMARY_EMPIRICAL`: Central bank release, working paper, official dataset, court/regulatory filing, or benchmark measurement.
   - `ANALYST_SYNTHESIS`: Substantive policy, market, or technical analysis grounded in real facts.
   - `SPECULATIVE_OR_RUMOR`: Fictional future scenario, uncorroborated personal gossip, or satire riff. (Must NOT be kept as factual news!)
2. COHERENCE CHECK (`keep_indices`): Keep ONLY sources that genuinely illuminate the SAME concrete event, policy problem, dataset, or causal mechanism, AND exclude any `SPECULATIVE_OR_RUMOR` source.
   - If the paired sources cover two separate historical episodes, distinct diseases/technologies, or unrelated essays that merely sit in the same broad field without a shared mechanism, do NOT stitch them into a compound story: return `[1]` ONLY if `[1]` is a self-standing `PRIMARY_EMPIRICAL` full report, or return `[]` to drop the incoherent mashup.
3. CONTEXTUAL CONTRAST FRAME (`contrast_pair_labels`): When kept sources (`>= 2`) present genuine empirical tension, mechanism vs. constraint, projection vs. baseline, or policy promise vs. implementation friction, pick ONE two-sided pair from this exact menu:
   `["Headline", "Context"]`, `["Today", "History"]`, `["Surface", "Depth"]`, `["Gain", "Cost"]`, `["Promise", "Practice"]`, `["Claim", "Catch"]`.
   Only when a story is genuinely one-sided with no factual counter-angle in the sources, return `["Headline", null]`, or `null` if no contrast box adds value.
4. CORE TENSION (`core_tension`): State in 1-2 plain sentences what concrete numbers, rules, or mechanisms collide across the kept sources.
5. CONCEPTS TO UNPACK (`concepts_to_unpack`): List `0`, `1`, or at most `2` named technical concepts, economic theorems, treaties, or historical regimes ACTUALLY PRESENT in the kept sources that benefit from a 1-sentence factual origin gloss. Return `[]` if plain English already suffices.

Return ONLY valid JSON:
{
  "modalities": {"1": "PRIMARY_EMPIRICAL", "2": "ANALYST_SYNTHESIS"},
  "keep_indices": [1, 2],
  "contrast_pair_labels": ["Promise", "Practice"],
  "core_tension": "1-2 plain sentences",
  "concepts_to_unpack": []
}"""

CRITIC_SYSTEM = """You are Fathom's Cross-Family Fact & Precision Editor.
Verify the DRAFT JSON against the NUMBERED SOURCES (and optional VERIFIED ORIGIN CONTEXT `[CTX]`):
1. FACTUAL PRECISION (`claim`, `mechanism`, `contrast_pair`, `figures`): Every number, timeframe, geographic scope, attribution, and percentage vs. percentage-point change (`0.6pp lift to 7.0%` != `7.0% lift`) must match `[1]..[N]` or `[CTX]` accurately, with `[idx]` pointing to the exact supporting source. Do NOT issue `REVISE` for benign synonymous phrasing that is literally supported in the source (e.g., "browser connections" when the source explicitly says "browser-generated connections").
2. PROVENANCE LOCKS: Any source marked `ABSTRACT_ONLY` or `PAYWALLED_PREVIEW` must NOT have unread internal tables, methodology, or locked conclusions invented for it.
3. CONTRAST HONESTY (`pair_forced`): Set `"pair_forced": true` if `contrast_pair` invents a fake opposition, pads a one-sided story into two columns, or uses unsupported claims on either side.
4. TRIPWIRE RULE: `tripwire.condition` (or `what_changes_the_story`) is a FORWARD-LOOKING FALSIFIER stating what *future* data or event would prove the claim wrong. Do NOT penalize `tripwire` for describing a future shift that has not happened yet in `[1]..[N]`; only flag it if it misstates baseline facts from `[1]..[N]`.
5. FIGURE CHECK: If `figures` contains any fabricated point or unstated value, demand removing that figure in `surgical_fix`.

Return ONLY valid JSON:
{
  "verdict": "PASS|REVISE|REJECT",
  "pair_forced": false,
  "surgical_fix": "Exact concise factual correction needed for claim/mechanism/citations/figures, or empty string if PASS"
}"""

UNHEARD_GLOSS_SYSTEM = """You prepare minimal marginalia for an 'Unheard' primary research document in Fathom.
We display the document's own verbatim text in the center; you provide ONLY a 1-line real-world question and a 1-sentence plain-English stakes note.
Respect the source's `EVIDENCE_DEPTH` banner strictly (never guess unread methodology if `ABSTRACT_ONLY`).
Never quote ceremonial speech greetings, salutations, or thank-yous; quote a substantive factual sentence.
Return ONLY valid JSON:
{
  "question": "The real-world question this document tackles (<= 16 words, plain English)",
  "finding": "What they actually found or announced, with exact numbers if present (1 crisp sentence)",
  "why_it_matters": "Why someone outside the field should care (1 crisp sentence, <= 24 words)",
  "verbatim_quote": "EXACT verbatim 1-2 sentence substantive passage copied word-for-word from the text (<= 220 chars)"
}"""

AUTHOR_BYLINE_RE = re.compile(
    r"^[Bb]y\s+[A-Z][a-z]+\s+(?:[A-Z]\.\s+)?[A-Z][A-Za-z'’\-]+(?:[,|\s•\-–—][^\n]{0,130})?$"
)

BOILERPLATE_LINE_PREFIXES = re.compile(
    r"^(?:table of contents|contents|listen (?:now|and watch)|watch on youtube|see the episode transcript|"
    r"episode transcript|timestamps?:|sponsored by|brought to you by|share|subscribe|upgrade to paid|"
    r"this article .*?will feature in|thanks for reading|read in app|hello and welcome to|\(?(?:partial[- ])?crosspost\)?:|"
    r"arxiv:\d{4}\.\d+(?:v\d+)?\s*(?:announce type:\s*\w+)?|"
    r"photo by |image:|source:|editor'?s note:|audio transcript|working paper\s*(?:no\.?|series)?\s*\d*|"
    r"(?:\d+\.\s*)?(?:address by (?:mr|ms|mrs|dr|prof|shri|smt)\b|distinguished dignitaries|ladies and gentlemen|honourable|namaskar|"
    r"it (?:gives me|is my|is a) (?:great |immense )?(?:pleasure|privilege|honour|honor)|"
    r"i (?:congratulate|thank|extend my warm)|thank you for inviting|"
    r"a very good (?:morning|afternoon|evening)|good (?:morning|afternoon|evening)[,\s]|welcome address by ))",
    re.I,
)

PERSONAL_DIARY_NOISE_RE = re.compile(
    r"\b(?:my\s+sweet\s+(?:rabbit|dog|cat)|passed\s+away\s+at\s+the\s+age|thanksgiving\s+weekend|"
    r"sorry\s+for\s+the\s+late\s+post|housekeeping\s+note|before\s+we\s+get\s+started)\b",
    re.I,
)

UNHEARD_REFUSAL_RE = re.compile(
    r"\b(?:document\s+does\s+not\s+state|not\s+stated?\s+in\s+the\s+provided|provided\s+text\s+does\s+not|"
    r"cannot\s+be\s+determined\s+from\s+the\s+provided|no\s+information\s+is\s+provided)\b",
    re.I,
)


def _load_exemplars_prompt(config: FathomConfig) -> str:
    ex_path = config.root_dir / "data" / "golden_exemplars.json"
    if not ex_path.exists():
        return ""
    exemplars = json.loads(ex_path.read_text(encoding="utf-8")).get("exemplars") or []
    blocks = []
    for i, ex in enumerate(exemplars[:2], 1):
        blocks.append(
            f"Exemplar {i}:\n"
            f"Headline: {ex['headline']}\n"
            f"{ex['body_markdown']}\n"
            f"Tripwire: {ex['what_changes_the_story']}"
        )
    return "\n\n".join(blocks)


def _build_writer_system(config: FathomConfig, has_ctx: bool, suggested_pair: list | None) -> str:
    exemplars_str = _load_exemplars_prompt(config)
    ctx_rule = (
        "- You are given verified `[CTX]` origin notes for technical concepts/history in the sources. "
        "Where it genuinely helps a curious reader situate the story, weave 1-2 effortless sentences explaining "
        "that origin or precedent directly into `mechanism` (or `History`/`Context` bullets), using ONLY facts in `[CTX]` or `[1..N]`.\n"
        if has_ctx
        else ""
    )
    pair_hint = json.dumps(suggested_pair) if suggested_pair is not None else '["Claim", "Catch"] or ["Headline", null] or null'
    return (
        "You are writing a 'Glossed Leaf' for Fathom from the numbered sources.\n"
        "Aim for the exact register of our favorite writers (Matt Levine, Byrne Hobart, Derek Thompson, Works in Progress):\n"
        "- Expressive, clean, simple 50-cent words doing serious analytical work. Conversational, classy, lightly sardonic when the facts themselves are ironic, never stuffy or bureaucratic.\n"
        "- Never pad or invent connections. If only one side of a contrast is supported, set the second label to `null` and write one honest `open_note` explaining what remains unknown.\n"
        "- Only emit a `figures` entry when 2+ distinct comparable numbers or a clear empirical range appear LITERALLY in your cited `source_idx` text (for `ABSTRACT_ONLY` or `PAYWALLED_PREVIEW` sources, ONLY numbers present inside the visible abstract/preview); never reuse one number across two bars. No honest figure -> return `\"figures\": []`.\n"
        f"{ctx_rule}"
        "- Respect every source's `EVIDENCE_DEPTH` banner (`OPEN_FULL_PDF`, `OPEN_FULL_TEXT`, `ABSTRACT_ONLY`, `PAYWALLED_PREVIEW`) and cite EVERY kept source `[1]..[N]` inline in `claim` or `mechanism`.\n\n"
        f"REFERENCE VOICE EXEMPLARS:\n{exemplars_str}\n\n"
        f"Analyst suggested contrast frame: {pair_hint}\n"
        "Allowed two-sided pairs ONLY: [\"Headline\",\"Context\"], [\"Today\",\"History\"], [\"Surface\",\"Depth\"], [\"Gain\",\"Cost\"], [\"Promise\",\"Practice\"], [\"Claim\",\"Catch\"], or one-sided [\"Headline\", null], or null.\n\n"
        "Return ONLY valid JSON:\n"
        "{\n"
        '  "headline": "Crisp magazine headline (6-11 words, no clickbait)",\n'
        '  "claim": "1 adjudicated thesis sentence upfront with inline [1], [2] citations (<= 30 words)",\n'
        '  "mechanism": "2-3 fluent plain-English sentences unpacking the causal plumbing (and [CTX] history if relevant) with inline [1], [2] citations",\n'
        '  "contrast_pair": {\n'
        '    "labels": ["Promise", "Practice"],\n'
        '    "left_points": ["1-2 concise concrete points with figures and [1] citations"],\n'
        '    "right_points": ["1-2 concise counter-points/constraints with [2] citations (or [] if labels[1] is null)"],\n'
        '    "open_note": "Empty if two-sided; if labels[1] is null, 1 honest sentence on what counter-evidence is not yet known"\n'
        "  },\n"
        '  "figures": [\n'
        '    {"side": "left", "kind": "trend|bar_compare|range", "title": "Short caption", "unit": "%", "source_idx": 1, "points": [{"label": "2023", "value": 2.6}], "unknown_note": ""}\n'
        "  ],\n"
        '  "tripwire": {\n'
        '    "condition": "1 concrete, falsifiable future data shift or event that would prove `claim` wrong",\n'
        '    "watching": "Specific agency release, dataset, or filing we monitor for it (<= 10 words)"\n'
        "  },\n"
        '  "receipts": [{"idx": 1, "quote": "EXACT word-for-word substring from source [1] (<= 230 chars)"}]\n'
        "}"
    )


def normalize_contrast_pair(raw_pair: dict | None, force_downgrade: bool = False) -> dict | None:
    if not isinstance(raw_pair, dict):
        return None
    labels = raw_pair.get("labels")
    if not isinstance(labels, list) or len(labels) == 0 or not labels[0]:
        return None

    l0 = str(labels[0]).strip().title()
    l1 = str(labels[1]).strip().title() if (len(labels) > 1 and labels[1]) else None

    left_pts = [str(x).strip() for x in (raw_pair.get("left_points") or []) if str(x).strip()][:3]
    right_pts = [str(x).strip() for x in (raw_pair.get("right_points") or []) if str(x).strip()][:3]
    open_note = str(raw_pair.get("open_note") or "").strip()

    if not left_pts:
        return None

    if force_downgrade:
        l1 = None
        right_pts = []
        if not open_note:
            open_note = "Only one side is backed by hard primary evidence so far; we leave the counter-frame open rather than force one."

    if l1 is not None:
        if (l0, l1) not in ALLOWED_TWO_SIDED_PAIRS or not right_pts:
            if l0 not in ALLOWED_SINGLE_LEFT_LABELS:
                l0 = "Headline"
            l1 = None
            right_pts = []
            if not open_note:
                open_note = "Nothing yet sets this in a wider counter-frame; we leave the other side open rather than invent one."
    else:
        if l0 not in ALLOWED_SINGLE_LEFT_LABELS:
            l0 = "Headline"
        right_pts = []
        if not open_note:
            open_note = "Nothing yet sets this in a wider counter-frame; we leave the other side open rather than invent one."

    return {
        "labels": [l0, l1],
        "left_points": left_pts,
        "right_points": right_pts,
        "open_note": open_note if l1 is None else "",
    }


def _normalize_draft_fields(draft: dict, fallback_title: str, force_downgrade_pair: bool = False) -> dict | None:
    claim = str(draft.get("claim") or "").strip()
    mechanism = str(draft.get("mechanism") or "").strip()
    body_md = str(draft.get("body_markdown") or "").strip()

    if claim and mechanism:
        body_md = f"{claim}\n\n{mechanism}"
    elif body_md and not claim:
        paras = [p.strip() for p in body_md.split("\n\n") if p.strip()]
        if len(paras) >= 2:
            claim = paras[0]
            mechanism = "\n\n".join(paras[1:])
        else:
            sents = re.split(r"(?<=[.!?])\s+", body_md, maxsplit=1)
            claim = sents[0].strip()
            mechanism = sents[1].strip() if len(sents) > 1 else ""
    elif claim and not mechanism:
        body_md = claim

    if not body_md or not claim:
        return None

    raw_tw = draft.get("tripwire")
    if isinstance(raw_tw, dict):
        tw_cond = str(raw_tw.get("condition") or draft.get("what_changes_the_story") or "").strip()
        tw_watch = str(raw_tw.get("watching") or "Subsequent primary releases").strip()
    else:
        tw_cond = str(draft.get("what_changes_the_story") or "").strip()
        tw_watch = "Subsequent primary releases"

    norm_pair = normalize_contrast_pair(draft.get("contrast_pair"), force_downgrade=force_downgrade_pair)
    raw_figs = draft.get("figures") if isinstance(draft.get("figures"), list) else []

    return {
        "headline": str(draft.get("headline") or fallback_title).strip(),
        "claim": claim,
        "mechanism": mechanism,
        "body_markdown": body_md,
        "contrast_pair": norm_pair,
        "raw_figures": raw_figs,
        "tripwire": {"condition": tw_cond, "watching": tw_watch},
        "what_changes_the_story": tw_cond,
        "receipts": draft.get("receipts") if isinstance(draft.get("receipts"), list) else [],
    }


def _reconstruct_chunks(src: dict) -> list[DocumentChunk]:
    return [
        DocumentChunk(
            item_id=src["item_id"],
            chunk_index=int(c["chunk_index"]),
            section_kind=str(c["section_kind"]),
            page_start=c.get("page_start"),
            page_end=c.get("page_start"),
            extraction_method=str(c["extraction_method"]),
            text=str(c["text"]),
        )
        for c in (src.get("chunks") or [])
    ]


def _reload_chunks_from_db(conn: sqlite3.Connection, item_id: str) -> list[dict]:
    rows = conn.execute(
        "SELECT chunk_index, section_kind, page_start, extraction_method, text FROM document_chunks WHERE item_id = ? ORDER BY chunk_index ASC",
        (item_id,),
    ).fetchall()
    return [
        {
            "chunk_index": int(r["chunk_index"]),
            "section_kind": str(r["section_kind"]),
            "page_start": r["page_start"],
            "extraction_method": str(r["extraction_method"]),
            "text": str(r["text"]),
        }
        for r in rows
    ]


def _full_haystack_for_source(src: dict) -> str:
    chunk_txt = "\n".join(str(c.get("text") or "") for c in (src.get("chunks") or []))
    return f"{src.get('clean_text', '')}\n{chunk_txt}".strip()


def _snap_quote_word_boundary(quote: str, haystack: str, max_chars: int = 260) -> str:
    """Ensure a verbatim quote never slices mid-word while staying 100% substring-faithful to `haystack`."""
    flat_q = re.sub(r"\s+", " ", (quote or "")).strip()
    if not flat_q:
        return ""
    flat_h = re.sub(r"\s+", " ", (haystack or "")).strip()
    pos = flat_h.lower().find(flat_q.lower())
    if pos >= 0:
        end = pos + len(flat_q)
        if end < len(flat_h) and flat_h[end].isalnum():
            # Try extending to end of sentence or end of current word in haystack
            sent_m = re.search(r"[.!?]", flat_h[end : end + 35])
            if sent_m and (end + sent_m.end() - pos) <= max_chars:
                return flat_h[pos : end + sent_m.end()].strip()
            word_end = end
            while word_end < len(flat_h) and not flat_h[word_end].isspace():
                word_end += 1
            if word_end - pos <= max_chars:
                return flat_h[pos:word_end].strip()
            return flat_q.rsplit(" ", 1)[0].strip() if " " in flat_q else flat_q
        if len(flat_q) <= max_chars:
            return flat_h[pos:end].strip()
    if len(flat_q) <= max_chars:
        return flat_q
    trimmed = flat_q[:max_chars]
    return trimmed.rsplit(" ", 1)[0].strip() if " " in trimmed else trimmed


def _best_fallback_quote(
    haystack: str,
    max_chars: int = 200,
    tier: int = 3,
    *,
    reference_text: str = "",
    preferred_numbers: list[str] | None = None,
) -> str:
    """
    Extract a guaranteed 100% verbatim substring from `haystack` (NEVER appending synthetic `"…"`),
    respecting `<= 15%` proportionality caps for independent writers (`tier in (2, 3)`) AND ranking
    candidate sentences by lexical + numeric alignment with `reference_text` so personal intro chatter
    never becomes a margin quote!
    """
    eff_cap = max_chars
    if tier in (2, 3) and len(haystack) > 400:
        eff_cap = min(max_chars, max(90, int(len(haystack) * 0.15)))

    clean_hay = re.sub(
        r"^\s*arXiv:\d{4}\.\d+(?:v\d+)?\s*(?:Announce Type:\s*[\w\-]+\s*)?(?:Abstract:\s*)?",
        "",
        haystack or "",
        flags=re.I,
    )
    norm_hay = re.sub(r"(?<=[.!?])\s+(?=\d+\.\s+[A-Z])", "\n", clean_hay)
    raw_sents = re.split(r"(?<=[.!?])\s+(?=[A-Z0-9\"“'])|\n+", norm_hay)

    sents: list[str] = []
    for raw_s in raw_sents:
        s_clean = re.sub(r"^\d+\.\s+", "", raw_s.strip())
        s_clean = re.sub(r"^Abstract:\s*", "", s_clean, flags=re.I).strip()
        if (
            35 <= len(s_clean) <= eff_cap
            and len(s_clean.split()) >= 7
            and "\n" not in s_clean
            and not s_clean.isupper()
            and not BOILERPLATE_LINE_PREFIXES.search(s_clean)
            and not AUTHOR_BYLINE_RE.match(s_clean)
            and not PERSONAL_DIARY_NOISE_RE.search(s_clean)
            and normalize_for_grounding(s_clean) in normalize_for_grounding(haystack or "")
        ):
            sents.append(s_clean)

    if sents:
        if not reference_text and not preferred_numbers:
            return sents[0]
        stop = {"that", "this", "with", "from", "have", "been", "were", "their", "they", "will", "would", "could", "into", "over", "more", "than", "also", "when", "what", "where", "which"}
        ref_tokens = {w for w in re.findall(r"[a-z0-9]{4,}", reference_text.lower()) if w not in stop}
        ref_nums = set(re.findall(r"\b\d+(?:\.\d+)?\b", reference_text))
        pref_nums = [n for n in (preferred_numbers or []) if n]

        def _sent_score(idx_and_s: tuple[int, str]) -> float:
            pos_i, cand_s = idx_and_s
            c_tokens = set(re.findall(r"[a-z0-9]{4,}", cand_s.lower()))
            c_nums = set(re.findall(r"\b\d+(?:\.\d+)?\b", cand_s))
            tok_ov = len(ref_tokens & c_tokens) * 2.2
            num_ov = len(ref_nums & c_nums) * 3.5
            fig_bonus = 9.0 if (pref_nums and all(pn in cand_s for pn in pref_nums)) else 0.0
            has_any_num = 0.8 if c_nums else 0.0
            pos_tiebreak = max(0.0, 0.35 - pos_i * 0.01)
            return tok_ov + num_ov + fig_bonus + has_any_num + pos_tiebreak

        best_sent = max(enumerate(sents), key=_sent_score)[1]
        return best_sent

    clean_flat = re.sub(r"\s+", " ", clean_hay).strip()
    if len(clean_flat) <= eff_cap:
        return clean_flat
    trimmed = clean_flat[:eff_cap].rsplit(" ", 1)[0].rstrip(",;:")
    return re.sub(
        r"\s+\b(?:and|or|but|of|to|in|for|with|by|from|as|at|on|the|a|an|that|which|who)\s*$",
        "",
        trimmed,
        flags=re.I,
    ).strip()


def extract_verbatim_primary_excerpt(item: dict, max_chars: int = 440) -> tuple[str, str]:
    raw = strip_leading_editorial_chrome(item.get("clean_text") or "", title=item.get("title", "")).strip()
    raw = re.sub(r"\[(?:ABSTRACT|INTRO|FINDINGS|CONCLUSION|TABLE_MD)\s+p\.\d+\]", "\n\n", raw)
    raw = re.sub(r"(?<=[.!?])\s+(?=\d+\.\s+[A-Z])", "\n\n", raw)

    paras = [re.sub(r"\s+", " ", p).strip() for p in re.split(r"\n\s*\n", raw) if p.strip()]
    if len(paras) <= 1:
        paras = [re.sub(r"\s+", " ", p).strip() for p in re.split(r"\n+", raw) if p.strip()]

    clean_paras: list[str] = []
    for p in paras:
        # Strip leading ceremonial sentences if a speech opens with salutations in the same paragraph
        p_sents = [s.strip() for s in re.split(r"(?<=[.!?])\s+(?=[A-Z0-9\"“'])", p) if s.strip()]
        while p_sents and (BOILERPLATE_LINE_PREFIXES.search(p_sents[0]) or AUTHOR_BYLINE_RE.match(p_sents[0])):
            p_sents.pop(0)
        p_clean = re.sub(r"^\d+\.\s+", "", " ".join(p_sents)).strip()
        if len(p_clean) < 55:
            continue
        if re.search(
            r"(?:NBER WORKING PAPER SERIES|National Bureau of Economic Research|Massachusetts Avenue|"
            r"working papers are circulated for discussion|JEL No\.|ISSN\s+\d|All rights reserved)",
            p_clean,
            re.I,
        ):
            continue
        if BOILERPLATE_LINE_PREFIXES.search(p_clean):
            continue
        clean_paras.append(p_clean)

    chosen = clean_paras[0] if clean_paras else re.sub(r"\s+", " ", raw).strip()
    chosen = re.sub(r"^Abstract[:.\s—–-]+", "", chosen, flags=re.I).strip()

    if len(chosen) > max_chars:
        sents = re.split(r"(?<=[.!?])\s+", chosen)
        acc = ""
        for s in sents:
            cand = f"{acc} {s}".strip() if acc else s
            if len(cand) <= max_chars:
                acc = cand
            else:
                break
        chosen = acc if len(acc) >= 90 else chosen[:max_chars].rsplit(" ", 1)[0]

    ped = str(item.get("pedigree") or "").upper()
    fmt = str(item.get("format_kind") or "").lower()
    title_low = str(item.get("title") or "").lower()
    format_doc_kind = {
        "peer_reviewed_journal": "Peer-reviewed journal",
        "working_paper": "Working paper",
        "preprint": "Preprint (unreviewed)",
        "think_tank_brief": "Think-tank brief",
        "gov_policy_brief": "Government brief",
        "central_bank_research": "Central bank research",
        "empirical_report": "Empirical report",
    }
    if fmt in format_doc_kind:
        kind_lbl = format_doc_kind[fmt]
    elif ped in ("WORKING_PAPER", "ACADEMIC_JOURNAL"):
        kind_lbl = "Abstract"
    elif "speech" in title_low or "remarks" in title_low or "speeches" in str(item.get("source_name", "")).lower():
        kind_lbl = "Speech"
    else:
        kind_lbl = "Primary release"
    return chosen, kind_lbl


def extract_clean_opening_line(clean_text: str, title: str = "", max_chars: int = 275) -> str:
    stripped = strip_leading_editorial_chrome(clean_text or "", title=title)
    norm_title = normalize_for_grounding(title)
    blocks = [re.sub(r"\s+", " ", b).strip() for b in re.split(r"\n\s*\n+", stripped) if b.strip()]

    candidate_blocks: list[str] = []
    for b in blocks:
        if BOILERPLATE_LINE_PREFIXES.search(b) or AUTHOR_BYLINE_RE.match(b):
            continue
        if norm_title and normalize_for_grounding(b) == norm_title:
            continue
        if len(b) < 42 or len(b.split()) < 7:
            continue
        if b.startswith(("(", "[", "http://", "https://")):
            continue
        candidate_blocks.append(b)
        if len(candidate_blocks) >= 3:
            break

    source_para = candidate_blocks[0] if candidate_blocks else re.sub(r"\s+", " ", stripped or clean_text or "").strip()
    sents = [s.strip() for s in re.split(r"(?<=[.!?])\s+(?=[A-Z0-9\"“‘'])", source_para) if s.strip()]
    if not sents:
        return source_para[:max_chars].rsplit(" ", 1)[0] if len(source_para) > max_chars else source_para

    opening = sents[0]
    if len(opening) < 115 and len(sents) > 1 and len(f"{opening} {sents[1]}") <= max_chars:
        opening = f"{opening} {sents[1]}"
    if len(opening) > max_chars:
        opening = opening[:max_chars].rsplit(" ", 1)[0]
    return opening.strip()


def compose_sounding(
    conn: sqlite3.Connection,
    config: FathomConfig,
    router: NIMRouter,
    packet: dict,
    thread_match: dict | None = None,
) -> dict | None:
    orig_sources = packet.get("sources") or []
    if not orig_sources:
        return None

    for s in orig_sources:
        if s.get("access_state") == AccessState.OPEN_FULL_PDF.value and s.get("item_id"):
            added_vlm = upgrade_item_pdf_tables_vlm(conn, str(s["item_id"]), config, router)
            if added_vlm > 0:
                s["chunks"] = _reload_chunks_from_db(conn, str(s["item_id"]))

    raw_envelopes = "\n".join(
        format_source_with_provenance(int(s["idx"]), s, _reconstruct_chunks(s)) for s in orig_sources
    )

    keep_indices = [int(s["idx"]) for s in orig_sources]
    core_tension = packet.get("anchor_title", "")
    concepts_to_unpack: list[str] = []
    suggested_pair: list | None = None
    modalities_by_orig_idx: dict[int, str] = {}

    if len(orig_sources) > 1:
        try:
            ana_raw, _ = router.chat_role(
                "extractor",
                [
                    {"role": "system", "content": ANALYST_SYSTEM},
                    {"role": "user", "content": raw_envelopes},
                ],
                temperature=0.1,
                max_tokens=1600,
                json_mode=True,
            )
            ana = parse_json_object(ana_raw) or {}
            raw_mods = ana.get("modalities") if isinstance(ana.get("modalities"), dict) else {}
            quarantined: set[int] = set()
            for k_str, mod_val in raw_mods.items():
                try:
                    k_int = int(k_str)
                except ValueError:
                    continue
                m_up = str(mod_val or "").upper()
                modalities_by_orig_idx[k_int] = m_up
                if "SPECULATIVE" in m_up or "RUMOR" in m_up or "FICTION" in m_up:
                    quarantined.add(k_int)

            has_keep_list = isinstance(ana.get("keep_indices"), list)
            cand_keep = [int(i) for i in (ana.get("keep_indices") or []) if isinstance(i, int)]
            valid_idx = {int(s["idx"]) for s in orig_sources} - quarantined
            filtered_keep = [i for i in cand_keep if i in valid_idx]
            if filtered_keep:
                subset = [s for s in orig_sources if int(s["idx"]) in filtered_keep]
                if not validate_packet_eligibility(subset)[0]:
                    # Never resurrect incoherent sources when the coherent subset cannot stand alone!
                    return None
                keep_indices = filtered_keep
            elif has_keep_list:
                # Analyst deliberately rejected the incoherent mashup (`keep_indices: []`) or kept only quarantined items
                return None
            elif quarantined:
                surviving = [i for i in keep_indices if i not in quarantined]
                subset = [s for s in orig_sources if int(s["idx"]) in surviving]
                if not surviving or not validate_packet_eligibility(subset)[0]:
                    return None
                keep_indices = surviving

            core_tension = str(ana.get("core_tension") or core_tension)
            concepts_to_unpack = [str(c) for c in (ana.get("concepts_to_unpack") or [])[:2] if str(c).strip()]
            if isinstance(ana.get("contrast_pair_labels"), list):
                suggested_pair = ana["contrast_pair_labels"][:2]
        except Exception:
            pass

    kept_sources = []
    for new_idx, s in enumerate([s for s in orig_sources if int(s["idx"]) in keep_indices], 1):
        s_copy = dict(s)
        orig_i = int(s["idx"])
        s_copy["idx"] = new_idx
        s_copy["epistemic_modality"] = modalities_by_orig_idx.get(
            orig_i,
            "PRIMARY_EMPIRICAL" if int(s.get("tier", 3)) == 1 else "ANALYST_SYNTHESIS",
        )
        kept_sources.append(s_copy)

    if not validate_packet_eligibility(kept_sources)[0]:
        return None
    if (
        packet.get("kind") == "multi_source"
        and len(kept_sources) == 1
        and kept_sources[0].get("access_state") != AccessState.OPEN_FULL_PDF.value
    ):
        return None

    origin_notes: list[OriginContextNote] = []
    if concepts_to_unpack:
        origin_notes = pull_verified_origin_context(concepts_to_unpack, core_tension, router=router)

    lit_trail: list[dict] = []
    for s in kept_sources:
        if s.get("doi") or s.get("pedigree") in ("WORKING_PAPER", "ACADEMIC_JOURNAL"):
            lit_trail = enrich_literature_trail(conn, doi=s.get("doi", ""), title=s.get("title", ""))
            if lit_trail:
                break

    kept_envelopes = "\n".join(
        format_source_with_provenance(int(s["idx"]), s, _reconstruct_chunks(s)) for s in kept_sources
    )
    ctx_block = ""
    if origin_notes:
        ctx_lines = [
            f"- {n.canonical_title} ({n.source_url}"
            + (f"; primary text: {n.primary_doc_url}" if n.primary_doc_url else "")
            + f"): {n.extract}"
            for n in origin_notes
        ]
        ctx_block = "\n\nVERIFIED ORIGIN CONTEXT `[CTX]`:\n" + "\n".join(ctx_lines)

    thread_block = ""
    if thread_match and thread_match.get("story_so_far"):
        thread_block = (
            f"\n\nRUNNING THREAD MEMORY ({thread_match['question']}):\n"
            f"Story so far: {thread_match['story_so_far']}"
        )

    writer_sys = _build_writer_system(config, has_ctx=bool(origin_notes), suggested_pair=suggested_pair)
    writer_user = f"ANALYST BRIEF: {core_tension}\n\nSOURCES:\n{kept_envelopes}{ctx_block}{thread_block}"

    draft_raw, writer_spec = router.chat_role(
        "lead_writer",
        [
            {"role": "system", "content": writer_sys},
            {"role": "user", "content": writer_user},
        ],
        temperature=0.28,
        max_tokens=4096,
        json_mode=True,
    )
    raw_draft_obj = parse_json_object(draft_raw) or {}
    norm_draft = _normalize_draft_fields(raw_draft_obj, packet.get("anchor_title", ""))
    if not norm_draft:
        return None

    full_haystacks = {int(s["idx"]): _full_haystack_for_source(s) for s in kept_sources}

    def _run_epistemic_audit(nd: dict):
        pair_obj = nd.get("contrast_pair") or {}
        bullets = [b.rstrip(".") + "." for b in (pair_obj.get("left_points") or []) + (pair_obj.get("right_points") or []) if b]
        prose_txt = " ".join([nd["claim"], nd["mechanism"], *bullets]).strip()
        aux_txt = f"{nd['headline']} {nd['tripwire']['condition']} {pair_obj.get('open_note', '')}"
        return audit_draft_epistemics(
            prose_txt,
            nd["receipts"],
            kept_sources,
            source_full_texts=full_haystacks,
            auxiliary_cited_text=aux_txt,
        )

    ep_report = _run_epistemic_audit(norm_draft)

    def _join_quotes_by_idx(receipts_list: list[dict]) -> dict[int, str]:
        grouped: dict[int, list[str]] = {}
        for r in receipts_list or []:
            if isinstance(r, dict) and str(r.get("idx", "")).isdigit() and r.get("quote"):
                grouped.setdefault(int(r["idx"]), []).append(str(r["quote"]))
        return {k: " ".join(v) for k, v in grouped.items()}

    def _sanitize_draft_for_critic(raw_obj: dict, ep_rep) -> dict:
        """Strip unverified figures before Critic review so honest figure pruning never stalls READY."""
        cleaned = dict(raw_obj)
        raw_figs = cleaned.get("figures")
        if isinstance(raw_figs, list) and raw_figs:
            v_quotes = _join_quotes_by_idx(ep_rep.repaired_receipts)
            for s in kept_sources:
                si = int(s["idx"])
                if si not in v_quotes and full_haystacks.get(si):
                    fb = _best_fallback_quote(
                        full_haystacks[si],
                        max_chars=150 if s.get("has_paywall") else 220,
                        tier=int(s.get("tier", 3)),
                    )
                    if fb:
                        v_quotes[si] = fb
            s_by_i = {int(s["idx"]): s for s in kept_sources}
            kept_figs = [
                f
                for f in raw_figs
                if isinstance(f, dict)
                and verify_and_render_figure(f, v_quotes, s_by_i, full_texts_by_idx=full_haystacks) is not None
            ]
            cleaned["figures"] = kept_figs
        return cleaned

    critic_draft_obj = _sanitize_draft_for_critic(raw_draft_obj, ep_report)
    pass1_verified_figs = list(critic_draft_obj.get("figures") or [])
    norm_draft["raw_figures"] = pass1_verified_figs
    critic_user = (
        f"SOURCES:\n{kept_envelopes}{ctx_block}\n\n"
        f"DRAFT JSON:\n{json.dumps(critic_draft_obj, indent=2)}"
    )
    critic_raw, critic_spec = router.chat_role(
        "cross_family_critic",
        [
            {"role": "system", "content": CRITIC_SYSTEM},
            {"role": "user", "content": critic_user},
        ],
        temperature=0.1,
        max_tokens=2048,
        json_mode=True,
        exclude_family=writer_spec.family,
    )
    critic = parse_json_object(critic_raw) or {"verdict": "PASS", "pair_forced": False, "surgical_fix": ""}
    revised = False

    if critic.get("pair_forced"):
        norm_draft["contrast_pair"] = normalize_contrast_pair(norm_draft.get("contrast_pair"), force_downgrade=True)

    for _pass in range(3):
        # Let deterministic `_best_fallback_quote` repair quote-length / formatting slips cleanly
        # instead of firing an extra 550B rewrite pass purely for `unverified_quote`.
        hard_viol = [
            v
            for v in ep_report.violations
            if "abstract_overreach" in v or "dangling_citation" in v
        ]
        if critic.get("verdict") != "REVISE" and not hard_viol:
            break
        fix_instructions = " ".join(p for p in [critic.get("surgical_fix", ""), "; ".join(hard_viol)] if p)
        if not fix_instructions:
            break
        figs_disputed = any(
            kw in fix_instructions.lower()
            for kw in ("figure", "bar_compare", "chart", "plot", "graph", "svg", "visual", "bars")
        )
        fig_instruction = (
            "\n- Remove any invalid or disputed `figures` entries (`\"figures\": []`)."
            if figs_disputed
            else "\n- Preserve any verified `figures` entries unless correcting a number inside them."
        )
        polish_user = (
            f"{writer_user}\n\nPREVIOUS DRAFT:\n{json.dumps(critic_draft_obj, indent=2)}\n\n"
            f"PRECISION FIXES REQUIRED (apply EVERY point faithfully):\n{fix_instructions}{fig_instruction}\n\n"
            "Return corrected complete JSON."
        )
        pol_raw, pol_spec = router.chat_role(
            "lead_writer",
            [
                {"role": "system", "content": writer_sys},
                {"role": "user", "content": polish_user},
            ],
            temperature=0.15,
            max_tokens=4096,
            json_mode=True,
        )
        pol_obj = parse_json_object(pol_raw)
        pol_norm = _normalize_draft_fields(
            pol_obj or {},
            packet.get("anchor_title", ""),
            force_downgrade_pair=bool(critic.get("pair_forced")),
        )
        if not pol_norm:
            break
        writer_spec = pol_spec  # Track actual writer family in case of failover!
        raw_draft_obj = pol_obj or raw_draft_obj
        if (
            not figs_disputed
            and pass1_verified_figs
            and not (isinstance(raw_draft_obj.get("figures"), list) and raw_draft_obj.get("figures"))
        ):
            raw_draft_obj["figures"] = pass1_verified_figs
            pol_norm["raw_figures"] = pass1_verified_figs
        norm_draft = pol_norm
        revised = True
        ep_report = _run_epistemic_audit(norm_draft)
        critic_draft_obj = _sanitize_draft_for_critic(raw_draft_obj, ep_report)
        norm_draft["raw_figures"] = critic_draft_obj.get("figures") if isinstance(critic_draft_obj.get("figures"), list) else []
        critic_raw2, critic_spec = router.chat_role(
            "cross_family_critic",
            [
                {"role": "system", "content": CRITIC_SYSTEM},
                {"role": "user", "content": f"SOURCES:\n{kept_envelopes}{ctx_block}\n\nREVISED DRAFT:\n{json.dumps(critic_draft_obj, indent=2)}"},
            ],
            temperature=0.1,
            max_tokens=2048,
            json_mode=True,
            exclude_family=writer_spec.family,
        )
        critic = parse_json_object(critic_raw2) or critic
        if critic.get("pair_forced"):
            norm_draft["contrast_pair"] = normalize_contrast_pair(norm_draft.get("contrast_pair"), force_downgrade=True)

    if critic.get("verdict") == "REJECT":
        return None

    def _remap_citations_in_str(txt: str, idx_map: dict[int, int]) -> str:
        def _repl(m: re.Match) -> str:
            mapped: list[int] = []
            for part in m.group(1).split(","):
                part = part.strip()
                if part.isdigit() and int(part) in idx_map:
                    ni = idx_map[int(part)]
                    if ni not in mapped:
                        mapped.append(ni)
            return f"[{', '.join(str(x) for x in mapped)}]" if mapped else ""

        return re.sub(r"\s*\[(\d+(?:\s*,\s*\d+)*)\]", lambda m: (" " + _repl(m)) if _repl(m) else "", txt or "").strip()

    # Enforce Citation Utilization: prune uncited straggler sources and reject fake multi-source wrappers
    pair_curr = norm_draft.get("contrast_pair") or {}
    cited_prose = " ".join(
        [
            norm_draft["claim"],
            norm_draft["mechanism"],
            *(pair_curr.get("left_points") or []),
            *(pair_curr.get("right_points") or []),
        ]
    )
    valid_source_ids = {int(s["idx"]) for s in kept_sources}
    cited_indices = {i for i in extract_citation_indices(cited_prose) if i in valid_source_ids}
    if len(kept_sources) > 1:
        cited_subset = [s for s in kept_sources if int(s["idx"]) in cited_indices]
        if not validate_packet_eligibility(cited_subset)[0]:
            return None
        if (
            packet.get("kind") == "multi_source"
            and len(cited_subset) == 1
            and cited_subset[0].get("access_state") != AccessState.OPEN_FULL_PDF.value
        ):
            return None
        if len(cited_subset) < len(kept_sources):
            idx_map = {int(s["idx"]): new_i for new_i, s in enumerate(cited_subset, 1)}
            norm_draft["headline"] = _remap_citations_in_str(norm_draft["headline"], idx_map)
            norm_draft["claim"] = _remap_citations_in_str(norm_draft["claim"], idx_map)
            norm_draft["mechanism"] = _remap_citations_in_str(norm_draft["mechanism"], idx_map)
            norm_draft["body_markdown"] = (
                f"{norm_draft['claim']}\n\n{norm_draft['mechanism']}".strip()
                if norm_draft["mechanism"]
                else norm_draft["claim"]
            )
            norm_draft["tripwire"]["condition"] = _remap_citations_in_str(norm_draft["tripwire"]["condition"], idx_map)
            norm_draft["what_changes_the_story"] = norm_draft["tripwire"]["condition"]
            if isinstance(norm_draft.get("contrast_pair"), dict):
                cp = norm_draft["contrast_pair"]
                cp["left_points"] = [_remap_citations_in_str(x, idx_map) for x in (cp.get("left_points") or [])]
                cp["right_points"] = [_remap_citations_in_str(x, idx_map) for x in (cp.get("right_points") or [])]
                cp["open_note"] = _remap_citations_in_str(cp.get("open_note", ""), idx_map)
            remapped_receipts = []
            for r in norm_draft["receipts"]:
                if isinstance(r, dict) and str(r.get("idx", "")).isdigit() and int(r["idx"]) in idx_map:
                    rc = dict(r)
                    rc["idx"] = idx_map[int(r["idx"])]
                    remapped_receipts.append(rc)
            norm_draft["receipts"] = remapped_receipts
            remapped_figs = []
            for f in norm_draft["raw_figures"]:
                if isinstance(f, dict) and str(f.get("source_idx", "")).isdigit() and int(f["source_idx"]) in idx_map:
                    fc = dict(f)
                    fc["source_idx"] = idx_map[int(f["source_idx"])]
                    remapped_figs.append(fc)
            norm_draft["raw_figures"] = remapped_figs
            reindexed_sources = []
            for s in cited_subset:
                sc = dict(s)
                sc["idx"] = idx_map[int(s["idx"])]
                reindexed_sources.append(sc)
            kept_sources = reindexed_sources
            full_haystacks = {int(s["idx"]): _full_haystack_for_source(s) for s in kept_sources}
            ep_report = _run_epistemic_audit(norm_draft)

    ref_context = f"{norm_draft['headline']} {norm_draft['claim']} {norm_draft['mechanism']}"
    fig_nums_by_src: dict[int, list[str]] = {}
    for f_spec in norm_draft["raw_figures"][:3]:
        if isinstance(f_spec, dict) and str(f_spec.get("source_idx", "")).isdigit():
            f_idx = int(f_spec["source_idx"])
            nums: list[str] = []
            for pt in (f_spec.get("points") or [])[:5]:
                if isinstance(pt, dict) and pt.get("value") is not None:
                    nums.append(str(pt["value"]).rstrip("0").rstrip(".") if "." in str(pt["value"]) else str(pt["value"]))
            if nums:
                fig_nums_by_src.setdefault(f_idx, []).extend(nums)

    verified_by_idx = {r["idx"]: r for r in ep_report.repaired_receipts}
    final_receipts = []
    for s in kept_sources:
        idx = int(s["idx"])
        existing_r = verified_by_idx.get(idx)
        if existing_r and not PERSONAL_DIARY_NOISE_RE.search(str(existing_r.get("quote") or "")):
            final_receipts.append(existing_r)
        else:
            cap = 150 if s.get("has_paywall") else 220
            fb_q = _best_fallback_quote(
                full_haystacks[idx],
                max_chars=cap,
                tier=int(s.get("tier", 3)),
                reference_text=ref_context,
                preferred_numbers=fig_nums_by_src.get(idx),
            )
            is_ver = bool(
                fb_q
                and len(normalize_for_grounding(fb_q)) >= 12
                and normalize_for_grounding(fb_q) in normalize_for_grounding(full_haystacks[idx])
            )
            final_receipts.append(
                {
                    "idx": idx,
                    "quote": fb_q,
                    "source_name": s["source_name"],
                    "pedigree": s.get("pedigree", ""),
                    "url": s.get("url", ""),
                    "access_state": s["access_state"],
                    "ui_icon": s["ui_icon"],
                    "has_paywall": s["has_paywall"],
                    "verified": is_ver,
                }
            )
            if is_ver:
                verified_by_idx[idx] = final_receipts[-1]

    sources_by_idx = {int(s["idx"]): s for s in kept_sources}
    for r in final_receipts:
        so = sources_by_idx.get(int(r["idx"]), {})
        r.setdefault("url", so.get("url", ""))
        r.setdefault("pedigree", so.get("pedigree", ""))

    verified_quote_strings = _join_quotes_by_idx([r for r in final_receipts if r.get("verified")])
    verified_figures: dict[str, dict | None] = {"left": None, "right": None}
    for f_spec in norm_draft["raw_figures"][:3]:
        rendered = verify_and_render_figure(
            f_spec,
            verified_quote_strings,
            sources_by_idx,
            full_texts_by_idx=full_haystacks,
        )
        if rendered is None and isinstance(f_spec, dict) and str(f_spec.get("source_idx", "")).isdigit():
            f_idx = int(f_spec["source_idx"])
            s_obj = sources_by_idx.get(f_idx)
            if s_obj and f_idx in fig_nums_by_src:
                cap = 150 if s_obj.get("has_paywall") else 230
                cand_q = _best_fallback_quote(
                    full_haystacks[f_idx],
                    max_chars=cap,
                    tier=int(s_obj.get("tier", 3)),
                    reference_text=ref_context,
                    preferred_numbers=fig_nums_by_src[f_idx],
                )
                if cand_q and normalize_for_grounding(cand_q) in normalize_for_grounding(full_haystacks[f_idx]):
                    trial_quotes = {**verified_quote_strings, f_idx: cand_q}
                    trial_fig = verify_and_render_figure(
                        f_spec,
                        trial_quotes,
                        sources_by_idx,
                        full_texts_by_idx=full_haystacks,
                    )
                    if trial_fig is not None:
                        for r_obj in final_receipts:
                            if int(r_obj["idx"]) == f_idx:
                                r_obj["quote"] = cand_q
                                r_obj["verified"] = True
                        verified_quote_strings[f_idx] = cand_q
                        rendered = trial_fig
        if rendered and verified_figures.get(rendered["side"]) is None:
            verified_figures[rendered["side"]] = rendered

    hard_epistemic_errors = [
        v for v in ep_report.violations if "abstract_overreach" in v or "dangling_citation" in v
    ] + [f"unverified_fallback_on_[{r['idx']}]" for r in final_receipts if not r.get("verified")]

    editorial_status = (
        "READY"
        if (critic.get("verdict") == "PASS" and not hard_epistemic_errors)
        else "NEEDS_EYE"
    )

    return {
        "packet_id": packet["packet_id"],
        "editorial_status": editorial_status,
        "headline": norm_draft["headline"],
        "claim": norm_draft["claim"],
        "mechanism": norm_draft["mechanism"],
        "body_markdown": norm_draft["body_markdown"],
        "contrast_pair": norm_draft["contrast_pair"],
        "figures": verified_figures,
        "tripwire": {
            "condition": norm_draft["tripwire"]["condition"],
            "watching": norm_draft["tripwire"]["watching"],
            "status": "HOLDING",
        },
        "what_changes_the_story": norm_draft["what_changes_the_story"],
        "beat": kept_sources[0].get("beat") or packet.get("beat", "Global"),
        "india_linked": any(s.get("region") == "india" for s in kept_sources),
        "receipts": final_receipts,
        "origin_context": [
            {
                "title": n.canonical_title,
                "extract": n.extract,
                "url": n.source_url,
                "primary_doc_url": n.primary_doc_url,
                "primary_doc_title": n.primary_doc_title,
            }
            for n in origin_notes
        ],
        "literature_trail": lit_trail,
        "sources": kept_sources,
        "audit": {
            "writer_model": writer_spec.model_id,
            "critic_model": critic_spec.model_id,
            "critic_verdict": critic.get("verdict", "PASS"),
            "critic_note": critic.get("surgical_fix", ""),
            "pair_forced_downgraded": bool(critic.get("pair_forced")),
            "revised": revised,
            "coherence_kept_count": len(kept_sources),
            "coherence_dropped_count": len(orig_sources) - len(kept_sources),
            "epistemic_violations": hard_epistemic_errors,
        },
    }


def compose_unheard(conn: sqlite3.Connection, config: FathomConfig, router: NIMRouter, item: dict) -> dict:
    if item.get("access_state") == AccessState.OPEN_FULL_PDF.value and item.get("item_id"):
        if upgrade_item_pdf_tables_vlm(conn, str(item["item_id"]), config, router) > 0:
            item["chunks"] = _reload_chunks_from_db(conn, str(item["item_id"]))

    verbatim_excerpt, doc_kind = extract_verbatim_primary_excerpt(item, max_chars=440)
    haystack = _full_haystack_for_source(item)

    obj: dict = {}
    if router.config.nvidia_api_key:
        env = format_source_with_provenance(1, item, _reconstruct_chunks(item))
        try:
            raw, _ = router.chat_role(
                "extractor",
                [{"role": "system", "content": UNHEARD_GLOSS_SYSTEM}, {"role": "user", "content": env}],
                temperature=0.15,
                max_tokens=1600,
                json_mode=True,
            )
            obj = parse_json_object(raw) or {}
        except Exception:
            obj = {}

    def _clean_unheard_field(val: str, max_len: int = 240) -> str:
        # Strip any accidental multi-key prompt bleed (`\n\nfinding: ...`)
        cleaned = re.split(
            r"\n+\s*(?:question|finding|why_it_matters|verbatim_quote)\s*:",
            str(val or "").strip(),
            maxsplit=1,
            flags=re.I,
        )[0].strip()
        return re.sub(r"\s+", " ", cleaned)[:max_len].strip()

    question = _clean_unheard_field(str(obj.get("question") or ""), max_len=160) or str(item["title"])
    finding = _clean_unheard_field(str(obj.get("finding") or ""), max_len=260)
    why_matters = _clean_unheard_field(str(obj.get("why_it_matters") or ""), max_len=200)

    if not finding or UNHEARD_REFUSAL_RE.search(finding):
        finding = _best_fallback_quote(haystack, 180, tier=1, reference_text=str(item.get("title") or ""))
    if UNHEARD_REFUSAL_RE.search(why_matters):
        why_matters = ""

    # Guard `ABSTRACT_ONLY` Unheard items against table/appendix hallucinations too
    ep = audit_draft_epistemics(
        f"{finding} [1]. {why_matters} [1].",
        [],
        [{**item, "idx": 1}],
        source_full_texts={1: haystack},
    )
    if any("abstract_overreach" in v for v in ep.violations):
        finding = _best_fallback_quote(haystack, 180, tier=1, reference_text=str(item.get("title") or ""))
        why_matters = ""

    raw_vq = _clean_unheard_field(str(obj.get("verbatim_quote") or ""), max_len=280)
    quote = _snap_quote_word_boundary(raw_vq, haystack, max_chars=260)
    if not (len(quote) >= 20 and normalize_for_grounding(quote) in normalize_for_grounding(haystack)):
        quote = _best_fallback_quote(haystack, max_chars=220, tier=1, reference_text=finding)
    lit = enrich_literature_trail(conn, doi=item.get("doi", ""), title=item.get("title", ""))

    return {
        "item_id": item["item_id"],
        "source_name": item["source_name"],
        "pedigree": item["pedigree"],
        "doc_kind": doc_kind,
        "title": item["title"],
        "url": item["url"],
        "pdf_url": item.get("pdf_url", ""),
        "pdf_page_count": item.get("pdf_page_count", 0),
        "published_at": item.get("published_at", ""),
        "access_state": item["access_state"],
        "ui_icon": item["ui_icon"],
        "has_paywall": bool(item.get("has_paywall")),
        "silence_score": item.get("silence_score", 0.0),
        "max_blog_overlap": item.get("max_blog_overlap", 0.0),
        "verbatim_excerpt": verbatim_excerpt,
        "question": question,
        "finding": finding,
        "why_it_matters": why_matters,
        "verbatim_quote": quote,
        "literature_trail": lit,
    }


def compose_paper_brief(conn: sqlite3.Connection, router: NIMRouter, item: dict, config: FathomConfig | None = None) -> dict:
    cfg = config or router.config
    return compose_unheard(conn, cfg, router, item)


def compose_opening_line(_router: NIMRouter | None, item: dict) -> dict:
    haystack = item.get("clean_text") or ""
    opening = extract_clean_opening_line(haystack, title=item.get("title", ""), max_chars=275)
    if not (len(opening) >= 20 and normalize_for_grounding(opening) in normalize_for_grounding(haystack)):
        opening = _best_fallback_quote(haystack, max_chars=240, tier=int(item.get("tier", 3)))
    word_cnt = int(item.get("word_count") or 0)
    full_chars = int(item.get("full_char_len") or item.get("char_len") or len(haystack))
    if word_cnt > 0:
        read_mins = max(3, round(word_cnt / 230))
    else:
        read_mins = max(3, round(full_chars / 1200))
    return {
        "item_id": item["item_id"],
        "source_name": item["source_name"],
        "pedigree": item.get("pedigree", "INDIE_ESSAY"),
        "beat": item["beat"],
        "title": item["title"],
        "url": item["url"],
        "published_at": item.get("published_at", ""),
        "read_minutes": read_mins,
        "access_state": item["access_state"],
        "ui_icon": item["ui_icon"],
        "has_paywall": bool(item.get("has_paywall")),
        "opening_line": opening[:280],
        "verbatim_quote": opening[:280],
        "hook": opening[:280],
    }


compose_indie_teaser = compose_opening_line
