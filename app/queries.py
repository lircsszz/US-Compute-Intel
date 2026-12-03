"""Read queries used by pages and reports."""
from __future__ import annotations

import re
import sqlite3
from collections import Counter, defaultdict
from datetime import timedelta
from typing import Any

from app import db
from app.classify import CATEGORY_LABELS, CATEGORY_ORDER
from app.utils import json_loads, to_local, trend_window, utc_now


def stats(conn: sqlite3.Connection) -> dict[str, Any]:
    day_start, now = trend_window(1)
    week_start, _ = trend_window(7)
    last24 = conn.execute(
        "SELECT COUNT(*) AS count FROM items WHERE COALESCE(published_at, fetched_at) >= ?",
        (day_start,),
    ).fetchone()["count"]
    last7 = conn.execute(
        "SELECT COUNT(*) AS count FROM items WHERE COALESCE(published_at, fetched_at) >= ?",
        (week_start,),
    ).fetchone()["count"]
    total = conn.execute("SELECT COUNT(*) AS count FROM items").fetchone()["count"]
    projects = conn.execute(
        "SELECT COUNT(*) AS count FROM items WHERE category = 'project'"
    ).fetchone()["count"]
    mw_row = conn.execute(
        "SELECT SUM(mw) AS total FROM items WHERE category = 'project' AND mw IS NOT NULL"
    ).fetchone()
    total_mw = mw_row["total"] or 0
    policies = conn.execute("SELECT COUNT(*) AS count FROM policies").fetchone()["count"]
    states = conn.execute(
        "SELECT COUNT(DISTINCT state) AS count FROM items WHERE state IS NOT NULL AND state != ''"
    ).fetchone()["count"]
    sources_total = conn.execute(
        "SELECT COUNT(*) AS count FROM sources WHERE enabled = 1"
    ).fetchone()["count"]
    sources_ok = conn.execute(
        "SELECT COUNT(*) AS count FROM sources WHERE enabled = 1 AND last_status = 'ok'"
    ).fetchone()["count"]
    last_item = conn.execute("SELECT MAX(fetched_at) AS value FROM items").fetchone()["value"]
    last_source = conn.execute("SELECT MAX(last_fetch_at) AS value FROM sources").fetchone()["value"]
    last_updated = max([value for value in (last_item, last_source) if value], default=None)
    return {
        "last24": last24,
        "last7": last7,
        "total": total,
        "projects": projects,
        "total_mw": total_mw,
        "policies": policies,
        "states": states,
        "sources_total": sources_total,
        "sources_ok": sources_ok,
        "last_updated": last_updated,
        "now": now,
    }


def _fts_query(query: str) -> str:
    tokens = re.findall(r"[A-Za-z0-9\u4e00-\u9fff]{2,}", query)
    return " ".join(f'"{token}"*' for token in tokens[:8])


def recent_items(
    conn: sqlite3.Connection,
    *,
    limit: int = 30,
    category: str | None = None,
    state: str | None = None,
    days: int | None = None,
    source_id: str | None = None,
    verification: str | None = None,
    q: str | None = None,
    order: str = "recent",
) -> list[dict]:
    clauses: list[str] = []
    params: list[Any] = []
    if category:
        clauses.append("items.category = ?")
        params.append(category)
    if state:
        clauses.append("items.state = ?")
        params.append(state)
    if days:
        start, _ = trend_window(days)
        clauses.append("COALESCE(items.published_at, items.fetched_at) >= ?")
        params.append(start)
    if source_id:
        clauses.append("items.source_id = ?")
        params.append(source_id)
    if verification:
        clauses.append("items.verification_status = ?")
        params.append(verification)

    if q and db.has_fts(conn):
        fts = _fts_query(q)
        if fts:
            sql = (
                "SELECT items.* FROM items JOIN items_fts ON items.id = items_fts.rowid "
                "WHERE items_fts MATCH ?"
            )
            fts_params: list[Any] = [fts]
            if clauses:
                sql += " AND " + " AND ".join(clauses)
                fts_params.extend(params)
            sql += " ORDER BY COALESCE(items.published_at, items.fetched_at) DESC LIMIT ?"
            fts_params.append(limit)
            try:
                return [dict(row) for row in conn.execute(sql, fts_params).fetchall()]
            except sqlite3.OperationalError:
                pass

    if q:
        like = f"%{q.strip()}%"
        clauses.append("(items.title LIKE ? OR items.summary_zh LIKE ? OR items.entities LIKE ?)")
        params.extend([like, like, like])

    sql = "SELECT items.* FROM items"
    if clauses:
        sql += " WHERE " + " AND ".join(clauses)
    if order == "confidence":
        sql += " ORDER BY items.confidence DESC, COALESCE(items.published_at, items.fetched_at) DESC"
    else:
        sql += " ORDER BY COALESCE(items.published_at, items.fetched_at) DESC"
    sql += " LIMIT ?"
    params.append(limit)
    return [dict(row) for row in conn.execute(sql, params).fetchall()]


