"""
Recency-Gated Hybrid Packet Assembler, Inter-Edition Novelty Gate, Outbound Convergence
(including Microblog Radar & Converged Packet Seeding), On-Demand Candidate PDF Waterfall,
& Genuine Long-Form Essay Selector.
"""

from __future__ import annotations

from collections import defaultdict
import hashlib
import json
import re
import sqlite3
import time
import urllib.parse

from fathom.config import FathomConfig
from fathom.db import unpack_vector_f32
from fathom.guards.epistemic_guard import validate_packet_eligibility
from fathom.ingest.openalex import OpenAlexClient
from fathom.ingest.pdf_waterfall import upgrade_candidate_item_pdf
from fathom.llm.decisions import PROMO_OR_ROUNDUP_RE, DecisionJudge
from fathom.llm.registry import EMBED_PRIMARY_MODEL
from fathom.llm.router import NIMRouter, cosine_similarity
from fathom.models import AccessState, DocumentChunk

CROSSPOST_TITLE_RE = re.compile(
    r"(?:^\s*\(?(?:partial[- ])?crosspost\)?[:\s—–-]|\bcrosspost:\s+|^\s*repost:\s+)",
    re.I,
)

NON_ESSAY_OPENING_RE = re.compile(
    r"(?:^\[ainews\]|\b(?:open\s+thread|weekly\s+roundup|daily\s+digest|friday\s+links|assorted\s+links|"
    r"reading\s+list|year\s+in\s+illustration|episode\s+transcript|podcast\s+episode|"
    r"listen\s+(?:now|and\s+watch)|watch\s+on\s+youtube|(?:partial[- ])?crosspost)\b)",
    re.I,
)

EVERGREEN_SKIP_HOSTS = (
    "wikipedia.org",
    "wikimedia.org",
    "wiktionary.org",
    "youtube.com",
    "youtu.be",
    "open.spotify.com",
    "podcasts.apple.com",
    "amazon.com",
    "amzn.to",
    "goodreads.com",
    "archive.org",
)

OLD_PREPRINT_RE = re.compile(r"arxiv\.org/(?:abs|pdf)/(?:0\d|1\d|2[0-4])\d{2}\.", re.I)


def _source_family_key(source_id: str) -> str:
    sid = str(source_id or "")
    for pref in ("repec-nep-", "arxiv-", "rbi-", "fed-", "economist-", "ft-"):
        if sid.startswith(pref):
            return pref.rstrip("-")
    return sid


def _normalize_shared_link_key(url: str) -> str:
    try:
        p = urllib.parse.urlsplit((url or "").strip())
    except Exception:
        return ""
    if p.scheme not in ("http", "https") or not p.netloc:
        return ""
    host = p.netloc.lower().lstrip("www.")
    path = p.path.rstrip("/")
    if not path or len(path) < 4:
        return ""
    if any(host == h or host.endswith(f".{h}") for h in EVERGREEN_SKIP_HOSTS):
        return ""
    if host in (
        "twitter.com",
        "x.com",
        "bsky.app",
        "mastodon.social",
        "news.ycombinator.com",
        "techmeme.com",
        "mediagazer.com",
        "linkedin.com",
        "facebook.com",
        "substack.com",
        "news.google.com",
    ):
        return ""
    if "google.com" in host and path.startswith("/preferences"):
        return ""
    if OLD_PREPRINT_RE.search(url):
        return ""
    return f"{host}{path}"


_TITLE_STOPWORDS = {
    "crosspost", "partial", "the", "and", "for", "with", "from", "that", "this",
    "into", "over", "under", "about", "address", "remarks", "speech", "lecture",
}


def _title_tokens(t: str) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9]{3,}", (t or "").lower()) if w not in _TITLE_STOPWORDS}


def _title_token_jaccard(t1: str, t2: str) -> float:
    w1, w2 = _title_tokens(t1), _title_tokens(t2)
    if not w1 or not w2:
        return 0.0
    return len(w1 & w2) / max(1, len(w1 | w2))


def _title_containment(t1: str, t2: str) -> float:
    """Asymmetric containment `|A ∩ B| / min(|A|, |B|)` catching reposts with appended speaker/venue suffixes."""
    w1, w2 = _title_tokens(t1), _title_tokens(t2)
    shortest = min(len(w1), len(w2))
    if shortest < 5:
        return 0.0
    return len(w1 & w2) / shortest


def _is_syndicated_duplicate_pair(a: dict, b: dict, raw_cos: float) -> bool:
    if raw_cos >= 0.88:
        return True
    if _title_token_jaccard(a.get("title", ""), b.get("title", "")) >= 0.72:
        return True
    if _title_containment(a.get("title", ""), b.get("title", "")) >= 0.82 and raw_cos >= 0.55:
        return True
    if a.get("pedigree") == "CENTRAL_BANK" and b.get("pedigree") == "CENTRAL_BANK" and raw_cos >= 0.75:
        return True
    return False


def _resonance_score(a: dict, b: dict, raw_cos: float) -> float:
    """
    Inverted-U semantic resonance curve (`Relevance × PerspectiveDistance`):
      - Peaks around `0.48..0.68` across distinct pedigrees (`WORKING_PAPER` + `INDIE_ESSAY`, etc.)
      - Tapers above `0.70` and penalizes same-pedigree near-echoes (`raw_cos >= 0.74`) so mirror rewrites
        never outrank genuine cross-perspective collisions.
    """
    if raw_cos <= 0.68:
        base = raw_cos
    else:
        base = 0.68 - (raw_cos - 0.68) * 0.45
    if a.get("pedigree") == b.get("pedigree") and raw_cos >= 0.74:
        base -= 0.16
    elif a.get("pedigree") != b.get("pedigree") and 0.42 <= raw_cos <= 0.72:
        base += 0.045
    return base


