"""Unit & contract tests for merit-first section separation, JSON-mode caching guard, surgical stream clustering, and cross-speed co-presence."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from fathom.config import FathomConfig
from fathom.db import open_db, pack_vector_f32
from fathom.desk.composer import compose_sounding
from fathom.desk.editor_persona import (
    compose_stream_editor_note,
    parse_editor_note_paragraphs,
    select_slate_with_editor,
    select_stream_clusters_with_editor,
)
from fathom.enrich.figures import verify_and_render_figure
from fathom.ingest.rss import RawFeedEntry, RETRYABLE_PROXY_CODES, enrich_short_open_entries_html, fetch_single_feed
from fathom.llm.decisions import DecisionJudge
from fathom.llm.registry import EMBED_PRIMARY_MODEL
from fathom.llm.router import NIMRouter
from fathom.memory.connections import discover_and_adjudicate_crossings
from fathom.pipeline.orchestrator import seed_field_guides
from fathom.signals.packets import _source_family_key, assemble_edition_candidates
from fathom.signals.stream import build_and_export_stream_wire, discover_fast_stream_clusters


@pytest.mark.unit
def test_router_rejects_and_never_caches_truncated_json_then_fails_over(tmp_path: Path) -> None:
    db_p = tmp_path / "router.db"
    conn = open_db(db_p)
    cfg = FathomConfig(db_path=db_p, nvidia_api_key="nvapi-test", nim_max_retries=0)
    calls: list[str] = []

    def transport(url: str, headers: dict, body: bytes, timeout: int) -> tuple[int, str]:
        req = json.loads(body.decode("utf-8"))
        mdl = req["model"]
        calls.append(mdl)
        if mdl == "minimaxai/minimax-m3.1-flash":
            # Truncated JSON from max_tokens cutoff must NOT be cached and must fail over
            return 200, json.dumps(
                {"choices": [{"finish_reason": "length", "message": {"content": '{"selected_ids": ["a1"'}}]}
            )
        return 200, json.dumps(
            {"choices": [{"finish_reason": "stop", "message": {"content": '{"selected_ids": ["a1"], "dropped": [], "desk_note": "Clean"}'}}]}
        )

    router = NIMRouter(cfg, conn=conn, transport=transport, sleeper=lambda _: None)
    raw, spec = router.chat_role("cross_family_critic", [{"role": "user", "content": "pick"}], json_mode=True)
    assert spec.model_id == "poolside/laguna-xs-2.1"
    assert '"selected_ids": ["a1"]' in raw
    cached_models = [r[0] for r in conn.execute("SELECT model FROM llm_cache").fetchall()]
    assert "minimaxai/minimax-m3.1-flash" not in cached_models
    assert "poolside/laguna-xs-2.1" in cached_models


@pytest.mark.unit
def test_dual_axis_wire_significance_and_legacy_cache_compatibility(tmp_path: Path) -> None:
    db_p = tmp_path / "dec.db"
    conn = open_db(db_p)
    cfg = FathomConfig(db_path=db_p, nvidia_api_key="nvapi-test", gemini_api_key="")

    def transport(url: str, headers: dict, body: bytes, timeout: int) -> tuple[int, str]:
        return 200, json.dumps(
            {
                "choices": [
                    {
                        "message": {
                            "content": json.dumps(
                                {
                                    "scores": {
                                        "it-deal": {
                                            "information_gain": 1.35,
                                            "wire_significance": 2.45,
                                            "primary_class": "AI",
                                            "domain_confidence": 0.91,
                                            "half_life": "pulse",
                                            "is_promo_prob": 0.04,
                                            "india_prob": 0.05,
                                            "is_english": True,
                                        }
                                    }
                                }
                            )
                        }
                    }
                ]
            }
        )

    router = NIMRouter(cfg, conn=conn, transport=transport, sleeper=lambda _: None)
    judge = DecisionJudge(conn, router=router)
    scored = judge.score_pool(
        [
            {
                "id": "it-deal",
                "content_hash": "h-deal",
                "source_name": "Bloomberg",
                "pedigree": "NEWS_WIRE",
                "tier": 1,
                "title": "Samsung agrees to buy Modexus for $14.5B for data-center cooling",
                "clean_text": "Samsung Electronics acquires Modexus in a $14.5 billion all-cash deal.",
            }
        ],
        max_live_calls=1,
    )
    assert scored["it-deal"].information_gain == 1.35
    assert scored["it-deal"].wire_significance == 2.45

    # Legacy cached row with wire_significance=0.0 transparently backfills > 0 without failing
    conn.execute(
        """
        INSERT INTO decision_scores(
            item_id, content_hash, judge_backend, is_primary_prob, is_promo_or_roundup_prob,
            india_transmission_prob, half_life, information_gain, wire_significance, primary_class,
            domain_confidence, region_lens, secondary_classes_json, raw_answers_json, scored_at
        ) VALUES ('it-old', 'h-old', 'minimax-m3.1-flash', 0.8, 0.05, 0.1, 'pulse', 1.5, 0.0, 'EC', 0.9, 'global', '[]', '{}', '2026-12-08T00:00:00Z')
        """
    )
    conn.commit()
    legacy = judge._get_cached_score(
        {
            "id": "it-old",
            "content_hash": "h-old",
            "pedigree": "CENTRAL_BANK",
            "title": "RBI hikes repo rate by 25 bps to 6.75%",
            "clean_text": "Central bank monetary policy committee voted 5-1 to tighten rates.",
        }
    )
    assert legacy is not None
    assert legacy.wire_significance >= 1.5


@pytest.mark.unit
def test_editor_merit_selection_no_forced_padding_and_multibatch_stream(tmp_path: Path) -> None:
    db_p = tmp_path / "ed2.db"
    conn = open_db(db_p)
    cfg = FathomConfig(db_path=db_p, nvidia_api_key="nvapi-test", gemini_api_key="")

    # 1. When Editor deliberately picks only 2 strong items out of 10 (even < target_count // 2), do NOT pad with rejected items!
    cands_small = [{"id": f"c{i}", "title": f"Item {i}"} for i in range(1, 11)]

    def selective_transport(url: str, headers: dict, body: bytes, timeout: int) -> tuple[int, str]:
        return 200, json.dumps(
            {
                "choices": [
                    {
                        "message": {
                            "content": json.dumps(
                                {
                                    "selected_ids": ["c2", "c5"],
                                    "dropped": [{"id": "c1", "reason": "Weak PR"}],
                                    "desk_note": "Kept only two meritorious items.",
                                }
                            )
                        }
                    }
                ]
            }
        )

    router_sel = NIMRouter(cfg, conn=conn, transport=selective_transport, sleeper=lambda _: None)
    chosen, meta = select_slate_with_editor(
        router_sel,
        speed_key="opening_lines",
        candidates=cands_small,
        target_count=8,
        id_key="id",
        item_brief_fn=lambda x: x,
    )
    assert [c["id"] for c in chosen] == ["c2", "c5"]
    assert meta["mode"] == "editor_selected"

    # 2. Pools > 48 items evaluate across multiple batches so candidates #49+ can be selected
    clusters_many = [
        {"cluster_id": f"stm-{i:03d}", "lead": {"title": f"Story {i}", "clean_text": "Fact body."}, "members": [{}]}
        for i in range(60)
    ]

    def multibatch_transport(url: str, headers: dict, body: bytes, timeout: int) -> tuple[int, str]:
        req = json.loads(body.decode("utf-8"))
        user_obj = json.loads(req["messages"][1]["content"])
        ids = [c["id"] for c in user_obj["CANDIDATES"] if int(c["id"].split("-")[1]) >= 45]
        if not ids:
            ids = [user_obj["CANDIDATES"][0]["id"]]
        return 200, json.dumps({"choices": [{"message": {"content": json.dumps({"selected_ids": ids, "dropped": [], "desk_note": "Late batch gems"})}}]})

    router_mb = NIMRouter(cfg, conn=conn, transport=multibatch_transport, sleeper=lambda _: None)
    mb_chosen, mb_meta = select_stream_clusters_with_editor(router_mb, clusters_many, target_count=80)
    mb_ids = [c["cluster_id"] for c in mb_chosen]
    assert "stm-055" in mb_ids
    assert mb_meta["batches"] == 2
    assert mb_meta["mode"] == "editor_selected"


@pytest.mark.unit
def test_surgical_stream_clustering_and_cross_speed_sounding_bridge(tmp_path: Path) -> None:
    cfg = FathomConfig(
        db_path=tmp_path / "surg.db",
        site_cache_dir=tmp_path / "site_cache",
        nvidia_api_key="",
        gemini_api_key="",
    )
    conn = open_db(cfg.db_path)
    seed_field_guides(conn, cfg)
    now_ts = 1796700000

    for sid, name, ped in [
        ("s-1", "Outlet One", "ANALYST_DESK"),
        ("s-2", "Outlet Two", "NEWS_WIRE"),
        ("s-3", "Outlet Three", "NEWS_WIRE"),
        ("s-4", "Outlet Four", "ANALYST_DESK"),
        ("s-5", "Outlet Five", "NEWS_WIRE"),
        ("s-6", "Outlet Six", "NEWS_WIRE"),
    ]:
        conn.execute(
            "INSERT INTO sources(id, name, tier, pedigree, region, beat, feed_url, primary_speed, eligible_speeds_json, format_kind, status) VALUES (?, ?, 2, ?, 'global', 'ai-tech', 'https://ex.test/rss', 'fast', '[\"fast\"]', 'beat_news', 'active')",
            (sid, name, ped),
        )

    def _seed(iid: str, sid: str, title: str, text: str, vec: list[float], url: str = "") -> None:
        u = url or f"https://ex.test/{iid}"
        ch = f"h-{iid}"
        conn.execute(
            """
            INSERT INTO items(id, source_id, title, url, canonical_url, published_at, published_ts, clean_text, char_len, numeric_density, outbound_links_json, content_hash, noise_filtered, access_state, ui_icon)
            VALUES (?, ?, ?, ?, ?, '2026-12-08T10:00:00Z', ?, ?, ?, 4.0, '[]', ?, 0, 'OPEN_FULL_TEXT', 'open-article')
            """,
            (iid, sid, title, u, u, now_ts - 1800, text, len(text), ch),
        )
        conn.execute(
            "INSERT INTO embeddings_cache(content_hash, model, dim, vector_blob) VALUES (?, ?, 4, ?)",
            (ch, EMBED_PRIMARY_MODEL, pack_vector_f32(vec)),
        )
        conn.execute(
            "INSERT INTO decision_scores(item_id, content_hash, judge_backend, is_primary_prob, is_promo_or_roundup_prob, india_transmission_prob, half_life, information_gain, wire_significance, primary_class, domain_confidence, region_lens, secondary_classes_json, scored_at) VALUES (?, ?, 'minimax-m3.1-flash', 0.85, 0.05, 0.1, 'pulse', 2.0, 2.2, 'AI', 0.9, 'global', '[]', '2026-12-08T10:00:00Z')",
            (iid, ch),
        )

    # 4 distinct AI stories sharing ~0.62 cosine similarity in the same beat, with ZERO shared rare entities -> MUST stay 4 separate entries!
    _seed("ai-a", "s-1", "OpenAI unveils automated Control Room for rogue training runs", "Internal oversight monitors gradient anomalies across training clusters. " * 6, [0.80, 0.60, 0.0, 0.0])
    _seed("ai-b", "s-2", "Samsung buys data-center cooling specialist Modexus for $14.5B", "Liquid cooling manifolds for hyperscale racks expand thermal capacity. " * 6, [0.80, 0.0, 0.60, 0.0])
    _seed("ai-c", "s-3", "Microsoft fixes 1,329 flaws including critical .NET framework bug", "December security patch addresses remote execution across enterprise servers. " * 6, [0.80, 0.0, 0.0, 0.60])
    _seed("ai-d", "s-4", "Reflexivity deploys trading-desk agents for institutional investors", "Equity analysts automate filing synthesis across portfolio teams. " * 6, [0.80, 0.35, 0.35, 0.34])

    # 2 outlets covering the EXACT same event (`cos >= 0.90` + shared rare entities `Megaspeed` / `Shao`) -> MUST merge into 1 CONVERGED entry + bridge to Sounding!
    _seed("mega-1", "s-5", "DOJ indicts Shuzei Shao over Megaspeed Nvidia chip smuggling", "Prosecutors allege Megaspeed diverted Nvidia chips via Malaysia. " * 6, [0.0, 0.0, 0.70, 0.71])
    _seed("mega-2", "s-6", "Megaspeed executive Shuzei Shao charged in Nvidia export case", "Federal indictment details Nvidia chip diversion through Megaspeed. " * 6, [0.0, 0.0, 0.68, 0.73])
    conn.commit()

    soundings = [
        {
            "accession_id": "AI·004·01",
            "headline": "Chip Controls Meet the Rental Loophole",
            "sources": [{"item_id": "mega-1", "content_hash": "h-mega-1", "title": "DOJ indicts Shuzei Shao over Megaspeed Nvidia chip smuggling"}],
        }
    ]

    payload = build_and_export_stream_wire(
        conn, cfg, NIMRouter(cfg, conn=conn, sleeper=lambda _: None), edition_slug="edition-2026-12-08", soundings=soundings, max_entries=80, now_ts=now_ts
    )
    entries = payload["entries"]
    assert len(entries) == 5  # 4 distinct AI items + 1 merged Megaspeed cluster
    badges = {e["lead_link"]["item_id"]: e["cluster_badge"] for e in entries}
    mega_entry = next(
        e for e in entries
        if e["lead_link"]["item_id"] in ("mega-1", "mega-2")
        or any(r["item_id"] in ("mega-1", "mega-2") for r in e["related_links"])
    )
    assert mega_entry["cluster_badge"] == "CONVERGED"
    assert mega_entry["source_count"] == 2
    for iid in ("ai-a", "ai-b", "ai-c", "ai-d"):
        assert badges[iid] == "SIGNAL_DISPATCH"
    assert mega_entry["edition_accession_id"] == "AI·004·01"


@pytest.mark.unit
def test_packets_used_ids_do_not_starve_unheard_or_opening_lines(tmp_path: Path) -> None:
    cfg = FathomConfig(db_path=tmp_path / "copres.db", site_cache_dir=tmp_path / "site_cache", nvidia_api_key="", gemini_api_key="")
    conn = open_db(cfg.db_path)
    seed_field_guides(conn, cfg)
    now_ts = 1796700000

    conn.execute(
        """
        INSERT INTO sources(id, name, tier, pedigree, region, beat, feed_url, primary_speed, eligible_speeds_json, format_kind, status) VALUES
        ('nber-wp', 'NBER Working Papers', 1, 'WORKING_PAPER', 'global', 'macro-econ', 'https://nber.org/rss', 'slow_research', '["slow_research","deep"]', 'working_paper', 'active'),
        ('essay-desk', 'Long Essayist', 2, 'INDIE_ESSAY', 'global', 'macro-econ', 'https://essay.test/rss', 'slow_read', '["fast","slow_read","deep"]', 'long_essay', 'active')
        """
    )
    nber_txt = "Customs panel across 42,000 Harmonized System shipments shows origin rules lifted intermediary tariffs 19.4%. " * 14
    essay_txt = "When rule-of-origin audits tightened in 2026, customs brokers rerouted assembly lines across ASEAN ports. " * 40
    for iid, sid, tit, txt, acc, vec in [
        ("p-nber", "nber-wp", "Origin Enforcement and Tariff Pass-Through", nber_txt, "OPEN_FULL_PDF", [1.0, 0.0, 0.0, 0.0]),
        ("p-essay", "essay-desk", "How Origin Audits Rerouted Assembly Lines", essay_txt, "OPEN_FULL_TEXT", [0.80, 0.60, 0.0, 0.0]),
    ]:
        ch = f"ch-{iid}"
        conn.execute(
            """
            INSERT INTO items(id, source_id, title, url, canonical_url, published_at, published_ts, clean_text, char_len, numeric_density, outbound_links_json, content_hash, noise_filtered, access_state, ui_icon)
            VALUES (?, ?, ?, ?, ?, '2026-12-08T00:00:00Z', ?, ?, ?, 6.0, '[]', ?, 0, ?, ?)
            """,
            (iid, sid, tit, f"https://ex.test/{iid}", f"https://ex.test/{iid}", now_ts - 3600, txt, len(txt), ch, acc, "pdf-verified" if acc == "OPEN_FULL_PDF" else "open-article"),
        )
        conn.execute("INSERT INTO embeddings_cache(content_hash, model, dim, vector_blob) VALUES (?, ?, 4, ?)", (ch, EMBED_PRIMARY_MODEL, pack_vector_f32(vec)))
        conn.execute(
            "INSERT INTO decision_scores(item_id, content_hash, judge_backend, is_primary_prob, is_promo_or_roundup_prob, india_transmission_prob, half_life, information_gain, wire_significance, primary_class, domain_confidence, region_lens, secondary_classes_json, scored_at) VALUES (?, ?, 'minimax-m3.1-flash', 0.9, 0.02, 0.1, 'lindy', 2.2, 2.0, 'EC', 0.9, 'global', '[]', '2026-12-08T00:00:00Z')",
            (iid, ch),
        )
    conn.commit()

    ed = assemble_edition_candidates(conn, cfg, NIMRouter(cfg, conn=conn, sleeper=lambda _: None), max_packets=6, now_ts=now_ts, edition_slug="edition-2026-12-08")
    assert len(ed["packets"]) == 1
    assert any(u["item_id"] == "p-nber" for u in ed["paper_to_pulse"])
    assert any(o["item_id"] == "p-essay" for o in ed["indie_long_reads"])


@pytest.mark.unit
def test_adversarial_regressions_cache_read_family_dup_multibatch_fairness_and_sqlite_bridge(tmp_path: Path) -> None:
    # 1. Poisoned truncated JSON in llm_cache is ignored on read and overwritten cleanly
    db_p = tmp_path / "adv.db"
    conn = open_db(db_p)
    cfg = FathomConfig(db_path=db_p, site_cache_dir=tmp_path / "sc", nvidia_api_key="nvapi-test", gemini_api_key="")
    seed_field_guides(conn, cfg)

    import hashlib
    msgs = [{"role": "user", "content": "check cache"}]
    ck = hashlib.sha256(
        json.dumps({"m": "minimaxai/minimax-m3.1-flash", "j": True, "t": 0.15, "msgs": msgs}, sort_keys=True).encode("utf-8")
    ).hexdigest()
    conn.execute(
        "INSERT INTO llm_cache(cache_key, model, response_text, created_at) VALUES (?, 'minimaxai/minimax-m3.1-flash', '{\"broken\":', '2026-12-08T00:00:00Z')",
        (ck,),
    )
    conn.commit()

    def good_transport(url: str, headers: dict, body: bytes, timeout: int) -> tuple[int, str]:
        return 200, json.dumps({"choices": [{"finish_reason": "stop", "message": {"content": '{"ok": true}'}}]})

    router = NIMRouter(cfg, conn=conn, transport=good_transport, sleeper=lambda _: None)
    raw, _ = router.chat_role("cross_family_critic", msgs, json_mode=True)
    assert raw == '{"ok": true}'
    assert router.call_stats["cache_hits"] == 0

    # 2. Multi-batch Editor round-robins across batches, isolates partial errors, and respects empty batch cuts
    cands = [{"cluster_id": f"stm-{i:03d}", "lead": {"title": f"Item {i}", "clean_text": "Fact body."}, "members": [{}]} for i in range(95)]

    def fair_mb_transport(url: str, headers: dict, body: bytes, timeout: int) -> tuple[int, str]:
        req = json.loads(body.decode("utf-8"))
        c_list = json.loads(req["messages"][1]["content"])["CANDIDATES"]
        first_num = int(c_list[0]["id"].split("-")[1])
        if first_num == 0:
            return 200, json.dumps({"choices": [{"message": {"content": json.dumps({"selected_ids": [c["id"] for c in c_list], "dropped": [], "desk_note": "B0"})}}]})
        if first_num == 44:
            # Intentional empty selection on Batch 1 -> must NOT dump all 44 items back in!
            return 200, json.dumps({"choices": [{"message": {"content": '{"selected_ids": [], "dropped": [], "desk_note": "Weak batch"}'}}]})
        # Batch 2 returns its top pick -> must survive round-robin even though Batch 0 had 44 items and target_count=10!
        return 200, json.dumps({"choices": [{"message": {"content": json.dumps({"selected_ids": [c_list[0]["id"]], "dropped": [], "desk_note": "B2"})}}]})

    router_mb = NIMRouter(cfg, conn=conn, transport=fair_mb_transport, sleeper=lambda _: None)
    mb_out, mb_meta = select_stream_clusters_with_editor(router_mb, cands, target_count=10)
    mb_ids = [c["cluster_id"] for c in mb_out]
    assert "stm-088" in mb_ids
    assert "stm-044" not in mb_ids
    assert mb_meta["mode"] == "editor_selected"

    # 3. Same-family duplicate (`bbc-world` + `bbc-business`) folds into 1 link & semantic Sounding bridge resolves via SQLite
    now_ts = 1796700000
    for sid, sname, ped in [
        ("ft-int", "Financial Times", "ANALYST_DESK"),
        ("bbc-world", "BBC News World", "NEWS_WIRE"),
        ("bbc-business", "BBC News Business", "NEWS_WIRE"),
        ("semafor", "Semafor", "NEWS_WIRE"),
    ]:
        conn.execute(
            "INSERT INTO sources(id, name, tier, pedigree, region, beat, feed_url, primary_speed, eligible_speeds_json, format_kind, status) VALUES (?, ?, 2, ?, 'global', 'ai-tech', 'https://ex.test/rss', 'fast', '[\"fast\"]', 'news_wire', 'active')",
            (sid, sname, ped),
        )
    for iid, sid, tit, vec in [
        ("ft-1", "ft-int", "DOJ charges Megaspeed executive over Nvidia chip diversion", [0.0, 1.0, 0.0, 0.0]),
        ("bbc-w1", "bbc-world", "Executive linked to Megaspeed charged with diverting Nvidia chips", [0.0, 0.99, 0.14, 0.0]),
        ("bbc-b1", "bbc-business", "Executive linked to Megaspeed charged with diverting Nvidia chips", [0.0, 0.99, 0.14, 0.0]),
        ("sem-1", "semafor", "Federal prosecutors charge Megaspeed associate over Nvidia export scheme", [0.0, 0.98, 0.19, 0.0]),
    ]:
        ch = f"h-{iid}"
        body_txt = (tit + ". ") * 8
        conn.execute(
            "INSERT INTO items(id, source_id, title, url, canonical_url, published_at, published_ts, clean_text, char_len, numeric_density, outbound_links_json, content_hash, noise_filtered, access_state, ui_icon) VALUES (?, ?, ?, ?, ?, '2026-12-08T10:00:00Z', ?, ?, ?, 4.0, '[]', ?, 0, 'OPEN_FULL_TEXT', 'open-article')",
            (iid, sid, tit, f"https://ex.test/{iid}", f"https://ex.test/{iid}", now_ts - 1000, body_txt, len(body_txt), ch),
        )
        conn.execute("INSERT INTO embeddings_cache(content_hash, model, dim, vector_blob) VALUES (?, ?, 4, ?)", (ch, EMBED_PRIMARY_MODEL, pack_vector_f32(vec)))
        conn.execute(
            "INSERT INTO decision_scores(item_id, content_hash, judge_backend, is_primary_prob, is_promo_or_roundup_prob, india_transmission_prob, half_life, information_gain, wire_significance, primary_class, domain_confidence, region_lens, secondary_classes_json, scored_at) VALUES (?, ?, 'minimax-m3.1-flash', 0.85, 0.05, 0.1, 'pulse', 2.2, 2.4, 'AI', 0.9, 'global', '[]', '2026-12-08T10:00:00Z')",
            (iid, ch),
        )
    conn.commit()

    # Sounding uses `sem-1`? No — use a DIFFERENT item `ft-1` vs `sem-1` omitted from content_hash & centroid so SQLite resolves `sem-1`!
    cfg_off = FathomConfig(db_path=db_p, site_cache_dir=tmp_path / "sc", nvidia_api_key="", gemini_api_key="")
    res = build_and_export_stream_wire(
        conn,
        cfg_off,
        NIMRouter(cfg_off, conn=conn, sleeper=lambda _: None),
        edition_slug="edition-2026-12-08",
        soundings=[
            {
                "accession_id": "AI·004·09",
                "headline": "Megaspeed Chip Diversion Probe",
                "sources": [{"item_id": "sem-1", "title": "Federal prosecutors charge Megaspeed associate over Nvidia export scheme"}],
            }
        ],
        exclude_item_ids={"sem-1"},
        max_entries=20,
        now_ts=now_ts,
    )
    assert len(res["entries"]) == 1
    entry = res["entries"][0]
    rel_sources = [r["source_name"] for r in entry["related_links"]]
    assert len([s for s in rel_sources if s.startswith("BBC News")]) == 1
    assert entry["edition_accession_id"] == "AI·004·09"


@pytest.mark.unit
def test_fast_convergence_feeds_soundings_and_blocks_unreranked_essay_mashup(tmp_path: Path) -> None:
    db_p = tmp_path / "conv.db"
    cfg = FathomConfig(db_path=db_p, site_cache_dir=tmp_path / "sc", nvidia_api_key="nvapi-test", gemini_api_key="")
    conn = open_db(db_p)
    seed_field_guides(conn, cfg)
    now_ts = 1796700000

    for sid, name, ped, tier, fmt in [
        ("ejil", "EJIL: Talk!", "ANALYST_DESK", 2, "analyst_dispatch"),
        ("verf", "Verfassungsblog", "ANALYST_DESK", 2, "analyst_dispatch"),
        ("ind-a", "History Essay", "INDIE_ESSAY", 3, "indie_essay"),
        ("ind-b", "Bio Essay", "INDIE_ESSAY", 3, "indie_essay"),
    ]:
        conn.execute(
            "INSERT INTO sources(id, name, tier, pedigree, region, beat, feed_url, primary_speed, eligible_speeds_json, format_kind, status) VALUES (?, ?, ?, ?, 'global', 'law', 'https://ex.test/rss', 'fast', '[\"fast\",\"deep\"]', ?, 'active')",
            (sid, name, tier, ped, fmt),
        )

    def _ins(iid: str, sid: str, title: str, text: str, vec: list[float], ig: float, ws: float) -> None:
        ch = f"h-{iid}"
        conn.execute(
            "INSERT INTO items(id, source_id, title, url, canonical_url, published_at, published_ts, clean_text, char_len, numeric_density, outbound_links_json, content_hash, noise_filtered, access_state, ui_icon) VALUES (?, ?, ?, ?, ?, '2026-12-08T10:00:00Z', ?, ?, ?, 3.0, '[]', ?, 0, 'OPEN_FULL_TEXT', 'open-article')",
            (iid, sid, title, f"https://ex.test/{iid}", f"https://ex.test/{iid}", now_ts - 900, text, len(text), ch),
        )
        conn.execute("INSERT INTO embeddings_cache(content_hash, model, dim, vector_blob) VALUES (?, ?, 4, ?)", (ch, EMBED_PRIMARY_MODEL, pack_vector_f32(vec)))
        conn.execute(
            "INSERT INTO decision_scores(item_id, content_hash, judge_backend, is_primary_prob, is_promo_or_roundup_prob, india_transmission_prob, half_life, information_gain, wire_significance, primary_class, domain_confidence, region_lens, secondary_classes_json, scored_at) VALUES (?, ?, 'minimax-m3.1-flash', 0.8, 0.05, 0.1, 'arc', ?, ?, 'HI', 0.9, 'global', '[]', '2026-12-08T10:00:00Z')",
            (iid, ch, ig, ws),
        )

    # Converged Myanmar legal ruling (high fast-stream convergence -> must feed Speed-3 packet with stream_converged=True!)
    _ins("icj-1", "ejil", "ICJ rules Myanmar responsible for Rohingya genocide", "The International Court of Justice lowered dual-intent thresholds under Bosnia precedent. " * 6, [0.85, 0.526, 0.0, 0.0], 2.0, 2.5)
    _ins("icj-2", "verf", "Preventing Genocide after the ICJ Myanmar ruling", "The ICJ held Myanmar violated the duty to prevent Rohingya genocide without requiring completion. " * 6, [0.85, 0.0, 0.526, 0.0], 1.9, 2.4)
    # Loose essay mashup (0.58 cosine, 0 shared entities, terrible rerank logit -3.8 -> MUST NOT pair!)
    _ins("ess-1", "ind-a", "How Smallpox Eradication Succeeded on Two Billion Dollars", "Ring vaccination eliminated variola globally through coordinated surveillance. " * 6, [0.0, 0.0, 1.0, 0.0], 2.2, 1.4)
    _ins("ess-2", "ind-b", "Why Antibiotic Pipelines Fail Under Broken Drug Pricing", "Hospital reimbursement prevents recovering clinical discovery investment in new antibiotics. " * 6, [0.0, 0.0, 0.58, 0.814], 2.2, 1.4)
    conn.commit()

    def rerank_transport(url: str, headers: dict, body: bytes, timeout: int) -> tuple[int, str]:
        if "ranking" in url or "rerank" in url:
            req = json.loads(body.decode("utf-8"))
            q = req["query"]["text"].lower()
            rankings = []
            for idx, p in enumerate(req["passages"]):
                pt = p["text"].lower()
                logit = 2.5 if ("myanmar" in q and "myanmar" in pt) else -3.8
                rankings.append({"index": idx, "logit": logit})
            return 200, json.dumps({"rankings": rankings})
        return 200, json.dumps({"choices": [{"message": {"content": "{}"}}]})

    router = NIMRouter(cfg, conn=conn, transport=rerank_transport, sleeper=lambda _: None)
    fast_clusters, _, _, _ = discover_fast_stream_clusters(conn, cfg, router, now_ts=now_ts)
    cands = assemble_edition_candidates(conn, cfg, router, max_packets=6, now_ts=now_ts, fast_clusters=fast_clusters)
    pkts = cands["packets"]
    assert len(pkts) == 1
    assert pkts[0]["stream_converged"] is True
    assert pkts[0]["stream_source_count"] == 2
    assert {s["item_id"] for s in pkts[0]["sources"]} == {"icj-1", "icj-2"}


@pytest.mark.unit
def test_full_source_figure_verification_and_polish_preservation(tmp_path: Path) -> None:
    cfg = FathomConfig(db_path=tmp_path / "fig.db", nvidia_api_key="nvapi-test", gemini_api_key="")
    conn = open_db(cfg.db_path)

    full_body_1 = "CEA data estimates 171.1 GW solar, satellite data puts it at 163.3 GW, and CMIE capex shows 129.0 GW. " + "Context sentence. " * 15
    full_body_2 = "Ember and GEM report India renewable capacity reached 331.7 GW versus 302 GW fossil capacity."
    # Verify figure renders via full_texts_by_idx even when short receipt doesn't contain all numbers,
    # while ABSTRACT_ONLY still blocks unread numbers!
    fig_spec = {
        "side": "left",
        "kind": "bar_compare",
        "title": "Solar capacity estimates",
        "unit": "GW",
        "source_idx": 1,
        "points": [{"label": "CEA", "value": 171.1}, {"label": "GRW", "value": 163.3}, {"label": "CMIE", "value": 129.0}],
    }
    rendered_open = verify_and_render_figure(
        fig_spec,
        {1: "CEA publishes aggregate capacity figures."},
        {1: {"source_name": "The Leap", "access_state": "OPEN_FULL_TEXT", "clean_text": "CEA publishes aggregate capacity figures."}},
        full_texts_by_idx={1: full_body_1},
    )
    assert rendered_open is not None and len(rendered_open["points"]) == 3
    blocked_abs = verify_and_render_figure(
        fig_spec,
        {1: "Abstract describes solar estimates."},
        {1: {"source_name": "Working Paper", "access_state": "ABSTRACT_ONLY", "clean_text": "Abstract describes solar estimates."}},
        full_texts_by_idx={1: full_body_1},
    )
    assert blocked_abs is None

    # Mock Writer + Critic REVISE (non-figure prose tweak) where Polish drops `figures` -> composer preserves verified figure!
    call_n = {"n": 0}

    def fig_transport(url: str, headers: dict, body: bytes, timeout: int) -> tuple[int, str]:
        call_n["n"] += 1
        req = json.loads(body.decode("utf-8"))
        sys_msg = req["messages"][0]["content"]
        if "Senior Beat Analyst" in sys_msg:
            content = json.dumps({"modalities": {"1": "ANALYST_SYNTHESIS", "2": "ANALYST_SYNTHESIS"}, "keep_indices": [1, 2], "contrast_pair_labels": ["Promise", "Practice"], "core_tension": "Solar capacity figures diverge across datasets.", "concepts_to_unpack": []})
        elif "Fact & Precision Editor" in sys_msg:
            if "REVISED DRAFT" in req["messages"][1]["content"]:
                content = json.dumps({"verdict": "PASS", "pair_forced": False, "surgical_fix": ""})
            else:
                content = json.dumps({"verdict": "REVISE", "pair_forced": False, "surgical_fix": "Clarify wording in claim only."})
        elif "PREVIOUS DRAFT" in req["messages"][1]["content"]:
            content = json.dumps({
                "headline": "Solar Capacity Estimates Diverge Across Trackers",
                "claim": "India solar figures differ across trackers [1][2].",
                "mechanism": "Plant-level vs aggregate tracking creates a gap [1][2].",
                "contrast_pair": {"labels": ["Promise", "Practice"], "left_points": ["Total renewable capacity reached 331.7 GW [2]"], "right_points": ["Trackers range from 129.0 to 171.1 GW [1]"], "open_note": ""},
                "figures": [],  # Dropped during prose-only revision!
                "tripwire": {"condition": "CEA releases plant-level data matching CMIE within 5%", "watching": "CEA monthly capacity report"},
                "receipts": [{"idx": 1, "quote": "CEA data estimates 171.1 GW solar, satellite data puts it at 163.3 GW, and CMIE capex shows 129.0 GW."}, {"idx": 2, "quote": full_body_2}],
            })
        else:
            content = json.dumps({
                "headline": "Solar Capacity Estimates Diverge Across Trackers",
                "claim": "India solar figures diverge [1][2].",
                "mechanism": "Plant-level vs aggregate tracking creates a gap [1][2].",
                "contrast_pair": {"labels": ["Promise", "Practice"], "left_points": ["Total renewable capacity reached 331.7 GW [2]"], "right_points": ["Trackers range from 129.0 to 171.1 GW [1]"], "open_note": ""},
                "figures": [fig_spec],
                "tripwire": {"condition": "CEA releases plant-level data matching CMIE within 5%", "watching": "CEA monthly capacity report"},
                "receipts": [{"idx": 1, "quote": "CEA data estimates 171.1 GW solar, satellite data puts it at 163.3 GW, and CMIE capex shows 129.0 GW."}, {"idx": 2, "quote": full_body_2}],
            })
        return 200, json.dumps({"choices": [{"message": {"content": content}}]})

    pkt = {
        "packet_id": "pkt-figtest",
        "kind": "multi_source",
        "anchor_title": "India solar capacity measurement gap",
        "beat": "energy",
        "india_linked": True,
        "sources": [
            {"idx": 1, "item_id": "i1", "source_id": "s1", "source_name": "The Leap", "tier": 2, "pedigree": "ANALYST_DESK", "title": "Solar gap", "url": "https://ex.test/1", "published_at": "2026-12-08T00:00:00Z", "access_state": "OPEN_FULL_TEXT", "evidence_depth": "FULL_DOCUMENT", "has_paywall": False, "paywall_prob": 0.0, "ui_icon": "open-article", "clean_text": full_body_1, "chunks": []},
            {"idx": 2, "item_id": "i2", "source_id": "s2", "source_name": "Phenomenal World", "tier": 2, "pedigree": "ANALYST_DESK", "title": "Renewable milestone", "url": "https://ex.test/2", "published_at": "2026-12-08T00:00:00Z", "access_state": "OPEN_FULL_TEXT", "evidence_depth": "FULL_DOCUMENT", "has_paywall": False, "paywall_prob": 0.0, "ui_icon": "open-article", "clean_text": full_body_2, "chunks": []},
        ],
    }
    composed = compose_sounding(conn, cfg, NIMRouter(cfg, conn=conn, transport=fig_transport, sleeper=lambda _: None), pkt)
    assert composed is not None
    assert composed["editorial_status"] == "READY"
    assert composed["figures"]["left"] is not None
    assert len(composed["figures"]["left"]["points"]) == 3

    # Analyst returning explicit `keep_indices: []` drops incoherent mashup cleanly (`compose_sounding -> None`)
    conn_drop = open_db(tmp_path / "drop.db")
    cfg_drop = FathomConfig(db_path=tmp_path / "drop.db", nvidia_api_key="nvapi-test", gemini_api_key="")

    def drop_transport(url: str, headers: dict, body: bytes, timeout: int) -> tuple[int, str]:
        return 200, json.dumps({"choices": [{"message": {"content": json.dumps({"modalities": {"1": "ANALYST_SYNTHESIS", "2": "ANALYST_SYNTHESIS"}, "keep_indices": [], "contrast_pair_labels": None, "core_tension": "Unrelated articles.", "concepts_to_unpack": []})}}]})

    dropped = compose_sounding(conn_drop, cfg_drop, NIMRouter(cfg_drop, conn=conn_drop, transport=drop_transport, sleeper=lambda _: None), {**pkt, "packet_id": "pkt-drop"})
    assert dropped is None


@pytest.mark.unit
def test_418_proxy_fallback_nature_family_key_and_connections_gate(tmp_path: Path) -> None:
    assert 418 in RETRYABLE_PROXY_CODES
    assert _source_family_key("oa-nature-physics") == "oa-nature"
    assert _source_family_key("oa-nature-medicine") == "oa-nature"

    # 1. HTTP 418 direct -> transparently retries via Cloudflare Worker proxy!
    cfg = FathomConfig(db_path=tmp_path / "rss.db", substack_proxy_url="https://proxy.example/fetch", feed_timeout_sec=5, nvidia_api_key="", gemini_api_key="")
    seen_targets: list[str] = []

    def fake_http_get(target: str, timeout: int) -> tuple[int, bytes]:
        seen_targets.append(target)
        if "proxy.example" not in target:
            raise urllib.error.HTTPError(target, 418, "I'm a teapot", {}, None)
        rss = b'<?xml version="1.0"?><rss><channel><item><title>RBI Bulletin Update</title><link>https://rbi.org.in/1</link><description>Substantive central bank reserve liquidity note covering over two hundred characters of real policy analysis.</description></item></channel></rss>'
        return 200, rss

    import urllib.error
    out = fetch_single_feed(
        {"id": "rbi-press", "name": "RBI Press", "feed_url": "https://rbi.org.in/press.xml", "site_url": "https://www.rbi.org.in", "requires_proxy": False},
        cfg,
        http_get=fake_http_get,
        sleeper=lambda _: None,
    )
    assert out.ok is True
    assert out.used_proxy is True
    assert len(seen_targets) == 2 and len(out.entries) == 1

    # 2. Landing-page rescue on expects_pdf=1 sets pdf_enclosure_url and upgrades 0-char entries
    import unittest.mock
    e0 = RawFeedEntry(title="Policy Brief", url="https://icrier.org/brief-1", canonical_url="https://icrier.org/brief-1", raw_published="", clean_text="", raw_tail_text="", outbound_links=[])
    fake_html = b'<html><body><nav><a href="https://icrier.org/privacy-policy.pdf">Privacy</a></nav><article><p>This policy brief analyzes India bilateral tariff exposure across electronics, chemicals, and pharmaceuticals in detail, finding asymmetric supplier switching costs across producing states and trade corridors.</p><a href="https://icrier.org/files/brief-1.pdf">Download PDF</a></article></body></html>'

    class _FakeResp:
        def __init__(self, body: bytes) -> None:
            self.headers = {"Content-Type": "text/html; charset=utf-8"}
            self._body = body
        def read(self, n: int = -1) -> bytes:
            return self._body
        def __enter__(self):
            return self
        def __exit__(self, *args):
            return False

    with unittest.mock.patch("fathom.ingest.rss.safe_urlopen", return_value=_FakeResp(fake_html)):
        rescued = enrich_short_open_entries_html([e0], {"id": "icrier", "expects_pdf": 1, "known_paywall_mode": "always_open", "pedigree": "THINK_TANK", "site_url": "https://icrier.org"})
    assert rescued == 1
    assert e0.pdf_enclosure_url == "https://icrier.org/files/brief-1.pdf"
    assert len(e0.clean_text) >= 160

    # 3. Connections Channel 2b ignores uncurated low-merit items!
    conn = open_db(cfg.db_path)
    seed_field_guides(conn, cfg)
    for ts_row in conn.execute("SELECT slug FROM threads LIMIT 2").fetchall():
        conn.execute("UPDATE threads SET centroid_vector_json = '[1.0, 0.0, 0.0, 0.0]' WHERE slug = ?", (ts_row[0],))
    conn.execute("INSERT INTO sources(id, name, tier, pedigree, region, beat, feed_url) VALUES ('s-blog', 'Random Blog', 3, 'INDIE_BLOG', 'global', 'tech', 'https://ex.test/rss')")
    conn.execute("INSERT INTO items(id, source_id, title, url, canonical_url, published_at, published_ts, clean_text, char_len, numeric_density, outbound_links_json, content_hash, noise_filtered, access_state, ui_icon) VALUES ('low-it', 's-blog', 'Uncurated chatter', 'https://ex.test/low', 'https://ex.test/low', '2026-12-08T00:00:00Z', 1796700000, 'Some chatter bridging topics.', 500, 1.0, '[]', 'h-low', 0, 'OPEN_FULL_TEXT', 'open-article')")
    conn.execute("INSERT INTO embeddings_cache(content_hash, model, dim, vector_blob) VALUES ('h-low', ?, 4, ?)", (EMBED_PRIMARY_MODEL, pack_vector_f32([1.0, 0.0, 0.0, 0.0])))
    conn.execute("INSERT INTO decision_scores(item_id, content_hash, judge_backend, is_primary_prob, is_promo_or_roundup_prob, india_transmission_prob, half_life, information_gain, primary_class, domain_confidence, region_lens, secondary_classes_json, scored_at) VALUES ('low-it', 'h-low', 'minimax', 0.4, 0.2, 0.1, 'pulse', 1.4, 'AI', 0.8, 'global', '[]', '2026-12-08T00:00:00Z')")
    conn.commit()
    router_conn = NIMRouter(cfg, conn=conn, transport=lambda *a, **k: (200, "{}"), sleeper=lambda _: None)
    crossings = discover_and_adjudicate_crossings(conn, [], router_conn)
    assert crossings == []


@pytest.mark.unit
def test_editor_note_parser_validates_links_and_blocks_greeting_slop(tmp_path: Path) -> None:
    refs = {"S1": "https://example.org/ecb", "D1": "/stories/ec-004-01/"}
    good = parse_editor_note_paragraphs(
        [
            "Central banks diverged sharply this morning as [the ECB trimmed its deposit rate](S1) while inflation expectations stayed sticky across services.",
            "Elsewhere, look closely at [our latest investigation](D1) showing how energy traders absorbed shadow-fleet spreads without raising pump prices [missing](S99).",
        ],
        refs,
    )
    assert len(good) == 2
    assert good[0][1] == {"text": "the ECB trimmed its deposit rate", "url": "https://example.org/ecb"}
    assert good[1][1] == {"text": "our latest investigation", "url": "/stories/ec-004-01/"}
    # Unknown ref `[missing](S99)` downgraded safely to plain text!
    assert all(seg.get("url") != "S99" for seg in good[1])

    bad = parse_editor_note_paragraphs(
        [
            "Good morning readers! Here is everything happening across [the ECB release](S1) and global bond desks in today's news roundup.",
            "Click through to read more about [our analysis](D1) on international markets and shipping routes today.",
        ],
        refs,
    )
    assert bad == []

    slop = parse_editor_note_paragraphs(
        [
            "The day's most consequential developments center on [the ECB release](S1) and underscore the high stakes for European bond desks.",
            "On the scientific front, [our analysis](D1) highlights the dual nature of today's news and pushes the boundaries of what is possible.",
        ],
        refs,
    )
    assert slop == []

    # Offline router returns [] cleanly
    cfg = FathomConfig(db_path=tmp_path / "en.db", nvidia_api_key="", gemini_api_key="")
    assert compose_stream_editor_note(NIMRouter(cfg, sleeper=lambda _: None), [{"lead_link": {"url": "https://ex.test/1"}, "delta_line": "x"}] * 6) == []


@pytest.mark.unit
def test_append_desk_note_dedupes_by_edition_and_keeps_newest_first(tmp_path: Path) -> None:
    from fathom.desk.editor_persona import append_desk_note

    p = tmp_path / "notes.json"
    n1 = {
        "id": "note-2026-12-09-am",
        "edition_slug": "edition-2026-12-09-am",
        "edition_no": 5,
        "published_at": "2026-12-09T06:00:00Z",
        "kicker": "Macro",
        "headline": "First take",
        "paragraphs": [[{"text": "Body one."}]],
    }
    n2 = {**n1, "id": "note-2026-12-10-pm", "edition_slug": "edition-2026-12-10-pm", "edition_no": 6, "published_at": "2026-12-10T18:00:00Z", "headline": "Second take"}
    n2_rev = {**n2, "headline": "Second take revised"}

    append_desk_note(p, n1)
    append_desk_note(p, n2)
    out = append_desk_note(p, n2_rev)
    assert [n["headline"] for n in out["notes"]] == ["Second take revised", "First take"]
