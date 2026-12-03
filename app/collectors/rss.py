"""RSS/Atom collector."""
from __future__ import annotations

import requests

from app import config
from app.collectors.base import RawEntry
from app.utils import parse_datetime, strip_html


def collect(source: dict) -> list[RawEntry]:
    import feedparser

    resp = requests.get(
        source["url"],
        timeout=config.REQUEST_TIMEOUT,
        headers={"User-Agent": config.USER_AGENT, "Accept": "application/rss+xml, application/xml, text/xml"},
    )
    resp.raise_for_status()
    feed = feedparser.parse(resp.content)
    feed_title = strip_html(feed.feed.get("title", "")) if getattr(feed, "feed", None) else ""
    entries: list[RawEntry] = []
    for entry in feed.entries[:120]:
        title = strip_html(entry.get("title", ""))
        url = entry.get("link", "")
        if not title or not url:
            continue
        publisher = ""
        raw_source = entry.get("source")
        if isinstance(raw_source, dict):
            publisher = strip_html(raw_source.get("title", ""))
        elif raw_source:
            publisher = strip_html(getattr(raw_source, "title", "") or "")
        if publisher and title.endswith(" - " + publisher):
            title = title[: -(len(publisher) + 3)].strip()
        summary = strip_html(entry.get("summary") or entry.get("description") or "")
        published = parse_datetime(entry.get("published") or entry.get("updated"))
        entries.append(
            RawEntry(
                title=title,
                url=url,
                summary=summary,
                published_at=published,
                source_name=publisher or feed_title or source["name"],
            )
        )
    return entries