def _load_chunks_for_item(conn: sqlite3.Connection, item_id: str) -> list[DocumentChunk]:
    rows = conn.execute(
        """
        SELECT chunk_index, section_kind, page_start, page_end, extraction_method, text
        FROM document_chunks
        WHERE item_id = ?
        ORDER BY chunk_index ASC
        """,
        (item_id,),
    ).fetchall()
    return [
        DocumentChunk(
            item_id=item_id,
            chunk_index=int(r["chunk_index"]),
            section_kind=str(r["section_kind"]),
            page_start=r["page_start"],
            page_end=r["page_end"],
            extraction_method=str(r["extraction_method"]),
            text=str(r["text"]),
        )
        for r in rows
    ]


def _load_prior_published_exclusions(
    conn: sqlite3.Connection,
    config: FathomConfig,
    *,
    current_edition_slug: str | None = None,
) -> tuple[set[str], set[str], list[list[float]]]:
    """
    Collect `(prior_packet_ids, prior_item_ids, prior_leaf_vectors)` across all earlier editions
    (`edition_slug != current_edition_slug`) so Fathom never repeats yesterday's Soundings,
    Unheard papers, or Opening Lines.
    """
    today_slug = current_edition_slug or time.strftime("edition-%Y-%m-%d", time.gmtime())
    prior_packet_ids: set[str] = set()
    prior_item_ids: set[str] = set()
    prior_hashes: set[str] = set()

    try:
        rows = conn.execute(
            "SELECT packet_id, leaf_json FROM published_leaves WHERE edition_slug != ?",
            (today_slug,),
        ).fetchall()
        for r in rows:
            prior_packet_ids.add(str(r["packet_id"]))
            try:
                leaf = json.loads(r["leaf_json"] or "{}")
                for src in leaf.get("sources") or []:
                    if src.get("item_id"):
                        prior_item_ids.add(str(src["item_id"]))
            except Exception:
                pass

        acc_rows = conn.execute(
            """
            SELECT object_kind, object_key
            FROM accession_ledger
            WHERE edition_slug != ? AND object_kind IN ('SOUNDING', 'UNHEARD', 'OPENING_LINE', 'DEACCESSIONED')
            """,
            (today_slug,),
        ).fetchall()
        for r in acc_rows:
            kind = str(r["object_kind"])
            key = str(r["object_key"])
            if kind in ("SOUNDING", "DEACCESSIONED"):
                prior_packet_ids.add(key)
            else:
                prior_item_ids.add(key)
    except sqlite3.OperationalError:
        pass

    # Also check archived edition JSONs on disk for complete safety
    ed_dir = config.site_cache_dir / "editions"
    if ed_dir.exists():
        for p in ed_dir.glob("edition-*.json"):
            if p.stem == today_slug:
                continue
            try:
                ed = json.loads(p.read_text(encoding="utf-8"))
            except Exception:
                continue
            for s in ed.get("soundings") or []:
                if s.get("packet_id"):
                    prior_packet_ids.add(str(s["packet_id"]))
                for src in s.get("sources") or []:
                    if src.get("item_id"):
                        prior_item_ids.add(str(src["item_id"]))
            for u in ed.get("unheard") or []:
                if u.get("item_id"):
                    prior_item_ids.add(str(u["item_id"]))
            for ol in ed.get("opening_lines") or []:
                if ol.get("item_id"):
                    prior_item_ids.add(str(ol["item_id"]))

    prior_vecs: list[list[float]] = []
    if prior_item_ids:
        id_list = list(prior_item_ids)[:300]
        ph = ",".join("?" for _ in id_list)
        try:
            h_rows = conn.execute(f"SELECT content_hash FROM items WHERE id IN ({ph})", tuple(id_list)).fetchall()
            prior_hashes = {str(r[0]) for r in h_rows if r[0]}
            if prior_hashes:
                h_list = list(prior_hashes)[:300]
                ph2 = ",".join("?" for _ in h_list)
                v_rows = conn.execute(
                    f"SELECT vector_blob FROM embeddings_cache WHERE model = ? AND content_hash IN ({ph2}) AND vector_blob IS NOT NULL",
                    (EMBED_PRIMARY_MODEL, *h_list),
                ).fetchall()
                prior_vecs = [list(unpack_vector_f32(bytes(r[0]))) for r in v_rows if r[0]]
        except sqlite3.OperationalError:
            prior_vecs = []

    return prior_packet_ids, prior_item_ids, prior_vecs


