"""Application configuration loaded from environment variables."""
from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

DATA_DIR = BASE_DIR / "data"
REPORTS_DIR = BASE_DIR / "reports"
TEMPLATES_DIR = BASE_DIR / "app" / "templates"
STATIC_DIR = BASE_DIR / "app" / "static"

DATA_DIR.mkdir(exist_ok=True)
REPORTS_DIR.mkdir(exist_ok=True)

DB_PATH = Path(os.getenv("DB_PATH", str(DATA_DIR / "intel.db")))
SOURCES_PATH = BASE_DIR / "sources.json"

FETCH_INTERVAL_HOURS = int(os.getenv("FETCH_INTERVAL_HOURS", "2"))
REPORT_TZ = os.getenv("REPORT_TZ", "Asia/Shanghai")
REPORT_HOUR = int(os.getenv("REPORT_HOUR", "8"))
ENABLE_SCHEDULER = os.getenv("ENABLE_SCHEDULER", "0") == "1"
REQUEST_TIMEOUT = int(os.getenv("REQUEST_TIMEOUT", "25"))

USER_AGENT = os.getenv(
    "USER_AGENT",
    "USComputeIntel/0.1 (local research tool; contact: local-user)",
)
SEC_USER_AGENT = os.getenv(
    "SEC_USER_AGENT",
    "USComputeIntel/0.1 (local research; contact: local@example.com)",
)

LLM_API_KEY = os.getenv("LLM_API_KEY", "")
LLM_BASE_URL = os.getenv("LLM_BASE_URL", "https://api.openai.com/v1")
LLM_MODEL = os.getenv("LLM_MODEL", "gpt-4o-mini")

APP_TITLE = "美国算力情报站"
APP_SUBTITLE = "US Compute Intel"
APP_VERSION = "0.1.0"