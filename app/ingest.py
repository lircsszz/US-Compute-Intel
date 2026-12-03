"""Ingestion pipeline: relevance -> classify -> extract -> dedupe -> store."""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse

from app import classify, config, db
from app.collectors import collect as collect_source
from app.collectors.base import RawEntry
from app.dedupe import find_duplicate, merge_duplicate
from app.extract import extract_fields
from app.summarize import summarize
from app.utils import (
    canonicalize_url,
    json_dumps,
    make_fingerprint,
    normalize_title,
    strip_html,
    utc_now_iso,
)

OFFICIAL_SOURCE_NAMES = {
    "White House",
    "The White House",
    "U.S. Department of Energy",
    "Department of Energy",
    "Federal Register",
    "SEC EDGAR",
    "FERC",
    "Federal Energy Regulatory Commission",
    "Congress.gov",
    "U.S. Congress",
    "Supreme Court of the United States",
    "Bureau of Industry and Security",
}


def load_sources_file(path: Path | None = None) -> list[dict]:
    path = path or config.SOURCES_PATH
    with open(path, "r", encoding="utf-8") as handle:
        data = json.load(handle)
    if isinstance(data, dict):
        data = data.get("sources", [])
    return data


def sync_sources(conn: sqlite3.Connection) -> None:
    for source in load_sources_file():
        conn.execute(
            """
            INSERT INTO sources (id, name, type, url, method, category_hint, enabled)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
                name = excluded.name,
                type = excluded.type,
                url = excluded.url,
                method = excluded.method,
                category_hint = excluded.category_hint,
                enabled = excluded.enabled
            """,
            (
                source["id"],
                source["name"],
                source.get("type", "news"),
                source["url"],
                source.get("method", "rss"),
                source.get("category_hint"),
                1 if source.get("enabled", True) else 0,
            ),
        )
    conn.commit()


def _is_official(url: str, source_name: str | None) -> bool:
    if source_name and source_name in OFFICIAL_SOURCE_NAMES:
        return True
    try:
        host = urlparse(url).netloc.lower()
    except Exception:
        return False
    return host.endswith(".gov") or host.endswith(".mil") or host.endswith(".us")


def _verification(url: str, source_name: str | None) -> str:
    return "verified" if _is_official(url, source_name) else "pending"


def build_item(entry: RawEntry, source: dict) -> dict:
    title = strip_html(entry.title)[:500]
    summary = strip_html(entry.summary)[:2500]
    source_name = entry.source_name or source["name"]
    # Google News descriptions are often "headline + publisher". Remove both so
    # the stored raw summary (and state extraction) is not polluted.
    if summary.startswith(title):
        summary = summary[len(title):].strip(" -–—|·:")
    if source_name and summary.endswith(source_name):
        summary = summary[: -len(source_name)].strip(" -–—|·:")
    url = entry.url.strip()
    canonical_url = canonicalize_url(url)
    category, tags, classify_confidence = classify.classify(
        title, summary, source.get("category_hint")
    )
    fields = extract_fields(title, summary)
    extra_company = (entry.extra or {}).get("company")
    if extra_company:
        fields["entities"] = [extra_company] + [
            name for name in fields["entities"] if name.lower() != extra_company.lower()
        ]
        fields["entities"] = fields["entities"][:4]
    source_name = entry.source_name or source["name"]
    verification = _verification(url, source_name)
    published_at = entry.published_at or utc_now_iso()
    fetched_at = utc_now_iso()
    primary_entity = fields["entities"][0] if fields["entities"] else None
    fingerprint = make_fingerprint(title, fields["state"], primary_entity, published_at)

    confidence = (classify_confidence + fields["extract_confidence"]) / 2
    if verification == "verified":
        confidence += 0.08
    if not fields["state"] and not fields["entities"]:
        confidence -= 0.05
    confidence = round(max(0.2, min(confidence, 0.95)), 2)

    summary_meta = {
        "source_name": source_name,
        "entities": fields["entities"],
        "state": fields["state"],
        "amount": fields["amount"],
        "mw": fields["mw"],
        "status": fields["status"],
        "raw_summary": summary,
    }
    summary_zh, summary_method = summarize(title, summary, category, summary_meta)

    return {
        "canonical_url": canonical_url,
        "url": url,
        "title": title,
        "original_title": title,
        "source_name": source_name,
        "source_id": source["id"],
        "published_at": published_at,
        "fetched_at": fetched_at,
        "category": category,
        "tags": json_dumps(tags),
        "entities": json_dumps(fields["entities"]),
        "state": fields["state"],
        "amount": fields["amount"],
        "mw": fields["mw"],
        "status": fields["status"],
        "confidence": confidence,
        "verification_status": verification,
        "summary_zh": summary_zh,
        "summary_method": summary_method,
        "raw_summary": summary,
        "fingerprint": fingerprint,
        "related_sources": json_dumps(
            [{"name": source_name, "url": url, "source_id": source["id"]}]
        ),
    }


