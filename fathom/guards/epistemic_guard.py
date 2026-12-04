"""
Anti-Hallucination Epistemic & Creator-Respect Guard.

Enforces three hard invariants before and after LLM synthesis:
  1. Never hallucinate internal paper details (`Table 2`, `Table II`, `Table A1`, `online appendix`,
     `regression`, `sample of N`, `p < 0.01`) when `AccessState == ABSTRACT_ONLY` — including multi-citation
     brackets `[1, 3]` and unattributed follow-on sentences.
  2. Never publish standalone synthesis of a `PAYWALLED_PREVIEW`, `ABSTRACT_ONLY`, or non-institutional
     indie source, and enforce strict quote caps (`<= 160 chars` paywalled; `<= 240 chars` & `<= 15%` indie).
  3. Normalize curly quotes/dashes and verify 100% substring fidelity on every verbatim receipt.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from fathom.models import AccessState, DocumentChunk, EpistemicContract

ABSTRACT_OVERREACH_TERMS = re.compile(
    r"\b(?:table\s+(?:[a-z]?\d+|[ivx]+)|figure\s+(?:[a-z]?\d+|[ivx]+)|online\s+appendix|appendix\s+[a-z0-9]+|"
    r"column\s+\(\d+\)|robustness\s+checks?|regression\s+(?:table|specifications?|columns?)|"
    r"sample\s+of\s+[\d,]+|p\s*[<≤]\s*0\.0\d+)\b",
    re.I,
)


def extract_citation_indices(text: str) -> list[int]:
    """Extract all integer citation indices from `[1]`, `[2][3]`, AND multi-index brackets `[1, 3]`."""
    out: list[int] = []
    for grp in re.findall(r"\[(\d+(?:\s*,\s*\d+)*)\]", text or ""):
        for num_s in grp.split(","):
            num_s = num_s.strip()
            if num_s.isdigit():
                out.append(int(num_s))
    return out


@dataclass
class EpistemicAuditReport:
    passed: bool
    violations: list[str] = field(default_factory=list)
    verified_receipt_count: int = 0
    repaired_receipts: list[dict] = field(default_factory=list)


def normalize_for_grounding(text: str) -> str:
    cleaned = (
        (text or "")
        .replace("’", "'")
        .replace("‘", "'")
        .replace("“", '"')
        .replace("”", '"')
        .replace("–", "-")
        .replace("—", "-")
    )
    return re.sub(r"\s+", " ", cleaned).strip().lower()


def format_source_with_provenance(
    idx: int,
    item: dict,
    chunks: list[DocumentChunk] | None = None,
) -> str:
    state = AccessState(item.get("access_state") or "OPEN_FULL_TEXT")
    tier = int(item.get("tier", 3))
    contract = EpistemicContract.for_state(state, is_public_institution=(tier == 1))

    header = (
        f"[{idx}] {item.get('source_name', '')} | pedigree={item.get('pedigree', '')} | "
        f"date={item.get('published_at', '')} | badge={contract.ui_label} (icon={contract.ui_icon.value})\n"
        f"{contract.llm_envelope_warning}\n"
        f"TITLE: {item.get('title', '')}\n"
    )

    if state == AccessState.OPEN_FULL_PDF and chunks:
        sec_blocks = []
        for ch in chunks[:8]:
            pg = f"p.{ch.page_start}" if ch.page_start else ""
            sec_blocks.append(f"--- [{ch.section_kind.upper()} {pg} via {ch.extraction_method}] ---\n{ch.text[:1800]}")
        body = "\n".join(sec_blocks)
    elif state == AccessState.PAYWALLED_PREVIEW:
        body = f"PUBLIC_PREVIEW_TEXT:\n{(item.get('clean_text') or '')[:1400]}"
    elif state == AccessState.ABSTRACT_ONLY:
        body = f"OFFICIAL_ABSTRACT_ONLY:\n{(item.get('clean_text') or '')[:2200]}"
    else:
        body = f"FULL_TEXT:\n{(item.get('clean_text') or '')[:3800]}"

    return f"{header}{body}\n"


def validate_packet_eligibility(sources: list[dict]) -> tuple[bool, str]:
    usable = [
        s
        for s in sources
        if s.get("access_state") != AccessState.STUB_OR_NOISE.value
        and s.get("pedigree") != "MICROBLOG_RADAR"
    ]
    if not usable:
        return False, "all_sources_are_stubs"

    if len(usable) == 1:
        only = usable[0]
        state = AccessState(only.get("access_state") or "OPEN_FULL_TEXT")
        contract = EpistemicContract.for_state(state, is_public_institution=(int(only.get("tier", 3)) == 1))
        if not contract.allow_solo_sounding:
            return False, f"solo_sounding_forbidden_for_{state.value}_tier_{only.get('tier', 3)}"

    full_sources = [
        s
        for s in usable
        if s.get("access_state") in (AccessState.OPEN_FULL_PDF.value, AccessState.OPEN_FULL_TEXT.value)
    ]
    if not full_sources:
        return False, "no_full_depth_source_in_packet"

    return True, "ok"


def audit_draft_epistemics(
    prose_text: str,
    receipts: list[dict],
    sources: list[dict],
    source_full_texts: dict[int, str] | None = None,
    auxiliary_cited_text: str = "",
) -> EpistemicAuditReport:
    violations: list[str] = []
    by_idx = {int(s["idx"]): s for s in sources}
    abstract_indices = [idx for idx, s in by_idx.items() if s.get("access_state") == AccessState.ABSTRACT_ONLY.value]

    # Check dangling `[idx]` citations across auxiliary fields (`headline`, `tripwire`, `open_note`) too
    for aux_idx in extract_citation_indices(auxiliary_cited_text):
        if aux_idx not in by_idx:
            violations.append(f"dangling_citation:[{aux_idx}]")

    # Split sentences while protecting common abbreviations (`Fig.`, `U.S.`, `No.`)
    protected = re.sub(r"\b(Fig|Tab|Eq|No|Vol|pp|vs|al|Mr|Ms|Dr|Prof|St)\.\s+", r"\1<DOT> ", prose_text or "")
    sentences = [s.replace("<DOT>", ".") for s in re.split(r"(?<=[.!?])\s+", protected) if s.strip()]

    for sent in sentences:
        cited_indices = extract_citation_indices(sent)
        for c_idx in cited_indices:
            src = by_idx.get(c_idx)
            if not src:
                violations.append(f"dangling_citation:[{c_idx}]")
                continue
            if src.get("access_state") == AccessState.ABSTRACT_ONLY.value:
                m_over = ABSTRACT_OVERREACH_TERMS.search(sent)
                raw_abs = (source_full_texts or {}).get(c_idx) or src.get("clean_text") or src.get("text") or ""
                if m_over and m_over.group(0).lower() not in raw_abs.lower():
                    violations.append(
                        f"abstract_overreach_on_[{c_idx}]:mentioned '{m_over.group(0)}' without full PDF"
                    )
        # If an un-cited follow-on sentence mentions `Table X` / `Appendix` when an ABSTRACT_ONLY source is in packet
        # and the term appears in ZERO full-depth sources, flag unattributed abstract overreach!
        if not cited_indices and abstract_indices:
            m_over = ABSTRACT_OVERREACH_TERMS.search(sent)
            if m_over:
                term_low = m_over.group(0).lower()
                in_any_source = any(
                    term_low in ((source_full_texts or {}).get(i) or s.get("clean_text") or "").lower()
                    for i, s in by_idx.items()
                )
                if not in_any_source:
                    violations.append(f"abstract_overreach_on_[{abstract_indices[0]}]:unattributed '{m_over.group(0)}'")

    repaired: list[dict] = []
    verified_hits = 0
    for r in receipts or []:
        if not isinstance(r, dict):
            continue
        idx = int(r.get("idx", -1))
        src = by_idx.get(idx)
        if not src:
            continue
        state = AccessState(src.get("access_state") or "OPEN_FULL_TEXT")
        tier = int(src.get("tier", 3))
        contract = EpistemicContract.for_state(state, is_public_institution=(tier == 1))

        quote = str(r.get("quote") or "").strip()
        full_haystack = (source_full_texts or {}).get(idx) or src.get("clean_text") or src.get("text") or ""

        max_chars = contract.max_verbatim_chars
        if tier in (2, 3) and len(full_haystack) > 400:
            max_chars = min(max_chars, max(90, int(len(full_haystack) * 0.15)))

        if len(quote) > max_chars:
            violations.append(f"quote_exceeds_cap_on_[{idx}]:{len(quote)}>{max_chars}")
            # Prefer trimming at a complete sentence boundary before falling back to word boundary without dangling conjunctions
            prefix = quote[:max_chars]
            sent_matches = list(re.finditer(r"[.!?](?:\s|$)", prefix))
            if sent_matches and sent_matches[-1].end() >= 42:
                quote = prefix[: sent_matches[-1].end()].strip()
            else:
                trimmed = quote[: max_chars - 1].rsplit(" ", 1)[0].rstrip(",;:")
                quote = re.sub(
                    r"\s+\b(?:and|or|but|of|to|in|for|with|by|from|as|at|on|the|a|an|that|which|who)\s*$",
                    "",
                    trimmed,
                    flags=re.I,
                ).strip()

        norm_q = normalize_for_grounding(quote)
        norm_src = normalize_for_grounding(full_haystack)
        if norm_q and len(norm_q) >= 16 and norm_q in norm_src:
            verified_hits += 1
            repaired.append(
                {
                    "idx": idx,
                    "quote": quote,
                    "source_name": src.get("source_name", ""),
                    "pedigree": src.get("pedigree", ""),
                    "url": src.get("url", ""),
                    "access_state": state.value,
                    "ui_icon": contract.ui_icon.value,
                    "has_paywall": contract.has_paywall,
                    "verified": True,
                }
            )
        else:
            violations.append(f"unverified_quote_on_[{idx}]")

    return EpistemicAuditReport(
        passed=(len(violations) == 0),
        violations=violations,
        verified_receipt_count=verified_hits,
        repaired_receipts=repaired,
    )
