"""Collector dispatch."""
from __future__ import annotations

from app.collectors import federal_register, rss, sec_edgar
from app.collectors.base import RawEntry

COLLECTORS = {
    "rss": rss.collect,
    "federal_register": federal_register.collect,
    "sec_edgar": sec_edgar.collect,
}


def collect(source: dict) -> list[RawEntry]:
    method = source.get("method", "rss")
    collector = COLLECTORS.get(method)
    if not collector:
        raise ValueError(f"Unknown collector method: {method}")
    return collector(source)