def compute_outbound_convergence(
    all_items: list[dict],
    radar_items: list[dict] | None = None,
    limit: int = 12,
    *,
    now_ts: int | None = None,
    window_days: int = 14,
) -> list[dict]:
    """
    Compute deduplicated, recency-gated outbound-link convergence across curated feeds & radar.
    """
    ref_now = now_ts or int(time.time())
    max_age = window_days * 86400
    citations: dict[str, dict[str, dict]] = defaultdict(dict)
    canonical_display_url: dict[str, str] = {}

    combined = list(all_items) + list(radar_items or [])
    for it in combined:
        pub_ts = int(it.get("published_ts") or 0)
        if pub_ts > 0 and (ref_now - pub_ts) > max_age:
            continue
        if CROSSPOST_TITLE_RE.search(str(it.get("title") or "")):
            continue
        src_id = str(it["source_id"])
        cand_ext_links = list(it.get("outbound_links") or [])
        if it.get("pedigree") == "MICROBLOG_RADAR" and it.get("url"):
            cand_ext_links.append(str(it["url"]))
        for ext_u in cand_ext_links:
            norm_key = _normalize_shared_link_key(ext_u)
            if not norm_key:
                continue
            canonical_display_url.setdefault(norm_key, ext_u)
            if src_id not in citations[norm_key]:
                citations[norm_key][src_id] = {
                    "source_id": src_id,
                    "source_name": it["source_name"],
                    "pedigree": it.get("pedigree", ""),
                    "post_title": it["title"],
                    "post_url": it["url"],
                    "ui_icon": it.get("ui_icon", "open-article"),
                    "item_id": it.get("id", ""),
                }

    converged = []
    for norm_key, by_src in citations.items():
        if len(by_src) < 2:
            continue
        ext_url = canonical_display_url[norm_key]
        host = urllib.parse.urlsplit(ext_url).netloc.lower().lstrip("www.")
        cites = list(by_src.values())
        converged.append(
            {
                "external_url": ext_url,
                "normalized_key": norm_key,
                "host": host,
                "distinct_source_count": len(by_src),
                "cited_by": cites[:6],
            }
        )
    converged.sort(key=lambda x: x["distinct_source_count"], reverse=True)
    return converged[:limit]


def _topic_bucket(beat: str, title: str = "", text_head: str = "") -> str:
    sample = f"{title} {text_head[:500]}".lower()
    if any(
        k in sample
        for k in ("openai", "anthropic", "claude", "llm", "nvidia", "jensen huang", "h100", "blackwell", "artificial intelligence", "open-weight", "coding agent")
    ):
        return "ai-tech"
    b = (beat or "").lower()
    if any(k in b for k in ("ai", "tech", "semi")):
        return "ai-tech"
    if "india" in b or any(k in sample for k in ("india", "rbi", "rupee", "mumbai")):
        return "india"
    if any(k in b for k in ("energy", "mineral", "climate")):
        return "energy-minerals"
    if any(k in b for k in ("geo", "china", "defense", "trade", "chokepoint")):
        return "geopolitics-trade"
    if any(k in b for k in ("bio", "science", "math")):
        return "science-bio"
    if any(k in b for k in ("history", "state-capacity", "law")):
        return "history-institutions"
    if any(k in b for k in ("demograph", "society", "psych")):
        return "society-demography"
    if any(k in b for k in ("macro", "econ", "finance", "central", "dev")):
        return "macro-econ"
    return b or "general"


