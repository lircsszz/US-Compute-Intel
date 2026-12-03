"""Page contexts shared by the FastAPI app and the static exporter.

Templates never touch ``request``, so both callers build the same dict here and
the two render paths cannot drift apart.
"""
from __future__ import annotations

import re
import sqlite3
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape

from app import config, queries, reports
from app.classify import CATEGORY_LABELS, CATEGORY_ORDER
from app.utils import (
    format_date,
    format_dt,
    human_number,
    json_loads,
    relative_time,
    to_local,
    utc_now,
)

TEMPLATES_DIR = Path(__file__).resolve().parent / "templates"
STATIC_DIR = Path(__file__).resolve().parent / "static"

VERIFICATION_LABELS = reports.VERIFICATION_LABELS
SOURCE_TYPE_LABELS = {
    "official": "官方机构",
    "official_news": "官方线索",
    "think_tank": "国际智库",
    "industry": "行业媒体",
    "news": "聚合新闻",
}

VERIFICATION_CLASS = {
    "verified": "ok",
    "cross_checked": "cross",
    "pending": "warn",
}


def company_slug(name: str) -> str:
    """Stable directory-safe identifier for an entity name."""
    slug = re.sub(r"[^a-z0-9]+", "-", (name or "").lower()).strip("-")
    return slug or "unknown"


def epoch_ms(value: object) -> int:
    """Epoch milliseconds for the browser-side time filters."""
    local = to_local(value) if isinstance(value, str) else value
    return int(local.timestamp() * 1000) if local else 0


def build_env(
    *, auto_reload: bool = False, root: str = "", static_build: bool = False
) -> Environment:
    env = Environment(
        loader=FileSystemLoader(str(TEMPLATES_DIR)),
        autoescape=select_autoescape(["html", "xml"]),
        auto_reload=auto_reload,
    )
    env.filters["dt"] = format_dt
    env.filters["date"] = format_date
    env.filters["rel"] = relative_time
    env.filters["num"] = human_number
    env.filters["ts"] = epoch_ms

    def api(name: str, **params: object) -> str:
        """URL for a JSON endpoint, in both the live and the exported build.

        The export ships one unfiltered snapshot per endpoint, so query strings
        are dropped there rather than pointing at a file that ignores them.
        """
        if static_build:
            return f"{root}/api/{name}.json"
        base = f"{root}/api/{name}"
        if params:
            base += "?" + "&".join(f"{k}={v}" for k, v in params.items())
        return base

    env.globals.update(
        categories=CATEGORY_ORDER,
        category_labels=CATEGORY_LABELS,
        verification_labels=VERIFICATION_LABELS,
        verification_class=VERIFICATION_CLASS,
        source_type_labels=SOURCE_TYPE_LABELS,
        report_tz=config.REPORT_TZ,
        company_slug=company_slug,
        api=api,
        api_stats_url=api("stats"),
        root=root,
        static_build=static_build,
    )
    return env


env = build_env()

# Compact tile cartogram (col, row) for 50 states + DC. Not geographic, but
# keeps relative positions readable without shipping a heavy SVG map.
STATE_GRID = {
    "AK": (0, 0), "ME": (11, 0),
    "VT": (10, 1), "NH": (11, 1),
    "WA": (1, 2), "ID": (2, 2), "MT": (3, 2), "ND": (4, 2), "MN": (5, 2),
    "WI": (6, 2), "MI": (7, 2), "NY": (9, 2), "MA": (10, 2), "RI": (11, 2),
    "OR": (1, 3), "NV": (2, 3), "WY": (3, 3), "SD": (4, 3), "IA": (5, 3),
    "IL": (6, 3), "IN": (7, 3), "OH": (8, 3), "PA": (9, 3), "NJ": (10, 3), "CT": (11, 3),
    "CA": (1, 4), "UT": (2, 4), "CO": (3, 4), "NE": (4, 4), "MO": (5, 4),
    "KY": (6, 4), "WV": (7, 4), "VA": (8, 4), "MD": (9, 4), "DE": (10, 4),
    "AZ": (2, 5), "NM": (3, 5), "KS": (4, 5), "AR": (5, 5), "TN": (6, 5),
    "NC": (7, 5), "SC": (8, 5), "DC": (9, 5),
    "OK": (4, 6), "LA": (5, 6), "MS": (6, 6), "AL": (7, 6), "GA": (8, 6),
    "HI": (0, 7), "TX": (4, 7), "FL": (9, 7),
}


