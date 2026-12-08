"""
Techmeme-Grade Fast Stream Wire Compiler (`fathom/signals/stream.py`).

Builds `data/site_cache/stream.json` + persists `stream_entries`:
  - Sieves recent factual items via `DecisionJudge` (`information_gain`, `is_promo_or_roundup_prob`, `half_life`).
  - Groups items into tight **Same-Event / Shared-Citation Clusters** (shared canonical primary URL OR `cos >= 0.50` + rerank).
  - Orders cluster links **Primary-First** (`■` Institution / `▲` Research PDF -> `◆` Analyst -> `●`/`○` Writer),
    each tagged with `v16` provenance glyphs, washes, and honest access badges (`PDF ✓`, `Paywall 🔒`, `Abstract`).
  - Enforces **Zero-Slop 1-Line Factual Deltas** (`<= 24 words`, concrete subject + active verb + hard fact/figure;
    hard regex ban on AI meta-slop like "discusses", "explores", "delves", "highlights").
  - Balances entries across all 4 `v16` classes (`IN`, `MO`, `TE`, `PO`) and attaches Running Thread hooks.
"""

from __future__ import annotations

from collections import defaultdict
import hashlib
import json
from pathlib import Path
import re
import sqlite3
import time
import urllib.parse

from fathom.catalogue import (
    CATALOGUE_CLASSES,
    allocate_accession_id,
    provenance_for_pedigree,
)
from fathom.config import FathomConfig
from fathom.db import unpack_vector_f32
from fathom.desk.composer import extract_clean_opening_line
from fathom.desk.editor_persona import select_stream_clusters_with_editor
from fathom.desk.text_hygiene import (
    clean_snippet_for_llm,
    is_non_english_text,
    normalize_shared_article_url,
)
from fathom.llm.decisions import DecisionJudge, ItemDecisionScore
from fathom.llm.registry import EMBED_PRIMARY_MODEL
from fathom.llm.router import NIMRouter, cosine_similarity, parse_json_object
from fathom.memory.threads import score_threads_for_packet
from fathom.signals.packets import (
    CROSSPOST_TITLE_RE,
    _load_prior_published_exclusions,
    _source_family_key,
    _title_token_jaccard,
    load_factual_pool,
    rare_title_tokens,
)

META_SLOP_RE = re.compile(
    r"\b(?:(?:this|the)\s+(?:article|post|paper|essay|piece|report|speech|study|work)\s+"
    r"(?:discusses|explores|examines|addresses|integrates|investigates|analyzes|looks\s+at)|"
    r"the\s+author(?:s)?\s+(?:discuss|explore|examine|argue|look\s+at)|"
    r"discusses\s+how|explores\s+how|examines\s+how|delves\s+into|highlights\s+the\s+importance|"
    r"sheds\s+light\s+on|provides\s+an\s+overview|discuss\s+market\s+pressures\s+on\s+the)\b",
    re.I,
)

STREAM_PROCEDURAL_SKIP_RE = re.compile(
    r"\b(?:underwriting\s+auctions?|variable\s+rate\s+(?:repo|reverse\s+repo)|liquidity\s+adjustment\s+facility|"
    r"certificates?\s+of\s+authorisation|call,\s*notice\s+and\s+term\s+money\s+markets|"
    r"auction\s+for\s+sale\s+of\s+government\s+securities|corrigendum|tender\s+notice)\b",
    re.I,
)

STREAM_DELTA_SYSTEM = """You write Techmeme-sharp, zero-fluff 1-line factual wire headlines for Fathom's Stream.
For each cluster ID key (e.g. `"stm-a1b2c3d4e5f6"`), write ONE standalone active-voice sentence (`11 to 22 words`) summarizing THAT EXACT cluster:
- State WHAT concretely happened, was found, or was measured — lead with the hard number, policy change, or empirical finding.
- For speeches or remarks, report the concrete statistic, rule, or policy stance inside the excerpt (e.g., "MSMEs generate 31% of Indian GDP and nearly half of exports, RBI Governor Malhotra notes"), NEVER "Speaker X addressed/discussed Topic Y at Conference Z".
- NEVER use meta-language ("This paper examines...", "The study integrates...", "Author discusses...", "explores", "highlights", "delves").
- Copy the exact cluster ID key from the input; NEVER renumber or shift keys, and never invent numbers absent from that cluster's snippet.

Return ONLY valid JSON mapping each exact `stm-...` cluster ID to its 1-line string:
{
  "stm-1111aaaa2222": "NBER survey finds annuity-regret nudges lift annuitization advice 16.9 pp solely among longevity underestimators",
  "stm-3333bbbb4444": "Maharashtra mandates digital-rupee disbursements for tribal welfare aid starting April 2027 despite weak retail CBDC uptake"
}"""


def _normalize_shared_url(url: str) -> str:
    return normalize_shared_article_url(url)


