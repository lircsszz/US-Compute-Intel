"""Entity, state, amount, capacity and status extraction."""
from __future__ import annotations

import re
from typing import Any

COMPANY_ALIASES: dict[str, list[str]] = {
    "Nvidia": ["nvidia"],
    "AMD": ["amd", "advanced micro devices"],
    "Intel": ["intel"],
    "TSMC": ["tsmc", "taiwan semiconductor"],
    "Samsung": ["samsung"],
    "SK Hynix": ["sk hynix", "hynix"],
    "Micron": ["micron"],
    "Broadcom": ["broadcom"],
    "Qualcomm": ["qualcomm"],
    "Microsoft": ["microsoft"],
    "Amazon": ["amazon", "aws", "amazon web services"],
    "Google": ["google", "alphabet"],
    "Meta": ["meta", "facebook"],
    "Oracle": ["oracle"],
    "OpenAI": ["openai"],
    "xAI": ["xai"],
    "Anthropic": ["anthropic"],
    "CoreWeave": ["coreweave"],
    "Equinix": ["equinix"],
    "Digital Realty": ["digital realty"],
    "Apple": ["apple"],
    "Dell": ["dell"],
    "Supermicro": ["supermicro", "super micro"],
    "Vertiv": ["vertiv"],
    "Eaton": ["eaton"],
    "Schneider Electric": ["schneider electric", "schneider"],
    "Constellation Energy": ["constellation energy"],
    "Vistra": ["vistra"],
    "NextEra": ["nextera"],
    "Dominion Energy": ["dominion energy", "dominion"],
    "AEP": ["aep", "american electric power"],
    "Duke Energy": ["duke energy"],
    "Southern Company": ["southern company"],
    "PG&E": ["pg&e", "pacific gas"],
    "Entergy": ["entergy"],
    "Exelon": ["exelon"],
    "Tesla": ["tesla"],
    "SpaceX": ["spacex"],
    "SoftBank": ["softbank"],
    "Blackstone": ["blackstone"],
    "Blue Owl": ["blue owl"],
    "Crusoe": ["crusoe"],
    "Lambda": ["lambda"],
    "Nebius": ["nebius"],
    "Applied Digital": ["applied digital"],
    "IREN": ["iren"],
    "Cipher Mining": ["cipher mining"],
    "TeraWulf": ["terawulf"],
}

STATE_NAMES: dict[str, str] = {
    "Alabama": "AL",
    "Alaska": "AK",
    "Arizona": "AZ",
    "Arkansas": "AR",
    "California": "CA",
    "Colorado": "CO",
    "Connecticut": "CT",
    "Delaware": "DE",
    "Florida": "FL",
    "Georgia": "GA",
    "Hawaii": "HI",
    "Idaho": "ID",
    "Illinois": "IL",
    "Indiana": "IN",
    "Iowa": "IA",
    "Kansas": "KS",
    "Kentucky": "KY",
    "Louisiana": "LA",
    "Maine": "ME",
    "Maryland": "MD",
    "Massachusetts": "MA",
    "Michigan": "MI",
    "Minnesota": "MN",
    "Mississippi": "MS",
    "Missouri": "MO",
    "Montana": "MT",
    "Nebraska": "NE",
    "Nevada": "NV",
    "New Hampshire": "NH",
    "New Jersey": "NJ",
    "New Mexico": "NM",
    "New York": "NY",
    "North Carolina": "NC",
    "North Dakota": "ND",
    "Ohio": "OH",
    "Oklahoma": "OK",
    "Oregon": "OR",
    "Pennsylvania": "PA",
    "Rhode Island": "RI",
    "South Carolina": "SC",
    "South Dakota": "SD",
    "Tennessee": "TN",
    "Texas": "TX",
    "Utah": "UT",
    "Vermont": "VT",
    "Virginia": "VA",
    "Washington": "WA",
    "West Virginia": "WV",
    "Wisconsin": "WI",
    "Wyoming": "WY",
}

STATE_ABBRS = {abbr: abbr for abbr in STATE_NAMES.values()}

COMPANY_PATTERNS: list[tuple[str, re.Pattern[str]]] = []
for canonical, aliases in COMPANY_ALIASES.items():
    for alias in aliases:
        pattern = re.compile(r"\b" + re.escape(alias) + r"\b", re.IGNORECASE)
        COMPANY_PATTERNS.append((canonical, pattern))

STATE_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    (abbr, re.compile(r"\b" + re.escape(name) + r"\b", re.IGNORECASE))
    for name, abbr in STATE_NAMES.items()
    if name != "Washington"
]
# "Washington" alone usually means the newspaper or the federal government.
STATE_PATTERNS.append(("WA", re.compile(r"\bWashington\s+(?:state|State)\b")))
STATE_PATTERNS.insert(0, ("DC", re.compile(r"\b(?:Washington,\s*D\.?C\.?|D\.?C\.?)\b")))
# Only match two-letter abbreviations when they are upper-case in the source
# text; this avoids "in", "or", "me" being read as Indiana/Oregon/Maine.
STATE_ABBR_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    (abbr, re.compile(r"(?<![A-Za-z])" + abbr + r"(?![A-Za-z])"))
    for abbr in STATE_ABBRS
]

