"""APScheduler jobs: fetch every N hours, daily/weekly reports."""
from __future__ import annotations

import logging

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.interval import IntervalTrigger

from app import config, ingest, reports

log = logging.getLogger("scheduler")
_scheduler: BackgroundScheduler | None = None


def fetch_job() -> None:
    log.info("scheduled fetch start")
    results = ingest.run_all()
    ok = sum(1 for row in results if row.get("status") == "ok")
    log.info("scheduled fetch done: %s/%s ok", ok, len(results))


def daily_job() -> None:
    try:
        report = reports.generate_daily()
        log.info("daily report ready: %s", report.get("title"))
    except Exception:  # noqa: BLE001
        log.exception("daily report failed")


def weekly_job() -> None:
    try:
        report = reports.generate_weekly()
        log.info("weekly report ready: %s", report.get("title"))
    except Exception:  # noqa: BLE001
        log.exception("weekly report failed")


def start() -> BackgroundScheduler:
    global _scheduler
    if _scheduler is not None:
        return _scheduler
    scheduler = BackgroundScheduler(timezone=config.REPORT_TZ or "Asia/Shanghai")
    scheduler.add_job(
        fetch_job,
        IntervalTrigger(hours=max(1, config.FETCH_INTERVAL_HOURS)),
        id="fetch",
        max_instances=1,
        coalesce=True,
    )
    scheduler.add_job(
        daily_job,
        CronTrigger(hour=config.REPORT_HOUR, minute=0),
        id="daily-report",
        max_instances=1,
        coalesce=True,
    )
    scheduler.add_job(
        weekly_job,
        CronTrigger(day_of_week="mon", hour=config.REPORT_HOUR, minute=0),
        id="weekly-report",
        max_instances=1,
        coalesce=True,
    )
    scheduler.start()
    _scheduler = scheduler
    log.info(
        "scheduler started: fetch every %sh, daily %02d:00, weekly Mon %02d:00 (%s)",
        config.FETCH_INTERVAL_HOURS,
        config.REPORT_HOUR,
        config.REPORT_HOUR,
        config.REPORT_TZ,
    )
    return scheduler


def shutdown() -> None:
    global _scheduler
    if _scheduler is not None:
        _scheduler.shutdown(wait=False)
        _scheduler = None