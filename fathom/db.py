"""SQLite database initialization, non-destructive schema migrations, binary vector codecs, and repositories."""

from __future__ import annotations

import json
import sqlite3
import sys
from array import array
from pathlib import Path
from typing import Sequence


def pack_vector_f32(vec: Sequence[float]) -> bytes:
    """Pack float sequence into little-endian IEEE-754 float32 bytes (~4x smaller & ~15x faster than JSON)."""
    arr = array("f", vec)
    if sys.byteorder != "little":
        arr.byteswap()
    return arr.tobytes()


def unpack_vector_f32(blob: bytes) -> array:
    """Unpack little-endian IEEE-754 float32 bytes into a Python `array('f')`."""
    arr = array("f")
    arr.frombytes(blob)
    if sys.byteorder != "little":
        arr.byteswap()
    return arr


BASE_SCHEMA_SQL = """
PRAGMA journal_mode=WAL;
PRAGMA foreign_keys=ON;

CREATE TABLE IF NOT EXISTS sources (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    tier INTEGER NOT NULL,
    pedigree TEXT NOT NULL,
    region TEXT NOT NULL,
    beat TEXT NOT NULL,
    feed_url TEXT NOT NULL,
    site_url TEXT DEFAULT '',
    requires_proxy INTEGER DEFAULT 0,
    expects_pdf INTEGER DEFAULT 0,
    known_paywall_mode TEXT DEFAULT 'auto', -- 'auto' | 'always_open' | 'hard_paywall' | 'freemium'
    ingest_kind TEXT DEFAULT 'rss',
    primary_speed TEXT DEFAULT 'slow_read',
    eligible_speeds_json TEXT DEFAULT '["fast","slow_read","deep"]',
    format_kind TEXT DEFAULT 'analyst_dispatch',
    status TEXT DEFAULT 'active',
    status_reason TEXT DEFAULT '',
    verified_at TEXT DEFAULT '',
    etag TEXT DEFAULT '',
    last_modified TEXT DEFAULT '',
    last_status TEXT,
    item_count INTEGER DEFAULT 0,
    updated_at TEXT
);

CREATE TABLE IF NOT EXISTS items (
    id TEXT PRIMARY KEY,
    source_id TEXT NOT NULL,
    title TEXT NOT NULL,
    url TEXT NOT NULL,
    canonical_url TEXT NOT NULL,
    doi TEXT DEFAULT '',
    published_at TEXT NOT NULL,
    published_ts INTEGER DEFAULT 0,
    first_seen_at TEXT DEFAULT '',
    clean_text TEXT NOT NULL,
    char_len INTEGER NOT NULL,
    full_char_len INTEGER DEFAULT 0,
    word_count INTEGER DEFAULT 0,
    numeric_density REAL NOT NULL,
    outbound_links_json TEXT NOT NULL,
    content_hash TEXT NOT NULL,
    noise_filtered INTEGER NOT NULL DEFAULT 0,
    noise_reason TEXT DEFAULT '',
    -- Epistemic Provenance & PDF/Paywall Tracking
    access_state TEXT NOT NULL DEFAULT 'OPEN_FULL_TEXT',
    evidence_depth TEXT NOT NULL DEFAULT 'FULL_DOCUMENT',
    has_paywall INTEGER NOT NULL DEFAULT 0,
    paywall_prob REAL NOT NULL DEFAULT 0.0,
    ui_icon TEXT NOT NULL DEFAULT 'open-article',
    is_satire INTEGER NOT NULL DEFAULT 0,
    pdf_url TEXT DEFAULT '',
    pdf_local_path TEXT DEFAULT '',
    pdf_status TEXT DEFAULT '',
    pdf_page_count INTEGER DEFAULT 0,
    FOREIGN KEY (source_id) REFERENCES sources(id)
);

CREATE INDEX IF NOT EXISTS idx_items_published_ts ON items(published_ts DESC);
CREATE INDEX IF NOT EXISTS idx_items_source_id ON items(source_id);
CREATE INDEX IF NOT EXISTS idx_items_access_state ON items(access_state);

CREATE VIRTUAL TABLE IF NOT EXISTS items_fts USING fts5(
    id UNINDEXED,
    source_id UNINDEXED,
    title,
    clean_text
);

CREATE TABLE IF NOT EXISTS document_chunks (
    item_id TEXT NOT NULL,
    chunk_index INTEGER NOT NULL,
    section_kind TEXT NOT NULL,
    page_start INTEGER,
    page_end INTEGER,
    extraction_method TEXT NOT NULL,
    text TEXT NOT NULL,
    PRIMARY KEY (item_id, chunk_index),
    FOREIGN KEY (item_id) REFERENCES items(id) ON DELETE CASCADE
);

CREATE VIRTUAL TABLE IF NOT EXISTS document_chunks_fts USING fts5(
    item_id UNINDEXED,
    chunk_index UNINDEXED,
    section_kind UNINDEXED,
    page_start UNINDEXED,
    text
);

CREATE TABLE IF NOT EXISTS access_verdicts (
    item_id TEXT PRIMARY KEY,
    content_hash TEXT NOT NULL,
    access_state TEXT NOT NULL,
    has_paywall INTEGER NOT NULL,
    paywall_prob REAL NOT NULL,
    is_satire INTEGER NOT NULL DEFAULT 0,
    satire_prob REAL NOT NULL DEFAULT 0.0,
    classifier_model TEXT NOT NULL,
    calibrated_by TEXT DEFAULT '',
    reason TEXT DEFAULT '',
    classified_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS fetch_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id TEXT NOT NULL,
    source_id TEXT NOT NULL,
    status TEXT NOT NULL,
    http_code INTEGER DEFAULT 0,
    used_proxy INTEGER DEFAULT 0,
    item_count INTEGER DEFAULT 0,
    new_item_count INTEGER DEFAULT 0,
    latency_ms INTEGER DEFAULT 0,
    error TEXT DEFAULT '',
    fetched_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS embeddings_cache (
    content_hash TEXT NOT NULL,
    model TEXT NOT NULL,
    dim INTEGER NOT NULL,
    vector_json TEXT NOT NULL DEFAULT '',
    vector_blob BLOB DEFAULT NULL,
    PRIMARY KEY (content_hash, model)
);

CREATE TABLE IF NOT EXISTS llm_cache (
    cache_key TEXT PRIMARY KEY,
    model TEXT NOT NULL,
    response_text TEXT NOT NULL,
    created_at TEXT NOT NULL
);

-- Multi-Horizon Memory: Field Guides (Slow Rooms), Running Threads (The Plot), Tripwires & Crossings
CREATE TABLE IF NOT EXISTS field_guides (
    slug TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    subtitle TEXT NOT NULL,
    lens_summary TEXT NOT NULL,
    sort_order INTEGER NOT NULL DEFAULT 0,
    active INTEGER NOT NULL DEFAULT 1,
    standing_anchors_json TEXT NOT NULL DEFAULT '[]',
    overview_markdown TEXT NOT NULL DEFAULT '',
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS threads (
    slug TEXT PRIMARY KEY,
    guide_slug TEXT NOT NULL,
    question TEXT NOT NULL,
    story_so_far TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'OPEN', -- 'OPEN' | 'INFLECTING' | 'CONTESTED' | 'REVISED' | 'RESOLVED'
    scoreboard_json TEXT NOT NULL DEFAULT '[]',
    centroid_vector_json TEXT DEFAULT '',
    corroborating_count INTEGER NOT NULL DEFAULT 0,
    started_at TEXT DEFAULT '',
    updated_at TEXT NOT NULL,
    FOREIGN KEY (guide_slug) REFERENCES field_guides(slug)
);

CREATE TABLE IF NOT EXISTS thread_nodes (
    id TEXT PRIMARY KEY,
    thread_slug TEXT NOT NULL,
    event_date TEXT NOT NULL,
    transition_type TEXT NOT NULL, -- 'OPENED' | 'TWIST' | 'MIND_CHANGED' | 'SURPRISE_TRIGGERED'
    headline TEXT NOT NULL,
    body_note TEXT NOT NULL,
    prior_view TEXT DEFAULT '',
    revised_view TEXT DEFAULT '',
    source_item_ids_json TEXT NOT NULL DEFAULT '[]',
    created_at TEXT NOT NULL,
    FOREIGN KEY (thread_slug) REFERENCES threads(slug)
);

CREATE VIRTUAL TABLE IF NOT EXISTS thread_nodes_fts USING fts5(
    id UNINDEXED,
    thread_slug UNINDEXED,
    headline,
    body_note,
    prior_view,
    revised_view
);

CREATE TABLE IF NOT EXISTS tripwires (
    id TEXT PRIMARY KEY,
    packet_id TEXT NOT NULL,
    thread_slug TEXT DEFAULT '',
    claim_headline TEXT NOT NULL,
    condition_text TEXT NOT NULL,
    watching_metric TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'HOLDING', -- 'HOLDING' | 'STRAINED' | 'TRIPPED'
    status_reason TEXT DEFAULT '',
    triggered_by_item_id TEXT DEFAULT '',
    created_at TEXT NOT NULL,
    last_checked_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_tripwires_thread ON tripwires(thread_slug, status);

CREATE TABLE IF NOT EXISTS thread_crossings (
    id TEXT PRIMARY KEY,
    thread_a TEXT NOT NULL,
    thread_b TEXT NOT NULL,
    crossing_date TEXT NOT NULL,
    link_kind TEXT NOT NULL, -- 'SHARED_MECHANISM' | 'SHARED_BOTTLENECK' | 'POLICY_SPILLOVER' | 'EMPIRICAL_CONTRADICTION' | 'SHARED_ACTOR'
    reason_sentence TEXT NOT NULL,
    source_item_ids_json TEXT NOT NULL DEFAULT '[]',
    proposer_model TEXT NOT NULL,
    skeptic_model TEXT NOT NULL,
    skeptic_verdict TEXT NOT NULL, -- 'APPROVED' | 'BORDERLINE_EIC'
    approved INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_crossings_pair ON thread_crossings(thread_a, thread_b);

CREATE TABLE IF NOT EXISTS published_leaves (
    packet_id TEXT PRIMARY KEY,
    edition_slug TEXT NOT NULL,
    thread_slug TEXT DEFAULT '',
    headline TEXT NOT NULL,
    claim TEXT NOT NULL,
    mechanism TEXT NOT NULL,
    tripwire_condition TEXT DEFAULT '',
    watching_metric TEXT DEFAULT '',
    leaf_json TEXT NOT NULL,
    published_at TEXT NOT NULL
);

CREATE VIRTUAL TABLE IF NOT EXISTS published_leaves_fts USING fts5(
    packet_id UNINDEXED,
    edition_slug UNINDEXED,
    headline,
    claim,
    mechanism,
    tripwire_condition
);

CREATE TABLE IF NOT EXISTS indicators_cache (
    indicator_id TEXT PRIMARY KEY,
    provider TEXT NOT NULL,
    title TEXT NOT NULL,
    unit TEXT NOT NULL,
    source_url TEXT NOT NULL,
    guide_slug TEXT DEFAULT '',
    thread_slug TEXT DEFAULT '',
    series_json TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS literature_cache (
    work_id TEXT PRIMARY KEY,
    lookup_key TEXT NOT NULL,
    title TEXT NOT NULL,
    venue TEXT DEFAULT '',
    pub_year INTEGER DEFAULT 0,
    is_oa INTEGER DEFAULT 0,
    oa_pdf_url TEXT DEFAULT '',
    abstract_text TEXT DEFAULT '',
    neighbors_json TEXT NOT NULL DEFAULT '[]',
    updated_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_literature_lookup_key ON literature_cache(lookup_key);

CREATE TABLE IF NOT EXISTS pipeline_runs (
    run_id TEXT PRIMARY KEY,
    stage TEXT NOT NULL,
    status TEXT NOT NULL,
    started_at TEXT NOT NULL,
    finished_at TEXT DEFAULT '',
    stats_json TEXT NOT NULL DEFAULT '{}',
    error_text TEXT DEFAULT ''
);

CREATE TABLE IF NOT EXISTS golden_taste (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at TEXT NOT NULL,
    packet_or_item_id TEXT NOT NULL,
    action TEXT NOT NULL, -- 'APPROVE' | 'KILL' | 'EDIT'
    critic_verdict_before TEXT DEFAULT '',
    headline TEXT NOT NULL,
    eic_note TEXT DEFAULT '',
    snapshot_json TEXT NOT NULL
);

-- v16 Catalogue Drawers & Permanent Accession Numbers (`IN·001·01`, `001·R1`, `TE·001·S01`)
CREATE TABLE IF NOT EXISTS editions_registry (
    edition_slug TEXT PRIMARY KEY,
    drawer_no INTEGER NOT NULL UNIQUE,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS accession_ledger (
    accession_id TEXT PRIMARY KEY,
    edition_slug TEXT NOT NULL,
    drawer_no INTEGER NOT NULL,
    object_kind TEXT NOT NULL, -- 'SOUNDING' | 'UNHEARD' | 'OPENING_LINE' | 'STREAM' | 'DEACCESSIONED'
    object_key TEXT NOT NULL,  -- packet_id or item_id or cluster_id
    class_code TEXT NOT NULL,  -- 'IN' | 'MO' | 'TE' | 'PO'
    seq_no INTEGER NOT NULL,
    created_at TEXT NOT NULL,
    UNIQUE(edition_slug, object_kind, object_key)
);

CREATE INDEX IF NOT EXISTS idx_accession_lookup ON accession_ledger(object_kind, object_key);

-- Calibrated System-1 Decision Cache (`gemini-decision-1` or structural fallback)
CREATE TABLE IF NOT EXISTS decision_scores (
    item_id TEXT PRIMARY KEY,
    content_hash TEXT NOT NULL,
    judge_backend TEXT NOT NULL, -- 'gemini-decision-1' | 'calibrated-fallback-v2'
    is_primary_prob REAL NOT NULL DEFAULT 0.5,
    is_promo_or_roundup_prob REAL NOT NULL DEFAULT 0.1,
    india_transmission_prob REAL NOT NULL DEFAULT 0.0,
    half_life TEXT NOT NULL DEFAULT 'arc', -- 'pulse' | 'arc' | 'lindy'
    information_gain REAL NOT NULL DEFAULT 1.5, -- 0.0 .. 3.0 calibrated rubric (Slow/Deep analytical depth)
    wire_significance REAL NOT NULL DEFAULT 0.0, -- 0.0 .. 3.0 calibrated rubric (Fast Stream event consequence)
    primary_class TEXT NOT NULL DEFAULT 'VA',   -- 'EC' | 'GP' | 'AI' | 'EN' | 'SC' | 'HI' | 'SO' | 'VA'
    domain_confidence REAL NOT NULL DEFAULT 0.5,
    region_lens TEXT NOT NULL DEFAULT 'global', -- 'india' | 'china-asia' | 'us-eu' | 'global'
    secondary_classes_json TEXT NOT NULL DEFAULT '[]',
    raw_answers_json TEXT NOT NULL DEFAULT '{}',
    scored_at TEXT NOT NULL
);

-- Governed Domain Registry & Thresholded Varia Emergence Proposals (anti-bloat)
CREATE TABLE IF NOT EXISTS canonical_domains (
    code TEXT PRIMARY KEY,
    slug TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL,
    palette_family TEXT NOT NULL,
    description TEXT NOT NULL,
    active INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS domain_proposals (
    proposal_id TEXT PRIMARY KEY,
    cluster_size INTEGER NOT NULL,
    distinct_sources INTEGER NOT NULL,
    max_existing_overlap REAL NOT NULL,
    sample_titles_json TEXT NOT NULL,
    sample_item_ids_json TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'PROPOSED', -- 'PROPOSED' | 'PROMOTED' | 'DISMISSED'
    created_at TEXT NOT NULL
);

-- Techmeme-style Fast Stream Wire Persistence
CREATE TABLE IF NOT EXISTS stream_entries (
    cluster_id TEXT PRIMARY KEY,
    edition_slug TEXT NOT NULL,
    accession_id TEXT NOT NULL,
    primary_class TEXT NOT NULL,
    region_lens TEXT NOT NULL DEFAULT 'global',
    secondary_classes_json TEXT NOT NULL DEFAULT '[]',
    cluster_badge TEXT NOT NULL, -- 'CONVERGED' | 'SILENT_PRIMARY' | 'SIGNAL_DISPATCH'
    delta_line TEXT NOT NULL,
    lead_item_id TEXT NOT NULL,
    thread_slug TEXT DEFAULT '',
    entry_json TEXT NOT NULL,
    published_ts INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);
"""

