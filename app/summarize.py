"""Chinese summary generation with an optional LLM and a rule fallback."""
from __future__ import annotations

import re
from typing import Any

import requests

from app import config
from app.classify import CATEGORY_LABELS

STATUS_LABELS = {
    "announced": "已宣布",
    "proposed": "已提交",
    "approved": "已批准",
    "under_construction": "建设中",
    "operational": "已投运",
    "paused": "已暂停",
    "cancelled": "已取消",
    "denied": "被否决",
}


def _llm_summary(title: str, summary: str, category: str, meta: dict[str, Any]) -> str | None:
    if not config.LLM_API_KEY:
        return None
    base = config.LLM_BASE_URL.rstrip("/")
    url = base + "/chat/completions"
    prompt = (
        "你是美国算力情报编辑。请用 80-120 个中文字符概括下面这条信息，"
        "只基于给定内容，不添加未出现的事实、数字或判断。保留关键数字、公司、州和状态。"
        "输出纯文本，不要标题，不要引号。\n\n"
        f"标题：{title}\n"
        f"来源：{meta.get('source_name', '')}\n"
        f"分类：{CATEGORY_LABELS.get(category, category)}\n"
        f"摘要：{summary[:1200]}"
    )
    try:
        resp = requests.post(
            url,
            headers={
                "Authorization": f"Bearer {config.LLM_API_KEY}",
                "Content-Type": "application/json",
            },
            json={
                "model": config.LLM_MODEL,
                "messages": [
                    {
                        "role": "system",
                        "content": "你只做忠实摘要，不编造事实，不输出分析建议。",
                    },
                    {"role": "user", "content": prompt},
                ],
                "temperature": 0.1,
                "max_tokens": 260,
            },
            timeout=35,
        )
        resp.raise_for_status()
        data = resp.json()
        text = data["choices"][0]["message"]["content"].strip()
        text = re.sub(r"^[\"“”']|[\"“”']$", "", text).strip()
        if 20 <= len(text) <= 260:
            return text
    except Exception:
        return None
    return None


ACTIONS: list[tuple[str, str]] = [
    (r"\b(approv\w*|greenlight\w*|clears?|cleared|wins?\s+approval)\b", "获批"),
    (r"\b(reject\w*|deni\w*|block\w*|halt\w*|struck\s+down)\b", "被否决或受阻"),
    (r"\b(sue[sd]?|lawsuit|legal\s+challenge|court|judge|injunction)\b", "进入司法程序"),
    (r"\b(delay\w*|postpon\w*|push(?:ed)?\s+back)\b", "延期"),
    (r"\b(cancel\w*|scrap\w*|abandon\w*|withdraw\w*)\b", "被取消或撤回"),
    (r"\b(propos\w*|plan\w*|unveil\w*|announc\w*|reveal\w*)\b", "公布计划"),
    (r"\b(expand\w*|expansion|add\w*\s+capacity)\b", "推进扩建"),
    (r"\b(sign\w*|agreement|partnership|deal|contract|joint\s+venture)\b", "签署合作或合同"),
    (r"\b(earnings|revenue|profit|results|guidance)\b", "披露业绩"),
    (r"\b(invest\w*|investment|capex|capital\s+expenditure|spend\w*)\b", "公布投资"),
    (r"\b(export\s+control\w*|export\s+licen[cs]\w*|entity\s+list)\b", "涉及出口管制"),
    (r"\b(ban\w*|restrict\w*)\b", "面临限制或禁令"),
    (r"\b(tariff\w*|duty|duties)\b", "涉及关税"),
    (r"\b(moratorium|pause[sd]?|freeze)\b", "涉及暂停令"),
    (r"\b(grid|utility|utilities|power\s+plant|electricity|interconnection)\b", "涉及供电与电网"),
    (r"\b(water|cooling|environment\w*|emission\w*|pollution)\b", "涉及水资源或环评"),
    (r"\b(construct\w*|build\w*|groundbreak\w*|under\s+construction)\b", "进入建设阶段"),
    (r"\b(hire\w*|jobs?|employ\w*)\b", "涉及就业"),
]


def _detect_action(text: str) -> str | None:
    for pattern, label in ACTIONS:
        if re.search(pattern, text, re.IGNORECASE):
            return label
    return None


def _rule_summary(title: str, category: str, meta: dict[str, Any]) -> str:
    entities = meta.get("entities") or []
    entity_text = "、".join(entities[:2]) if entities else "相关企业"
    state = meta.get("state")
    state_text = ("华盛顿特区" if state == "DC" else f"{state}州") if state else ""
    amount = meta.get("amount")
    mw = meta.get("mw")
    status = STATUS_LABELS.get(meta.get("status") or "", "")
    source = meta.get("source_name") or "外媒"

    action = _detect_action(title) or _detect_action(meta.get("raw_summary") or "") or "出现新进展"
    detail_parts = []
    if amount:
        detail_parts.append(f"涉及投资 {amount}")
    if mw:
        detail_parts.append(f"规模约 {mw:g} MW")
    if status:
        detail_parts.append(f"状态为{status}")
    detail = "，".join(detail_parts)
    detail = f"，{detail}" if detail else ""

    if category == "policy":
        where = f"{state_text}" if state else "算力相关政策议题"
        return f"据{source}报道，{where}{action}，涉及{entity_text}{detail}。"
    if category == "project":
        where = f"在{state_text}" if state else ""
        return f"据{source}报道，{entity_text}{where}的数据中心项目{action}{detail}。"
    if category == "chip":
        return f"据{source}报道，{entity_text}的芯片、服务器或出口管制动态{action}{detail}。"
    if category == "power":
        where = f"{state_text}的" if state else ""
        return f"据{source}报道，{where}电力、电网或大型负荷供电议题{action}，涉及{entity_text}{detail}。"
    if category == "company":
        return f"据{source}报道，{entity_text}在算力投资、订单或财报方面{action}{detail}。"
    if category == "risk":
        where = f"{state_text}的" if state else ""
        return f"据{source}报道，{where}数据中心项目在社区、环境或审批方面{action}{detail}。"
    return f"据{source}报道，{entity_text}的算力相关动态{action}{detail}。"


def summarize(title: str, summary: str, category: str, meta: dict[str, Any]) -> tuple[str, str]:
    """Return (summary_zh, method)."""
    llm = _llm_summary(title, summary, category, meta)
    if llm:
        return llm, "llm"
    return _rule_summary(title, category, meta), "rule"