def items_view(rows: list[dict]) -> list[dict]:
    for row in rows:
        row["entities_list"] = json_loads(row.get("entities"), [])
        row["tags_list"] = json_loads(row.get("tags"), [])
        row["related_list"] = json_loads(row.get("related_sources"), [])
        row["ts_ms"] = epoch_ms(row.get("published_at") or row.get("fetched_at"))
    return rows


def export_item(row: dict) -> dict:
    """Trim a DB row down to what the browser needs for filtering/searching."""
    published = to_local(row.get("published_at") or row.get("fetched_at"))
    ts = int(published.timestamp() * 1000) if published else 0
    entities = json_loads(row.get("entities"), [])
    tags = json_loads(row.get("tags"), [])
    blob = " ".join(
        str(x)
        for x in (
            row.get("title") or "",
            row.get("original_title") or "",
            row.get("summary_zh") or "",
            row.get("state") or "",
            row.get("source_name") or "",
            " ".join(entities),
            " ".join(tags),
        )
    ).lower()
    return {
        "id": row["id"],
        "title": row.get("title") or "",
        "summary": row.get("summary_zh") or "",
        "url": row.get("url") or "",
        "category": row.get("category") or "",
        "state": row.get("state") or "",
        "source_id": row.get("source_id") or "",
        "source_name": row.get("source_name") or "",
        "verification_status": row.get("verification_status") or "",
        "ts": ts,
        "entities": entities,
        "text": blob,
    }


def items_export(rows: list[dict]) -> list[dict]:
    return [export_item(row) for row in rows]


def base_context(conn: sqlite3.Connection, active: str = "") -> dict:
    stats = queries.stats(conn)
    health = queries.source_health(conn)
    bad = [s for s in health if s.get("enabled") and s.get("last_status") == "error"]
    return {
        "active": active,
        "stats": stats,
        "bad_sources": bad,
        "source_total": stats["sources_total"],
        "source_ok": stats["sources_ok"],
    }


def index_context(conn: sqlite3.Connection, days: int = 7) -> dict:
    ctx = base_context(conn, "home")
    ctx.update(
        top=items_view(queries.recent_items(conn, limit=6, days=days, order="confidence")),
        recent=items_view(queries.recent_items(conn, limit=18, days=days)),
        timeline=queries.timeline(conn, days=14),
        counts=queries.category_counts(conn, days=days),
        states=sorted(queries.state_stats(conn).items(), key=lambda kv: -kv[1]["count"])[:12],
        reports_list=queries.reports_list(conn)[:4],
        policies=queries.policies_list(conn)[:4],
        days=days,
    )
    return ctx


def category_context(
    conn: sqlite3.Connection,
    category: str,
    *,
    state: str | None = None,
    days: int | None = None,
    source: str | None = None,
    verification: str | None = None,
    q: str | None = None,
    limit: int = 100,
) -> dict:
    rows = queries.recent_items(
        conn,
        limit=limit,
        category=category,
        state=state,
        days=days,
        source_id=source,
        verification=verification,
        q=q,
    )
    ctx = base_context(conn, category)
    ctx.update(
        rows=items_view(rows),
        current_category=category,
        filters={
            "state": state or "",
            "days": days or "",
            "source": source or "",
            "verification": verification or "",
            "q": q or "",
        },
        states=sorted(queries.state_stats(conn).keys()),
        sources=queries.source_health(conn),
        counts=queries.category_counts(conn, days=30),
    )
    return ctx


def item_context(conn: sqlite3.Connection, item: dict) -> dict:
    item = items_view([item])[0]
    ctx = base_context(conn, item["category"])
    ctx.update(
        item=item,
        related=items_view(queries.related_items(conn, item, limit=6)),
        policies=queries.policies_list(conn)[:5],
    )
    return ctx


