"""Run one collection pass over all enabled sources."""
from __future__ import annotations

import argparse
import os
import sys

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE_DIR)
sys.path.insert(0, os.path.join(BASE_DIR, "vendor"))

from app import ingest  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description="抓取一次全部启用的数据源")
    parser.add_argument("--source", action="append", help="只跑指定 source id，可重复")
    args = parser.parse_args()

    results = ingest.run_all(args.source)
    print(f"{'源':<28}{'状态':<8}{'抓取':>6}{'新增':>6}{'重复':>6}")
    print("-" * 58)
    for row in results:
        print(
            f"{row['source'][:26]:<28}{row['status']:<8}"
            f"{row.get('found', 0):>6}{row.get('new', 0):>6}{row.get('duplicates', 0):>6}"
        )
        if row.get("error"):
            print(f"  ! {row['error'][:160]}")
    ok = sum(1 for row in results if row["status"] == "ok")
    print("-" * 58)
    print(f"完成：{ok}/{len(results)} 个源成功")


if __name__ == "__main__":
    main()