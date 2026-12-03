"""Keyword-based relevance and category classification."""
from __future__ import annotations

import re
from typing import Iterable

CATEGORY_ORDER = ["policy", "project", "chip", "power", "company", "risk"]

# Tie-break preference when two categories score the same. "data center" is a
# very common phrase in summaries, so project sits late here: a story that is
# really about a chip, a policy or a utility should win the tie.
TIE_ORDER = ["policy", "chip", "power", "company", "project", "risk"]

CATEGORY_LABELS = {
    "policy": "政策与立法",
    "project": "数据中心项目",
    "chip": "芯片与供应链",
    "power": "电力与电网",
    "company": "企业与资本",
    "risk": "风险与争议",
}

# (pattern, weight). Phrases and single words are both matched with word
# boundaries so "chip" does not match "chipotle" and "grid" not "gridlock".
KEYWORDS: dict[str, list[tuple[str, int]]] = {
    "policy": [
        (r"executive\s+order", 3),
        (r"federal\s+register", 3),
        (r"department\s+of\s+energy", 2),
        (r"white\s+house", 2),
        (r"congress", 2),
        (r"senate", 2),
        (r"house\s+of\s+representatives", 2),
        (r"legislation", 2),
        (r"bill", 1),
        (r"act\b", 1),
        (r"statute", 2),
        (r"preemption", 3),
        (r"moratorium", 3),
        (r"regulation", 2),
        (r"regulatory", 2),
        (r"rulemaking", 2),
        (r"permit", 1),
        (r"permitting", 2),
        (r"tax", 1),
        (r"subsidy", 2),
        (r"incentive", 1),
        (r"tariff", 2),
        (r"export\s+control", 3),
        (r"export\s+license", 3),
        (r"entity\s+list", 3),
        (r"bureau\s+of\s+industry\s+and\s+security", 3),
        (r"governor", 1),
        (r"state\s+law", 2),
        (r"court", 1),
        (r"lawsuit", 1),
        (r"hearing", 1),
        (r"markup", 1),
        (r"appropriation", 2),
        (r"public\s+utility\s+commission", 3),
    ],
    "project": [
        (r"data\s+cent(?:er|re)", 3),
        (r"datacenter", 3),
        (r"campus", 1),
        (r"facility", 1),
        (r"groundbreaking", 2),
        (r"construction", 1),
        (r"build\s*out", 2),
        (r"expansion", 1),
        (r"megawatt", 2),
        (r"gigawatt", 3),
        (r"mw\b", 1),
        (r"gw\b", 2),
        (r"power\s+purchase", 2),
        (r"lease", 1),
        (r"site", 1),
        (r"cancel", 1),
        (r"pause", 1),
        (r"delay", 1),
    ],
    "chip": [
        (r"\bgpu\b", 3),
        (r"\btpu\b", 3),
        (r"\basic\b", 2),
        (r"nvidia", 3),
        (r"\bamd\b", 3),
        (r"intel", 2),
        (r"\btsmc\b", 3),
        (r"samsung", 2),
        (r"\bhbm\b", 3),
        (r"semiconductor", 3),
        (r"advanced\s+chip", 3),
        (r"\bchip\b", 2),
        (r"\bchips\b", 2),
        (r"accelerator", 2),
        (r"blackwell", 3),
        (r"hopper", 2),
        (r"\bh200\b", 3),
        (r"\bmi325\b", 3),
        (r"wafer", 2),
        (r"\bfab\b", 2),
        (r"packaging", 1),
        (r"server", 1),
        (r"rack", 1),
    ],
    "power": [
        (r"utility", 3),
        (r"\bgrid\b", 3),
        (r"electricity", 3),
        (r"power\s+plant", 2),
        (r"power\s+supply", 2),
        (r"transmission", 3),
        (r"distribution", 1),
        (r"generation", 2),
        (r"nuclear", 2),
        (r"coal", 2),
        (r"natural\s+gas", 2),
        (r"gas\s+turbine", 2),
        (r"substation", 2),
        (r"interconnection", 3),
        (r"queue", 1),
        (r"ratepayer", 3),
        (r"electric\s+bill", 2),
        (r"reliability", 2),
        (r"blackout", 2),
        (r"load", 1),
        (r"capacity", 1),
        (r"puc\b", 2),
    ],
    "company": [
        (r"earnings", 2),
        (r"revenue", 2),
        (r"capex", 3),
        (r"capital\s+expenditure", 3),
        (r"investment", 1),
        (r"invest", 1),
        (r"deal", 1),
        (r"partnership", 1),
        (r"contract", 1),
        (r"order", 1),
        (r"backlog", 2),
        (r"guidance", 1),
        (r"acquisition", 2),
        (r"merger", 2),
        (r"joint\s+venture", 2),
        (r"ipo", 1),
        (r"hyperscale", 2),
        (r"hyperscaler", 2),
        (r"stock", 1),
        (r"share\s+price", 1),
        (r"spending", 1),
        (r"valuation", 2),
        (r"market\s+cap", 2),
        (r"analyst", 1),
        (r"forecast", 1),
    ],
    "risk": [
        (r"lawsuit", 2),
        (r"opposition", 2),
        (r"protest", 2),
        (r"environmental", 2),
        (r"water", 1),
        (r"cooling", 1),
        (r"noise", 1),
        (r"zoning", 2),
        (r"permit\s+denied", 3),
        (r"denied", 1),
        (r"community", 1),
        (r"residents", 1),
        (r"pollution", 2),
        (r"emissions", 2),
        (r"air\s+permit", 2),
        (r"moratorium", 2),
    ],
}

