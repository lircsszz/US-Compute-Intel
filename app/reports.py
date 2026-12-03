"""Daily/weekly Markdown report generation."""
from __future__ import annotations

import html
import sqlite3
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import markdown as markdown_lib

from app import config, db, queries
from app.classify import CATEGORY_LABELS, CATEGORY_ORDER
from app.utils import format_dt, utc_now_iso

VERIFICATION_LABELS = {
    "verified": "已核验",
    "cross_checked": "多源交叉",
    "pending": "待核验",
}
VERIFICATION_WEIGHT = {"verified": 3, "cross_checked": 2, "pending": 1}


def _escape(text: str | None) -> str:
    return html.escape(text or "", quote=False)


def _window(kind: str, report_date: str | None = None) -> tuple[datetime, datetime, str]:
    try:
        tz = ZoneInfo(config.REPORT_TZ)
    except Exception:
        tz = timezone.utc
    if report_date:
        try:
            day = datetime.fromisoformat(report_date).date()
        except ValueError:
            day = datetime.now(tz).date()
    else:
        day = datetime.now(tz).date()
    end_local = datetime(day.year, day.month, day.day, 8, 0, 0, tzinfo=tz)
    days = 1 if kind == "daily" else 7
    start_local = end_local - timedelta(days=days)
    return (
        start_local.astimezone(timezone.utc),
        end_local.astimezone(timezone.utc),
        end_local.strftime("%Y-%m-%d"),
    )


def _items_in_window(conn: sqlite3.Connection, start: datetime, end: datetime) -> list[dict]:
    rows = conn.execute(
        """
        SELECT * FROM items
        WHERE COALESCE(published_at, fetched_at) >= ?
          AND COALESCE(published_at, fetched_at) <= ?
        ORDER BY COALESCE(published_at, fetched_at) DESC
        """,
        (start.isoformat(timespec="seconds"), end.isoformat(timespec="seconds")),
    ).fetchall()
    return [dict(row) for row in rows]


def _item_line(item: dict) -> str:
    title = _escape(item["title"])
    url = item["url"]
    source = _escape(item.get("source_name") or "未知来源")
    published = format_dt(item.get("published_at") or item.get("fetched_at"))
    verification = VERIFICATION_LABELS.get(item.get("verification_status"), "待核验")
    summary = _escape(item.get("summary_zh") or "")
    extras = []
    if item.get("state"):
        extras.append(f"州：{item['state']}")
    if item.get("amount"):
        extras.append(f"金额：{item['amount']}")
    if item.get("mw"):
        extras.append(f"规模：{item['mw']:g} MW")
    extra_text = "；".join(extras)
    extra_line = f"\n  - {extra_text}" if extra_text else ""
    return (
        f"- [{title}](<{url}>) — {source} · {published} · {verification}"
        f"\n  - {summary}{extra_line}"
    )


def _section(title: str, items: list[dict], limit: int = 10) -> str:
    if not items:
        return f"## {title}\n\n本周期暂无新增信息。\n"
    lines = [f"## {title}\n"]
    for item in items[:limit]:
        lines.append(_item_line(item))
    return "\n".join(lines) + "\n"


