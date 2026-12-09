"""
Model-Calibrated Paywall, Truncation & Satire Classifier (`v2`).

Architecture:
  1. Unambiguous Provenance & Deterministic Substack Cliff Short-Circuits:
       - `pdf_resolved=True` -> `OPEN_FULL_PDF` (`ui_icon='pdf-verified'`)
       - `expects_pdf=True` & `pdf_resolved=False` & short body -> `ABSTRACT_ONLY` (`ui_icon='abstract-only'`)
       - Explicit subscriber paywall cliffs (`Subscribe to unlock`, `Already a paid subscriber?`,
         or newsletter/Substack posts terminating at a `Read more` cliff) -> `PAYWALLED_PREVIEW` (`paywall-lock`)
       - Administrative central-bank tender/auction notices -> `STUB_OR_NOISE`
  2. Calibrated Model Sieve (`v2` cache namespace) for remaining articles & essays:
       - Primary (when `GEMINI_API_KEY` set): `gemini-decision-1` calibrated probabilities (`0` output tokens).
       - Active NVIDIA 2-Stage Ensemble: `nemotron-3.5-bolt-e4b` -> `ising-calibration-1.5-31b` on uncertain `[0.22..0.78]`.
"""

from __future__ import annotations

import json
import re
import sqlite3
import time

from fathom.llm.router import NIMRouter, parse_json_object
from fathom.models import AccessState, AccessVerdict, EpistemicContract

CLASSIFIER_VERSION = "v2"

ADMIN_NOISE_PATTERNS = [
    re.compile(r"certificate of authorisation", re.I),
    re.compile(r"auction of .*?(?:treasury bills|government stocks?|state (?:development loans|government securities))", re.I),
    re.compile(r"government stock\s*[-–:]\s*(?:full )?auction results", re.I),
    re.compile(r"underwriting auctions?|variable rate (?:repo|reverse repo)|liquidity adjustment facility", re.I),
    re.compile(r"call,\s*notice\s+and\s+term\s+money\s+markets", re.I),
    re.compile(r"^\d+\s*\([a-z]\)\.\s+(?:stocks?|flow)\s+of\s+financial", re.I),
    re.compile(r"money market operations as on", re.I),
    re.compile(r"scheduled banks'? statement", re.I),
    re.compile(r"foreign exchange turnover", re.I),
    re.compile(r"weekly statistical supplement", re.I),
    re.compile(r"reference rate for", re.I),
    re.compile(r"result of .* auction", re.I),
    re.compile(r"tenders? invited|corrigendum|cancellation of tender", re.I),
    re.compile(r"working paper series.*table of contents", re.I),
    re.compile(r"^session \d+[a-z]?\s*:", re.I),
    re.compile(r"^(?:top links\s+\d+|reading list\b|assorted links\b|roundup\s*#?\d+)", re.I),
]

SHORT_ISSUE_STUB_RE = re.compile(r"newsletter\s*[-–#]?\s*issue\s*\d+", re.I)

HARD_CLIFF_MARKERS = (
    "subscribe to unlock",
    "paid subscribers only",
    "this post is for paid subscribers",
    "upgrade to paid to continue",
    "to read the full story, subscribe",
    "unlock our full",
    "institutional subscribers",
    "already a paid subscriber",
    "continue reading with a",
)