def item_by_id(conn: sqlite3.Connection, item_id: int) -> dict | None:
    row = conn.execute("SELECT * FROM items WHERE id = ?", (item_id,)).fetchone()
    return dict(row) if row else None


def related_items(conn: sqlite3.Connection, item: dict, limit: int = 5) -> list[dict]:
    clauses = ["id != ?"]
    params: list[Any] = [item["id"]]
    if item.get("state"):
        clauses.append("state = ?")
        params.append(item["state"])
    else:
        clauses.append("category = ?")
        params.append(item.get("category"))
    params.append(limit)
    rows = conn.execute(
        f"SELECT * FROM items WHERE {' AND '.join(clauses)} "
        "ORDER BY COALESCE(published_at, fetched_at) DESC LIMIT ?",
        params,
    ).fetchall()
    return [dict(row) for row in rows]


def category_counts(conn: sqlite3.Connection, days: int | None = 30) -> list[dict]:
    clauses = ""
    params: list[Any] = []
    if days:
        start, _ = trend_window(days)
        clauses = " WHERE COALESCE(published_at, fetched_at) >= ?"
        params.append(start)
    rows = conn.execute(
        f"SELECT category, COUNT(*) AS count FROM items{clauses} GROUP BY category",
        params,
    ).fetchall()
    counts = {row["category"]: row["count"] for row in rows}
    return [
        {
            "key": category,
            "label": CATEGORY_LABELS[category],
            "count": counts.get(category, 0),
        }
        for category in CATEGORY_ORDER
    ]


def state_stats(conn: sqlite3.Connection) -> dict[str, dict]:
    rows = conn.execute(
        """
        SELECT state, COUNT(*) AS count, SUM(COALESCE(mw, 0)) AS mw,
               MAX(COALESCE(published_at, fetched_at)) AS last_seen
        FROM items
        WHERE state IS NOT NULL AND state != ''
        GROUP BY state
        """
    ).fetchall()
    return {
        row["state"]: {
            "count": row["count"],
            "mw": row["mw"] or 0,
            "last_seen": row["last_seen"],
        }
        for row in rows
    }


def timeline(conn: sqlite3.Connection, days: int = 14) -> list[dict]:
    start, _ = trend_window(days)
    rows = conn.execute(
        "SELECT COALESCE(published_at, fetched_at) AS ts FROM items WHERE COALESCE(published_at, fetched_at) >= ?",
        (start,),
    ).fetchall()
    counts: Counter[str] = Counter()
    for row in rows:
        local = to_local(row["ts"])
        if local:
            counts[local.strftime("%Y-%m-%d")] += 1
    today = to_local(utc_now().isoformat())
    output = []
    for offset in range(days - 1, -1, -1):
        if not today:
            break
        day = (today - timedelta(days=offset)).strftime("%Y-%m-%d")
        output.append({"date": day, "count": counts.get(day, 0)})
    return output


def policies_list(conn: sqlite3.Connection) -> list[dict]:
    rows = conn.execute(
        "SELECT * FROM policies ORDER BY status_date DESC, id DESC"
    ).fetchall()
    return [dict(row) for row in rows]


