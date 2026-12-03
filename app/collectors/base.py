"""Collector data structures."""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class RawEntry:
    title: str
    url: str
    summary: str = ""
    published_at: str | None = None
    source_name: str | None = None
    extra: dict = field(default_factory=dict)