BATCH_CLASSIFIER_SYSTEM = """You evaluate ingested articles and newsletters for an editorial intelligence publication.
For each item, determine:
1. `access_state`:
   - `OPEN_FULL_TEXT`: Complete article, essay, or speech whose argument reaches a real conclusion. NOTE: A complete multi-paragraph Substack essay that merely has a polite "Subscribe" button at the very bottom is STILL `OPEN_FULL_TEXT`!
   - `PAYWALLED_PREVIEW`: Subscriber-locked post, teaser preview, or article that cuts off mid-argument behind a paywall ("Read more", "Subscribe to unlock the rest", "For paid subscribers", or stops abruptly after a short setup teaser without delivering the promised analysis).
   - `ABSTRACT_ONLY`: Academic paper or report summary providing only the abstract without the full paper text.
   - `STUB_OR_NOISE`: Bare link dump ("Links for Friday"), 1-paragraph event invite, podcast audio-only show notes with no prose argument, or administrative notice.
2. `paywall_prob`: Calibrated probability from `0.00` to `1.00` that full text is gated behind a paywall/subscription.
3. `is_satire_or_fiction`: `true` if the piece is satirical fiction, sci-fi counterfactual storytelling, or parody rather than factual analysis.
4. `satire_prob`: Calibrated probability from `0.00` to `1.00` of satire/fiction.

Return ONLY valid JSON:
{"verdicts": [{"id": "item_id", "access_state": "OPEN_FULL_TEXT|PAYWALLED_PREVIEW|ABSTRACT_ONLY|STUB_OR_NOISE", "paywall_prob": 0.05, "is_satire_or_fiction": false, "satire_prob": 0.02, "reason": "short 1-line reason"}]}"""

ISING_CALIBRATION_SYSTEM = """You are a calibrated epistemic adjudicator resolving borderline paywall/completeness and fiction classifications.
Inspect the item's character length, source type, opening, and final 600 characters carefully:
- Distinguish genuine paywall truncation (argument stops before delivering promised analysis, or says full post is for paid subscribers) from complete free essays that just append a generic newsletter sign-up footer.
- Distinguish counterfactual fiction/satire from factual policy analysis.
Return ONLY valid JSON:
{"access_state": "OPEN_FULL_TEXT|PAYWALLED_PREVIEW|ABSTRACT_ONLY|STUB_OR_NOISE", "paywall_prob": 0.0, "is_satire_or_fiction": false, "satire_prob": 0.0, "reason": "concise justification"}"""


def check_deterministic_admin_noise(
    title: str,
    char_len: int,
    tier: int,
    *,
    known_paywall_mode: str = "auto",
) -> tuple[bool, str]:
    for pat in ADMIN_NOISE_PATTERNS:
        if pat.search(title or ""):
            return True, f"admin_boilerplate:{pat.pattern[:28]}"
    if char_len < 700 and SHORT_ISSUE_STUB_RE.search(title or ""):
        return True, "admin_boilerplate:short_newsletter_issue"
    if known_paywall_mode == "hard_paywall":
        min_chars = 45
    else:
        min_chars = 160 if tier == 1 else 260
    if char_len < min_chars:
        return True, f"too_short:{char_len}<{min_chars}"
    return False, ""


def _is_newsletter_platform(item: dict) -> bool:
    sid = str(item.get("source_id") or "")
    url = str(item.get("url") or "").lower()
    if sid.startswith("sub-") or "substack.com" in url or "/p/" in url or bool(item.get("requires_proxy")) or bool(item.get("is_substack_html")):
        return True
    return False


def has_deterministic_paywall_cliff(item: dict) -> tuple[bool, str]:
    """Detect unambiguous Substack / newsletter paywall truncation cliffs across both `clean_text` and `raw_tail_text`."""
    txt = (item.get("clean_text") or "").strip()
    raw_tail = (item.get("raw_tail_text") or txt[-700:]).strip()
    combined_tail = f"{txt[-650:]}\n{raw_tail}".lower()

    for marker in HARD_CLIFF_MARKERS:
        if marker in combined_tail:
            return True, f"cliff_marker:{marker[:24]}"

    # Substack custom-domain & proxied feeds append a standalone `\n\nRead more` paragraph at the exact subscriber cliff
    if _is_newsletter_platform(item):
        if re.search(r"(?:^|\n\s*)(?:read more|read on|continue reading)\s*$", txt, re.I) or re.search(
            r"(?:^|\n\s*)(?:read more|read on|continue reading)\s*$", raw_tail, re.I
        ):
            return True, "substack_read_more_cliff"
    return False, ""


