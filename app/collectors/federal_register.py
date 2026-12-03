"""Federal Register API collector."""
from __future__ import annotations

import requests

from app import config
from app.collectors.base import RawEntry
from app.utils import parse_datetime, strip_html


def collect(source: dict) -> list[RawEntry]:
    resp = requests.get(
        source["url"],
        timeout=config.REQUEST_TIMEOUT,
        headers={"User-Agent": config.USER_AGENT, "Accept": "application/json"},
    )
    resp.raise_for_status()
    data = resp.json()
    results = data.get("results", [])
    terms = [term.lower() for term in source.get("filter_terms", [])]
    entries: list[RawEntry] = []
    for item in results:
        title = strip_html(item.get("title", ""))
        abstract = strip_html(item.get("abstract", ""))
        text = f"{title} {abstract}".lower()
        if terms and not any(term in text for term in terms):
            continue
        agencies = item.get("agencies") or []
        agency_names = ", ".join(
            agency.get("name", "") for agency in agencies if isinstance(agency, dict)
        )
        summary = abstract
        if agency_names:
            summary = f"{summary} Agencies: {agency_names}."
        url = item.get("html_url") or item.get("raw_text_url") or ""
        if not title or not url:
            continue
        entries.append(
            RawEntry(
                title=title,
                url=url,
                summary=summary,
                published_at=parse_datetime(item.get("publication_date")),
                source_name="Federal Register",
                extra={"agency": agency_names, "document_number": item.get("document_number")},
            )
        )
        if len(entries) >= 40:
            break
    return entries