def map_context(conn: sqlite3.Connection, category: str | None = None) -> dict:
    stats = queries.state_stats(conn)
    items = items_view(queries.recent_items(conn, limit=400, category=category))
    by_state: dict[str, list[dict]] = {}
    for item in items:
        if item.get("state"):
            by_state.setdefault(item["state"], []).append(item)
    tiles = []
    for abbr, (col, row) in STATE_GRID.items():
        entry = stats.get(abbr) or {"count": 0, "mw": 0, "last_seen": None}
        tiles.append(
            {
                "abbr": abbr,
                "col": col,
                "row": row,
                "count": entry["count"],
                "mw": entry["mw"],
                "last_seen": entry.get("last_seen"),
            }
        )
    tiles.sort(key=lambda t: (t["row"], t["col"]))
    ctx = base_context(conn, "map")
    ctx.update(
        state_stats=stats,
        state_rows=sorted(stats.items(), key=lambda kv: (-kv[1]["count"], -kv[1]["mw"])),
        tiles=tiles,
        by_state=by_state,
        current_category=category or "",
        max_count=max([v["count"] for v in stats.values()], default=1),
    )
    return ctx


def policies_context(conn: sqlite3.Connection) -> dict:
    ctx = base_context(conn, "policies")
    policies = queries.policies_list(conn)
    for policy in policies:
        policy["item_links"] = queries.recent_items(
            conn, limit=3, q=policy["title"].split(":")[0][:40]
        )
    ctx.update(policies=policies, policy_counts=queries.policy_counts(conn))
    return ctx


def companies_context(conn: sqlite3.Connection) -> dict:
    ctx = base_context(conn, "companies")
    ctx.update(
        companies=queries.company_stats(conn, limit=48),
        recent=items_view(queries.recent_items(conn, limit=12, days=14)),
    )
    return ctx


def company_context(conn: sqlite3.Connection, name: str) -> dict:
    rows = queries.recent_items(conn, limit=200)
    matched = items_view([r for r in rows if name in json_loads(r.get("entities"), [])])
    ctx = base_context(conn, "companies")
    ctx.update(company=name, rows=matched)
    return ctx


def reports_context(conn: sqlite3.Connection) -> dict:
    ctx = base_context(conn, "reports")
    ctx.update(reports_list=queries.reports_list(conn))
    return ctx


def report_context(conn: sqlite3.Connection, report: dict) -> dict:
    ctx = base_context(conn, "reports")
    ctx.update(
        report=report,
        body=reports.render_markdown(report["content_md"]),
        reports_list=queries.reports_list(conn),
    )
    return ctx


def sources_context(conn: sqlite3.Connection, fetch_state: dict | None = None) -> dict:
    ctx = base_context(conn, "sources")
    ctx.update(
        sources=queries.source_health(conn),
        fetch_state=fetch_state or {"running": False, "started_at": None, "last_result": None},
    )
    return ctx


def search_context(
    conn: sqlite3.Connection,
    *,
    q: str = "",
    days: int | None = None,
    category: str | None = None,
    state: str | None = None,
) -> dict:
    rows = []
    if q.strip():
        rows = queries.recent_items(
            conn, limit=100, q=q.strip(), days=days, category=category, state=state
        )
    ctx = base_context(conn, "search")
    ctx.update(
        rows=items_view(rows),
        q=q,
        days=days or "",
        category=category or "",
        state=state or "",
        states=sorted(queries.state_stats(conn).keys()),
        counts=queries.category_counts(conn, days=30),
    )
    return ctx


def think_tanks_context(
    conn: sqlite3.Connection,
    *,
    source: str | None = None,
    category: str | None = None,
    days: int | None = None,
    q: str | None = None,
    limit: int = 500,
) -> dict:
    rows = queries.think_tank_items(
        conn,
        limit=limit,
        source_id=source,
        category=category,
        days=days,
        q=q,
    )
    tt_sources = queries.think_tank_sources(conn)
    ctx = base_context(conn, "think_tanks")
    ctx.update(
        rows=items_view(rows),
        think_tank_sources=tt_sources,
        filters={
            "source": source or "",
            "category": category or "",
            "days": days or "",
            "q": q or "",
        },
    )
    return ctx