def _build_item_digest(item: dict) -> str:
    txt = item.get("clean_text") or ""
    tail = item.get("raw_tail_text") or txt[-600:]
    head = txt[:550]
    para_count = max(1, txt.count("\n\n") + 1)
    is_nl = _is_newsletter_platform(item)
    return (
        f"ID: {item['id']}\n"
        f"SOURCE: {item.get('source_name', '')} (pedigree={item.get('pedigree', '')}, is_newsletter_platform={is_nl})\n"
        f"TITLE: {item.get('title', '')}\n"
        f"STATS: char_len={len(txt)}, paragraphs={para_count}, pdf_resolved={bool(item.get('pdf_resolved'))}\n"
        f"OPENING_550_CHARS:\n{head}\n"
        f"FINAL_600_CHARS:\n{tail}\n"
    )


def _needs_ising_calibration(verdict: AccessVerdict, _item: dict) -> bool:
    return (0.22 <= verdict.paywall_prob <= 0.78) or (0.22 <= verdict.satire_prob <= 0.78)


def _fallback_structural_verdict(item: dict) -> AccessVerdict:
    txt = item.get("clean_text") or ""
    title_low = (item.get("title") or "").lower()

    if item.get("known_paywall_mode") == "hard_paywall":
        return AccessVerdict(
            item_id=item["id"],
            access_state=AccessState.PAYWALLED_PREVIEW,
            has_paywall=True,
            paywall_prob=0.97,
            is_satire_or_fiction=False,
            satire_prob=0.0,
            classifier_model=f"{CLASSIFIER_VERSION}:deterministic_fallback",
            reason="hard_paywall_source",
        )

    is_cliff, cliff_reason = has_deterministic_paywall_cliff(item)
    if is_cliff:
        return AccessVerdict(
            item_id=item["id"],
            access_state=AccessState.PAYWALLED_PREVIEW,
            has_paywall=True,
            paywall_prob=0.95,
            is_satire_or_fiction=False,
            satire_prob=0.0,
            classifier_model=f"{CLASSIFIER_VERSION}:deterministic_fallback",
            reason=cliff_reason,
        )

    is_sat = any(w in title_low or w in txt[:400].lower() for w in ("satire", "counterfactual fiction", "short story:"))
    return AccessVerdict(
        item_id=item["id"],
        access_state=AccessState.OPEN_FULL_TEXT,
        has_paywall=False,
        paywall_prob=0.08,
        is_satire_or_fiction=is_sat,
        satire_prob=0.85 if is_sat else 0.02,
        classifier_model=f"{CLASSIFIER_VERSION}:deterministic_fallback",
        reason="offline_fallback",
    )