def generate_report(
    kind: str = "daily",
    report_date: str | None = None,
    conn: sqlite3.Connection | None = None,
) -> dict:
    own_conn = conn is None
    conn = conn or db.get_conn()
    try:
        start, end, date_str = _window(kind, report_date)
        items = _items_in_window(conn, start, end)
        by_category = {category: [] for category in CATEGORY_ORDER}
        for item in items:
            by_category.setdefault(item["category"], []).append(item)
        for category in by_category:
            by_category[category].sort(
                key=lambda item: (
                    VERIFICATION_WEIGHT.get(item.get("verification_status"), 0),
                    item.get("confidence") or 0,
                    item.get("published_at") or item.get("fetched_at") or "",
                ),
                reverse=True,
            )

        top = sorted(
            items,
            key=lambda item: (
                VERIFICATION_WEIGHT.get(item.get("verification_status"), 0),
                item.get("confidence") or 0,
                item.get("published_at") or item.get("fetched_at") or "",
            ),
            reverse=True,
        )[:6]

        project_items = by_category.get("project", [])
        total_mw = sum(item.get("mw") or 0 for item in project_items)
        states = sorted({item["state"] for item in items if item.get("state")})
        policies = queries.policies_list(conn)[:6]
        sources = queries.source_health(conn)
        bad_sources = [
            source
            for source in sources
            if source.get("enabled") and (source.get("last_status") == "error" or source.get("stale"))
        ]
        pending = [item for item in items if item.get("verification_status") != "verified"]

        kind_label = "日报" if kind == "daily" else "周报"
        title = f"美国算力情报{kind_label} {date_str}"
        lines = [
            f"# {title}",
            "",
            f"**统计窗口**：{format_dt(start.isoformat(), '%Y-%m-%d %H:%M')} — {format_dt(end.isoformat(), '%Y-%m-%d %H:%M')}（{config.REPORT_TZ}）  ",
            f"**生成时间**：{format_dt(utc_now_iso(), '%Y-%m-%d %H:%M')}  ",
            f"**信息量**：{len(items)} 条；项目类 {len(project_items)} 条；涉及州 {len(states)} 个  ",
            f"**数据源**：{len([s for s in sources if s.get('enabled')])} 个启用，"
            f"{len([s for s in sources if s.get('enabled') and s.get('last_status') == 'ok'])} 个正常",
            "",
            "## 一页结论",
            "",
            f"- 本周期共收录 {len(items)} 条算力相关信息；"
            f"项目类 {len(project_items)} 条，披露/涉及容量合计约 {total_mw:,.0f} MW。",
            f"- 已核验 {len([i for i in items if i.get('verification_status') == 'verified'])} 条，"
            f"多源交叉 {len([i for i in items if i.get('verification_status') == 'cross_checked'])} 条，"
            f"待核验 {len(pending)} 条。",
            f"- 覆盖州：{('、'.join(states) if states else '本周期无州级项目信息')}。",
            f"- 数据源异常/超时：{('、'.join(s['name'] for s in bad_sources) if bad_sources else '无')}。",
            "",
            "## 今日要点" if kind == "daily" else "## 本周要点",
            "",
        ]
        if top:
            for item in top:
                lines.append(_item_line(item))
        else:
            lines.append("本周期暂无新增信息。")
        lines.append("")

        for category in CATEGORY_ORDER:
            lines.append(_section(CATEGORY_LABELS[category], by_category.get(category, [])))
            lines.append("")

        lines.append("## 政策追踪")
        lines.append("")
        if policies:
            for policy in policies:
                lines.append(
                    f"- **{_escape(policy['title'])}** — {_escape(policy.get('jurisdiction') or '')} · "
                    f"{_escape(policy.get('status') or '')} · {_escape(policy.get('status_date') or '')}"
                    f"\n  - {_escape(policy.get('summary') or '')}"
                    f"\n  - 来源：[{_escape(policy.get('source_name') or '原文')}](<{policy.get('source_url') or ''}>) · "
                    f"{_escape(policy.get('verification_status') or '')}"
                )
        else:
            lines.append("暂无政策记录。")
        lines.append("")

        lines.append("## 待核验")
        lines.append("")
        if pending:
            for item in pending[:12]:
                lines.append(
                    f"- [{_escape(item['title'])}](<{item['url']}>) — "
                    f"{_escape(item.get('source_name') or '')} · "
                    f"{VERIFICATION_LABELS.get(item.get('verification_status'), '待核验')}"
                )
        else:
            lines.append("本周期所有条目均已核验。")
        lines.append("")

        lines.append("## 数据源状态")
        lines.append("")
        for source in sources:
            if not source.get("enabled"):
                continue
            status = source.get("last_status") or "未运行"
            stale = "（超过6小时未更新）" if source.get("stale") else ""
            lines.append(
                f"- {_escape(source['name'])}：{status}{stale} · "
                f"最近抓取 {format_dt(source.get('last_fetch_at'))} · 累计 {source.get('item_count', 0)} 条"
            )
        lines.append("")
        lines.append("---")
        lines.append("")
        lines.append("> 说明：本报告由本地情报站自动生成，信息以原始链接为准，不构成投资建议。")
        content = "\n".join(lines)

        if own_conn:
            conn.execute(
                """
                INSERT INTO reports (report_date, kind, title, content_md, created_at)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(report_date, kind) DO UPDATE SET
                    title = excluded.title,
                    content_md = excluded.content_md,
                    created_at = excluded.created_at
                """,
                (date_str, kind, title, content, utc_now_iso()),
            )
            conn.commit()
            path = config.REPORTS_DIR / f"{date_str}-{kind}.md"
            path.write_text(content, encoding="utf-8")
            row = queries.report_by_key(conn, date_str, kind)
            return row or {"report_date": date_str, "kind": kind, "title": title, "content_md": content}
        return {"report_date": date_str, "kind": kind, "title": title, "content_md": content}
    finally:
        if own_conn:
            conn.close()


def render_markdown(text: str) -> str:
    return markdown_lib.markdown(text, extensions=["tables", "sane_lists"])


def generate_daily(report_date: str | None = None) -> dict:
    return generate_report("daily", report_date)


def generate_weekly(report_date: str | None = None) -> dict:
    return generate_report("weekly", report_date)