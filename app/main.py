"""FastAPI application: pages, JSON API, local admin trigger."""
from __future__ import annotations

import threading

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import HTMLResponse, JSONResponse, PlainTextResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from app import config, db, ingest, pages, queries, reports, seed

VERIFICATION_LABELS = reports.VERIFICATION_LABELS

_fetch_state = {"running": False, "started_at": None, "last_result": None}

templates = Jinja2Templates(env=pages.env)

app = FastAPI(title="美国算力情报站", docs_url=None, redoc_url=None)
app.mount("/static", StaticFiles(directory=str(pages.STATIC_DIR)), name="static")


def _conn():
    db.init_db()
    return db.get_conn()


def _with_request(ctx: dict, request: Request) -> dict:
    ctx["request"] = request
    return ctx


@app.on_event("startup")
def _startup() -> None:
    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    config.REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    db.init_db()
    seed.seed_all()
    if config.ENABLE_SCHEDULER:
        from app import scheduler

        scheduler.start()


@app.get("/", response_class=HTMLResponse)
def index(request: Request, days: int = Query(7, ge=1, le=90)):
    conn = _conn()
    try:
        ctx = pages.index_context(conn, days)
        return templates.TemplateResponse(request, "index.html", _with_request(ctx, request))
    finally:
        conn.close()


@app.get("/category/{category}", response_class=HTMLResponse)
def category_page(
    request: Request,
    category: str,
    state: str | None = None,
    days: int | None = Query(None, ge=1, le=365),
    source: str | None = None,
    verification: str | None = None,
    q: str | None = None,
):
    if category not in pages.CATEGORY_ORDER:
        raise HTTPException(status_code=404, detail="未知分类")
    conn = _conn()
    try:
        ctx = pages.category_context(
            conn,
            category,
            state=state,
            days=days,
            source=source,
            verification=verification,
            q=q,
        )
        return templates.TemplateResponse(request, "list.html", _with_request(ctx, request))
    finally:
        conn.close()


@app.get("/item/{item_id}", response_class=HTMLResponse)
def item_page(request: Request, item_id: int):
    conn = _conn()
    try:
        item = queries.item_by_id(conn, item_id)
        if not item:
            raise HTTPException(status_code=404, detail="条目不存在")
        ctx = pages.item_context(conn, item)
        return templates.TemplateResponse(request, "item.html", _with_request(ctx, request))
    finally:
        conn.close()


@app.get("/think-tanks", response_class=HTMLResponse)
def think_tanks_page(
    request: Request,
    source: str | None = None,
    category: str | None = None,
    days: int | None = Query(None, ge=1, le=365),
    q: str | None = None,
):
    conn = _conn()
    try:
        ctx = pages.think_tanks_context(
            conn, source=source, category=category, days=days, q=q
        )
        return templates.TemplateResponse(request, "think_tanks.html", _with_request(ctx, request))
    finally:
        conn.close()


@app.get("/map", response_class=HTMLResponse)
def map_page(request: Request, category: str | None = None):
    conn = _conn()
    try:
        ctx = pages.map_context(conn, category)
        return templates.TemplateResponse(request, "map.html", _with_request(ctx, request))
    finally:
        conn.close()


@app.get("/policies", response_class=HTMLResponse)
def policies_page(request: Request):
    conn = _conn()
    try:
        ctx = pages.policies_context(conn)
        return templates.TemplateResponse(request, "policies.html", _with_request(ctx, request))
    finally:
        conn.close()


@app.get("/companies", response_class=HTMLResponse)
def companies_page(request: Request):
    conn = _conn()
    try:
        ctx = pages.companies_context(conn)
        return templates.TemplateResponse(request, "companies.html", _with_request(ctx, request))
    finally:
        conn.close()


@app.get("/company/{name}", response_class=HTMLResponse)
def company_page(request: Request, name: str):
    conn = _conn()
    try:
        ctx = pages.company_context(conn, name)
        return templates.TemplateResponse(request, "company.html", _with_request(ctx, request))
    finally:
        conn.close()


@app.get("/reports", response_class=HTMLResponse)
def reports_page(request: Request):
    conn = _conn()
    try:
        ctx = pages.reports_context(conn)
        return templates.TemplateResponse(request, "reports.html", _with_request(ctx, request))
    finally:
        conn.close()


@app.get("/reports/{report_id}", response_class=HTMLResponse)
def report_detail(request: Request, report_id: int):
    conn = _conn()
    try:
        report = queries.report_by_id(conn, report_id)
        if not report:
            raise HTTPException(status_code=404, detail="报告不存在")
        ctx = pages.report_context(conn, report)
        return templates.TemplateResponse(request, "report_detail.html", _with_request(ctx, request))
    finally:
        conn.close()