COMPILED: dict[str, list[tuple[re.Pattern[str], int]]] = {
    category: [(re.compile(pattern, re.IGNORECASE), weight) for pattern, weight in rows]
    for category, rows in KEYWORDS.items()
}

# A story must hit at least one of these to be considered compute-relevant.
STRONG_PATTERNS = [
    r"data\s+cent(?:er|re)",
    r"datacenter",
    r"ai\s+compute",
    r"compute\s+capacity",
    r"compute\s+governance",
    r"compute\s+power",
    r"computing\s+power",
    r"compute\s+cluster",
    r"compute\s+infrastructure",
    r"compute\s+gap",
    r"ai\s+infrastructure",
    r"sovereign\s+ai",
    r"supercomput",
    r"\bgpu\b",
    r"\btpu\b",
    r"\basic\b",
    r"accelerator",
    r"semiconductor",
    r"advanced\s+chip",
    r"\bchip\b",
    r"\bchips\b",
    r"\bhbm\b",
    r"nvidia",
    r"\bamd\b",
    r"\btsmc\b",
    r"wafer",
    r"\bfab\b",
    r"hyperscale",
    r"hyperscaler",
    r"megawatt",
    r"gigawatt",
    r"interconnection",
    r"export\s+control",
    r"export\s+license",
    r"bureau\s+of\s+industry\s+and\s+security",
    r"entity\s+list",
    r"ratepayer",
    r"electric\s+bill",
    r"power\s+purchase",
    r"capital\s+expenditure",
    r"\bcapex\b",
]
STRONG_COMPILED = [re.compile(pattern, re.IGNORECASE) for pattern in STRONG_PATTERNS]

# Obvious non-compute AI stories. Excluded only when no strong compute keyword
# is present, so a data-center policy story mentioning "model" still passes.
EXCLUDE_PATTERNS = [
    r"model\s+benchmark",
    r"benchmark\s+score",
    r"chatbot",
    r"prompt\s+engineering",
    r"image\s+generator",
    r"music\s+generator",
    r"movie",
    r"celebrity",
    r"box\s+office",
    r"recipe",
]
EXCLUDE_COMPILED = [re.compile(pattern, re.IGNORECASE) for pattern in EXCLUDE_PATTERNS]


def _matches(text: str, patterns: Iterable[re.Pattern[str]]) -> int:
    return sum(1 for pattern in patterns if pattern.search(text))


def is_relevant(title: str, summary: str = "") -> bool:
    text = f"{title} {summary}"
    strong = _matches(text, STRONG_COMPILED)
    if strong == 0:
        return False
    excluded = _matches(text, EXCLUDE_COMPILED)
    # Require more evidence when the story looks like a generic AI product item.
    return excluded == 0 or strong >= 2


def score_categories(title: str, summary: str = "") -> dict[str, int]:
    text = f"{title} {summary}"
    scores: dict[str, int] = {}
    for category, patterns in COMPILED.items():
        score = sum(weight for pattern, weight in patterns if pattern.search(text))
        if score:
            scores[category] = score
    return scores


def classify(
    title: str,
    summary: str = "",
    hint: str | None = None,
) -> tuple[str, list[str], float]:
    """Return (primary_category, all_categories, confidence).

    Title matches count double: Google News descriptions frequently mention
    "data center" in passing, which would otherwise flood the project bucket.
    """
    title_scores = score_categories(title)
    body_scores = score_categories(summary)
    scores: dict[str, int] = {}
    for category in set(title_scores) | set(body_scores):
        scores[category] = title_scores.get(category, 0) * 2 + body_scores.get(category, 0)
    if hint in CATEGORY_LABELS:
        scores[hint] = scores.get(hint, 0) + 2
    if not scores:
        return "project", [], 0.3
    top = max(scores.values())
    primary = min(
        (category for category, score in scores.items() if score == top),
        key=lambda category: TIE_ORDER.index(category) if category in TIE_ORDER else 99,
    )
    tags = [category for category in CATEGORY_ORDER if scores.get(category, 0) > 0]
    confidence = min(0.95, 0.45 + (scores.get(primary, 0) - 2) * 0.05)
    return primary, tags, round(max(0.3, confidence), 2)