MIGRATION_COLUMNS: list[tuple[str, str, str]] = [
    ("sources", "site_url", "TEXT DEFAULT ''"),
    ("sources", "requires_proxy", "INTEGER DEFAULT 0"),
    ("sources", "expects_pdf", "INTEGER DEFAULT 0"),
    ("sources", "known_paywall_mode", "TEXT DEFAULT 'auto'"),
    ("sources", "ingest_kind", "TEXT DEFAULT 'rss'"),
    ("sources", "primary_speed", "TEXT DEFAULT 'slow_read'"),
    ("sources", "eligible_speeds_json", "TEXT DEFAULT '[\"fast\",\"slow_read\",\"deep\"]'"),
    ("sources", "format_kind", "TEXT DEFAULT 'analyst_dispatch'"),
    ("sources", "status", "TEXT DEFAULT 'active'"),
    ("sources", "status_reason", "TEXT DEFAULT ''"),
    ("sources", "verified_at", "TEXT DEFAULT ''"),
    ("sources", "etag", "TEXT DEFAULT ''"),
    ("sources", "last_modified", "TEXT DEFAULT ''"),
    ("items", "doi", "TEXT DEFAULT ''"),
    ("items", "published_ts", "INTEGER DEFAULT 0"),
    ("items", "first_seen_at", "TEXT DEFAULT ''"),
    ("items", "access_state", "TEXT NOT NULL DEFAULT 'OPEN_FULL_TEXT'"),
    ("items", "evidence_depth", "TEXT NOT NULL DEFAULT 'FULL_DOCUMENT'"),
    ("items", "has_paywall", "INTEGER NOT NULL DEFAULT 0"),
    ("items", "paywall_prob", "REAL NOT NULL DEFAULT 0.0"),
    ("items", "ui_icon", "TEXT NOT NULL DEFAULT 'open-article'"),
    ("items", "is_satire", "INTEGER NOT NULL DEFAULT 0"),
    ("items", "pdf_url", "TEXT DEFAULT ''"),
    ("items", "pdf_local_path", "TEXT DEFAULT ''"),
    ("items", "pdf_status", "TEXT DEFAULT ''"),
    ("items", "pdf_page_count", "INTEGER DEFAULT 0"),
    ("items", "full_char_len", "INTEGER DEFAULT 0"),
    ("items", "word_count", "INTEGER DEFAULT 0"),
    ("embeddings_cache", "vector_blob", "BLOB DEFAULT NULL"),
    ("field_guides", "overview_markdown", "TEXT NOT NULL DEFAULT ''"),
    ("threads", "started_at", "TEXT DEFAULT ''"),
    ("decision_scores", "domain_confidence", "REAL NOT NULL DEFAULT 0.5"),
    ("decision_scores", "region_lens", "TEXT NOT NULL DEFAULT 'global'"),
    ("decision_scores", "wire_significance", "REAL NOT NULL DEFAULT 0.0"),
    ("stream_entries", "region_lens", "TEXT NOT NULL DEFAULT 'global'"),
]


