"""Probe candidate data sources and print status.

Run: PYTHONPATH=vendor python scripts/test_sources.py
"""
from __future__ import annotations

import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
import app.bootstrap  # noqa: F401

import feedparser
import requests

CANDIDATES = {
    "google_news_datacenter": (
        "rss",
        "https://news.google.com/rss/search?q=%22data+center%22+AI+when:7d&hl=en-US&gl=US&ceid=US:en",
    ),
    "google_news_chips": (
        "rss",
        "https://news.google.com/rss/search?q=AI+chip+export+controls+when:7d&hl=en-US&gl=US&ceid=US:en",
    ),
    "google_news_power": (
        "rss",
        "https://news.google.com/rss/search?q=data+center+electricity+utility+when:7d&hl=en-US&gl=US&ceid=US:en",
    ),
    "whitehouse": ("rss", "https://www.whitehouse.gov/feed/"),
    "doe_news": ("rss", "https://www.energy.gov/rss/news"),
    "ferc_news": ("rss", "https://www.ferc.gov/rss/news"),
    "cnbc_technology": ("rss", "https://www.cnbc.com/id/100003114/device/rss/rss.html"),
    "dcd": ("rss", "https://www.datacenterdynamics.com/en/rss/"),
    "federal_register": (
        "json",
        "https://www.federalregister.gov/api/v1/documents.json?conditions%5Bterm%5D=%22data+center%22&per_page=3&order=newest",
    ),
    "sec_edgar": (
        "json",
        "https://efts.sec.gov/LATEST/search-index?q=%22data%20center%22&dateRange=custom&startdt=2026-01-01&enddt=2026-11-26",
    ),
}

HEADERS = {"User-Agent": "USComputeIntel/0.1 (local research; contact: local)"}


def probe(name: str, kind: str, url: str) -> None:
    try:
        resp = requests.get(url, timeout=25, headers=HEADERS)
        print(f"{name}: HTTP {resp.status_code} | {len(resp.content)} bytes | {resp.headers.get('content-type','')}")
        if not resp.ok:
            print("  body:", resp.text[:160].replace("\n", " "))
            return
        if kind == "rss":
            feed = feedparser.parse(resp.content)
            print(f"  feed title: {feed.feed.get('title','')[:90]}")
            print(f"  entries: {len(feed.entries)}")
            if feed.entries:
                first = feed.entries[0]
                print(f"  first: {first.get('title','')[:110]}")
        elif kind == "json":
            try:
                data = resp.json()
            except Exception:
                print("  non-JSON body:", resp.text[:160])
                return
            if "results" in data:
                print(f"  results: {data.get('count', len(data['results']))}")
            else:
                print(f"  keys: {list(data.keys())[:8]}")
    except Exception as exc:  # noqa: BLE001
        print(f"{name}: ERROR {type(exc).__name__}: {exc}")


if __name__ == "__main__":
    for source_name, (source_kind, source_url) in CANDIDATES.items():
        probe(source_name, source_kind, source_url)