def _clean_title_delta(title: str, clean_text: str) -> str:
    """Deterministic anti-slop fallback delta line built from cleaned title + concrete opening fact."""
    t = re.sub(r"\s+--\s+by\s+.*$", "", (title or "").strip(), flags=re.I)
    t = re.sub(r"\s+[–—-]\s+Address by.*$", "", t, flags=re.I).strip(" -–—:")
    if len(t.split()) >= 8 and re.search(r"\d", t):
        return t[:175]
    op = extract_clean_opening_line(clean_text, title=title, max_chars=165)
    if op and len(op.split()) >= 8 and not META_SLOP_RE.search(op):
        # Prefer opening sentence if it carries numbers and is concise
        if re.search(r"\d", op) and len(op) <= 170:
            return op.rstrip(".")
    return t[:175]


def _load_cached_vectors(conn: sqlite3.Connection, hashes: list[str]) -> dict[str, list[float]]:
    if not hashes:
        return {}
    out: dict[str, list[float]] = {}
    for i in range(0, len(hashes), 200):
        chunk = hashes[i : i + 200]
        ph = ",".join("?" for _ in chunk)
        rows = conn.execute(
            f"SELECT content_hash, vector_blob, vector_json FROM embeddings_cache WHERE model = ? AND content_hash IN ({ph})",
            (EMBED_PRIMARY_MODEL, *chunk),
        ).fetchall()
        for r in rows:
            if r["vector_blob"]:
                out[str(r["content_hash"])] = list(unpack_vector_f32(bytes(r["vector_blob"])))
            elif r["vector_json"]:
                out[str(r["content_hash"])] = json.loads(r["vector_json"])
    return out


PRIMARY_LAB_RELEASE_IDS = frozenset({
    "openai-news",
    "allenai-blog",
    "google-deepmind",
    "google-ai-blog",
    "anthropic-news",
    "anthropic-research",
    "anthropic-eng",
    "mistral-ai",
    "qwen-blog",
    "xai-news",
    "huggingface-blog",
    "microsoft-research",
    "apple-ml",
    "nvidia-tech",
    "meta-eng",
    "bair-blog",
    "goodfire-ai",
    "transluce-ai",
    "epoch-ai",
    "metr-blog",
    "redwood-research",
    "cset-georgetown",
    "uk-aisi",
})


def _link_sort_key(item: dict) -> tuple[int, int, float]:
    ped = str(item.get("pedigree") or "").upper()
    sid = str(item.get("source_id") or "")
    acc = str(item.get("access_state") or "")
    if ped in ("CENTRAL_BANK", "STATISTICAL_AGENCY", "PUBLIC_INSTITUTION"):
        rank = 0
    elif ped in ("WORKING_PAPER", "ACADEMIC_JOURNAL") or sid in PRIMARY_LAB_RELEASE_IDS:
        rank = 1
    elif ped in ("THINK_TANK", "ANALYST_DESK"):
        rank = 2
    else:
        rank = 3
    paywall_pen = 1 if item.get("has_paywall") or acc == "PAYWALLED_PREVIEW" else 0
    return (rank, paywall_pen, -float(item.get("_info_gain", 1.0)))


def _format_stream_link(item: dict) -> dict:
    prov = provenance_for_pedigree(item.get("pedigree", ""), int(item.get("tier", 3)))
    return {
        "item_id": item["id"],
        "title": item["title"],
        "url": item.get("pdf_url") or item["url"] if item.get("access_state") == "OPEN_FULL_PDF" else item["url"],
        "article_url": item["url"],
        "pdf_url": item.get("pdf_url", ""),
        "source_id": item["source_id"],
        "source_name": item["source_name"],
        "tier": int(item["tier"]),
        "pedigree": item["pedigree"],
        "provenance_kind": prov["kind"],
        "provenance_wash": prov["wash"],
        "provenance_glyph": prov["glyph"],
        "access_state": item["access_state"],
        "ui_icon": item["ui_icon"],
        "has_paywall": bool(item["has_paywall"]),
        "published_at": item["published_at"],
    }


