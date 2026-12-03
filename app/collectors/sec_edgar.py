"""SEC EDGAR full-text search collector."""
from __future__ import annotations

from datetime import timedelta

import requests

from app import config
from app.collectors.base import RawEntry
from app.utils import parse_datetime, strip_html, utc_now


def _filing_url(hit: dict) -> str:
    source = hit.get("_source", {})
    hit_id = hit.get("_id", "")
    if ":" not in hit_id:
        return ""
    filename = hit_id.split(":", 1)[1]
    adsh = source.get("adsh", "")
    ciks = source.get("ciks") or []
    if not adsh or not ciks or not filename:
        return ""
    cik = str(ciks[0]).lstrip("0") or str(ciks[0])
    return f"https://www.sec.gov/Archives/edgar/data/{cik}/{adsh.replace('-', '')}/{filename}"


def collect(source: dict) -> list[RawEntry]:
    end = utc_now().date()
    start = end - timedelta(days=30)
    url = (
        "https://efts.sec.gov/LATEST/search-index"
        '?q=%22data%20center%22'
        f"&dateRange=custom&startdt={start.isoformat()}&enddt={end.isoformat()}"
    )
    resp = requests.get(
        url,
        timeout=config.REQUEST_TIMEOUT,
        headers={"User-Agent": config.SEC_USER_AGENT, "Accept": "application/json"},
    )
    resp.raise_for_status()
    data = resp.json()
    hits = data.get("hits", {}).get("hits", [])
    entries: list[RawEntry] = []
    for hit in hits[:50]:
        source_data = hit.get("_source", {})
        display_names = source_data.get("display_names") or []
        raw_company = display_names[0] if display_names else "SEC filer"
        company = raw_company.split(" (")[0].strip()
        form = source_data.get("form", "filing")
        file_description = source_data.get("file_description") or "data center disclosure"
        items = ", ".join(source_data.get("items") or [])
        title = f"{company} · {form} · {file_description}"
        summary = (
            f"SEC {form} filing by {company}. "
            f"File type: {source_data.get('file_type', '')}. "
            f"Items: {items or 'n/a'}."
        )
        filing_url = _filing_url(hit)
        if not filing_url:
            continue
        entries.append(
            RawEntry(
                title=strip_html(title),
                url=filing_url,
                summary=summary,
                published_at=parse_datetime(source_data.get("file_date")),
                source_name="SEC EDGAR",
                extra={"company": company, "form": form},
            )
        )
    return entries