"""Duplicate detection and multi-source merging."""
from __future__ import annotations

import sqlite3
from datetime import timedelta
from difflib import SequenceMatcher

from app.utils import json_dumps, json_loads, normalize_title, utc_now, utc_now_iso


def title_similarity(left: str, right: str) -> float:
    return SequenceMatcher(None, normalize_title(left), normalize_title(right)).ratio()


def find_duplicate(
    conn: sqlite3.Connection,
    canonical_url: str,
    fingerprint: str,
    title: str,
    category: str,
) -> sqlite3.Row | None:
    row = conn.execute(
        "SELECT * FROM items WHERE canonical_url = ? OR fingerprint = ? LIMIT 1",
        (canonical_url, fingerprint),
    ).fetchone()
    if row:
        return row

    cutoff = (utc_now() - timedelta(days=10)).isoformat(timespec="seconds")
    candidates = conn.execute(
        "SELECT * FROM items WHERE category = ? AND fetched_at >= ? "
        "ORDER BY fetched_at DESC LIMIT 400",
        (category, cutoff),
    ).fetchall()
    for candidate in candidates:
        if title_similarity(title, candidate["title"]) >= 0.88:
            return candidate
    return None


def merge_duplicate(
    conn: sqlite3.Connection,
    existing: sqlite3.Row,
    source_name: str,
    source_url: str,
    source_id: str | None,
) -> int:
    related = json_loads(existing["related_sources"], [])
    names = {entry.get("name") for entry in related if isinstance(entry, dict)}
    if source_name and source_name not in names:
        related.append({"name": source_name, "url": source_url, "source_id": source_id})
    verification = existing["verification_status"]
    if len({entry.get("name") for entry in related if isinstance(entry, dict)}) >= 2:
        if verification != "verified":
            verification = "cross_checked"
    conn.execute(
        "UPDATE items SET related_sources = ?, verification_status = ?, updated_at = ? WHERE id = ?",
        (json_dumps(related), verification, utc_now_iso(), existing["id"]),
    )
    return int(existing["id"])