def load_factual_pool(
    conn: sqlite3.Connection,
    config: FathomConfig,
    now_ts: int | None = None,
    *,
    router: NIMRouter | None = None,
    exclude_item_ids: set[str] | None = None,
) -> tuple[list[dict], list[dict], list[dict]]:
    """
    Returns `(recent_pool, all_factual_prose_items, recent_radar_items)`.
    Hard invariant: `MICROBLOG_RADAR` items NEVER enter `recent_pool` or `all_factual_prose_items`.
    """
    now = now_ts or int(time.time())
    max_age_sec = config.soundings_max_age_days * 86400
    excluded = exclude_item_ids or set()

    rows = conn.execute(
        """
        SELECT i.id, i.source_id, i.title, i.url, i.canonical_url, i.doi,
               i.published_at, i.published_ts, i.clean_text, i.char_len, i.numeric_density,
               i.outbound_links_json, i.content_hash, i.access_state, i.evidence_depth,
               i.has_paywall, i.paywall_prob, i.ui_icon, i.pdf_url, i.pdf_page_count, i.pdf_status,
               s.name AS source_name, s.tier, s.pedigree, s.region, s.beat,
               COALESCE(s.primary_speed, 'slow_read') AS primary_speed,
               COALESCE(s.eligible_speeds_json, '["fast","slow_read","deep"]') AS eligible_speeds_json,
               COALESCE(s.format_kind, 'analyst_dispatch') AS format_kind,
               COALESCE(s.status, 'active') AS source_status
        FROM items i
        JOIN sources s ON i.source_id = s.id
        WHERE i.noise_filtered = 0 AND i.is_satire = 0
          AND s.pedigree != 'MICROBLOG_RADAR'
          AND COALESCE(s.status, 'active') NOT IN ('dormant', 'retired')
        ORDER BY i.published_ts DESC, i.char_len DESC
        """
    ).fetchall()

    all_factual: list[dict] = []
    for r in rows:
        pub_ts = int(r["published_ts"] or 0)
        is_recent = (pub_ts > 0) and ((now - pub_ts) <= max_age_sec)
        try:
            elig_speeds = json.loads(r["eligible_speeds_json"] or '["fast","slow_read","deep"]')
            if not isinstance(elig_speeds, list):
                elig_speeds = ["fast", "slow_read", "deep"]
        except Exception:
            elig_speeds = ["fast", "slow_read", "deep"]
        all_factual.append(
            {
                "id": str(r["id"]),
                "source_id": str(r["source_id"]),
                "source_name": str(r["source_name"]),
                "tier": int(r["tier"]),
                "pedigree": str(r["pedigree"]),
                "region": str(r["region"]),
                "beat": str(r["beat"]),
                "primary_speed": str(r["primary_speed"]),
                "eligible_speeds": [str(sp) for sp in elig_speeds],
                "format_kind": str(r["format_kind"]),
                "source_status": str(r["source_status"]),
                "title": str(r["title"]),
                "url": str(r["url"]),
                "canonical_url": str(r["canonical_url"]),
                "doi": str(r["doi"] or ""),
                "published_at": str(r["published_at"]),
                "published_ts": pub_ts,
                "is_recent": is_recent,
                "clean_text": str(r["clean_text"]),
                "char_len": int(r["char_len"]),
                "numeric_density": float(r["numeric_density"]),
                "outbound_links": json.loads(r["outbound_links_json"] or "[]"),
                "content_hash": str(r["content_hash"]),
                "access_state": str(r["access_state"]),
                "evidence_depth": str(r["evidence_depth"]),
                "has_paywall": bool(r["has_paywall"]),
                "paywall_prob": float(r["paywall_prob"]),
                "ui_icon": str(r["ui_icon"]),
                "pdf_url": str(r["pdf_url"] or ""),
                "pdf_page_count": int(r["pdf_page_count"] or 0),
                "pdf_status": str(r["pdf_status"] or ""),
            }
        )

    radar_rows = conn.execute(
        """
        SELECT i.id, i.source_id, i.title, i.url, i.outbound_links_json, i.published_ts,
               s.name AS source_name, s.pedigree
        FROM items i
        JOIN sources s ON i.source_id = s.id
        WHERE s.pedigree = 'MICROBLOG_RADAR'
        ORDER BY i.published_ts DESC
        LIMIT 250
        """
    ).fetchall()
    radar_items = [
        {
            "id": str(r["id"]),
            "source_id": str(r["source_id"]),
            "source_name": str(r["source_name"]),
            "pedigree": str(r["pedigree"]),
            "title": str(r["title"]),
            "url": str(r["url"]),
            "published_ts": int(r["published_ts"] or 0),
            "outbound_links": json.loads(r["outbound_links_json"] or "[]"),
            "ui_icon": "none",
        }
        for r in radar_rows
        if (now - int(r["published_ts"] or 0)) <= max_age_sec
    ]

    recent_candidates = [
        it
        for it in all_factual
        if it["is_recent"]
        and it["id"] not in excluded
        and not CROSSPOST_TITLE_RE.search(it["title"])
    ]
    # Pre-balance per source before LLM batch scoring so MiniMax's call budget covers the diverse frontier!
    pre_by_src: dict[str, list[dict]] = defaultdict(list)
    for it in recent_candidates:
        pre_by_src[it["source_id"]].append(it)
    balanced_for_judge: list[dict] = []
    for _, s_list in pre_by_src.items():
        s_list.sort(
            key=lambda x: (
                (1 if x["access_state"] == AccessState.OPEN_FULL_PDF.value else 0),
                x["published_ts"],
                min(x["char_len"], 10000),
            ),
            reverse=True,
        )
        cap = 4 if s_list and s_list[0].get("pedigree") in ("WORKING_PAPER", "ACADEMIC_JOURNAL") else 2
        balanced_for_judge.extend(s_list[:cap])
    balanced_for_judge.sort(key=lambda x: x["published_ts"], reverse=True)

    judge = DecisionJudge(conn, router=router)
    scores_by_id = judge.score_pool(balanced_for_judge, max_live_calls=22 if router else 0)

    by_src: dict[str, list[dict]] = defaultdict(list)
    for it in balanced_for_judge:
        sc = scores_by_id.get(it["id"])
        if sc and sc.is_promo_or_roundup_prob >= 0.55:
            continue
        if sc:
            it["information_gain"] = sc.information_gain
            it["catalogue_class"] = sc.primary_class
            it["secondary_classes"] = sc.secondary_classes
            it["half_life"] = sc.half_life
        by_src[it["source_id"]].append(it)

    # Balance across source families (`repec-nep-*`, `arxiv-*`, `rbi-*`, `economist-*`) so firehoses never crowd out indie blogs
    per_src_trimmed: list[dict] = []
    for _, s_items in by_src.items():
        s_items.sort(
            key=lambda x: (
                float(x.get("information_gain", 1.4)) * 1.2
                + (0.55 if x["access_state"] == AccessState.OPEN_FULL_PDF.value else 0.0)
            ),
            reverse=True,
        )
        src_cap = 5 if s_items and s_items[0].get("pedigree") in ("WORKING_PAPER", "ACADEMIC_JOURNAL") else 3
        per_src_trimmed.extend(s_items[:src_cap])

    per_src_trimmed.sort(
        key=lambda x: (
            float(x.get("information_gain", 1.4))
            + (0.45 if x["access_state"] == AccessState.OPEN_FULL_PDF.value else 0.0)
            + (0.15 if x["access_state"] == AccessState.OPEN_FULL_TEXT.value else 0.0)
            + min(x["char_len"], 8000) / 32000.0
        ),
        reverse=True,
    )

    recent_pool: list[dict] = []
    family_counts: dict[str, int] = defaultdict(int)
    tier_counts: dict[int, int] = defaultdict(int)
    for it in per_src_trimmed:
        if len(recent_pool) >= 280:
            break
        fam = _source_family_key(it["source_id"])
        fam_cap = 12 if fam in ("repec-nep", "arxiv", "rbi", "fed", "economist") else 5 if it["tier"] == 1 else 3
        if family_counts[fam] >= fam_cap:
            continue
        if tier_counts[int(it["tier"])] >= (125 if int(it["tier"]) == 1 else 100):
            continue
        family_counts[fam] += 1
        tier_counts[int(it["tier"])] += 1
        recent_pool.append(it)

    return recent_pool, all_factual, radar_items


