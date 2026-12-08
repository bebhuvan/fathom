"""
Core domain models and epistemic provenance contracts for Fathom.

Crucial invariant: Downstream synthesis MUST know whether Fathom actually ingested
the full PDF / full essay vs. only an abstract or paywalled teaser, so models
never hallucinate methodology, regressions, or hidden conclusions.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum


class SourceStatus(StrEnum):
    """Operational lifecycle status of a curated source in `data/sources.json`."""

    ACTIVE = "active"
    DEGRADED = "degraded"
    DORMANT = "dormant"
    RETIRED = "retired"


class SourceSpeed(StrEnum):
    """Three-speed temporal taxonomy aligned to the public site + link radar."""

    FAST = "fast"                    # Speed 1: What's new · A minute (`stream.json`)
    SLOW_READ = "slow_read"          # Speed 2A: Worth the time · Long reads (`opening_lines`)
    SLOW_RESEARCH = "slow_research"  # Speed 2B: Worth the time · Research nobody covered (`unheard`)
    DEEP = "deep"                    # Speed 3: All the way down · Twenty minutes (`soundings`)
    RADAR = "radar"                  # Outbound-link convergence radar only (never prose)


class SourceFormatKind(StrEnum):
    """Granular editorial format of a source's primary output."""

    NEWS_WIRE = "news_wire"
    BEAT_NEWS = "beat_news"
    INSTITUTIONAL_NOTICE = "institutional_notice"
    ANALYST_DISPATCH = "analyst_dispatch"
    OP_ED_WIRE = "op_ed_wire"
    LONG_ESSAY = "long_essay"
    MAGAZINE_FEATURE = "magazine_feature"
    PEER_REVIEWED_JOURNAL = "peer_reviewed_journal"
    WORKING_PAPER = "working_paper"
    PREPRINT = "preprint"
    THINK_TANK_BRIEF = "think_tank_brief"
    GOV_POLICY_BRIEF = "gov_policy_brief"
    CENTRAL_BANK_RESEARCH = "central_bank_research"
    EMPIRICAL_REPORT = "empirical_report"
    RADAR = "radar"


class IngestKind(StrEnum):
    """Transport adapter used to ingest a source."""

    RSS = "rss"
    OPENALEX = "openalex"
    WORLDBANK_WDS = "worldbank_wds"
    WORLDBANK_OKR_JSON = "worldbank_okr_json"
    WP_JSON = "wp_json"
    EMAIL_DROP = "email_drop"


class AccessState(StrEnum):
    """User-facing and compiler-enforced access/paywall status of a source item."""

    OPEN_FULL_PDF = "OPEN_FULL_PDF"          # Full PDF verified (%PDF), parsed into text/tables
    OPEN_FULL_TEXT = "OPEN_FULL_TEXT"        # Complete open HTML/RSS essay or speech
    ABSTRACT_ONLY = "ABSTRACT_ONLY"          # Academic/think-tank abstract only; full PDF unavailable/blocked
    PAYWALLED_PREVIEW = "PAYWALLED_PREVIEW"  # Subscriber-gated post or truncated preview cliff
    STUB_OR_NOISE = "STUB_OR_NOISE"          # Bare announcement, roundup link dump, or administrative notice


class EvidenceDepth(StrEnum):
    """What level of empirical claims an LLM is permitted to make from this item."""

    FULL_DOCUMENT = "FULL_DOCUMENT"          # May cite methodology, tables, caveats, full argument
    ABSTRACT_LOCKED = "ABSTRACT_LOCKED"      # Strictly locked to abstract sentences; forbid inventing methodology/tables
    PREVIEW_LOCKED = "PREVIEW_LOCKED"        # Locked to public preview (<=160 char quote); forbid extrapolating past cliff
    METADATA_ONLY = "METADATA_ONLY"          # Convergence count / link citation only; zero prose synthesis


class UIBadgeIcon(StrEnum):
    """Standardized icon markers exposed to Astro frontend."""

    PDF_VERIFIED = "pdf-verified"    # Full paper PDF ingested & verified
    OPEN_ARTICLE = "open-article"    # Full open essay/bulletin
    ABSTRACT_ONLY = "abstract-only"  # Abstract-only badge (no full PDF)
    PAYWALL_LOCK = "paywall-lock"    # Paywall lock icon for gated newsletters/articles
    NONE = "none"


