"""Shared utilities: time, text, URLs, JSON."""
from __future__ import annotations

import hashlib
import html
import json
import re
from datetime import datetime, timedelta, timezone
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

from dateutil import parser as date_parser

try:
    from zoneinfo import ZoneInfo
except Exception:  # pragma: no cover
    ZoneInfo = None  # type: ignore

from app import config

TAG_RE = re.compile(r"<[^>]+>")
WHITESPACE_RE = re.compile(r"\s+")
TRACKING_PARAMS = {
    "utm_source",
    "utm_medium",
    "utm_campaign",
    "utm_term",
    "utm_content",
    "gclid",
    "fbclid",
    "mc_cid",
    "mc_eid",
    "ref",
    "source",
}


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def utc_now_iso() -> str:
    return utc_now().isoformat(timespec="seconds")


def parse_datetime(value: Any) -> str | None:
    """Parse a feed/API date into an ISO-8601 UTC string."""
    if not value:
        return None
    try:
        if isinstance(value, datetime):
            dt = value
        elif isinstance(value, (tuple, list)) or hasattr(value, "tm_year"):
            dt = datetime(*value[:6], tzinfo=timezone.utc)  # type: ignore[index]
        else:
            dt = date_parser.parse(str(value))
    except Exception:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).isoformat(timespec="seconds")


def to_local(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(value)
    except Exception:
        parsed = parse_datetime(value)
        if not parsed:
            return None
        dt = datetime.fromisoformat(parsed)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    if ZoneInfo is not None:
        try:
            return dt.astimezone(ZoneInfo(config.REPORT_TZ))
        except Exception:
            pass
    return dt.astimezone(timezone.utc)


def format_dt(value: str | None, fmt: str = "%m-%d %H:%M") -> str:
    dt = to_local(value)
    if not dt:
        return "—"
    return dt.strftime(fmt)


def format_date(value: str | None) -> str:
    dt = to_local(value)
    if not dt:
        return "—"
    return dt.strftime("%Y-%m-%d")


def relative_time(value: str | None) -> str:
    dt = to_local(value)
    if not dt:
        return "—"
    now = utc_now()
    delta = now - dt.astimezone(timezone.utc)
    seconds = int(delta.total_seconds())
    if seconds < 60:
        return "刚刚"
    if seconds < 3600:
        return f"{seconds // 60} 分钟前"
    if seconds < 86400:
        return f"{seconds // 3600} 小时前"
    return f"{seconds // 86400} 天前"


def strip_html(text: str | None) -> str:
    if not text:
        return ""
    cleaned = TAG_RE.sub(" ", text)
    cleaned = html.unescape(cleaned)
    return WHITESPACE_RE.sub(" ", cleaned).strip()


def canonicalize_url(url: str) -> str:
    if not url:
        return ""
    try:
        parsed = urlparse(url.strip())
    except Exception:
        return url.strip()
    query = [
        (k, v)
        for k, v in parse_qsl(parsed.query, keep_blank_values=True)
        if k.lower() not in TRACKING_PARAMS
    ]
    path = parsed.path.rstrip("/") or "/"
    return urlunparse(
        (
            parsed.scheme.lower() or "https",
            parsed.netloc.lower(),
            path,
            "",
            urlencode(query),
            "",
        )
    )


def normalize_title(title: str) -> str:
    title = strip_html(title).lower()
    title = re.sub(r"[^a-z0-9\u4e00-\u9fff]+", " ", title)
    return WHITESPACE_RE.sub(" ", title).strip()


def make_fingerprint(title: str, state: str | None, entity: str | None, date: str | None) -> str:
    raw = "|".join(
        [
            normalize_title(title),
            (state or "").lower(),
            (entity or "").lower(),
            (date or "")[:10],
        ]
    )
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()


def json_dumps(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def json_loads(value: str | None, default: Any = None) -> Any:
    if not value:
        return default if default is not None else []
    try:
        return json.loads(value)
    except Exception:
        return default if default is not None else []


def human_number(value: float | int | None) -> str:
    if value is None:
        return "—"
    number = float(value)
    if number >= 1_000_000:
        return f"{number / 1_000_000:.1f}M"
    if number >= 1_000:
        return f"{number / 1_000:.1f}K"
    return f"{number:,.0f}"


def trend_window(days: int) -> tuple[str, str]:
    end = utc_now()
    start = end - timedelta(days=days)
    return start.isoformat(timespec="seconds"), end.isoformat(timespec="seconds")