def _format_packet_member(conn: sqlite3.Connection, idx: int, m: dict) -> dict:
    chunks = (
        _load_chunks_for_item(conn, m["id"])
        if m.get("access_state") == AccessState.OPEN_FULL_PDF.value
        else []
    )
    return {
        "idx": idx,
        "item_id": m["id"],
        "source_id": m["source_id"],
        "source_name": m["source_name"],
        "tier": m["tier"],
        "pedigree": m["pedigree"],
        "region": m["region"],
        "beat": m["beat"],
        "title": m["title"],
        "url": m["url"],
        "doi": m.get("doi", ""),
        "published_at": m["published_at"],
        "access_state": m["access_state"],
        "evidence_depth": m["evidence_depth"],
        "has_paywall": m["has_paywall"],
        "paywall_prob": m["paywall_prob"],
        "ui_icon": m["ui_icon"],
        "pdf_url": m.get("pdf_url", ""),
        "pdf_page_count": m.get("pdf_page_count", 0),
        "char_len": int(m.get("char_len") or len(m.get("clean_text") or "")),
        "format_kind": str(m.get("format_kind") or ""),
        "primary_speed": str(m.get("primary_speed") or ""),
        "eligible_speeds": list(m.get("eligible_speeds") or []),
        "clean_text": m["clean_text"][:5500],
        "chunks": [
            {
                "chunk_index": c.chunk_index,
                "section_kind": c.section_kind,
                "page_start": c.page_start,
                "extraction_method": c.extraction_method,
                "text": c.text,
            }
            for c in chunks
        ],
    }


def _upgrade_shortlisted_pdfs(
    conn: sqlite3.Connection,
    recent_pool: list[dict],
    config: FathomConfig,
    router: NIMRouter | None,
    *,
    max_upgrades: int = 24,
) -> int:
    """
    Lazily resolve full PDFs for top shortlisted `ABSTRACT_ONLY` Tier-1 candidates across diverse sources
    (`arXiv`, `NBER`, `bioRxiv`, `medRxiv`, `PLOS`, `Fed`, `BIS`, `OpenAlex`, `RePEc`) before packet assembly.
    Only runs when live API keys are active so offline unit tests stay zero-network.
    """
    if router is None or not router.config.nvidia_api_key:
        return 0
    abstract_cands = [
        it
        for it in recent_pool
        if (it["tier"] == 1 or "slow_research" in (it.get("eligible_speeds") or []))
        and it["access_state"] == AccessState.ABSTRACT_ONLY.value
        and not str(it.get("pdf_status") or "").startswith(("waf_or_auth_", "pdf_too_sparse"))
    ]
    abstract_cands.sort(
        key=lambda x: (
            float(x.get("information_gain", 1.4))
            + min(x["numeric_density"], 10.0) * 0.12
        ),
        reverse=True,
    )
    oa_client = OpenAlexClient()
    resolved_cnt = 0
    tried_cnt = 0
    per_src_tried: dict[str, int] = defaultdict(int)
    for it in abstract_cands:
        if resolved_cnt >= max_upgrades or tried_cnt >= max_upgrades * 2:
            break
        fam = _source_family_key(it["source_id"])
        if per_src_tried[fam] >= 4:
            continue
        per_src_tried[fam] += 1
        tried_cnt += 1
        if upgrade_candidate_item_pdf(conn, it, config, openalex_client=oa_client, router=None):
            resolved_cnt += 1
    return resolved_cnt