def build_and_export_stream_wire(
    conn: sqlite3.Connection,
    config: FathomConfig,
    router: NIMRouter | None,
    *,
    edition_slug: str,
    soundings: list[dict] | None = None,
    exclude_item_ids: set[str] | None = None,
    exclude_centroids: list[list[float]] | None = None,
    all_factual_pool: list[dict] | None = None,
    radar_pool: list[dict] | None = None,
    max_entries: int = 20,
    now_ts: int | None = None,
) -> dict:
    """
    Compile Techmeme-style `Stream` wire (`data/site_cache/stream.json` + `stream_entries`).
    Screens the full recent fast-eligible pool without per-source slicing, consolidates same-event
    clusters across wires & analysts, prevents cross-section duplicates against Ready Soundings,
    Unheard, and Opening Lines, and attaches Running Thread hooks.
    """
    _, prior_item_ids, _ = _load_prior_published_exclusions(conn, config, current_edition_slug=edition_slug)
    if all_factual_pool is not None:
        all_factual = all_factual_pool
        radar_items = radar_pool or []
    else:
        _, all_factual, radar_items = load_factual_pool(conn, config, now_ts=now_ts, router=router)
    ref_now = now_ts or int(time.time())
    fast_window_sec = max(24, int(getattr(config, "stream_window_hours", 72))) * 3600
    fallback_window_sec = max(10, config.soundings_max_age_days) * 86400

    extra_excluded: set[str] = {str(x) for x in (exclude_item_ids or set()) if x}
    edition_item_to_acc: dict[str, str] = {}
    sounding_lead_ids: set[str] = set()
    sounding_all_ids: set[str] = set()
    sounding_hashes: list[str] = []
    for s in soundings or []:
        acc = str(s.get("accession_id") or "")
        srcs = s.get("sources") or []
        if srcs and srcs[0].get("item_id"):
            sounding_lead_ids.add(str(srcs[0]["item_id"]))
        for src in srcs:
            iid = str(src.get("item_id") or "")
            if iid:
                sounding_all_ids.add(iid)
                if acc:
                    edition_item_to_acc[iid] = acc
                if src.get("content_hash"):
                    sounding_hashes.append(str(src["content_hash"]))

    # Pre-compute radar & cross-source convergence hits so high-signal converged slow items can surface in Speed 1,
    # while un-converged preprints stay gated out of Speed 1.
    pre_radar_hits: dict[str, int] = defaultdict(int)
    for r_it in radar_items:
        for u in [r_it.get("url", ""), *(r_it.get("outbound_links") or [])]:
            nu = _normalize_shared_url(u)
            if nu:
                pre_radar_hits[nu] += 1

    pre_ext_sources: dict[str, set[str]] = defaultdict(set)
    for it in all_factual:
        if it["published_ts"] > 0 and (ref_now - int(it["published_ts"])) <= fallback_window_sec:
            for u in it.get("outbound_links") or []:
                nu = _normalize_shared_url(u)
                if nu:
                    pre_ext_sources[nu].add(str(it["source_id"]))

    def _collect_fast_pool(window_sec: int) -> list[dict]:
        collected: list[dict] = []
        for it in all_factual:
            if not (
                it["published_ts"] > 0
                and (ref_now - int(it["published_ts"])) <= window_sec
                and it["access_state"] != "STUB_OR_NOISE"
                and (it["char_len"] >= 320 or (it["has_paywall"] and it["char_len"] >= 90))
                and it["id"] not in prior_item_ids
                and it["id"] not in extra_excluded
                and not CROSSPOST_TITLE_RE.search(it["title"])
                and not STREAM_PROCEDURAL_SKIP_RE.search(it["title"])
                and not is_non_english_text(it["title"], it["clean_text"])
            ):
                continue
            own_norm = _normalize_shared_url(it["url"])
            conv_hits = pre_radar_hits.get(own_norm, 0) + len(pre_ext_sources.get(own_norm, set()) - {str(it["source_id"])})
            is_preprint = it.get("format_kind") == "preprint" or str(it["source_id"]).startswith(("arxiv-", "biorxiv-", "medrxiv-"))
            if is_preprint and conv_hits < 2:
                continue
            elig_speeds = it.get("eligible_speeds") or ["fast"]
            if "fast" not in elig_speeds and conv_hits < 2:
                continue
            collected.append(dict(it))
        return collected

    candidates = _collect_fast_pool(fast_window_sec)
    if len(candidates) < 12:
        candidates = _collect_fast_pool(fallback_window_sec)
    candidates.sort(key=lambda x: (int(x["published_ts"]), int(x["char_len"])), reverse=True)

    judge = DecisionJudge(conn, router=router)
    scores: dict[str, ItemDecisionScore] = judge.score_pool(
        candidates,
        max_live_calls=220 if (router and router.config.nvidia_api_key) else 0,
    )

    # Filter out promos/roundups, non-English, and low-signal fluff across ALL scored candidates
    vetted: list[dict] = []
    for it in candidates:
        sc = scores[it["id"]]
        if (
            sc.is_promo_or_roundup_prob >= 0.50
            or sc.information_gain < 1.22
            or getattr(sc, "is_english", True) is False
        ):
            continue
        it["_info_gain"] = sc.information_gain
        it["_half_life"] = sc.half_life
        it["_primary_class"] = sc.primary_class
        it["_domain_conf"] = sc.domain_confidence
        it["_region_lens"] = sc.region_lens
        it["_secondary_classes"] = sc.secondary_classes
        it["_themes"] = sc.themes
        vetted.append(it)

    # Radar link counts for convergence boost (radar posts themselves NEVER appear as prose!)
    radar_url_hits: dict[str, int] = defaultdict(int)
    for r_it in radar_items:
        for u in r_it.get("outbound_links") or []:
            nu = _normalize_shared_url(u)
            if nu:
                radar_url_hits[nu] += 1

    # Map outbound shared URLs across vetted items
    url_to_item_ids: dict[str, list[str]] = defaultdict(list)
    for it in vetted:
        own_norm = _normalize_shared_url(it["url"])
        if own_norm:
            url_to_item_ids[own_norm].append(it["id"])
        for u in it.get("outbound_links") or []:
            nu = _normalize_shared_url(u)
            if nu:
                url_to_item_ids[nu].append(it["id"])

    hashes = list({it["content_hash"] for it in vetted} | set(sounding_hashes))
    vecs = _load_cached_vectors(conn, hashes)
    if router and router.config.nvidia_api_key:
        missing_pairs = [
            (it["content_hash"], f"{it['title']}\n\n{clean_snippet_for_llm(it['clean_text'], it['title'], 1600)}")
            for it in vetted
            if it["content_hash"] not in vecs
        ]
        if missing_pairs:
            vecs.update(router.embed_passages(missing_pairs))

    # Build Soundings exclusion vectors so Stream never repeats a published Ready Sounding topic
    sounding_exclusion_vecs: list[list[float]] = [list(v) for v in (exclude_centroids or []) if v]
    for s in soundings or []:
        c_vec = s.get("centroid")
        if isinstance(c_vec, list) and c_vec:
            sounding_exclusion_vecs.append(c_vec)
        for src in s.get("sources") or []:
            ch = str(src.get("content_hash") or "")
            if ch and ch in vecs:
                sounding_exclusion_vecs.append(vecs[ch])

    # Sort vetted items by information_gain + recency freshness + radar convergence (without unfair Tier-1 double-boost!)
    def _anchor_priority(it: dict) -> float:
        age_days = max(0.0, (ref_now - int(it["published_ts"])) / 86400.0)
        recency_boost = max(0.0, 1.0 - (age_days / 14.0)) * 0.55
        own_norm = _normalize_shared_url(it["url"])
        radar_boost = min(0.45, radar_url_hits.get(own_norm, 0) * 0.15)
        depth_boost = 0.12 if it["access_state"] in ("OPEN_FULL_PDF", "OPEN_FULL_TEXT") else 0.0
        return float(it["_info_gain"]) + recency_boost + radar_boost + depth_boost

    vetted.sort(key=_anchor_priority, reverse=True)
    by_id = {it["id"]: it for it in vetted}

    def _item_shared_urls(it: dict) -> set[str]:
        s_urls = {_normalize_shared_url(it["url"])} | {
            _normalize_shared_url(u) for u in (it.get("outbound_links") or [])
        }
        s_urls.discard("")
        return s_urls

    def _items_belong_to_same_story(a: dict, b: dict, *, shared_url: bool = False) -> tuple[bool, bool]:
        """
        Return `(is_same_story, is_exact_duplicate)` using clean shared URL + embedding cosine + rare entities.
        In Stream, distinct outlets covering the same breaking event even with high semantic similarity (`cos >= 0.54`,
        including `>= 0.88`) belong together as `CONVERGED` multi-source links; only exact canonical copies or
        same-family wire syndications with near-identical headlines fold silently.
        """
        canon_a = str(a.get("canonical_url") or a.get("url") or "").strip()
        canon_b = str(b.get("canonical_url") or b.get("url") or "").strip()
        jacc = _title_token_jaccard(a["title"], b["title"])
        if (canon_a and canon_a == canon_b) or (
            jacc >= 0.84 and _source_family_key(a["source_id"]) == _source_family_key(b["source_id"])
        ):
            return True, True
        va = vecs.get(a["content_hash"])
        vb = vecs.get(b["content_hash"])
        cos = cosine_similarity(va, vb) if (va and vb) else None
        rare_shared = len(rare_title_tokens(a["title"]) & rare_title_tokens(b["title"]))
        same_family = _source_family_key(a["source_id"]) == _source_family_key(b["source_id"])
        if shared_url:
            if same_family and (cos is None or cos < 0.54):
                return False, False
            if cos is None:
                return True, False
            if cos >= 0.30 or rare_shared >= 2:
                return True, False
            return False, False
        if cos is not None and (cos >= 0.54 or (cos >= 0.48 and rare_shared >= 2)):
            return True, False
        return False, False

    raw_clusters_pre: list[dict] = []
    claimed_ids: set[str] = set()

    for anchor in vetted:
        if anchor["id"] in claimed_ids:
            continue
        group = [anchor]
        seen_sources = {anchor["source_id"]}
        folded_dups: list[str] = []

        # 1. Exact shared-URL companions (verified by semantic or rare-entity coherence!)
        shared_urls_for_anchor = _item_shared_urls(anchor)
        shared_peer_ids: set[str] = set()
        for su in shared_urls_for_anchor:
            for pid in url_to_item_ids.get(su, []):
                if pid != anchor["id"] and pid in by_id and pid not in claimed_ids:
                    shared_peer_ids.add(pid)

        for pid in shared_peer_ids:
            peer = by_id[pid]
            same_story, is_dup = _items_belong_to_same_story(anchor, peer, shared_url=True)
            if not same_story:
                continue
            if is_dup:
                folded_dups.append(peer["id"])
                continue
            if peer["source_id"] not in seen_sources and len(group) < 12:
                group.append(peer)
                seen_sources.add(peer["source_id"])

        # 2. Same-event semantic & entity companions (`0.54 <= cos < 0.88`, or `>= 0.48` with `>= 2` rare entities)
        va = vecs.get(anchor["content_hash"])
        if va and len(group) < 12:
            sem_peers: list[tuple[float, dict, bool]] = []
            for other in vetted:
                if other["id"] in claimed_ids or other["id"] == anchor["id"] or other["source_id"] in seen_sources:
                    continue
                same_story, is_dup = _items_belong_to_same_story(anchor, other, shared_url=False)
                if not same_story:
                    continue
                vb = vecs.get(other["content_hash"])
                c_val = cosine_similarity(va, vb) if vb else 0.0
                sem_peers.append((c_val, other, is_dup))
            sem_peers.sort(key=lambda x: x[0], reverse=True)
            for _, peer, is_dup in sem_peers:
                if is_dup:
                    folded_dups.append(peer["id"])
                    continue
                if peer["source_id"] not in seen_sources and len(group) < 12:
                    group.append(peer)
                    seen_sources.add(peer["source_id"])

        for did in folded_dups:
            claimed_ids.add(did)
        for m in group:
            claimed_ids.add(m["id"])

        member_vecs = [vecs[m["content_hash"]] for m in group if m["content_hash"] in vecs]
        centroid = (
            [sum(v[d] for v in member_vecs) / len(member_vecs) for d in range(len(member_vecs[0]))]
            if member_vecs
            else None
        )
        raw_clusters_pre.append(
            {
                "members": group,
                "centroid": centroid,
                "shared_urls": shared_urls_for_anchor,
                "rare_tokens": rare_title_tokens(anchor["title"]),
            }
        )

    # 3. Cluster Consolidation Pass: merge split wire clusters covering the exact same event (`Nvidia / Jensen Huang`)
    consolidated: list[dict] = []
    for cl_pre in raw_clusters_pre:
        merged_into = False
        for target in consolidated:
            cent_a, cent_b = cl_pre["centroid"], target["centroid"]
            c_cos = cosine_similarity(cent_a, cent_b) if (cent_a and cent_b) else 0.0
            rare_ov = len(cl_pre["rare_tokens"] & target["rare_tokens"])
            shared_ext = bool(cl_pre["shared_urls"] & target["shared_urls"])
            lead_fams_a = {_source_family_key(m["source_id"]) for m in cl_pre["members"]}
            lead_fams_b = {_source_family_key(m["source_id"]) for m in target["members"]}
            distinct_fam_ext = shared_ext and not (lead_fams_a == lead_fams_b and len(lead_fams_a) == 1)
            if (
                c_cos >= 0.52
                or (c_cos >= 0.44 and rare_ov >= 2)
                or (distinct_fam_ext and (c_cos >= 0.32 or cent_a is None or cent_b is None))
            ):
                seen_src_t = {m["source_id"] for m in target["members"]}
                seen_id_t = {m["id"] for m in target["members"]}
                for m in cl_pre["members"]:
                    if m["id"] in seen_id_t or m["source_id"] in seen_src_t or len(target["members"]) >= 12:
                        continue
                    if any(
                        (
                            str(em.get("canonical_url") or em.get("url") or "").strip()
                            and str(em.get("canonical_url") or em.get("url") or "").strip()
                            == str(m.get("canonical_url") or m.get("url") or "").strip()
                        )
                        or (
                            _title_token_jaccard(em["title"], m["title"]) >= 0.84
                            and _source_family_key(em["source_id"]) == _source_family_key(m["source_id"])
                        )
                        for em in target["members"]
                    ):
                        continue
                    target["members"].append(m)
                    seen_src_t.add(m["source_id"])
                    seen_id_t.add(m["id"])
                target["shared_urls"] |= cl_pre["shared_urls"]
                target["rare_tokens"] |= cl_pre["rare_tokens"]
                m_vecs = [vecs[m["content_hash"]] for m in target["members"] if m["content_hash"] in vecs]
                target["centroid"] = (
                    [sum(v[d] for v in m_vecs) / len(m_vecs) for d in range(len(m_vecs[0]))]
                    if m_vecs
                    else target["centroid"]
                )
                merged_into = True
                break
        if not merged_into:
            consolidated.append(cl_pre)

    raw_clusters: list[dict] = []
    for cl_c in consolidated:
        group = list(cl_c["members"])
        group.sort(key=_link_sort_key)
        lead = group[0]
        # Verify coherence of every supporting companion against lead before publishing
        lead_vec = vecs.get(lead["content_hash"])
        lead_urls = _item_shared_urls(lead)
        verified_group = [lead]
        for cand in group[1:]:
            if cand["id"] in sounding_all_ids or cand["id"] in extra_excluded:
                continue
            cand_vec = vecs.get(cand["content_hash"])
            sh_u = bool(lead_urls & _item_shared_urls(cand))
            if lead_vec and cand_vec:
                c_cos = cosine_similarity(lead_vec, cand_vec)
                r_sh = len(rare_title_tokens(lead["title"]) & rare_title_tokens(cand["title"]))
                if c_cos >= 0.38 or (sh_u and c_cos >= 0.30) or (c_cos >= 0.34 and r_sh >= 2):
                    verified_group.append(cand)
            else:
                verified_group.append(cand)

        if len(verified_group) == 1 and verified_group[0]["id"] in sounding_all_ids:
            continue
        if len(verified_group) == 1 and verified_group[0]["id"] in sounding_lead_ids:
            continue

        # Cross-section Soundings dedup: skip Stream clusters duplicating a published Ready Sounding topic
        m_vecs = [vecs[m["content_hash"]] for m in verified_group if m["content_hash"] in vecs]
        cl_centroid = (
            [sum(v[d] for v in m_vecs) / len(m_vecs) for d in range(len(m_vecs[0]))]
            if m_vecs
            else None
        )
        if cl_centroid and sounding_exclusion_vecs:
            max_snd_sim = max(cosine_similarity(cl_centroid, sv) for sv in sounding_exclusion_vecs)
            if max_snd_sim >= 0.54:
                continue
        if any(m["id"] in sounding_all_ids for m in verified_group) and len(verified_group) < 3:
            continue

        group = verified_group
        lead = group[0]
        supporting = group[1:6]

        # Merge secondary domains, region lenses, & themes across cluster members
        p_cls = str(lead["_primary_class"])
        sec_set: list[str] = []
        theme_set: list[str] = []
        has_india_member = any(m.get("_region_lens") == "india" or m.get("region") == "india" for m in group)
        reg_lens = "india" if has_india_member else str(lead.get("_region_lens") or "global")
        for m in group:
            for c in [m["_primary_class"], *m["_secondary_classes"]]:
                if c != p_cls and c != "VA" and c in CATALOGUE_CLASSES and c not in sec_set:
                    sec_set.append(c)
            for th in m["_themes"]:
                if th not in theme_set:
                    theme_set.append(th)

        distinct_tiers = {int(m["tier"]) for m in group}
        if len(group) >= 2:
            badge = "CONVERGED"
        elif int(lead["tier"]) == 1 and float(lead["_info_gain"]) >= 1.85:
            badge = "SILENT_PRIMARY"
        else:
            badge = "SIGNAL_DISPATCH"

        c_hash = hashlib.sha256("|".join(sorted(m["id"] for m in group)).encode("utf-8")).hexdigest()[:12]
        cluster_score = max(_anchor_priority(m) for m in group) + (0.45 * min(len(group) - 1, 4)) + (0.25 if len(distinct_tiers) > 1 else 0.0)

        raw_clusters.append(
            {
                "cluster_id": f"stm-{c_hash}",
                "score": round(cluster_score, 3),
                "badge": badge,
                "primary_class": p_cls,
                "domain_confidence": float(lead.get("_domain_conf", 0.5)),
                "region_lens": reg_lens,
                "secondary_classes": sec_set[:2],
                "themes": theme_set[:4],
                "half_life": lead["_half_life"],
                "information_gain": round(max(float(m["_info_gain"]) for m in group), 3),
                "lead": lead,
                "supporting": supporting,
                "members": group,
            }
        )

    raw_clusters.sort(key=lambda c: c["score"], reverse=True)

    # Domain- and provenance-balanced shortlist + Editor-in-Chief Speed-1 slate selection
    live_editor_enabled = bool(router and router.config.nvidia_api_key)
    pool_cap = min(54, max(max_entries + 12, int(max_entries * 1.9))) if live_editor_enabled else max_entries

    selected: list[dict] = []
    class_counts: dict[str, int] = defaultdict(int)
    source_counts: dict[str, int] = defaultdict(int)
    family_counts: dict[str, int] = defaultdict(int)
    solo_paper_count = 0
    news_wire_count = 0
    class_cap = max(6, int(pool_cap * 0.38))
    solo_paper_cap = max(4, int(pool_cap * 0.25))
    news_wire_cap = max(6, int(pool_cap * 0.48))

    for cl in raw_clusters:
        if len(selected) >= pool_cap:
            break
        lead_src = cl["lead"]["source_id"]
        fam = _source_family_key(lead_src)
        is_solo_paper = (
            cl["badge"] != "CONVERGED"
            and cl["lead"].get("pedigree") in ("WORKING_PAPER", "ACADEMIC_JOURNAL")
        )
        is_news_wire = cl["lead"].get("pedigree") == "NEWS_WIRE"
        if source_counts[lead_src] >= (2 if cl["badge"] == "CONVERGED" else 1):
            continue
        if family_counts[fam] >= 3 and cl["badge"] != "CONVERGED":
            continue
        if is_solo_paper and solo_paper_count >= solo_paper_cap:
            continue
        if is_news_wire and news_wire_count >= news_wire_cap and cl["badge"] != "CONVERGED":
            continue
        if class_counts[cl["primary_class"]] >= class_cap:
            continue
        selected.append(cl)
        class_counts[cl["primary_class"]] += 1
        source_counts[lead_src] += 1
        family_counts[fam] += 1
        if is_solo_paper:
            solo_paper_count += 1
        if is_news_wire:
            news_wire_count += 1

    # Second pass if strict caps left a small synthetic pool under `pool_cap`
    if len(selected) < pool_cap:
        sel_ids = {c["cluster_id"] for c in selected}
        for cl in raw_clusters:
            if len(selected) >= pool_cap:
                break
            if cl["cluster_id"] in sel_ids:
                continue
            lead_src = cl["lead"]["source_id"]
            if source_counts[lead_src] >= 2 or class_counts[cl["primary_class"]] >= class_cap:
                continue
            selected.append(cl)
            sel_ids.add(cl["cluster_id"])
            class_counts[cl["primary_class"]] += 1
            source_counts[lead_src] += 1

    stream_editor_meta: dict = {"mode": "deterministic_fallback", "speed": "stream", "selected_count": min(len(selected), max_entries)}
    if live_editor_enabled and len(selected) > 1:
        selected, stream_editor_meta = select_stream_clusters_with_editor(router, selected, target_count=max_entries)
    else:
        selected = selected[:max_entries]

    # Guard final wire ratio: NEWS_WIRE must never exceed 50% when quality non-wire clusters are available
    max_wires = max(1, len(selected) // 2)
    wire_in_sel = [c for c in selected if (c.get("lead") or {}).get("pedigree") == "NEWS_WIRE"]
    if len(wire_in_sel) > max_wires:
        sel_ids = {c["cluster_id"] for c in selected}
        non_wire_pool = [
            c for c in raw_clusters
            if c["cluster_id"] not in sel_ids and (c.get("lead") or {}).get("pedigree") != "NEWS_WIRE"
        ]
        while len([c for c in selected if (c.get("lead") or {}).get("pedigree") == "NEWS_WIRE"]) > max_wires and non_wire_pool:
            drop_idx = max(
                i for i, c in enumerate(selected)
                if (c.get("lead") or {}).get("pedigree") == "NEWS_WIRE"
            )
            selected[drop_idx] = non_wire_pool.pop(0)

    def _delta_matches_cluster(delta: str, cl: dict) -> bool:
        """Verify at least 1 substantive token (`>=4` chars) or number in `delta` comes from `cl`'s own members!"""
        stop = {"that", "this", "with", "from", "have", "been", "were", "their", "they", "will", "would", "could", "into", "over", "more", "than", "after", "under", "while", "among", "across"}
        d_toks = {w for w in re.findall(r"[a-z0-9]{4,}", delta.lower()) if w not in stop}
        d_nums = set(re.findall(r"\b\d+(?:\.\d+)?\b", delta))
        hay = " ".join(f"{m['source_name']} {m['title']} {m['clean_text'][:900]}" for m in cl["members"]).lower()
        h_toks = set(re.findall(r"[a-z0-9]{4,}", hay))
        h_nums = set(re.findall(r"\b\d+(?:\.\d+)?\b", hay))
        return len(d_toks & h_toks) >= 2 or (len(d_toks & h_toks) >= 1 and bool(d_nums & h_nums))

    # Batch-generate crisp Techmeme-style 1-line deltas in small chunks keyed by `cluster_id` (immune to index shift!)
    llm_deltas: dict[str, str] = {}
    if router and router.config.nvidia_api_key and selected:
        for start_i in range(0, len(selected), 8):
            chunk_cls = selected[start_i : start_i + 8]
            prompt_blocks = []
            for cl in chunk_cls:
                cid = cl["cluster_id"]
                m_lines = [
                    f"  - [{m['source_name']} | {m['pedigree']}] {m['title']} :: {clean_snippet_for_llm(m['clean_text'], m['title'], 450)}"
                    for m in cl["members"][:3]
                ]
                prompt_blocks.append(f"Cluster \"{cid}\":\n" + "\n".join(m_lines))
            try:
                raw_json, _ = router.chat_role(
                    "extractor",
                    [
                        {"role": "system", "content": STREAM_DELTA_SYSTEM},
                        {"role": "user", "content": "\n\n".join(prompt_blocks)},
                    ],
                    temperature=0.1,
                    max_tokens=1100,
                    json_mode=True,
                )
                parsed = parse_json_object(raw_json) or {}
                by_cid = {c["cluster_id"]: c for c in chunk_cls}
                for k, val in parsed.items():
                    cid_k = str(k).strip()
                    val_s = str(val or "").strip().rstrip(".")
                    if (
                        cid_k in by_cid
                        and 35 <= len(val_s) <= 210
                        and not META_SLOP_RE.search(val_s)
                        and _delta_matches_cluster(val_s, by_cid[cid_k])
                    ):
                        llm_deltas[cid_k] = val_s
            except Exception:
                continue

    now_iso = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    conn.execute("DELETE FROM stream_entries WHERE edition_slug = ?", (edition_slug,))
    entries_out: list[dict] = []

    for cl in selected:
        lead = cl["lead"]
        acc_id = allocate_accession_id(
            conn,
            edition_slug=edition_slug,
            object_kind="STREAM",
            object_key=cl["cluster_id"],
            class_code=cl["primary_class"],
        )
        delta_line = llm_deltas.get(cl["cluster_id"]) or _clean_title_delta(lead["title"], lead["clean_text"])

        # Match against Running Threads (`The Ocean`) using cluster vector centroid + titles
        member_vecs = [vecs[m["content_hash"]] for m in cl["members"] if m["content_hash"] in vecs]
        cluster_centroid = (
            [sum(v[d] for v in member_vecs) / len(member_vecs) for d in range(len(member_vecs[0]))]
            if member_vecs
            else None
        )
        pkt_probe = {
            "anchor_title": lead["title"],
            "centroid": cluster_centroid,
            "sources": [
                {
                    "title": m["title"],
                    "clean_text": m["clean_text"][:1200],
                    "content_hash": m["content_hash"],
                }
                for m in cl["members"]
            ],
        }
        t_matches = score_threads_for_packet(conn, pkt_probe, min_cosine=0.29)
        top_thread = t_matches[0][1] if t_matches else None
        second_thread = (
            next(
                (t for sc, t in t_matches[1:] if sc >= 0.265 and t["guide_slug"] != top_thread["guide_slug"]),
                None,
            )
            if top_thread
            else None
        )

        ed_acc = next((edition_item_to_acc[m["id"]] for m in cl["members"] if m["id"] in edition_item_to_acc), "")
        dom_meta = CATALOGUE_CLASSES[cl["primary_class"]]

        entry = {
            "cluster_id": cl["cluster_id"],
            "accession_id": acc_id,
            "domain_code": cl["primary_class"],
            "domain_slug": dom_meta["slug"],
            "domain_name": dom_meta["name"],
            "domain_confidence": cl["domain_confidence"],
            "secondary_domains": cl["secondary_classes"],
            "region_lens": cl["region_lens"],
            "india_lens": cl["region_lens"] == "india",
            "palette_family": dom_meta["palette_family"],
            "catalogue_class": cl["primary_class"],
            "catalogue_class_name": dom_meta["name"],
            "secondary_classes": cl["secondary_classes"],
            "themes": cl["themes"],
            "cluster_badge": cl["badge"],
            "half_life": cl["half_life"],
            "information_gain": cl["information_gain"],
            "delta_line": delta_line,
            "published_at": lead["published_at"],
            "published_ts": int(lead["published_ts"]),
            "lead_link": _format_stream_link(lead),
            "related_links": [_format_stream_link(s) for s in cl["supporting"]],
            "source_count": len(cl["members"]),
            "edition_accession_id": ed_acc,
            "thread_hook": (
                {
                    "slug": top_thread["slug"],
                    "guide_slug": top_thread["guide_slug"],
                    "guide_title": top_thread["guide_title"],
                    "question": top_thread["question"],
                }
                if top_thread
                else None
            ),
            "secondary_thread_hook": (
                {
                    "slug": second_thread["slug"],
                    "guide_slug": second_thread["guide_slug"],
                    "guide_title": second_thread["guide_title"],
                    "question": second_thread["question"],
                }
                if second_thread
                else None
            ),
        }
        entries_out.append(entry)

        conn.execute(
            """
            INSERT OR REPLACE INTO stream_entries(
                cluster_id, edition_slug, accession_id, primary_class, region_lens, secondary_classes_json,
                cluster_badge, delta_line, lead_item_id, thread_slug, entry_json, published_ts, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                cl["cluster_id"],
                edition_slug,
                acc_id,
                cl["primary_class"],
                cl["region_lens"],
                json.dumps(cl["secondary_classes"]),
                cl["badge"],
                delta_line,
                lead["id"],
                top_thread["slug"] if top_thread else "",
                json.dumps(entry),
                int(lead["published_ts"]),
                now_iso,
            ),
        )
    conn.commit()

    domain_breakdown = {k: sum(1 for e in entries_out if e["domain_code"] == k) for k in CATALOGUE_CLASSES}
    region_breakdown = {
        r: sum(1 for e in entries_out if e["region_lens"] == r)
        for r in ("india", "china-asia", "us-eu", "global")
    }
    payload = {
        "edition_slug": edition_slug,
        "updated_at": now_iso,
        "total_entries": len(entries_out),
        "domain_breakdown": domain_breakdown,
        "region_breakdown": region_breakdown,
        "class_breakdown": domain_breakdown,
        "badge_breakdown": {
            b: sum(1 for e in entries_out if e["cluster_badge"] == b)
            for b in ("CONVERGED", "SILENT_PRIMARY", "SIGNAL_DISPATCH")
        },
        "editor_desk": stream_editor_meta,
        "entries": entries_out,
    }
    target = config.site_cache_dir / "stream.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    tmp.replace(target)
    return payload