def insert_item(conn: sqlite3.Connection, item: dict) -> int:
    now = utc_now_iso()
    cursor = conn.execute(
        """
        INSERT INTO items (
            canonical_url, url, title, original_title, source_name, source_id,
            published_at, fetched_at, category, tags, entities, state, amount, mw,
            status, confidence, verification_status, summary_zh, summary_method,
            raw_summary, fingerprint, related_sources, created_at, updated_at
        ) VALUES (
            :canonical_url, :url, :title, :original_title, :source_name, :source_id,
            :published_at, :fetched_at, :category, :tags, :entities, :state, :amount, :mw,
            :status, :confidence, :verification_status, :summary_zh, :summary_method,
            :raw_summary, :fingerprint, :related_sources, :created_at, :updated_at
        )
        """,
        {**item, "created_at": now, "updated_at": now},
    )
    return int(cursor.lastrowid)


def ingest_entries(
    conn: sqlite3.Connection,
    source: dict,
    entries: list[RawEntry],
) -> dict:
    found = len(entries)
    new_count = 0
    duplicate_count = 0
    for entry in entries:
        title = strip_html(entry.title)
        summary = strip_html(entry.summary)
        if not title or not entry.url:
            continue
        if not classify.is_relevant(title, summary):
            continue
        item = build_item(entry, source)
        existing = find_duplicate(
            conn,
            item["canonical_url"],
            item["fingerprint"],
            item["title"],
            item["category"],
        )
        if existing:
            merge_duplicate(
                conn,
                existing,
                item["source_name"],
                item["url"],
                item["source_id"],
            )
            duplicate_count += 1
            continue
        insert_item(conn, item)
        new_count += 1
    conn.commit()
    return {"found": found, "new": new_count, "duplicates": duplicate_count}


def _update_source(
    conn: sqlite3.Connection,
    source_id: str,
    status: str,
    error: str | None = None,
) -> None:
    count = conn.execute(
        "SELECT COUNT(*) AS count FROM items WHERE source_id = ?", (source_id,)
    ).fetchone()["count"]
    conn.execute(
        """
        UPDATE sources
        SET last_fetch_at = ?, last_status = ?, last_error = ?, item_count = ?
        WHERE id = ?
        """,
        (utc_now_iso(), status, (error or "")[:500], count, source_id),
    )
    conn.commit()


def _log_fetch(
    conn: sqlite3.Connection,
    source: dict,
    started_at: str,
    status: str,
    result: dict,
    error: str | None,
) -> None:
    conn.execute(
        """
        INSERT INTO fetch_logs (
            source_id, source_name, started_at, finished_at, status,
            items_found, items_new, error
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            source["id"],
            source["name"],
            started_at,
            utc_now_iso(),
            status,
            result.get("found", 0),
            result.get("new", 0),
            (error or "")[:1000],
        ),
    )
    conn.commit()


def run_source(conn: sqlite3.Connection, source: sqlite3.Row) -> dict:
    source_dict = dict(source)
    started_at = utc_now_iso()
    try:
        entries = collect_source(source_dict)
        result = ingest_entries(conn, source_dict, entries)
        status = "ok" if entries else "empty"
        _update_source(conn, source_dict["id"], status)
        _log_fetch(conn, source_dict, started_at, status, result, None)
        return {
            "source": source_dict["name"],
            "status": status,
            **result,
            "error": None,
        }
    except Exception as exc:  # noqa: BLE001
        error = f"{type(exc).__name__}: {exc}"
        _update_source(conn, source_dict["id"], "error", error)
        _log_fetch(conn, source_dict, started_at, "error", {}, error)
        return {
            "source": source_dict["name"],
            "status": "error",
            "found": 0,
            "new": 0,
            "duplicates": 0,
            "error": error,
        }


def run_all(source_ids: list[str] | None = None) -> list[dict]:
    db.init_db()
    conn = db.get_conn()
    try:
        sync_sources(conn)
        if source_ids:
            placeholders = ",".join("?" for _ in source_ids)
            rows = conn.execute(
                f"SELECT * FROM sources WHERE id IN ({placeholders}) ORDER BY name",
                source_ids,
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM sources WHERE enabled = 1 ORDER BY name"
            ).fetchall()
        return [run_source(conn, row) for row in rows]
    finally:
        conn.close()