"""Unit & contract tests for 8-Domain Governed Taxonomy, Orthogonal Region Lens, `Varia` Valve, `DecisionJudge`, `Stream`, and `Network`."""

from __future__ import annotations

import json
from pathlib import Path

from fathom.catalogue import (
    allocate_accession_id,
    classify_domain_and_lenses,
    discover_emergent_varia_clusters,
    enrich_edition_with_catalogue_metadata,
    provenance_for_pedigree,
)
from fathom.config import FathomConfig
from fathom.db import open_db, pack_vector_f32
from fathom.llm.decisions import DecisionJudge
from fathom.llm.registry import EMBED_PRIMARY_MODEL
from fathom.llm.router import NIMRouter
from fathom.memory.connections import discover_and_adjudicate_crossings, export_connections_atlas
from fathom.pipeline.orchestrator import seed_field_guides
from fathom.signals.stream import META_SLOP_RE, build_and_export_stream_wire


def test_governed_8_domains_orthogonal_region_varia_valve_and_emergence(tmp_path: Path) -> None:
    conn = open_db(tmp_path / "cat.db")

    # 1. Ming Dynasty military grain logistics -> HI (History, Law & Institutions) + china-asia, NEVER Money!
    d_ming = classify_domain_and_lenses(
        beat="macro-econ",
        title="Bureaucratic Rigidity and Battle Outcomes: Evidence from Military Logistics in the Ming Dynasty",
        text="A 1492 Ming dynasty reform shifted military grain delivery from salt merchants to garrisons, documented in court records.",
    )
    assert d_ming["domain_code"] == "HI"
    assert d_ming["region_lens"] == "china-asia"

    # 2. Neuroscience / Parkinson's cell biology -> SC (Science & Biology), NEVER Tech!
    d_bio = classify_domain_and_lenses(
        beat="science",
        title="Investigation of disease-relevant lysine acetylation sites in alpha-synuclein",
        text="Mutagenesis and cell biological investigations in Parkinson's disease cortical neurons.",
    )
    assert d_bio["domain_code"] == "SC"

    # 3. RBI MSME credit speech -> EC (Macro & Markets) + orthogonal region_lens="india"!
    d_rbi = classify_domain_and_lenses(
        region="india",
        beat="central-banks",
        title="RBI Governor Address on MSME Credit Flow and GDP",
        text="MSMEs account for 31% of Indian GDP and bank credit liquidity.",
    )
    assert d_rbi["domain_code"] == "EC"
    assert d_rbi["region_lens"] == "india" and d_rbi["india_lens"] is True

    # 4. Unrelated literary/philosophical reflection -> VA (Varia escape valve, never forced!)
    d_varia = classify_domain_and_lenses(
        title="On Walking Slowly Through Autumn Rain",
        text="Reflections on silence, tea cups, and notebooks in an quiet mountain village.",
    )
    assert d_varia["domain_code"] == "VA"
    assert d_varia["domain_confidence"] < 0.45

    assert provenance_for_pedigree("CENTRAL_BANK", 1)["glyph"] == "■"
    assert provenance_for_pedigree("WORKING_PAPER", 1)["glyph"] == "▲"
    assert provenance_for_pedigree("ANALYST_DESK", 2)["glyph"] == "◆"
    assert provenance_for_pedigree("INDIE_BLOG", 3)["glyph"] == "●"
    assert provenance_for_pedigree("INDIE_ESSAY", 3)["glyph"] == "○"

    acc1 = allocate_accession_id(conn, edition_slug="edition-2026-11-29", object_kind="SOUNDING", object_key="pkt-a", class_code="AI")
    acc1_again = allocate_accession_id(conn, edition_slug="edition-2026-11-29", object_kind="SOUNDING", object_key="pkt-a", class_code="AI")
    acc_s = allocate_accession_id(conn, edition_slug="edition-2026-11-29", object_kind="STREAM", object_key="stm-1", class_code="HI")
    assert acc1 == "AI·001·01" and acc1_again == "AI·001·01"
    assert acc_s == "HI·001·S01"

    soundings = [
        {
            "packet_id": "pkt-a",
            "headline": "Lean Theorem Proving Crosses New Milestone",
            "claim": "Claude formalized a 17M-line Lean proof of the Riemann Hypothesis [1].",
            "mechanism": "Automated proof checkers verified each lemma [1].",
            "beat": "tech",
            "india_linked": False,
            "sources": [{"item_id": "i1", "pedigree": "WORKING_PAPER", "tier": 1, "region": "global"}],
            "receipts": [{"idx": 1, "pedigree": "WORKING_PAPER", "quote": "17M-line Lean proof"}],
            "figures": {"left": {"svg": "<svg></svg>"}, "right": None},
            "tripwire": {"condition": "Replication fails"},
        }
    ]
    meta = enrich_edition_with_catalogue_metadata(conn, "edition-2026-11-29", soundings, [], [])
    assert meta["drawer_code"] == "001"
    assert soundings[0]["domain_code"] == "AI"
    assert soundings[0]["receipts"][0]["locator"] == "AI·001·01·q1"

    # 5. Thresholded Varia emergence detector proposes ONLY when >= min_items across >= min_distinct_sources cluster tightly
    for s_idx in range(3):
        conn.execute(
            "INSERT INTO sources(id, name, tier, pedigree, region, beat, feed_url) VALUES (?, ?, 2, 'INDIE_ESSAY', 'global', 'essay', 'https://x.com/rss')",
            (f"src-{s_idx}", f"Source {s_idx}"),
        )
    for k in range(8):
        iid = f"space-{k}"
        ch = f"hspace-{k}"
        conn.execute(
            """
            INSERT INTO items(id, source_id, title, url, canonical_url, published_at, published_ts, clean_text, char_len, numeric_density, outbound_links_json, content_hash, noise_filtered)
            VALUES (?, ?, ?, 'https://x.com/1', 'https://x.com/1', '2026-11-28T00:00:00Z', 1795900000, 'Orbital debris and LEO constellation spectrum.', 600, 1.0, '[]', ?, 0)
            """,
            (iid, f"src-{k % 3}", f"LEO Orbital Mechanics Part {k}", ch),
        )
        conn.execute(
            "INSERT INTO decision_scores(item_id, content_hash, judge_backend, primary_class, scored_at) VALUES (?, ?, 'test', 'VA', '2026-11-28T00:00:00Z')",
            (iid, ch),
        )
        conn.execute(
            "INSERT INTO embeddings_cache(content_hash, model, dim, vector_blob) VALUES (?, ?, 4, ?)",
            (ch, EMBED_PRIMARY_MODEL, pack_vector_f32([0.0, 0.0, 0.98, 0.05])),
        )
    conn.commit()

    proposals = discover_emergent_varia_clusters(conn, min_items=8, min_distinct_sources=3)
    assert len(proposals) == 1 and proposals[0]["cluster_size"] == 8 and proposals[0]["distinct_sources"] == 3