def assemble_edition_candidates(
    conn: sqlite3.Connection,
    config: FathomConfig,
    router: NIMRouter,
    *,
    max_packets: int = 6,
    now_ts: int | None = None,
    edition_slug: str | None = None,
) -> dict:
    prior_pkt_ids, prior_item_ids, prior_leaf_vecs = _load_prior_published_exclusions(
        conn, config, current_edition_slug=edition_slug
    )
    recent_pool, all_factual, radar_items = load_factual_pool(
        conn, config, now_ts=now_ts, router=router, exclude_item_ids=prior_item_ids
    )
    _upgrade_shortlisted_pdfs(conn, recent_pool, config, router, max_upgrades=24)

    embed_pairs = [(it["content_hash"], f"{it['title']}\n\n{it['clean_text'][:1800]}") for it in recent_pool]
    hash_vecs = router.embed_passages(embed_pairs) if recent_pool else {}

    vecs: dict[str, list[float]] = {
        it["id"]: hash_vecs[it["content_hash"]]
        for it in recent_pool
        if it["content_hash"] in hash_vecs
    }
    embedded_items = [it for it in recent_pool if it["id"] in vecs]
    by_id = {it["id"]: it for it in embedded_items}

    # Build outbound shared-link index across recent embedded items + link radar so shared citations boost packets!
    radar_cited_keys: set[str] = set()
    for rit in radar_items or []:
        for ru in [rit.get("url", ""), *(rit.get("outbound_links") or [])]:
            rk = _normalize_shared_link_key(str(ru or ""))
            if rk:
                radar_cited_keys.add(rk)

    link_to_ids: dict[str, list[str]] = defaultdict(list)
    radar_backed_ids: set[str] = set()
    for it in embedded_items:
        own_k = _normalize_shared_link_key(it["url"])
        if own_k:
            link_to_ids[own_k].append(it["id"])
            if own_k in radar_cited_keys:
                radar_backed_ids.add(it["id"])
        for u in it.get("outbound_links") or []:
            nk = _normalize_shared_link_key(u)
            if nk:
                link_to_ids[nk].append(it["id"])
                if nk in radar_cited_keys:
                    radar_backed_ids.add(it["id"])

    shared_link_pairs: set[tuple[str, str]] = set()
    for _, ids in link_to_ids.items():
        if 2 <= len(ids) <= 12:
            for idx_a in range(len(ids)):
                for idx_b in range(idx_a + 1, len(ids)):
                    if ids[idx_a] != ids[idx_b]:
                        shared_link_pairs.add((ids[idx_a], ids[idx_b]))
                        shared_link_pairs.add((ids[idx_b], ids[idx_a]))

    # 1. Pairwise semantic + shared-citation + cross-tier resonance candidates (anchor must be FULL_DOCUMENT depth & deep-eligible!)
    anchor_candidates = []
    for i, a in enumerate(embedded_items):
        if a["access_state"] not in (AccessState.OPEN_FULL_PDF.value, AccessState.OPEN_FULL_TEXT.value):
            continue
        if "deep" not in (a.get("eligible_speeds") or ["deep"]):
            continue
        if a.get("pedigree") == "NEWS_WIRE" and a.get("format_kind") == "news_wire":
            continue
        if float(a.get("information_gain", 1.5)) < 1.30:
            continue
        va = vecs[a["id"]]
        if prior_leaf_vecs and max(cosine_similarity(va, pv) for pv in prior_leaf_vecs) >= 0.80:
            continue
        sims: list[tuple[float, dict, float, bool]] = []
        for j, b in enumerate(embedded_items):
            if i == j or b["source_id"] == a["source_id"]:
                continue
            if float(b.get("information_gain", 1.5)) < 1.15:
                continue
            if _source_family_key(a["source_id"]) == _source_family_key(b["source_id"]) and a["tier"] == 1 and b["tier"] == 1:
                continue
            raw_cos = cosine_similarity(va, vecs[b["id"]])
            # Block near-duplicate crossposts / syndicated copies from pretending to be independent sources!
            if _is_syndicated_duplicate_pair(a, b, raw_cos):
                continue
            shares_link = (a["id"], b["id"]) in shared_link_pairs
            bonus = 0.0
            if shares_link:
                bonus += 0.14
            if a["tier"] != b["tier"] and 1 in (a["tier"], b["tier"]):
                bonus += 0.065
            elif a["tier"] != b["tier"]:
                bonus += 0.035
            if a["access_state"] == AccessState.OPEN_FULL_PDF.value:
                bonus += 0.03
            res_val = _resonance_score(a, b, raw_cos)
            ig_pair = max(0.0, float(b.get("information_gain", 1.4)) - 1.3) * 0.08
            sims.append((res_val + bonus + ig_pair, b, raw_cos, shares_link))
        sims.sort(key=lambda x: x[0], reverse=True)
        if sims and (sims[0][2] >= 0.38 or sims[0][3]):
            top_score, top_match, _, top_shared = sims[0]
            cross_b = 0.075 if (a["tier"] != top_match["tier"] and 1 in (a["tier"], top_match["tier"])) else 0.0
            conv_b = 0.08 if top_shared else 0.0
            radar_b = 0.055 if (a["id"] in radar_backed_ids or top_match["id"] in radar_backed_ids) else 0.0
            ig_b = min(0.18, max(0.0, float(a.get("information_gain", 1.4)) - 1.3) * 0.14)
            anchor_candidates.append((top_score + cross_b + conv_b + radar_b + ig_b, a, sims[:8]))

    anchor_candidates.sort(key=lambda x: x[0], reverse=True)

    packets: list[dict] = []
    used_ids: set[str] = set()
    beat_counts: dict[str, int] = defaultdict(int)
    tier3_counts: dict[str, int] = defaultdict(int)

    for _, anchor, top_sims in anchor_candidates:
        if len(packets) >= max_packets:
            break
        if anchor["id"] in used_ids:
            continue
        bb = _topic_bucket(anchor["beat"], anchor["title"], anchor["clean_text"])
        if beat_counts[bb] >= 2:
            continue
        if anchor["tier"] == 3 and tier3_counts[anchor["source_id"]] >= 1:
            continue
        if any(cosine_similarity(vecs[anchor["id"]], p["centroid"]) >= 0.48 for p in packets):
            continue

        avail = [
            b
            for _, b, _, _ in top_sims
            if b["id"] not in used_ids and not (b["tier"] == 3 and tier3_counts[b["source_id"]] >= 1)
        ][:8]
        if not avail:
            continue

        q_txt = f"{anchor['title']}. {anchor['clean_text'][:1000]}"
        p_txts = [f"{c['title']}. {c['clean_text'][:1000]}" for c in avail]
        fallback_cos = [cosine_similarity(vecs[anchor["id"]], vecs[c["id"]]) * 4.0 - 2.2 for c in avail]
        ranked = router.rerank(q_txt, p_txts, fallback_scores=fallback_cos)

        companions: list[tuple[float, dict]] = []
        seen_pref = {_source_family_key(anchor["source_id"]) if anchor["tier"] == 1 else anchor["source_id"]}
        for orig_idx, logit in ranked:
            if len(companions) >= 3:
                break
            cand = avail[orig_idx]
            pref = _source_family_key(cand["source_id"]) if cand["tier"] == 1 else cand["source_id"]
            if pref in seen_pref:
                continue
            c_val = cosine_similarity(vecs[anchor["id"]], vecs[cand["id"]])
            if _is_syndicated_duplicate_pair(anchor, cand, c_val):
                continue
            if any(
                _is_syndicated_duplicate_pair(ec, cand, cosine_similarity(vecs[ec["id"]], vecs[cand["id"]]))
                for _, ec in companions
            ):
                continue
            shares_link = (anchor["id"], cand["id"]) in shared_link_pairs
            # Require genuine cross-encoder + embedding agreement (or shared citation + semantic fit)
            if (logit > -2.6 and c_val >= 0.36) or c_val >= 0.54 or (shares_link and c_val >= 0.30 and logit > -3.6):
                companions.append((logit, cand))
                seen_pref.add(pref)

        if not companions:
            continue

        members = [anchor] + [c for _, c in companions]
        pkt_hash = hashlib.sha256("|".join(sorted(m["id"] for m in members)).encode("utf-8")).hexdigest()[:10]
        pkt_id = f"pkt-{pkt_hash}"
        if pkt_id in prior_pkt_ids:
            continue

        dim = len(vecs[anchor["id"]])
        centroid = [sum(vecs[m["id"]][d] for m in members) / len(members) for d in range(dim)]
        if prior_leaf_vecs and max(cosine_similarity(centroid, pv) for pv in prior_leaf_vecs) >= 0.80:
            continue

        formatted_sources = [_format_packet_member(conn, idx, m) for idx, m in enumerate(members, 1)]
        ok_elig, _ = validate_packet_eligibility(formatted_sources)
        if not ok_elig:
            continue

        beat_counts[bb] += 1
        for m in members:
            used_ids.add(m["id"])
            if m["tier"] == 3:
                tier3_counts[m["source_id"]] += 1

        packets.append(
            {
                "packet_id": pkt_id,
                "kind": "multi_source",
                "anchor_title": anchor["title"],
                "beat": anchor["beat"],
                "india_linked": any(m["region"] == "india" for m in members),
                "cross_tier": len({m["tier"] for m in members}) > 1 and any(m["tier"] == 1 for m in members),
                "top_rerank_logit": round(companions[0][0], 3),
                "centroid": centroid,
                "sources": formatted_sources,
            }
        )

    # 2. Speed 2B: Worth the time — Research nobody covered (`Unheard` / journals, working papers, preprints, think-tank & gov briefs)
    procedural_notice_re = re.compile(
        r"\b(?:certificates?\s+of\s+authorisation|automated\s+teller\s+machines?|corrigendum|"
        r"tender\s+notice|auction\s+result|underwriting\s+auctions?|press\s+release:\s*auction|"
        r"variable\s+rate\s+(?:repo|reverse\s+repo)|liquidity\s+adjustment\s+facility|"
        r"call,\s*notice\s+and\s+term\s+money\s+markets|half\s+yearly\s+report\s+on\s+management\s+of\s+foreign\s+exchange|"
        r"master\s+direction\s*[–—-]\s*amendment|list\s+of\s+holidays|caution\s+advice|recruitment\s+for)\b",
        re.I,
    )
    def _is_preprint_item(it: dict) -> bool:
        return it.get("format_kind") == "preprint" or str(it.get("source_id") or "").startswith(("arxiv-", "biorxiv-", "medrxiv-"))

    def _is_research_eligible(it: dict) -> bool:
        if "slow_research" in (it.get("eligible_speeds") or []):
            return True
        return it["tier"] == 1 and it.get("pedigree") in (
            "WORKING_PAPER", "ACADEMIC_JOURNAL", "CENTRAL_BANK", "THINK_TANK", "PUBLIC_INSTITUTION"
        )

    research_unused = [
        it
        for it in embedded_items
        if _is_research_eligible(it)
        and it["id"] not in used_ids
        and it["id"] not in prior_item_ids
        and it["access_state"] in (AccessState.OPEN_FULL_PDF.value, AccessState.OPEN_FULL_TEXT.value)
        and (it["access_state"] == AccessState.OPEN_FULL_PDF.value or it["char_len"] >= 1100)
        and not procedural_notice_re.search(it["title"] or "")
    ]
    silence_ranked = []
    for p in research_unused:
        if prior_leaf_vecs and max(cosine_similarity(vecs[p["id"]], pv) for pv in prior_leaf_vecs) >= 0.82:
            continue
        is_prep = _is_preprint_item(p)
        # arXiv / bioRxiv / medRxiv gate: unreviewed preprints must have full PDF & high information_gain
        if is_prep and (p["access_state"] != AccessState.OPEN_FULL_PDF.value or float(p.get("information_gain", 1.5)) < 1.85):
            continue
        blog_sims = [cosine_similarity(vecs[p["id"]], vecs[b["id"]]) for b in embedded_items if b["tier"] in (2, 3)]
        max_bs = max(blog_sims) if blog_sims else 0.0
        pdf_bonus = 1.15 if p["access_state"] == AccessState.OPEN_FULL_PDF.value else 0.0
        # Modest preference for peer-reviewed journals / briefs over unreviewed preprints
        review_bonus = 0.28 if p.get("format_kind") in ("peer_reviewed_journal", "think_tank_brief", "gov_policy_brief") else 0.0
        s_score = (
            min(p["numeric_density"], 12.0) * 0.22
            + float(p.get("information_gain", 1.5)) * 0.45
            + (1.0 - max_bs) * 2.0
            + min(p["char_len"], 5000) / 2200.0
            + pdf_bonus
            + review_bonus
        )
        silence_ranked.append((s_score, max_bs, p))
    silence_ranked.sort(key=lambda x: x[0], reverse=True)

    if len(packets) < max_packets and silence_ranked:
        solo_cand = next(
            (
                (sc, mb, sp)
                for sc, mb, sp in silence_ranked
                if "deep" in (sp.get("eligible_speeds") or ["deep"]) and not _is_preprint_item(sp)
            ),
            None,
        )
        if solo_cand is not None:
            top_s_score, _, solo_p = solo_cand
            solo_hash = hashlib.sha256(solo_p["id"].encode("utf-8")).hexdigest()[:10]
            solo_pkt_id = f"pkt-{solo_hash}"
            if (
                solo_pkt_id not in prior_pkt_ids
                and (solo_p["access_state"] == AccessState.OPEN_FULL_PDF.value or top_s_score >= 3.6)
            ):
                solo_src = [_format_packet_member(conn, 1, solo_p)]
                if validate_packet_eligibility(solo_src)[0]:
                    used_ids.add(solo_p["id"])
                    packets.append(
                        {
                            "packet_id": solo_pkt_id,
                            "kind": "solo_primary_silence",
                            "anchor_title": solo_p["title"],
                            "beat": solo_p["beat"],
                            "india_linked": solo_p["region"] == "india",
                            "cross_tier": False,
                            "top_rerank_logit": 0.0,
                            "centroid": vecs[solo_p["id"]],
                            "sources": solo_src,
                        }
                    )
                    silence_ranked = [t for t in silence_ranked if t[2]["id"] != solo_p["id"]]

    paper_to_pulse = []
    per_src_p: dict[str, int] = defaultdict(int)
    per_fam_p: dict[str, int] = defaultdict(int)
    bio_sources = {
        "biorxiv-neuro",
        "medrxiv-epi",
        "oa-elife",
        "plos-bio",
        "plos-med",
        "plos-compbio",
        "oa-pnas",
        "sci-advances",
        "nature-comms",
        "oa-bmj",
    }
    bio_count = 0
    preprint_count = 0
    for s_score, max_bs, p in silence_ranked:
        if len(paper_to_pulse) >= 24:
            break
        if s_score < 2.6:
            continue
        sid = p["source_id"]
        fam = _source_family_key(sid)
        if p["id"] in used_ids or p["id"] in prior_item_ids:
            continue
        is_prep = _is_preprint_item(p)
        if is_prep and preprint_count >= 2:
            continue
        is_bio = sid in bio_sources
        if is_bio and (bio_count >= 2 or per_src_p[sid] >= 1):
            continue
        if per_src_p[sid] >= 2 or per_fam_p[fam] >= 2:
            continue
        per_src_p[sid] += 1
        per_fam_p[fam] += 1
        if is_bio:
            bio_count += 1
        if is_prep:
            preprint_count += 1
        used_ids.add(p["id"])
        paper_to_pulse.append(
            {
                **_format_packet_member(conn, 1, p),
                "silence_score": round(s_score, 3),
                "max_blog_overlap": round(max_bs, 3),
            }
        )

    # 3. Speed 2A: Opening Lines (Genuine Long-Form Essays & Magazine Features — <= 30d open essays)
    now_cutoff_sec = 30 * 86400
    ref_now = now_ts or int(time.time())
    indie_raw = [
        it
        for it in all_factual
        if "slow_read" in (it.get("eligible_speeds") or ["slow_read"])
        and it.get("pedigree") != "NEWS_WIRE"
        and not _is_preprint_item(it)
        and it["id"] not in used_ids
        and it["id"] not in prior_item_ids
        and it["access_state"] == AccessState.OPEN_FULL_TEXT.value
        and it["char_len"] >= 3200
        and it["published_ts"] > 0
        and (ref_now - it["published_ts"]) <= now_cutoff_sec
        and it["source_id"] not in {"sub-theindiacable", "medianama"}
        and (len(it["outbound_links"]) / max(1.0, it["char_len"] / 1000.0)) <= 3.2
        and not CROSSPOST_TITLE_RE.search(it["title"])
        and not NON_ESSAY_OPENING_RE.search(f"{it['title']}\n{it['clean_text'][:500]}")
        and not PROMO_OR_ROUNDUP_RE.search(it["title"])
    ]
    # Diversify pre-filter per source (`<= 2` per writer) so one prolific daily newsletter doesn't monopolize candidate slots
    by_indie_src: dict[str, list[dict]] = defaultdict(list)
    for it in indie_raw:
        by_indie_src[it["source_id"]].append(it)
    indie_candidates: list[dict] = []
    for _, s_list in by_indie_src.items():
        s_list.sort(key=lambda x: x["published_ts"], reverse=True)
        indie_candidates.extend(s_list[:1])
    indie_candidates.sort(key=lambda x: (x["published_ts"], x["char_len"]), reverse=True)
    indie_candidates = indie_candidates[:180]

    indie_judge = DecisionJudge(conn, router=router)
    indie_scores = indie_judge.score_pool(indie_candidates, max_live_calls=20)
    indie_pool = [
        it
        for it in indie_candidates
        if it["id"] in indie_scores
        and indie_scores[it["id"]].is_promo_or_roundup_prob < 0.45
        and indie_scores[it["id"]].information_gain >= 1.45
        and indie_scores[it["id"]].half_life in ("lindy", "arc")
    ]
    indie_pool.sort(
        key=lambda x: (
            indie_scores[x["id"]].information_gain * 2.2
            + (0.55 if indie_scores[x["id"]].half_life == "lindy" else 0.0)
            + (0.45 if x["pedigree"] in ("INDIE_ESSAY", "INDIE_BLOG") else 0.0)
            + min(x["char_len"], 16000) / 8000.0
            + min(x["numeric_density"], 10.0) * 0.12
        ),
        reverse=True,
    )
    indie_long_reads = []
    seen_i_src: set[str] = set()
    domain_i_counts: dict[str, int] = defaultdict(int)
    for it in indie_pool:
        if len(indie_long_reads) >= 16:
            break
        if it["source_id"] in seen_i_src:
            continue
        dom = indie_scores[it["id"]].primary_class
        if domain_i_counts[dom] >= 4:
            continue
        seen_i_src.add(it["source_id"])
        domain_i_counts[dom] += 1
        indie_long_reads.append(_format_packet_member(conn, 1, it))

    return {
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "packets": packets,
        "paper_to_pulse": paper_to_pulse,
        "indie_long_reads": indie_long_reads,
        "outbound_convergence": compute_outbound_convergence(
            all_factual, radar_items=radar_items, now_ts=now_ts, window_days=14
        ),
    }