def _existing_columns(conn: sqlite3.Connection, table: str) -> set[str]:
    rows = conn.execute(f"PRAGMA table_info({table})").fetchall()
    return {r[1] for r in rows}


def _backfill_migrations(conn: sqlite3.Connection) -> None:
    """Idempotently backfill binary vectors and FTS5 shadow tables for pre-existing databases."""
    # 1. Backfill `vector_blob` from legacy `vector_json`
    legacy_vecs = conn.execute(
        "SELECT content_hash, model, vector_json FROM embeddings_cache WHERE vector_blob IS NULL AND vector_json != ''"
    ).fetchall()
    for row in legacy_vecs:
        try:
            vec = json.loads(row["vector_json"])
            if isinstance(vec, list) and vec:
                conn.execute(
                    "UPDATE embeddings_cache SET vector_blob = ?, vector_json = '' WHERE content_hash = ? AND model = ?",
                    (pack_vector_f32(vec), row["content_hash"], row["model"]),
                )
        except Exception:
            continue

    # 2. Backfill `document_chunks_fts` if empty while `document_chunks` has data
    dc_cnt = conn.execute("SELECT COUNT(*) FROM document_chunks").fetchone()[0]
    if dc_cnt > 0 and conn.execute("SELECT COUNT(*) FROM document_chunks_fts").fetchone()[0] == 0:
        conn.execute(
            """
            INSERT INTO document_chunks_fts(item_id, chunk_index, section_kind, page_start, text)
            SELECT item_id, chunk_index, section_kind, COALESCE(page_start, 1), text
            FROM document_chunks
            """
        )

    # 3. Backfill `thread_nodes_fts` if empty while `thread_nodes` has data
    tn_cnt = conn.execute("SELECT COUNT(*) FROM thread_nodes").fetchone()[0]
    if tn_cnt > 0 and conn.execute("SELECT COUNT(*) FROM thread_nodes_fts").fetchone()[0] == 0:
        conn.execute(
            """
            INSERT INTO thread_nodes_fts(id, thread_slug, headline, body_note, prior_view, revised_view)
            SELECT id, thread_slug, headline, body_note, COALESCE(prior_view, ''), COALESCE(revised_view, '')
            FROM thread_nodes
            """
        )


def open_db(db_path: Path) -> sqlite3.Connection:
    """Open SQLite DB in WAL mode and apply idempotent schema + column + FTS5/blob migrations."""
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    existing_tables = {
        r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
    }
    for table, col, ddl in MIGRATION_COLUMNS:
        if table in existing_tables and col not in _existing_columns(conn, table):
            conn.execute(f"ALTER TABLE {table} ADD COLUMN {col} {ddl}")
    conn.executescript(BASE_SCHEMA_SQL)
    _backfill_migrations(conn)
    conn.commit()
    return conn