AMOUNT_RE = re.compile(
    r"(?:US\$|\$|USD\s*)\s?([0-9][0-9,]*(?:\.[0-9]+)?)\s*"
    r"(billion|million|trillion|bn|mn|b|m|t)\b",
    re.IGNORECASE,
)
MW_RE = re.compile(
    r"([0-9][0-9,]*(?:\.[0-9]+)?)\s*(megawatts?|gigawatts?|MW|GW)\b",
    re.IGNORECASE,
)

STATUS_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("cancelled", re.compile(r"\b(cancel(?:led|ed)?|scrap(?:ped)?|abandon(?:ed)?|withdraw(?:n)?)\b", re.I)),
    ("denied", re.compile(r"\b(den(?:y|ied)|reject(?:ed)?|block(?:ed)?|veto(?:ed)?)\b", re.I)),
    ("paused", re.compile(r"\b(paus(?:e|ed)|halt(?:ed)?|suspend(?:ed)?|delay(?:ed)?|moratorium|freeze)\b", re.I)),
    ("operational", re.compile(r"\b(operational|online|goes live|went live|energized|opened|opens)\b", re.I)),
    ("under_construction", re.compile(r"\b(under construction|construction|groundbreaking|build(?:ing)?)\b", re.I)),
    ("approved", re.compile(r"\b(approv(?:e|ed)|greenlight(?:ed)?|permit granted|cleared)\b", re.I)),
    ("announced", re.compile(r"\b(announc(?:e|ed)|unveil(?:ed)?|plans?|propos(?:e|ed)|launch(?:ed)?)\b", re.I)),
    ("proposed", re.compile(r"\b(fil(?:e|ed)|submit(?:ted)?|proposal)\b", re.I)),
]


def extract_entities(text: str, limit: int = 4) -> list[str]:
    found: list[tuple[int, str]] = []
    for canonical, pattern in COMPANY_PATTERNS:
        match = pattern.search(text)
        if match:
            found.append((match.start(), canonical))
    seen: set[str] = set()
    entities: list[str] = []
    for _, canonical in sorted(found):
        if canonical not in seen:
            seen.add(canonical)
            entities.append(canonical)
        if len(entities) >= limit:
            break
    return entities


def extract_state(text: str) -> str | None:
    """Return the state whose name appears earliest in the text.

    Earliest-position wins (not dict order), and full state names beat
    two-letter abbreviations at the same position.
    """
    candidates: list[tuple[int, int, str]] = []
    for abbr, pattern in STATE_PATTERNS:
        match = pattern.search(text)
        if match:
            candidates.append((match.start(), -len(match.group(0)), abbr))
    if candidates:
        return min(candidates)[2]
    abbr_candidates: list[tuple[int, str]] = []
    for abbr, pattern in STATE_ABBR_PATTERNS:
        match = pattern.search(text)
        if match:
            abbr_candidates.append((match.start(), abbr))
    if abbr_candidates:
        return min(abbr_candidates)[1]
    return None


def extract_amount(text: str) -> str | None:
    match = AMOUNT_RE.search(text)
    if not match:
        return None
    number = match.group(1).replace(",", "")
    unit = match.group(2).lower()
    suffix = {
        "billion": "B",
        "bn": "B",
        "b": "B",
        "million": "M",
        "mn": "M",
        "m": "M",
        "trillion": "T",
        "t": "T",
    }.get(unit, "")
    try:
        value = float(number)
    except ValueError:
        return None
    if suffix == "B" and value >= 1000:
        return f"${value / 1000:g}T"
    return f"${value:g}{suffix}"


def extract_mw(text: str) -> float | None:
    values: list[float] = []
    for match in MW_RE.finditer(text):
        try:
            value = float(match.group(1).replace(",", ""))
        except ValueError:
            continue
        unit = match.group(2).lower()
        if unit in {"gw", "gigawatt", "gigawatts"}:
            value *= 1000
        values.append(value)
    return max(values) if values else None


def extract_status(text: str) -> str | None:
    for status, pattern in STATUS_PATTERNS:
        if pattern.search(text):
            return status
    return None


def extract_fields(title: str, summary: str = "") -> dict[str, Any]:
    text = f"{title} {summary}"
    entities = extract_entities(text)
    # Prefer the headline: feed descriptions often end with the publisher's
    # name ("... Washington Times"), which would otherwise mean Washington state.
    state = extract_state(title) or extract_state(summary)
    amount = extract_amount(text)
    mw = extract_mw(text)
    status = extract_status(text)
    confidence = 0.45
    if entities:
        confidence += 0.12
    if state:
        confidence += 0.1
    if amount:
        confidence += 0.08
    if mw:
        confidence += 0.1
    if status:
        confidence += 0.05
    return {
        "entities": entities,
        "state": state,
        "amount": amount,
        "mw": mw,
        "status": status,
        "extract_confidence": round(min(confidence, 0.95), 2),
    }