def test_decision_judge_gemini_decisions_and_low_confidence_varia_valve(tmp_path: Path) -> None:
    conn = open_db(tmp_path / "dec.db")

    fb_judge = DecisionJudge(conn, router=None)
    promo_sc = fb_judge.score_item(
        {
            "id": "roundup-1",
            "content_hash": "h-roundup",
            "title": "Friday Assorted Links and Open Thread",
            "clean_text": "Open thread and weekly roundup of assorted links for subscribers.",
            "pedigree": "INDIE_BLOG",
            "tier": 3,
            "char_len": 900,
            "numeric_density": 0.2,
            "outbound_links": [f"https://example.com/{i}" for i in range(15)],
        }
    )
    assert promo_sc.is_promo_or_roundup_prob >= 0.60

    call_no = {"n": 0}

    def mock_gemini_transport(url: str, headers: dict, body: bytes, timeout: int) -> tuple[int, str]:
        assert "v1beta/decisions" in url
        req_obj = json.loads(body.decode("utf-8"))
        assert req_obj["model"] == "gemini-decision-1"
        if "genuine_structural_tie" in req_obj["questions"]:
            return 200, json.dumps({"answers": {"genuine_structural_tie": {"noul": 0.41, "confidence": 0.59}}})
        call_no["n"] += 1
        if call_no["n"] == 1:
            return 200, json.dumps(
                {
                    "answers": {
                        "is_primary_or_original": {"noul": 0.96, "confidence": 0.96},
                        "is_promo_or_roundup": {"noul": 0.03, "confidence": 0.97},
                        "has_india_transmission": {"noul": 0.93, "confidence": 0.93},
                        "half_life": {"choice": "lindy", "confidence": 0.85},
                        "subject_domain": {"choice": "EN", "probabilities": {"EN": 0.68, "EC": 0.24, "GP": 0.08}, "confidence": 0.68},
                        "information_gain": {"score": 2.68, "confidence": 0.88},
                    }
                }
            )
        # Second call returns weak diffuse probabilities (< 0.45) -> must route to VA (`Varia`)!
        return 200, json.dumps(
            {
                "answers": {
                    "is_primary_or_original": {"noul": 0.65, "confidence": 0.65},
                    "is_promo_or_roundup": {"noul": 0.05, "confidence": 0.95},
                    "has_india_transmission": {"noul": 0.04, "confidence": 0.96},
                    "half_life": {"choice": "lindy", "confidence": 0.70},
                    "subject_domain": {"choice": "EC", "probabilities": {"EC": 0.31, "HI": 0.28, "SO": 0.25, "VA": 0.16}, "confidence": 0.31},
                    "information_gain": {"score": 2.10, "confidence": 0.80},
                }
            }
        )

    cfg = FathomConfig(gemini_api_key="gem-test-key", db_path=tmp_path / "dec.db")
    router = NIMRouter(cfg, conn=conn, transport=mock_gemini_transport, sleeper=lambda _: None)
    live_judge = DecisionJudge(conn, router=router)

    sc1 = live_judge.score_item(
        {
            "id": "rbi-paper-1",
            "content_hash": "h-rbi-1",
            "source_name": "RBI Working Papers",
            "pedigree": "WORKING_PAPER",
            "tier": 1,
            "title": "Critical Mineral Import Bottlenecks in Indian EV Battery Manufacturing",
            "clean_text": "Empirical customs panel of lithium carbonate and cobalt imports across Indian ports.",
            "published_at": "2026-11-28T00:00:00Z",
        }
    )
    assert sc1.primary_class == "EN"
    assert "EC" in sc1.secondary_classes
    assert sc1.region_lens == "india"  # Orthogonal geography!

    sc2 = live_judge.score_item(
        {
            "id": "ambig-essay",
            "content_hash": "h-ambig",
            "source_name": "Works in Progress",
            "pedigree": "INDIE_ESSAY",
            "tier": 2,
            "title": "The History of Concrete Sidewalks",
            "clean_text": "An essay on municipal pavements and walking habits.",
            "published_at": "2026-11-28T00:00:00Z",
        }
    )
    assert sc2.primary_class == "VA"  # Anti-shoehorn valve triggered at 0.31 < 0.45!

    ok_tie, prob_tie = live_judge.calibrate_crossing_tie("Thread A / Thread B", "Both involve batteries")
    assert ok_tie is False and prob_tie == 0.41


