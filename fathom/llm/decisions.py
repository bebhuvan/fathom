"""
Provider-Agnostic System-1 Calibrated Decision Judge (`fathom/llm/decisions.py`).

Primary Engine:
  - Google AI Studio Decisions API (`gemini-decision-1` over `POST /v1beta/decisions`)
    evaluating `noul` (yes/no), `choice` (closed-set 8 governed domains + `Varia` valve),
    and `score` (0..3 rubric) in a single prefill pass with `0` output tokens.
  - Anti-Shoehorn Rule: If `gemini-decision-1` top domain probability `< 0.45`, the item is
    assigned to `VA` (`Varia`) rather than forced into an ill-fitting box!
  - Geography (`has_india_transmission` / `region_lens`) is evaluated orthogonally to subject domain.
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
import json
import re
import sqlite3
import time

from fathom.catalogue import (
    CATALOGUE_CLASSES,
    VARIA_CONFIDENCE_FLOOR,
    classify_domain_and_lenses,
)
from fathom.desk.editor_persona import build_batch_judge_system_prompt
from fathom.desk.text_hygiene import clean_snippet_for_llm, is_non_english_text
from fathom.llm.router import NIMRouter, parse_json_object
from fathom.models import AccessState

PROMO_OR_ROUNDUP_RE = re.compile(
    r"(?:\[ainews\]|\b(?:open\s+thread|links\s+for\s+(?:today|the\s+week|\w+day)|weekly\s+roundup|daily\s+digest|"
    r"friday\s+links|assorted\s+links|reading\s+list|(?:partial[- )]+)?crosspost|year\s+in\s+illustration|"
    r"podcast\s+episode|episode\s+transcript|listen\s+and\s+watch\s+now|watch\s+on\s+youtube|"
    r"arrives\s+to\s+subscribers|gift\s+subscriptions?|gift-wrapped|"
    r"housekeeping|subscriber\s+chat|book\s+review\s+contest|mailbag|\bpharmalittle\b|we['’]re\s+reading\s+about|"
    r"classifieds|sponsored\s+by|join\s+our\s+webinar|register\s+now|office\s+hours)\b)",
    re.I,
)
MECHANISM_SIGNALS_RE = re.compile(
    r"\b(?:because|therefore|mechanism|bottleneck|elasticity|margin|constraint|incentive|"
    r"counterfactual|evidence\s+from|quasi-experimental|regression|percentage\s+points|"
    r"basis\s+points|balance\s+sheet|supply\s+chain|rules\s+of\s+origin|protocol|throughput)\b",
    re.I,
)

ITEM_CURATION_QUESTIONS: dict = {
    "is_primary_or_original": {
        "type": "noul",
        "instructions": "Does this item present primary empirical data, original research, an official policy filing, or a non-obvious analytical mechanism?",
        "criteria": {
            "true_description": "Working paper, central bank speech/bulletin, primary technical/empirical data, or original causal mechanism.",
            "false_description": "PR announcement, link roundup, superficial news recap, or unsupported commentary.",
        },
    },
    "is_promo_or_roundup": {
        "type": "noul",
        "instructions": "Is this post primarily a link roundup, open thread, podcast/event promo, or newsletter housekeeping notice?",
        "criteria": {
            "true_description": "Link dump, assorted links roundup, event registration, or housekeeping.",
            "false_description": "Focused substantive report, paper, speech, or analytical essay on a specific topic.",
        },
    },
    "has_india_transmission": {
        "type": "noul",
        "instructions": "Does this piece directly cover India or trace concrete economic, policy, technological, or supply-chain transmission into India?",
        "criteria": {
            "true_description": "Directly covers Indian data/policy or traces concrete spillover to India.",
            "false_description": "No concrete empirical or policy link to India.",
        },
    },
    "half_life": {
        "type": "choice",
        "instructions": "What is the expected useful analytical shelf-life of this piece?",
        "criteria": {
            "pulse": "Breaking or short-horizon update relevant mainly for 48-72 hours.",
            "arc": "Part of an unfolding multi-week or multi-month policy, market, or technology trajectory.",
            "lindy": "Durable structural mechanism, historical lesson, or primary empirical research valid for 1+ years.",
        },
    },
    "subject_domain": {
        "type": "choice",
        "instructions": "Which canonical intellectual domain best fits the subject matter of this piece? Choose VA if none fit cleanly.",
        "criteria": {
            "EC": "Macro & Markets: central banks, inflation, debt, labor, trade balances, and financial markets.",
            "GP": "Geopolitics & Statecraft: conflict, sanctions, export controls, maritime chokepoints, and military strategy.",
            "AI": "AI & Computing: frontier AI models, semiconductors, cybersecurity, software systems, and formal math proofs.",
            "EN": "Energy, Grid & Minerals: power grids, critical minerals, solar/nuclear hardware, and decarbonization.",
            "SC": "Science & Biology: life sciences, neuroscience, medicine, physics, and chemistry.",
            "HI": "History, Law & Institutions: economic/military history, legal regimes, bureaucracy, and state capacity.",
            "SO": "Society & Demography: household surveys, longevity/retirement, fertility, migration, education, and cities.",
            "VA": "Varia: cross-disciplinary essays, philosophy, culture, or topics outside the seven domains above.",
        },
    },
    "information_gain": {
        "type": "score",
        "instructions": "Rate the empirical information density and analytical novelty of this piece for Slow/Deep sections.",
        "criteria": [
            "Pure PR, housekeeping, fluff, or stale rehash",
            "Competent summary or commentary with minor new framing",
            "Strong empirical numbers, primary policy signal, or sharp non-obvious causal mechanism",
            "Landmark primary dataset, formal proof, or paradigm-challenging empirical finding",
        ],
    },
    "wire_significance": {
        "type": "score",
        "instructions": "Rate the fast-stream event significance of this piece for What's New (AI releases/evals/chips, markets/M&A/macro, geopolitics/policy/courts, science/history/philosophy).",
        "criteria": [
            "Trivial PR, link dump, routine auction notice, or filler",
            "Minor beat update or narrow commentary of limited broader consequence",
            "Consequential event, policy shift, market/deal move, primary release, or strong regional/specialist scoop",
            "Major inflection point, landmark institutional report, systemic market/policy shock, or frontier release",
        ],
    },
}


@dataclass(frozen=True)
class ItemDecisionScore:
    item_id: str
    judge_backend: str
    is_primary_prob: float
    is_promo_or_roundup_prob: float
    india_transmission_prob: float
    half_life: str
    information_gain: float  # 0.0 .. 3.0
    primary_class: str       # 'EC' | 'GP' | 'AI' | 'EN' | 'SC' | 'HI' | 'SO' | 'VA'
    domain_confidence: float
    region_lens: str         # 'india' | 'china-asia' | 'us-eu' | 'global'
    secondary_classes: list[str]
    themes: list[str]
    is_english: bool = True
    wire_significance: float = 0.0


WIRE_EVENT_SIGNALS_RE = re.compile(
    r"\b(?:announces?|launches?|unveils?|releases?|acquires?|acquisition|merger|raises?|valuation|"
    r"indicts?|charges?|sanctions?|tariffs?|export\s+controls?|approves?|passes?|enacts?|strikes?\s+down|"
    r"rules?\s+that|supreme\s+court|icj|antitrust|gatekeepers?|cuts?\s+rates?|hikes?\s+rates?|fomc|rbi|"
    r"central\s+bank|treasury|gdp|inflation|ipo|earnings|billion|million|gpt|claude|gemini|openai|"
    r"anthropic|deepmind|nvidia|tsmc|oecd|bis|imf|iea|report\s+finds|first\s+images)\b",
    re.I,
)


def _heuristic_wire_significance(item: dict, base_info_gain: float, promo_prob: float) -> float:
    """Compute fast-stream consequence score without penalizing wire/market items for shorter length or paywalls."""
    if promo_prob >= 0.50:
        return round(max(0.10, base_info_gain - 0.15), 3)
    title = str(item.get("title") or "")
    text = str(item.get("clean_text") or "")
    ped = str(item.get("pedigree") or "").upper()
    fmt = str(item.get("format_kind") or "").lower()
    num_dens = float(item.get("numeric_density") or 0.0)
    sample = f"{title}\n{text[:1500]}"
    wire_hits = len(WIRE_EVENT_SIGNALS_RE.findall(sample))
    sig = max(1.05, base_info_gain)
    if ped in ("NEWS_WIRE", "ANALYST_DESK", "CENTRAL_BANK", "PUBLIC_INSTITUTION", "THINK_TANK"):
        sig = max(sig, 1.25)
    if fmt in ("beat_news", "news_wire", "central_bank_research", "think_tank_brief", "gov_policy_brief"):
        sig += 0.12
    sig += min(0.65, wire_hits * 0.14)
    sig += min(0.32, num_dens * 0.04)
    return round(max(0.10, min(2.95, sig)), 3)


def _heuristic_score_item(item: dict) -> ItemDecisionScore:
    title = str(item.get("title") or "")
    text = str(item.get("clean_text") or "")
    ped = str(item.get("pedigree") or "").upper()
    tier = int(item.get("tier", 3))
    char_len = int(item.get("char_len") or len(text))
    num_dens = float(item.get("numeric_density") or 0.0)
    acc_state = str(item.get("access_state") or "OPEN_FULL_TEXT")

    d = classify_domain_and_lenses(
        region=str(item.get("region") or ""),
        beat=str(item.get("beat") or ""),
        title=title,
        text=text,
    )

    sample = f"{title}\n{text[:2000]}"
    promo_hits = len(PROMO_OR_ROUNDUP_RE.findall(sample))
    title_promo = bool(PROMO_OR_ROUNDUP_RE.search(title))
    out_links_cnt = len(item.get("outbound_links") or [])
    links_per_1k = out_links_cnt / max(1.0, char_len / 1000.0)
    is_link_dump = (out_links_cnt >= 12 and char_len < 3500) or (out_links_cnt >= 22 and links_per_1k >= 3.4)
    promo_prob = min(
        0.96,
        0.05 + (0.42 * promo_hits) + (0.30 if title_promo else 0.0) + (0.38 if is_link_dump else 0.0),
    )

    mech_hits = len(MECHANISM_SIGNALS_RE.findall(sample))
    if tier == 1 or ped in ("WORKING_PAPER", "ACADEMIC_JOURNAL", "CENTRAL_BANK"):
        primary_prob = 0.92 if acc_state == AccessState.OPEN_FULL_PDF.value else 0.82
    elif ped in ("THINK_TANK", "ANALYST_DESK"):
        primary_prob = min(0.84, 0.56 + 0.045 * mech_hits + min(0.16, num_dens * 0.022))
    else:
        primary_prob = min(0.80, 0.42 + 0.05 * mech_hits + min(0.18, num_dens * 0.025))

    if promo_prob >= 0.55:
        primary_prob = max(0.08, primary_prob - 0.45)

    india_prob = 0.92 if d["region_lens"] == "india" else (0.55 if d["india_lens"] else 0.05)

    if ped in ("WORKING_PAPER", "ACADEMIC_JOURNAL") or (char_len >= 4800 and (mech_hits >= 3 or ped == "INDIE_ESSAY") and links_per_1k < 2.8):
        half_life = "lindy"
    elif promo_prob >= 0.50 or char_len < 1600:
        half_life = "pulse"
    else:
        half_life = "arc"

    info_gain = 1.12
    if tier == 1:
        info_gain += 0.22
    elif tier == 2:
        info_gain += 0.14
    else:
        info_gain += 0.10
    if acc_state == AccessState.OPEN_FULL_PDF.value:
        info_gain += 0.38
    elif acc_state == AccessState.ABSTRACT_ONLY.value:
        info_gain -= 0.08
    elif acc_state == AccessState.PAYWALLED_PREVIEW.value:
        info_gain -= 0.22
    info_gain += min(0.55, num_dens * 0.065)
    info_gain += min(0.52, mech_hits * 0.09)
    info_gain += min(0.32, min(char_len, 9000) / 28000.0)
    if promo_prob >= 0.50:
        info_gain -= 1.05
    info_gain = round(max(0.10, min(2.95, info_gain)), 3)
    wire_sig = _heuristic_wire_significance(item, info_gain, promo_prob)

    return ItemDecisionScore(
        item_id=str(item["id"]),
        judge_backend="calibrated-fallback-v3",
        is_primary_prob=round(primary_prob, 3),
        is_promo_or_roundup_prob=round(promo_prob, 3),
        india_transmission_prob=round(india_prob, 3),
        half_life=half_life,
        information_gain=info_gain,
        primary_class=d["domain_code"],
        domain_confidence=d["domain_confidence"],
        region_lens=d["region_lens"],
        secondary_classes=d["secondary_domains"],
        themes=d["themes"],
        wire_significance=wire_sig,
    )


MINIMAX_BATCH_JUDGE_SYSTEM = build_batch_judge_system_prompt()

LLM_JUDGE_BACKENDS: tuple[str, ...] = (
    "gemini-decision-1",
    "minimax-m3.1-flash",
    "minimaxai/minimax-m3.1-flash",
    "nvidia/nemotron-3.5-super-vl-120b-a12b",
    "nvidia/nemotron-3.5-lightning-30b-a3b",
)


class DecisionJudge:
    """Unified calibrated decision engine (`gemini-decision-1` or batched `minimax-m3.1-flash` + SQLite cache + fallback)."""

    def __init__(self, conn: sqlite3.Connection, router: NIMRouter | None = None) -> None:
        self.conn = conn
        self.router = router
        self.live_gemini_enabled = bool(router and router.config.gemini_api_key)
        self.live_minimax_enabled = bool(router and router.config.nvidia_api_key and not router.config.gemini_api_key)

    def _get_cached_score(self, item: dict) -> ItemDecisionScore | None:
        item_id = str(item["id"])
        chash = str(item.get("content_hash") or item_id)
        row = self.conn.execute(
            """
            SELECT judge_backend, is_primary_prob, is_promo_or_roundup_prob, india_transmission_prob,
                   half_life, information_gain, wire_significance, primary_class, domain_confidence, region_lens,
                   secondary_classes_json, raw_answers_json
            FROM decision_scores
            WHERE item_id = ? AND content_hash = ?
            """,
            (item_id, chash),
        ).fetchone()
        if not row or str(row["primary_class"]) not in CATALOGUE_CLASSES:
            return None
        backend = str(row["judge_backend"])
        is_llm_judged = backend in LLM_JUDGE_BACKENDS
        live_any = self.live_gemini_enabled or self.live_minimax_enabled
        if not is_llm_judged and live_any:
            return None
        if backend not in (*LLM_JUDGE_BACKENDS, "calibrated-fallback-v3"):
            return None
        d_det = classify_domain_and_lenses(
            region=str(item.get("region") or ""),
            beat=str(item.get("beat") or ""),
            title=str(item.get("title") or ""),
            text=str(item.get("clean_text") or ""),
        )
        raw_ans = {}
        try:
            raw_ans = json.loads(row["raw_answers_json"] or "{}") if row["raw_answers_json"] else {}
        except Exception:
            raw_ans = {}
        is_eng_llm = raw_ans.get("is_english", True) if isinstance(raw_ans, dict) else True
        is_eng = bool(is_eng_llm) and not is_non_english_text(str(item.get("title") or ""), str(item.get("clean_text") or ""))
        llm_reg = str(row["region_lens"] or "")
        reg_lens = "india" if (llm_reg == "india" and d_det["india_lens"]) else d_det["region_lens"]
        p_promo = float(row["is_promo_or_roundup_prob"])
        if PROMO_OR_ROUNDUP_RE.search(str(item.get("title") or "")):
            p_promo = max(p_promo, 0.85)
        ig_val = float(row["information_gain"])
        raw_ws = float(row["wire_significance"] or 0.0) if "wire_significance" in row.keys() else 0.0
        ws_val = raw_ws if raw_ws > 0.0 else max(ig_val, _heuristic_wire_significance(item, ig_val, p_promo))
        return ItemDecisionScore(
            item_id=item_id,
            judge_backend=backend,
            is_primary_prob=float(row["is_primary_prob"]),
            is_promo_or_roundup_prob=p_promo,
            india_transmission_prob=float(row["india_transmission_prob"]),
            half_life=str(row["half_life"]),
            information_gain=ig_val,
            primary_class=str(row["primary_class"]),
            domain_confidence=float(row["domain_confidence"]),
            region_lens=reg_lens,
            secondary_classes=json.loads(row["secondary_classes_json"] or "[]"),
            themes=d_det["themes"],
            is_english=is_eng,
            wire_significance=round(ws_val, 3),
        )

    def _fetch_batch_scores_with_backend(self, batch: list[dict], *, use_cache: bool = True) -> tuple[dict, str]:
        if not batch or self.router is None:
            return {}, ""
        payload = [
            {
                "id": str(it["id"]),
                "source": f"{it.get('source_name', '')} ({it.get('pedigree', '')}, tier={it.get('tier', 3)})",
                "title": str(it.get("title") or "")[:180],
                "excerpt": clean_snippet_for_llm(str(it.get("clean_text") or ""), str(it.get("title") or ""), 420),
            }
            for it in batch
        ]
        try:
            raw, spec = self.router.chat_role(
                "batch_triage",
                [
                    {"role": "system", "content": MINIMAX_BATCH_JUDGE_SYSTEM},
                    {"role": "user", "content": json.dumps(payload, ensure_ascii=False)},
                ],
                json_mode=True,
                max_tokens=4096,
                use_cache=use_cache,
            )
            parsed = parse_json_object(raw) or {}
            scores_map = parsed.get("scores") if isinstance(parsed.get("scores"), dict) else {}
            return scores_map, spec.model_id
        except Exception:
            return {}, ""

    def _fetch_minimax_batch_scores_map(self, batch: list[dict], *, use_cache: bool = True) -> dict:
        scores_map, _ = self._fetch_batch_scores_with_backend(batch, use_cache=use_cache)
        return scores_map

    def _parse_and_persist_minimax_batch(
        self,
        batch: list[dict],
        scores_map: dict,
        *,
        judge_backend: str = "nvidia/nemotron-3.5-super-vl-120b-a12b",
    ) -> dict[str, ItemDecisionScore]:
        eff_backend = judge_backend or "nvidia/nemotron-3.5-super-vl-120b-a12b"
        results: dict[str, ItemDecisionScore] = {}
        for it in batch:
            iid = str(it["id"])
            entry = scores_map.get(iid)
            if not isinstance(entry, dict) or "information_gain" not in entry:
                continue
            d_det = classify_domain_and_lenses(
                region=str(it.get("region") or ""),
                beat=str(it.get("beat") or ""),
                title=str(it.get("title") or ""),
                text=str(it.get("clean_text") or ""),
            )
            heur = _heuristic_score_item(it)
            try:
                ig = round(max(0.1, min(3.0, float(entry.get("information_gain", heur.information_gain)))), 3)
                raw_ws = entry.get("wire_significance")
                ws = (
                    round(max(0.1, min(3.0, float(raw_ws))), 3)
                    if raw_ws is not None
                    else round(max(ig, heur.wire_significance), 3)
                )
                raw_dom = str(entry.get("primary_class") or d_det["domain_code"]).upper()
                dom_conf = round(max(0.0, min(1.0, float(entry.get("domain_confidence", 0.65)))), 3)
                p_cls = "VA" if (raw_dom not in CATALOGUE_CLASSES or dom_conf < VARIA_CONFIDENCE_FLOOR) else raw_dom
                hl = str(entry.get("half_life") or heur.half_life).lower()
                if hl not in ("pulse", "arc", "lindy"):
                    hl = heur.half_life
                p_promo = round(max(heur.is_promo_or_roundup_prob, min(1.0, float(entry.get("is_promo_prob", 0.05)))), 3)
                p_ind = round(max(0.0, min(1.0, float(entry.get("india_prob", heur.india_transmission_prob)))), 3)
                reg_lens = "india" if (p_ind >= 0.65 and d_det["india_lens"]) else d_det["region_lens"]
                raw_eng = entry.get("is_english", True)
                is_eng = bool(raw_eng) and not is_non_english_text(str(it.get("title") or ""), str(it.get("clean_text") or ""))
            except Exception:
                continue

            chash = str(it.get("content_hash") or iid)
            scored = ItemDecisionScore(
                item_id=iid,
                judge_backend=eff_backend,
                is_primary_prob=heur.is_primary_prob if p_promo < 0.5 else round(max(0.08, heur.is_primary_prob - 0.4), 3),
                is_promo_or_roundup_prob=p_promo,
                india_transmission_prob=p_ind,
                half_life=hl,
                information_gain=ig,
                primary_class=p_cls,
                domain_confidence=dom_conf,
                region_lens=reg_lens,
                secondary_classes=[c for c in d_det["secondary_domains"] if c != p_cls][:2],
                themes=d_det["themes"],
                is_english=is_eng,
                wire_significance=ws,
            )
            self._persist_score(chash, scored, entry)
            results[iid] = scored
        return results

    def _score_batch_minimax(self, batch: list[dict]) -> dict[str, ItemDecisionScore]:
        scores_map, backend_id = self._fetch_batch_scores_with_backend(batch, use_cache=True)
        return self._parse_and_persist_minimax_batch(batch, scores_map, judge_backend=backend_id)

    def score_item(self, item: dict, *, allow_live_api: bool = True) -> ItemDecisionScore:
        item_id = str(item["id"])
        chash = str(item.get("content_hash") or item_id)
        d_det = classify_domain_and_lenses(
            region=str(item.get("region") or ""),
            beat=str(item.get("beat") or ""),
            title=str(item.get("title") or ""),
            text=str(item.get("clean_text") or ""),
        )
        cached = self._get_cached_score(item)
        if cached is not None:
            return cached
        if not allow_live_api:
            row = self.conn.execute(
                """
                SELECT judge_backend, is_primary_prob, is_promo_or_roundup_prob, india_transmission_prob,
                       half_life, information_gain, wire_significance, primary_class, domain_confidence, region_lens, secondary_classes_json
                FROM decision_scores WHERE item_id = ? AND content_hash = ?
                """,
                (item_id, chash),
            ).fetchone()
            if row and str(row["primary_class"]) in CATALOGUE_CLASSES and str(row["judge_backend"]) == "calibrated-fallback-v3":
                ig_val = float(row["information_gain"])
                p_promo = float(row["is_promo_or_roundup_prob"])
                raw_ws = float(row["wire_significance"] or 0.0) if "wire_significance" in row.keys() else 0.0
                ws_val = raw_ws if raw_ws > 0.0 else max(ig_val, _heuristic_wire_significance(item, ig_val, p_promo))
                return ItemDecisionScore(
                    item_id=item_id,
                    judge_backend=str(row["judge_backend"]),
                    is_primary_prob=float(row["is_primary_prob"]),
                    is_promo_or_roundup_prob=p_promo,
                    india_transmission_prob=float(row["india_transmission_prob"]),
                    half_life=str(row["half_life"]),
                    information_gain=ig_val,
                    primary_class=str(row["primary_class"]),
                    domain_confidence=float(row["domain_confidence"]),
                    region_lens=str(row["region_lens"] or d_det["region_lens"]),
                    secondary_classes=json.loads(row["secondary_classes_json"] or "[]"),
                    themes=d_det["themes"],
                    wire_significance=round(ws_val, 3),
                )

        if self.live_gemini_enabled and allow_live_api and self.router is not None:
            doc = (
                f"Source: {item.get('source_name', '')} ({item.get('pedigree', '')}, tier={item.get('tier', 3)})\n"
                f"Title: {item.get('title', '')}\n"
                f"Published: {item.get('published_at', '')}\n\n"
                f"{str(item.get('clean_text') or '')[:9000]}"
            )
            res = self.router.gemini_decisions(doc, ITEM_CURATION_QUESTIONS)
            ans = (res or {}).get("answers") if isinstance(res, dict) else None
            if isinstance(ans, dict) and "information_gain" in ans:
                p_orig = float((ans.get("is_primary_or_original") or {}).get("noul", 0.5))
                p_promo = float((ans.get("is_promo_or_roundup") or {}).get("noul", 0.1))
                p_ind = float((ans.get("has_india_transmission") or {}).get("noul", 0.05))
                hl = str((ans.get("half_life") or {}).get("choice") or "arc")
                if hl not in ("pulse", "arc", "lindy"):
                    hl = "arc"

                dom_ans = ans.get("subject_domain") or ans.get("catalogue_class") or {}
                raw_dom = str(dom_ans.get("choice") or "VA")
                dom_conf = float(dom_ans.get("confidence", 0.5))
                probs = dom_ans.get("probabilities") if isinstance(dom_ans.get("probabilities"), dict) else {}
                if probs and raw_dom in probs:
                    dom_conf = float(probs[raw_dom])

                # Enforce anti-shoehorn Varia valve when top-domain probability < 0.45!
                if raw_dom not in CATALOGUE_CLASSES or dom_conf < VARIA_CONFIDENCE_FLOOR:
                    p_cls = "VA"
                    sec_cls: list[str] = []
                else:
                    p_cls = raw_dom
                    sec_cls = [
                        k for k, pr in sorted(probs.items(), key=lambda kv: -float(kv[1]))
                        if k != p_cls and k != "VA" and k in CATALOGUE_CLASSES and float(pr) >= 0.22
                    ][:2] or [c for c in d_det["secondary_domains"] if c != p_cls][:2]

                reg_lens = "india" if p_ind >= 0.65 else d_det["region_lens"]
                ig = round(float((ans.get("information_gain") or {}).get("score", 1.5)), 3)
                ws_raw = (ans.get("wire_significance") or {}).get("score")
                ws = round(float(ws_raw), 3) if ws_raw is not None else max(ig, _heuristic_wire_significance(item, ig, p_promo))

                scored = ItemDecisionScore(
                    item_id=item_id,
                    judge_backend="gemini-decision-1",
                    is_primary_prob=round(p_orig, 3),
                    is_promo_or_roundup_prob=round(p_promo, 3),
                    india_transmission_prob=round(p_ind, 3),
                    half_life=hl,
                    information_gain=ig,
                    primary_class=p_cls,
                    domain_confidence=round(dom_conf, 3),
                    region_lens=reg_lens,
                    secondary_classes=sec_cls,
                    themes=d_det["themes"],
                    wire_significance=ws,
                )
                self._persist_score(chash, scored, ans)
                return scored

        fallback = _heuristic_score_item(item)
        self._persist_score(chash, fallback, {})
        return fallback

    def score_pool(self, items: list[dict], *, max_live_calls: int = 150, batch_size: int = 20) -> dict[str, ItemDecisionScore]:
        out: dict[str, ItemDecisionScore] = {}
        if self.live_minimax_enabled and max_live_calls > 0:
            to_batch: list[dict] = []
            seen_batch_ids: set[str] = set()
            for it in items:
                iid = str(it["id"])
                cached = self._get_cached_score(it)
                if cached is not None:
                    out[iid] = cached
                elif iid not in seen_batch_ids:
                    seen_batch_ids.add(iid)
                    to_batch.append(it)

            eff_batch = max(1, min(30, int(batch_size)))
            all_chunks = [to_batch[start : start + eff_batch] for start in range(0, len(to_batch), eff_batch)]
            live_chunks = all_chunks[:max_live_calls]
            calls_used = len(live_chunks)

            if len(live_chunks) == 1:
                out.update(self._score_batch_minimax(live_chunks[0]))
            elif len(live_chunks) > 1:
                # Parallelize HTTP requests strictly paced by NIMRouter's thread-safe 28-RPM TokenBucket;
                # keep SQLite reads/writes exclusively on the main thread!
                batch_maps: dict[int, tuple[dict, str]] = {}
                with ThreadPoolExecutor(max_workers=5) as pool:
                    futs = {
                        pool.submit(self._fetch_batch_scores_with_backend, ch, use_cache=False): idx
                        for idx, ch in enumerate(live_chunks)
                    }
                    for fut in as_completed(futs):
                        idx = futs[fut]
                        try:
                            batch_maps[idx] = fut.result()
                        except Exception:
                            batch_maps[idx] = ({}, "")
                for idx, ch in enumerate(live_chunks):
                    s_map, b_id = batch_maps.get(idx, ({}, ""))
                    out.update(self._parse_and_persist_minimax_batch(ch, s_map, judge_backend=b_id))

            # Retry any items accidentally omitted by a batch response using smaller batches
            missed = [it for ch in live_chunks for it in ch if str(it["id"]) not in out]
            if missed and calls_used < max_live_calls:
                rem_calls = max_live_calls - calls_used
                retry_chunks = [missed[s : s + 10] for s in range(0, len(missed), 10)][:rem_calls]
                for rch in retry_chunks:
                    out.update(self._score_batch_minimax(rch))

            for it in to_batch:
                iid = str(it["id"])
                if iid not in out:
                    out[iid] = self.score_item(it, allow_live_api=False)
            return out

        live_used = 0
        for it in items:
            allow_live = self.live_gemini_enabled and (live_used < max_live_calls)
            before_calls = self.router.call_stats["api_calls"] if self.router else 0
            sc = self.score_item(it, allow_live_api=allow_live)
            after_calls = self.router.call_stats["api_calls"] if self.router else 0
            if after_calls > before_calls:
                live_used += 1
            out[str(it["id"])] = sc
        return out

    def calibrate_crossing_tie(self, context_blob: str, proposed_sentence: str) -> tuple[bool, float]:
        if not self.live_gemini_enabled or self.router is None:
            return True, 1.0
        questions = {
            "genuine_structural_tie": {
                "type": "noul",
                "instructions": (
                    "Does the BRIDGING EVIDENCE prove a concrete physical bottleneck, direct policy spillover, "
                    "shared actor, or empirical contradiction between THREAD A and THREAD B (as opposed to a vague topic analogy)?"
                ),
                "criteria": {
                    "true_description": "Direct causal, physical, or policy mechanism supported by concrete facts in the evidence.",
                    "false_description": "Forced thematic overlap, keyword coincidence, or unsupported extrapolation.",
                },
            }
        }
        res = self.router.gemini_decisions(f"{context_blob}\n\nPROPOSED TIE: {proposed_sentence}", questions)
        ans = ((res or {}).get("answers") or {}).get("genuine_structural_tie") if isinstance(res, dict) else None
        if not isinstance(ans, dict) or "noul" not in ans:
            return True, 1.0
        prob = float(ans["noul"])
        return prob >= 0.75, round(prob, 3)

    def _persist_score(self, content_hash: str, sc: ItemDecisionScore, raw_answers: dict) -> None:
        now_iso = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        self.conn.execute(
            """
            INSERT OR REPLACE INTO decision_scores(
                item_id, content_hash, judge_backend, is_primary_prob, is_promo_or_roundup_prob,
                india_transmission_prob, half_life, information_gain, wire_significance, primary_class,
                domain_confidence, region_lens, secondary_classes_json, raw_answers_json, scored_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                sc.item_id,
                content_hash,
                sc.judge_backend,
                sc.is_primary_prob,
                sc.is_promo_or_roundup_prob,
                sc.india_transmission_prob,
                sc.half_life,
                sc.information_gain,
                sc.wire_significance,
                sc.primary_class,
                sc.domain_confidence,
                sc.region_lens,
                json.dumps(sc.secondary_classes),
                json.dumps(raw_answers),
                now_iso,
            ),
        )
        self.conn.commit()
