"""Generate a daily or weekly Markdown report."""
from __future__ import annotations

import argparse
import os
import sys

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE_DIR)
sys.path.insert(0, os.path.join(BASE_DIR, "vendor"))

from app import reports  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description="生成日报或周报")
    parser.add_argument("kind", nargs="?", default="daily", choices=["daily", "weekly"])
    parser.add_argument("--date", help="报告日期 YYYY-MM-DD，默认今天")
    args = parser.parse_args()

    report = reports.generate_report(args.kind, args.date)
    print(f"已生成：{report['title']}")
    print(f"报告 ID：{report.get('id', '-')}")
    print(f"文件：reports/{report['report_date']}-{args.kind}.md")


if __name__ == "__main__":
    main()