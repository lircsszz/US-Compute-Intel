"""Initialize DB, sync sources and load seed data. Safe to re-run."""
from __future__ import annotations

import os
import sys

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE_DIR)
sys.path.insert(0, os.path.join(BASE_DIR, "vendor"))

from app import seed  # noqa: E402


def main() -> None:
    seed.seed_all()
    print("数据库初始化完成：data/intel.db")
    print("已同步 sources.json 中的数据源，并写入种子政策/条目（表为空时才写入）。")


if __name__ == "__main__":
    main()