def company_stats(conn: sqlite3.Connection, limit: int = 40) -> list[dict]:
    rows = conn.execute("SELECT * FROM items ORDER BY COALESCE(published_at, fetched_at) DESC").fetchall()
    companies: dict[str, dict] = {}
    for row in rows:
        entities = json_loads(row["entities"], [])
        for entity in entities:
            entry = companies.setdefault(
                entity,
                {
                    "name": entity,
                    "count": 0,
                    "categories": Counter(),
                    "last_seen": None,
                    "recent": [],
                },
            )
            entry["count"] += 1
            entry["categories"][row["category"]] += 1
            if not entry["last_seen"]:
                entry["last_seen"] = row["published_at"] or row["fetched_at"]
            if len(entry["recent"]) < 3:
                entry["recent"].append(dict(row))
    result = []
    for entry in companies.values():
        entry["top_category"] = entry["categories"].most_common(1)[0][0] if entry["categories"] else "company"
        entry["categories"] = [
            {"key": key, "label": CATEGORY_LABELS.get(key, key), "count": count}
            for key, count in entry["categories"].most_common()
        ]
        result.append(entry)
    result.sort(key=lambda item: (-item["count"], item["name"]))
    return result[:limit]


def source_health(conn: sqlite3.Connection) -> list[dict]:
    rows = conn.execute(
        "SELECT * FROM sources ORDER BY enabled DESC, name"
    ).fetchall()
    now = utc_now()
    output = []
    for row in rows:
        item = dict(row)
        last = to_local(item.get("last_fetch_at"))
        stale = False
        if last and item.get("last_status"):
            stale = (now - last).total_seconds() > 6 * 3600
        item["stale"] = stale
        item["never_run"] = last is None
        output.append(item)
    return output


def reports_list(conn: sqlite3.Connection) -> list[dict]:
    rows = conn.execute(
        "SELECT id, report_date, kind, title, created_at FROM reports ORDER BY report_date DESC, id DESC"
    ).fetchall()
    return [dict(row) for row in rows]


def report_by_id(conn: sqlite3.Connection, report_id: int) -> dict | None:
    row = conn.execute("SELECT * FROM reports WHERE id = ?", (report_id,)).fetchone()
    return dict(row) if row else None


def report_by_key(conn: sqlite3.Connection, report_date: str, kind: str) -> dict | None:
    row = conn.execute(
        "SELECT * FROM reports WHERE report_date = ? AND kind = ? ORDER BY id DESC LIMIT 1",
        (report_date, kind),
    ).fetchone()
    return dict(row) if row else None


def policy_counts(conn: sqlite3.Connection) -> dict[str, int]:
    rows = conn.execute(
        "SELECT verification_status, COUNT(*) AS count FROM policies GROUP BY verification_status"
    ).fetchall()
    return {row["verification_status"]: row["count"] for row in rows}


def think_tank_sources(conn: sqlite3.Connection) -> list[dict]:
    rows = conn.execute(
        """
        SELECT * FROM sources
        WHERE type = 'think_tank'
        ORDER BY item_count DESC, name ASC
        """
    ).fetchall()
    return [dict(row) for row in rows]


def think_tank_items(
    conn: sqlite3.Connection,
    *,
    limit: int = 300,
    source_id: str | None = None,
    category: str | None = None,
    days: int | None = None,
    q: str | None = None,
) -> list[dict]:
    where = ["s.type = 'think_tank'"]
    params: list[object] = []
    if source_id:
        where.append("i.source_id = ?")
        params.append(source_id)
    if category:
        where.append("i.category = ?")
        params.append(category)
    if days:
        cutoff = (utc_now() - timedelta(days=days)).isoformat()
        where.append("i.published_at >= ?")
        params.append(cutoff)
    if q:
        like = f"%{q.strip()}%"
        where.append("(i.title LIKE ? OR i.summary_zh LIKE ? OR i.raw_summary LIKE ? OR i.source_name LIKE ?)")
        params.extend([like, like, like, like])
    sql = f"""
        SELECT i.*
        FROM items i
        JOIN sources s ON i.source_id = s.id
        WHERE {' AND '.join(where)}
        ORDER BY i.published_at DESC, i.id DESC
        LIMIT ?
    """
    params.append(limit)
    rows = conn.execute(sql, params).fetchall()
    return [dict(row) for row in rows]