@app.get("/reports/{report_id}/download", response_class=PlainTextResponse)
def report_download(report_id: int):
    conn = _conn()
    try:
        report = queries.report_by_id(conn, report_id)
        if not report:
            raise HTTPException(status_code=404, detail="报告不存在")
        filename = f"{report['report_date']}-{report['kind']}.md"
        return PlainTextResponse(
            report["content_md"],
            media_type="text/markdown; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )
    finally:
        conn.close()


@app.get("/sources", response_class=HTMLResponse)
def sources_page(request: Request):
    conn = _conn()
    try:
        ctx = pages.sources_context(conn, _fetch_state)
        return templates.TemplateResponse(request, "sources.html", _with_request(ctx, request))
    finally:
        conn.close()


@app.get("/search", response_class=HTMLResponse)
def search_page(
    request: Request,
    q: str = Query("", max_length=120),
    days: int | None = Query(None, ge=1, le=365),
    category: str | None = None,
    state: str | None = None,
):
    conn = _conn()
    try:
        ctx = pages.search_context(conn, q=q, days=days, category=category, state=state)
        return templates.TemplateResponse(request, "search.html", _with_request(ctx, request))
    finally:
        conn.close()


@app.get("/api/stats")
def api_stats():
    conn = _conn()
    try:
        data = queries.stats(conn)
        data["categories"] = queries.category_counts(conn, days=30)
        data["timeline"] = queries.timeline(conn, days=14)
        return JSONResponse(data)
    finally:
        conn.close()


@app.get("/api/items")
def api_items(
    limit: int = Query(50, ge=1, le=500),
    category: str | None = None,
    state: str | None = None,
    days: int | None = Query(None, ge=1, le=365),
    source: str | None = None,
    verification: str | None = None,
    q: str | None = None,
    order: str = "recent",
):
    conn = _conn()
    try:
        rows = queries.recent_items(
            conn,
            limit=limit,
            category=category,
            state=state,
            days=days,
            source_id=source,
            verification=verification,
            q=q,
            order=order,
        )
        return JSONResponse({"count": len(rows), "items": pages.items_view(rows)})
    finally:
        conn.close()


@app.get("/api/sources")
def api_sources():
    conn = _conn()
    try:
        return JSONResponse({"sources": queries.source_health(conn)})
    finally:
        conn.close()


@app.get("/healthz")
def healthz():
    conn = _conn()
    try:
        total = conn.execute("SELECT COUNT(*) AS c FROM items").fetchone()["c"]
        last = conn.execute("SELECT MAX(fetched_at) AS v FROM items").fetchone()["v"]
        return {"ok": True, "items": total, "last_fetched_at": last, "fetch": _fetch_state}
    finally:
        conn.close()


def _run_fetch() -> None:
    try:
        _fetch_state["last_result"] = ingest.run_all()
    except Exception as exc:  # noqa: BLE001
        _fetch_state["last_result"] = [{"error": f"{type(exc).__name__}: {exc}"}]
    finally:
        _fetch_state["running"] = False


@app.post("/admin/fetch")
def admin_fetch(request: Request, background: bool = True):
    client = request.client.host if request.client else ""
    if client not in {"127.0.0.1", "::1", "localhost"}:
        raise HTTPException(status_code=403, detail="仅限本机调用")
    if _fetch_state["running"]:
        return {"ok": False, "message": "抓取任务正在运行"}
    _fetch_state["running"] = True
    thread = threading.Thread(target=_run_fetch, daemon=True)
    thread.start()
    if background:
        return RedirectResponse(url="/sources?started=1", status_code=303)
    thread.join()
    return {"ok": True, "result": _fetch_state["last_result"]}


@app.post("/admin/report/{kind}")
def admin_report(request: Request, kind: str):
    client = request.client.host if request.client else ""
    if client not in {"127.0.0.1", "::1", "localhost"}:
        raise HTTPException(status_code=403, detail="仅限本机调用")
    if kind not in {"daily", "weekly"}:
        raise HTTPException(status_code=400, detail="kind 必须是 daily 或 weekly")
    report = reports.generate_report(kind)
    return RedirectResponse(url=f"/reports/{report['id']}" if report.get("id") else "/reports", status_code=303)


@app.get("/admin/seed")
def admin_seed(request: Request):
    client = request.client.host if request.client else ""
    if client not in {"127.0.0.1", "::1", "localhost"}:
        raise HTTPException(status_code=403, detail="仅限本机调用")
    seed.seed_all()
    return {"ok": True}


@app.get("/go")
def go(url: str):
    """Open original article in a new tab (keeps the site header out of the flow)."""
    if not url.startswith(("http://", "https://")):
        raise HTTPException(status_code=400, detail="无效链接")
    return RedirectResponse(url=url, status_code=302)


@app.get("/feed.md", response_class=PlainTextResponse)
def latest_feed():
    conn = _conn()
    try:
        report = queries.report_by_key(conn, reports_date(), "daily")
    finally:
        conn.close()
    if not report:
        raise HTTPException(status_code=404, detail="今日日报尚未生成")
    return PlainTextResponse(report["content_md"], media_type="text/markdown; charset=utf-8")


def reports_date() -> str:
    from datetime import datetime
    from zoneinfo import ZoneInfo

    try:
        tz = ZoneInfo(config.REPORT_TZ)
    except Exception:
        tz = None
    now = datetime.now(tz) if tz else datetime.utcnow()
    return now.strftime("%Y-%m-%d")