@dataclass(frozen=True)
class EpistemicContract:
    access_state: AccessState
    evidence_depth: EvidenceDepth
    ui_icon: UIBadgeIcon
    ui_label: str
    has_paywall: bool
    max_verbatim_chars: int
    allow_solo_sounding: bool
    llm_envelope_warning: str

    @classmethod
    def for_state(cls, state: AccessState, is_public_institution: bool = False) -> "EpistemicContract":
        if state == AccessState.OPEN_FULL_PDF:
            return cls(
                access_state=state,
                evidence_depth=EvidenceDepth.FULL_DOCUMENT,
                ui_icon=UIBadgeIcon.PDF_VERIFIED,
                ui_label="Full PDF Verified",
                has_paywall=False,
                max_verbatim_chars=280,
                allow_solo_sounding=True,
                llm_envelope_warning="[EVIDENCE_DEPTH=FULL_PDF_VERIFIED: Full paper text and extracted tables available.]",
            )
        if state == AccessState.OPEN_FULL_TEXT:
            return cls(
                access_state=state,
                evidence_depth=EvidenceDepth.FULL_DOCUMENT,
                ui_icon=UIBadgeIcon.OPEN_ARTICLE,
                ui_label="Open Full Text",
                has_paywall=False,
                max_verbatim_chars=280 if is_public_institution else 240,
                allow_solo_sounding=is_public_institution,
                llm_envelope_warning=(
                    "[EVIDENCE_DEPTH=OPEN_FULL_TEXT: Full article ingested. "
                    + (
                        "Institutional public document.]"
                        if is_public_institution
                        else "Independent writer: highlight core tension without exhausting step-by-step walkthrough.]"
                    )
                ),
            )
        if state == AccessState.ABSTRACT_ONLY:
            return cls(
                access_state=state,
                evidence_depth=EvidenceDepth.ABSTRACT_LOCKED,
                ui_icon=UIBadgeIcon.ABSTRACT_ONLY,
                ui_label="Abstract Only",
                has_paywall=False,
                max_verbatim_chars=240,
                allow_solo_sounding=False,
                llm_envelope_warning=(
                    "[EVIDENCE_DEPTH=ABSTRACT_ONLY — FULL PDF NOT INGESTED: "
                    "You ONLY have the official abstract. NEVER claim knowledge of internal regression tables, "
                    "identification strategies, sample caveats, or appendix results not literally stated in this abstract.]"
                ),
            )
        if state == AccessState.PAYWALLED_PREVIEW:
            return cls(
                access_state=state,
                evidence_depth=EvidenceDepth.PREVIEW_LOCKED,
                ui_icon=UIBadgeIcon.PAYWALL_LOCK,
                ui_label="Subscriber Paywall",
                has_paywall=True,
                max_verbatim_chars=160,
                allow_solo_sounding=False,
                llm_envelope_warning=(
                    "[EVIDENCE_DEPTH=PAYWALLED_PREVIEW: Subscriber-locked source; only public preview ingested. "
                    "NEVER guess or extrapolate arguments behind the paywall, keep quotes <=160 chars, and pair with open sources.]"
                ),
            )
        return cls(
            access_state=AccessState.STUB_OR_NOISE,
            evidence_depth=EvidenceDepth.METADATA_ONLY,
            ui_icon=UIBadgeIcon.NONE,
            ui_label="Stub / Notice",
            has_paywall=False,
            max_verbatim_chars=0,
            allow_solo_sounding=False,
            llm_envelope_warning="[METADATA_ONLY: Do not synthesize prose from this stub.]",
        )


@dataclass
class DocumentChunk:
    item_id: str
    chunk_index: int
    section_kind: str  # 'abstract' | 'intro' | 'findings' | 'table_md' | 'conclusion' | 'body'
    page_start: int | None
    page_end: int | None
    extraction_method: str  # 'rss_html' | 'pdftotext' | 'paddleocr' | 'nano_omni_vlm' | 'super_vl_vlm' | 'openalex_abstract'
    text: str


@dataclass
class AccessVerdict:
    item_id: str
    access_state: AccessState
    has_paywall: bool
    paywall_prob: float
    is_satire_or_fiction: bool
    satire_prob: float
    classifier_model: str
    calibrated_by: str | None = None
    reason: str = ""


@dataclass
class PDFResolutionResult:
    resolved: bool
    pdf_url: str = ""
    local_pdf_path: str = ""
    resolution_source: str = ""  # 'direct_institutional' | 'openalex_oa' | 'unpaywall' | 'none'
    failure_reason: str = ""     # 'waf_403' | 'closed_access' | 'not_pdf' | 'timeout' | ''
    page_count: int = 0
    extracted_chars: int = 0
    ocr_pages_used: int = 0
    vlm_table_pages_used: int = 0
    chunks: list[DocumentChunk] = field(default_factory=list)