def _persist_verdict_batch(conn: sqlite3.Connection | None, batch_items: list[dict], verdicts: dict[str, AccessVerdict], now_iso: str) -> None:
    if conn is None:
        return
    for item in batch_items:
        iid = item["id"]
        chash = item.get("content_hash", "")
        v = verdicts.get(iid)
        if v and chash:
            mdl_tag = v.classifier_model if v.classifier_model.startswith(f"{CLASSIFIER_VERSION}:") else f"{CLASSIFIER_VERSION}:{v.classifier_model}"
            conn.execute(
                """
                INSERT OR REPLACE INTO access_verdicts(
                    item_id, content_hash, access_state, has_paywall, paywall_prob,
                    is_satire, satire_prob, classifier_model, calibrated_by, reason, classified_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    iid,
                    chash,
                    v.access_state.value,
                    int(v.has_paywall),
                    v.paywall_prob,
                    int(v.is_satire_or_fiction),
                    v.satire_prob,
                    mdl_tag,
                    v.calibrated_by or "",
                    v.reason,
                    now_iso,
                ),
            )
    conn.commit()


def classify_items_access(
    items: list[dict],
    router: NIMRouter | None,
    conn: sqlite3.Connection | None = None,
    batch_size: int = 6,
    llm_recency_days: int = 30,
) -> dict[str, AccessVerdict]:
    verdicts: dict[str, AccessVerdict] = {}
    to_classify: list[dict] = []
    now_iso = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())

    for item in items:
        iid = item["id"]
        chash = item.get("content_hash", "")
        txt = item.get("clean_text") or ""
        tier = int(item.get("tier", 3))

        # 1. Check `v2:` versioned cached verdict in SQLite first
        if conn is not None and chash:
            row = conn.execute(
                "SELECT access_state, has_paywall, paywall_prob, is_satire, satire_prob, classifier_model, calibrated_by, reason "
                "FROM access_verdicts WHERE item_id = ? AND content_hash = ? AND classifier_model LIKE ?",
                (iid, chash, f"{CLASSIFIER_VERSION}:%"),
            ).fetchone()
            if row:
                verdicts[iid] = AccessVerdict(
                    item_id=iid,
                    access_state=AccessState(row[0]),
                    has_paywall=bool(row[1]),
                    paywall_prob=float(row[2]),
                    is_satire_or_fiction=bool(row[3]),
                    satire_prob=float(row[4]),
                    classifier_model=str(row[5]),
                    calibrated_by=str(row[6]) or None,
                    reason=str(row[7]),
                )
                continue

        # 2. Unambiguous provenance & cliff short-circuits
        if item.get("pdf_resolved"):
            verdicts[iid] = AccessVerdict(
                item_id=iid,
                access_state=AccessState.OPEN_FULL_PDF,
                has_paywall=False,
                paywall_prob=0.0,
                is_satire_or_fiction=False,
                satire_prob=0.0,
                classifier_model=f"{CLASSIFIER_VERSION}:pdf_verified",
                reason=f"verified_pdf:{item.get('pdf_page_count', 0)}_pages",
            )
            continue

        is_noise, n_reason = check_deterministic_admin_noise(
            item.get("title", ""),
            len(txt),
            tier,
            known_paywall_mode=str(item.get("known_paywall_mode") or "auto"),
        )
        if is_noise:
            verdicts[iid] = AccessVerdict(
                item_id=iid,
                access_state=AccessState.STUB_OR_NOISE,
                has_paywall=False,
                paywall_prob=0.0,
                is_satire_or_fiction=False,
                satire_prob=0.0,
                classifier_model=f"{CLASSIFIER_VERSION}:provenance_rule",
                reason=n_reason,
            )
            continue

        if item.get("expects_pdf") and not item.get("pdf_resolved") and len(txt) < 3800:
            verdicts[iid] = AccessVerdict(
                item_id=iid,
                access_state=AccessState.ABSTRACT_ONLY,
                has_paywall=item.get("known_paywall_mode") == "hard_paywall",
                paywall_prob=0.85 if item.get("known_paywall_mode") == "hard_paywall" else 0.25,
                is_satire_or_fiction=False,
                satire_prob=0.0,
                classifier_model=f"{CLASSIFIER_VERSION}:provenance_rule",
                reason=f"pdf_unavailable:{item.get('pdf_status') or 'abstract_only'}",
            )
            continue

        if item.get("known_paywall_mode") == "hard_paywall":
            verdicts[iid] = AccessVerdict(
                item_id=iid,
                access_state=AccessState.PAYWALLED_PREVIEW,
                has_paywall=True,
                paywall_prob=0.98,
                is_satire_or_fiction=False,
                satire_prob=0.0,
                classifier_model=f"{CLASSIFIER_VERSION}:provenance_rule",
                reason="known_hard_paywall_outlet",
            )
            continue

        is_cliff, cliff_reason = has_deterministic_paywall_cliff(item)
        if is_cliff:
            verdicts[iid] = AccessVerdict(
                item_id=iid,
                access_state=AccessState.PAYWALLED_PREVIEW,
                has_paywall=True,
                paywall_prob=0.96,
                is_satire_or_fiction=False,
                satire_prob=0.0,
                classifier_model=f"{CLASSIFIER_VERSION}:cliff_rule",
                reason=cliff_reason,
            )
            continue

        if item.get("known_paywall_mode") == "always_open" and tier == 1 and len(txt) >= 900:
            verdicts[iid] = AccessVerdict(
                item_id=iid,
                access_state=AccessState.OPEN_FULL_TEXT,
                has_paywall=False,
                paywall_prob=0.01,
                is_satire_or_fiction=False,
                satire_prob=0.0,
                classifier_model=f"{CLASSIFIER_VERSION}:provenance_rule",
                reason="open_tier1_institution",
            )
            continue

        pub_ts = int(item.get("published_ts") or 0)
        if pub_ts > 0 and (time.time() - pub_ts) > (llm_recency_days * 86400):
            verdicts[iid] = _fallback_structural_verdict(item)
            continue

        to_classify.append(item)

    _persist_verdict_batch(conn, [it for it in items if it["id"] in verdicts], verdicts, now_iso)

    if to_classify:
        if router is None or (not router.config.nvidia_api_key and not router.config.gemini_api_key):
            for it in to_classify:
                verdicts[it["id"]] = _fallback_structural_verdict(it)
        else:
            for start in range(0, len(to_classify), batch_size):
                batch = to_classify[start : start + batch_size]
                by_id = {it["id"]: it for it in batch}

                if router.config.gemini_api_key:
                    unresolved = []
                    for it in batch:
                        dec = router.gemini_decisions(
                            _build_item_digest(it),
                            {
                                "is_paywalled": {
                                    "type": "noul",
                                    "instructions": "Is the full text truncated behind a subscriber paywall?",
                                    "criteria": {
                                        "true_description": "Teaser preview or subscriber cliff hiding the main analysis.",
                                        "false_description": "Complete open essay/article (even if a footer signup link appears).",
                                    },
                                },
                                "is_satire": {
                                    "type": "noul",
                                    "instructions": "Is this counterfactual fiction, satire, or parody?",
                                    "criteria": {
                                        "true_description": "Fictional scenario, future dateline story, or satire.",
                                        "false_description": "Factual reporting, empirical research, or serious commentary.",
                                    },
                                },
                            },
                        )
                        ans = (dec or {}).get("answers") if isinstance(dec, dict) else None
                        if isinstance(ans, dict) and "is_paywalled" in ans and "is_satire" in ans:
                            pw_p = float((ans.get("is_paywalled") or {}).get("noul", 0.1))
                            sat_p = float((ans.get("is_satire") or {}).get("noul", 0.02))
                            st = AccessState.PAYWALLED_PREVIEW if pw_p >= 0.55 else AccessState.OPEN_FULL_TEXT
                            verdicts[it["id"]] = AccessVerdict(
                                item_id=it["id"],
                                access_state=st,
                                has_paywall=pw_p >= 0.55,
                                paywall_prob=round(pw_p, 3),
                                is_satire_or_fiction=sat_p >= 0.55,
                                satire_prob=round(sat_p, 3),
                                classifier_model=f"{CLASSIFIER_VERSION}:gemini-decision-1",
                                reason="calibrated_decisions_api",
                            )
                        else:
                            unresolved.append(it)
                    batch = unresolved

                if not batch:
                    continue

                user_blob = "\n---\n".join(_build_item_digest(it) for it in batch)
                try:
                    raw_resp, spec_used = router.chat_role(
                        "fast_sieve",
                        [
                            {"role": "system", "content": BATCH_CLASSIFIER_SYSTEM},
                            {"role": "user", "content": user_blob},
                        ],
                        temperature=0.0,
                        max_tokens=2800,
                        json_mode=True,
                    )
                    parsed = parse_json_object(raw_resp) or {}
                    raw_list = parsed.get("verdicts") if isinstance(parsed.get("verdicts"), list) else []
                except Exception:
                    raw_list = []
                    spec_used = None

                seen_batch_ids: set[str] = set()
                for raw_v in raw_list:
                    if isinstance(raw_v, (list, tuple)) and len(raw_v) >= 5:
                        v_obj = {
                            "id": raw_v[0],
                            "access_state": raw_v[1],
                            "paywall_prob": raw_v[2],
                            "is_satire_or_fiction": raw_v[3],
                            "satire_prob": raw_v[4],
                            "reason": raw_v[5] if len(raw_v) > 5 else "",
                        }
                    elif isinstance(raw_v, dict):
                        v_obj = raw_v
                    else:
                        continue
                    vid = str(v_obj.get("id") or "")
                    if vid not in by_id:
                        continue
                    seen_batch_ids.add(vid)
                    raw_state = str(v_obj.get("access_state") or "OPEN_FULL_TEXT").upper()
                    state = AccessState(raw_state) if raw_state in AccessState.__members__ else AccessState.OPEN_FULL_TEXT
                    pw_prob = max(0.0, min(1.0, float(v_obj.get("paywall_prob", 0.85 if state == AccessState.PAYWALLED_PREVIEW else 0.05))))
                    sat_prob = max(0.0, min(1.0, float(v_obj.get("satire_prob", 0.85 if v_obj.get("is_satire_or_fiction") else 0.02))))
                    # Open publications with substantial rescued prose (>=1800 chars) and no cliff should not be
                    # false-flagged as paywalled/stubs due to reader-donation banners ("Support our Journalism").
                    src_item = by_id[vid]
                    if (
                        src_item.get("known_paywall_mode") == "always_open"
                        and len(src_item.get("clean_text") or "") >= 1800
                        and state in (AccessState.PAYWALLED_PREVIEW, AccessState.STUB_OR_NOISE)
                    ):
                        state = AccessState.OPEN_FULL_TEXT
                        pw_prob = min(pw_prob, 0.05)
                    has_pw = (state != AccessState.STUB_OR_NOISE) and (
                        state == AccessState.PAYWALLED_PREVIEW or pw_prob >= 0.60
                    )
                    if has_pw and state == AccessState.OPEN_FULL_TEXT:
                        state = AccessState.PAYWALLED_PREVIEW

                    verdict = AccessVerdict(
                        item_id=vid,
                        access_state=state,
                        has_paywall=has_pw,
                        paywall_prob=round(pw_prob, 3),
                        is_satire_or_fiction=bool(v_obj.get("is_satire_or_fiction")) or sat_prob >= 0.60,
                        satire_prob=round(sat_prob, 3),
                        classifier_model=f"{CLASSIFIER_VERSION}:{spec_used.model_id if spec_used else 'nim_fast_sieve'}",
                        reason=str(v_obj.get("reason") or "")[:160],
                    )

                    if _needs_ising_calibration(verdict, by_id[vid]):
                        try:
                            cal_raw, cal_spec = router.chat_role(
                                "uncertainty_calibration",
                                [
                                    {"role": "system", "content": ISING_CALIBRATION_SYSTEM},
                                    {"role": "user", "content": _build_item_digest(by_id[vid])},
                                ],
                                temperature=0.0,
                                max_tokens=1024,
                                json_mode=True,
                            )
                            cal_obj = parse_json_object(cal_raw)
                            if cal_obj:
                                c_state_str = str(cal_obj.get("access_state") or verdict.access_state.value).upper()
                                c_state = AccessState(c_state_str) if c_state_str in AccessState.__members__ else verdict.access_state
                                c_pw = max(0.0, min(1.0, float(cal_obj.get("paywall_prob", verdict.paywall_prob))))
                                c_sat = max(0.0, min(1.0, float(cal_obj.get("satire_prob", verdict.satire_prob))))
                                c_has_pw = (c_state != AccessState.STUB_OR_NOISE) and (
                                    c_state == AccessState.PAYWALLED_PREVIEW or c_pw >= 0.58
                                )
                                if c_has_pw and c_state == AccessState.OPEN_FULL_TEXT:
                                    c_state = AccessState.PAYWALLED_PREVIEW
                                verdict = AccessVerdict(
                                    item_id=vid,
                                    access_state=c_state,
                                    has_paywall=c_has_pw,
                                    paywall_prob=round(c_pw, 3),
                                    is_satire_or_fiction=bool(cal_obj.get("is_satire_or_fiction")) or c_sat >= 0.58,
                                    satire_prob=round(c_sat, 3),
                                    classifier_model=verdict.classifier_model,
                                    calibrated_by=cal_spec.model_id,
                                    reason=str(cal_obj.get("reason") or verdict.reason)[:160],
                                )
                        except Exception:
                            pass

                    verdicts[vid] = verdict

                for it in batch:
                    if it["id"] not in seen_batch_ids:
                        verdicts[it["id"]] = _fallback_structural_verdict(it)
                _persist_verdict_batch(conn, batch, verdicts, now_iso)

    _persist_verdict_batch(conn, items, verdicts, now_iso)
    return verdicts


def contract_for_item(verdict: AccessVerdict, tier: int) -> EpistemicContract:
    return EpistemicContract.for_state(verdict.access_state, is_public_institution=(tier == 1))
