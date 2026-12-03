"""Reprocess stored items: re-classify, re-extract, re-summarize.

Useful after tweaking keyword rules or after adding an LLM_API_KEY.
Does not re-fetch anything and never touches the original URL.
"""
from __future__ import annotations

import os
import sys

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE_DIR)
sys.path.insert(0, os.path.join(BASE_DIR, "vendor"))

from app import classify, db, extract, summarize  # noqa: E402
from app.utils import json_dumps, json_loads, make_fingerprint  # noqa: E402


def main() -> None:
    db.init_db()
    conn = db.get_conn()
    hints = {
        row["id"]: row["category_hint"]
        for row in conn.execute("SELECT id, category_hint FROM sources")
    }
    rows = conn.execute("SELECT * FROM items").fetchall()
    updated = 0
    for row in rows:
        item = dict(row)
        if item.get("summary_method") == "manual":
            continue
        title = item["title"]
        summary = item.get("raw_summary") or ""
        if summary.startswith(title):
            summary = summary[len(title):].strip(" -–—|·:")
        src_name = item.get("source_name") or ""
        if src_name and summary.endswith(src_name):
            summary = summary[: -len(src_name)].strip(" -–—|·:")
        category, tags, conf = classify.classify(title, summary, hints.get(item["source_id"]))
        fields = extract.extract_fields(title, summary)
        primary_entity = fields["entities"][0] if fields["entities"] else None
        fingerprint = make_fingerprint(title, fields["state"], primary_entity, item["published_at"])
        meta = {
            "source_name": item.get("source_name"),
            "entities": fields["entities"],
            "state": fields["state"],
            "amount": fields["amount"],
            "mw": fields["mw"],
            "status": fields["status"],
            "raw_summary": summary,
        }
        summary_zh, method = summarize.summarize(title, summary, category, meta)
        confidence = (conf + fields["extract_confidence"]) / 2
        if item.get("verification_status") == "verified":
            confidence += 0.08
        if not fields["state"] and not fields["entities"]:
            confidence -= 0.05
        confidence = round(max(0.2, min(confidence, 0.95)), 2)
        conn.execute(
            """
            UPDATE items SET category = ?, tags = ?, entities = ?, state = ?, amount = ?,
                mw = ?, status = ?, confidence = ?, summary_zh = ?, summary_method = ?,
                raw_summary = ?, fingerprint = ?, updated_at = datetime('now')
            WHERE id = ?
            """,
            (
                category,
                json_dumps(tags),
                json_dumps(fields["entities"]),
                fields["state"],
                fields["amount"],
                fields["mw"],
                fields["status"],
                confidence,
                summary_zh,
                method,
                summary,
                fingerprint,
                item["id"],
            ),
        )
        updated += 1
    conn.commit()
    print(f"已重算 {updated} 条（人工条目跳过）。")
    print("分类分布：")
    for row in conn.execute("SELECT category, COUNT(*) n FROM items GROUP BY category ORDER BY n DESC"):
        print(f"  {classify.CATEGORY_LABELS.get(row['category'], row['category'])}: {row['n']}")
    conn.close()


if __name__ == "__main__":
    main()