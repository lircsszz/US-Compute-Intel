"""SQLite schema and connection helpers."""
from __future__ import annotations

import sqlite3
from typing import Iterator

from app import config

SCHEMA = """
PRAGMA journal_mode=WAL;

CREATE TABLE IF NOT EXISTS sources (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    type TEXT NOT NULL,
    url TEXT NOT NULL,
    method TEXT NOT NULL,
    category_hint TEXT,
    enabled INTEGER NOT NULL DEFAULT 1,
    last_fetch_at TEXT,
    last_status TEXT,
    last_error TEXT,
    item_count INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    canonical_url TEXT NOT NULL UNIQUE,
    url TEXT NOT NULL,
    title TEXT NOT NULL,
    original_title TEXT,
    source_name TEXT,
    source_id TEXT,
    published_at TEXT,
    fetched_at TEXT NOT NULL,
    category TEXT NOT NULL,
    tags TEXT,
    entities TEXT,
    state TEXT,
    amount TEXT,
    mw REAL,
    status TEXT,
    confidence REAL,
    verification_status TEXT NOT NULL,
    summary_zh TEXT,
    summary_method TEXT,
    raw_summary TEXT,
    fingerprint TEXT,
    related_sources TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_items_published ON items(published_at DESC);
CREATE INDEX IF NOT EXISTS idx_items_fetched ON items(fetched_at DESC);
CREATE INDEX IF NOT EXISTS idx_items_category ON items(category);
CREATE INDEX IF NOT EXISTS idx_items_state ON items(state);
CREATE INDEX IF NOT EXISTS idx_items_fingerprint ON items(fingerprint);

CREATE TABLE IF NOT EXISTS policies (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    jurisdiction TEXT,
    policy_type TEXT,
    status TEXT,
    status_date TEXT,
    summary TEXT,
    source_name TEXT,
    source_url TEXT,
    last_checked TEXT,
    verification_status TEXT
);

CREATE TABLE IF NOT EXISTS reports (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    report_date TEXT NOT NULL,
    kind TEXT NOT NULL,
    title TEXT NOT NULL,
    content_md TEXT NOT NULL,
    created_at TEXT NOT NULL,
    UNIQUE(report_date, kind)
);

CREATE TABLE IF NOT EXISTS fetch_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    source_id TEXT,
    source_name TEXT,
    started_at TEXT,
    finished_at TEXT,
    status TEXT,
    items_found INTEGER,
    items_new INTEGER,
    error TEXT
);

CREATE VIRTUAL TABLE IF NOT EXISTS items_fts USING fts5(
    title,
    summary_zh,
    entities,
    tags,
    content='items',
    content_rowid='id'
);

CREATE TRIGGER IF NOT EXISTS items_ai AFTER INSERT ON items BEGIN
    INSERT INTO items_fts(rowid, title, summary_zh, entities, tags)
    VALUES (new.id, new.title, new.summary_zh, new.entities, new.tags);
END;

CREATE TRIGGER IF NOT EXISTS items_ad AFTER DELETE ON items BEGIN
    INSERT INTO items_fts(items_fts, rowid, title, summary_zh, entities, tags)
    VALUES ('delete', old.id, old.title, old.summary_zh, old.entities, old.tags);
END;

CREATE TRIGGER IF NOT EXISTS items_au AFTER UPDATE ON items BEGIN
    INSERT INTO items_fts(items_fts, rowid, title, summary_zh, entities, tags)
    VALUES ('delete', old.id, old.title, old.summary_zh, old.entities, old.tags);
    INSERT INTO items_fts(rowid, title, summary_zh, entities, tags)
    VALUES (new.id, new.title, new.summary_zh, new.entities, new.tags);
END;
"""


def get_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(str(config.DB_PATH), timeout=30)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA busy_timeout=30000")
    return conn


_FTS_MARKER = "\nCREATE VIRTUAL TABLE IF NOT EXISTS items_fts"


def init_db() -> None:
    with get_conn() as conn:
        core, _, fts_block = SCHEMA.partition(_FTS_MARKER)
        conn.executescript(core)
        if fts_block:
            try:
                conn.executescript("CREATE VIRTUAL TABLE IF NOT EXISTS items_fts" + fts_block)
            except sqlite3.OperationalError as exc:
                # FTS5 may be unavailable in some embedded builds. Keep the core
                # tables usable and let the search layer fall back to LIKE.
                if "fts5" not in str(exc).lower():
                    raise
        conn.commit()


def has_fts(conn: sqlite3.Connection | None = None) -> bool:
    own = conn is None
    conn = conn or get_conn()
    try:
        row = conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='items_fts'"
        ).fetchone()
        return row is not None
    finally:
        if own:
            conn.close()


def rows_to_dicts(rows: Iterator[sqlite3.Row] | list[sqlite3.Row]) -> list[dict]:
    return [dict(row) for row in rows]