def test_stream_wire_clustering_anti_slop_and_cross_domain_network(tmp_path: Path) -> None:
    cfg = FathomConfig(
        nvidia_api_key="nim-test",
        db_path=tmp_path / "sn.db",
        site_cache_dir=tmp_path / "site_cache",
    )
    conn = open_db(cfg.db_path)
    seed_field_guides(conn, cfg)

    conn.execute(
        """
        INSERT INTO sources(id, name, tier, pedigree, region, beat, feed_url, last_status) VALUES
        ('nber-new', 'NBER Working Papers', 1, 'WORKING_PAPER', 'global', 'macro-econ', 'https://nber.org/rss', 'OK 200'),
        ('sub-cphys', 'Construction Physics', 2, 'INDIE_ESSAY', 'global', 'energy-climate', 'https://cphys.com/feed', 'OK 200'),
        ('radar-1', 'Macro Radar', 3, 'MICROBLOG_RADAR', 'global', 'macro-econ', 'https://bsky.app/x', 'OK 200')
        """
    )
    now_ts = 1795900000
    conn.execute(
        """
        INSERT INTO items(
            id, source_id, title, url, canonical_url, published_at, published_ts, clean_text, char_len,
            numeric_density, outbound_links_json, content_hash, noise_filtered, access_state, ui_icon
        ) VALUES
        ('it-nber', 'nber-new', 'Gallium Export Quotas and AI Datacenter Transformer Queues', 'https://www.nber.org/papers/w39999', 'https://www.nber.org/papers/w39999', '2026-11-28T10:00:00Z', ?, 'Chinese gallium export licensing cut shipments 28% in Q3, delaying high-voltage power electronics and AI datacenter grid interconnections by 14 months.', 1400, 6.2, '[]', 'hash-nber', 0, 'OPEN_FULL_PDF', 'pdf-verified'),
        ('it-blog', 'sub-cphys', 'Why AI Datacenters Hit a Mineral and Transformer Wall', 'https://cphys.com/p/transformer-wall', 'https://cphys.com/p/transformer-wall', '2026-11-28T14:00:00Z', ?, 'Hyperscale AI clusters face a 14-month interconnection bottleneck after gallium and grain-oriented electrical steel constraints tightened.', 1900, 4.5, '["https://www.nber.org/papers/w39999"]', 'hash-blog', 0, 'OPEN_FULL_TEXT', 'open-article'),
        ('it-radar', 'radar-1', 'Must read NBER w39999', 'https://bsky.app/post/99', 'https://bsky.app/post/99', '2026-11-28T15:00:00Z', ?, 'Short post', 40, 0.0, '["https://www.nber.org/papers/w39999"]', 'hash-rad', 1, 'STUB_OR_NOISE', 'none')
        """,
        (now_ts - 3600, now_ts - 1800, now_ts - 900),
    )

    v_bridge = [0.7, 0.7, 0.0, 0.0]
    v_minerals = [0.9, 0.2, 0.0, 0.0]
    v_ai = [0.2, 0.9, 0.0, 0.0]
    for ch, vec in [("hash-nber", v_bridge), ("hash-blog", v_bridge)]:
        conn.execute(
            "INSERT INTO embeddings_cache(content_hash, model, dim, vector_blob) VALUES (?, ?, 4, ?)",
            (ch, EMBED_PRIMARY_MODEL, pack_vector_f32(vec)),
        )
    conn.execute("UPDATE threads SET centroid_vector_json = ? WHERE guide_slug = 'critical-minerals'", (json.dumps(v_minerals),))
    conn.execute("UPDATE threads SET centroid_vector_json = ? WHERE guide_slug = 'ai-and-power'", (json.dumps(v_ai),))
    conn.commit()

    def mock_nim_transport(url: str, headers: dict, body: bytes, timeout: int) -> tuple[int, str]:
        req = json.loads(body.decode("utf-8"))
        sys_msg = (req.get("messages") or [{}])[0].get("content", "")
        if "Techmeme-sharp" in sys_msg:
            return 200, json.dumps(
                {
                    "choices": [
                        {
                            "message": {
                                "content": json.dumps(
                                    {
                                        "1": "Chinese gallium export quotas cut shipments 28%, extending AI datacenter grid transformer queues by 14 months"
                                    }
                                )
                            }
                        }
                    ]
                }
            )
        if "structural links between two Fathom Running Threads" in sys_msg:
            return 200, json.dumps(
                {
                    "choices": [
                        {
                            "message": {
                                "content": json.dumps(
                                    {
                                        "has_tie": True,
                                        "link_kind": "SHARED_BOTTLENECK",
                                        "reason_sentence": "Gallium export caps delay power electronics and high-voltage transformers required for AI datacenter campuses.",
                                    }
                                )
                            }
                        }
                    ]
                }
            )
        return 200, json.dumps({"choices": [{"message": {"content": '{"verdict": "APPROVED", "critique": "Concrete physical bottleneck."}'}}]})

    assert META_SLOP_RE.search("This paper explores how export controls work") is not None

    router = NIMRouter(cfg, conn=conn, transport=mock_nim_transport, sleeper=lambda _: None)
    stream_payload = build_and_export_stream_wire(
        conn,
        cfg,
        router,
        edition_slug="edition-2026-11-29",
        max_entries=10,
        now_ts=now_ts,
    )
    assert stream_payload["total_entries"] == 1
    e0 = stream_payload["entries"][0]
    assert e0["cluster_badge"] == "CONVERGED"
    assert e0["domain_code"] in ("EN", "AI", "GP")
    assert e0["source_count"] == 2
    assert e0["lead_link"]["source_name"] == "NBER Working Papers"
    assert e0["lead_link"]["provenance_glyph"] == "▲"
    assert e0["thread_hook"]["guide_slug"] != e0["secondary_thread_hook"]["guide_slug"]

    crossings = discover_and_adjudicate_crossings(
        conn,
        [],
        router=router,
        stream_entries=stream_payload["entries"],
    )
    assert len(crossings) == 1 and crossings[0]["approved"] is True

    net_stats = export_connections_atlas(conn, cfg.site_cache_dir / "connections.json")
    assert net_stats["atlas_edges"] == 1
    net_json = json.loads((cfg.site_cache_dir / "network.json").read_text(encoding="utf-8"))
    edge0 = net_json["edges"][0]
    assert edge0["is_cross_guide"] is True
    assert edge0["verb_label"] == "Shared bottleneck"
    assert len(edge0["receipts"]) == 2
