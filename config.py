"""Central configuration for the Black-Box Reverse Engineering project.

Every tunable value is read from the environment (a local ``.env`` file is
loaded automatically).  Nothing here contains a hard-coded credential.
"""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")


def _env(name: str, default: str = "") -> str:
    return (os.getenv(name) or default).strip()


def _env_int(name: str, default: int, minimum: int = 0) -> int:
    try:
        return max(minimum, int(_env(name, str(default)) or default))
    except ValueError:
        return default


# --- paths -----------------------------------------------------------------
# BLACKBOX_STORAGE_DIR lets the test suite run against a throw-away directory.
STORAGE_DIR = Path(_env("BLACKBOX_STORAGE_DIR") or (BASE_DIR / "storage"))
ANALYSES_DIR = STORAGE_DIR / "analyses"
REPORTS_DIR = STORAGE_DIR / "reports"
HISTORY_DB = STORAGE_DIR / "history.db"
SAMPLE_DIR = BASE_DIR / "sample_programs"
DECOMPILED_DIR = SAMPLE_DIR / "decompiled"
SAMPLE_BIN_DIR = SAMPLE_DIR / "bin"
MOCK_API_DIR = BASE_DIR / "mock_api"

for _p in (STORAGE_DIR, ANALYSES_DIR, REPORTS_DIR, SAMPLE_BIN_DIR):
    _p.mkdir(parents=True, exist_ok=True)

# --- LLM -------------------------------------------------------------------
LLM_PROVIDER = (_env("LLM_PROVIDER", "offline") or "offline").lower()
OPENAI_API_KEY = _env("OPENAI_API_KEY")
OPENAI_MODEL = _env("OPENAI_MODEL", "gpt-4o-mini")
OPENAI_BASE_URL = _env("OPENAI_BASE_URL", "https://api.openai.com/v1").rstrip("/")
ANTHROPIC_API_KEY = _env("ANTHROPIC_API_KEY")
ANTHROPIC_MODEL = _env("ANTHROPIC_MODEL", "claude-3-5-sonnet-latest")

# --- Ghidra ----------------------------------------------------------------
GHIDRA_HOME = _env("GHIDRA_HOME")
GHIDRA_PROJECT_DIR = _env("GHIDRA_PROJECT_DIR") or str(STORAGE_DIR / "ghidra_projects")

# --- limits ----------------------------------------------------------------
MAX_UPLOAD_MB = _env_int("MAX_UPLOAD_MB", 64)
MAX_UPLOAD_BYTES = MAX_UPLOAD_MB * 1024 * 1024
EXEC_TIMEOUT_SECONDS = _env_int("EXEC_TIMEOUT_SECONDS", 5, minimum=1)
MAX_REFINE_ITERATIONS = _env_int("MAX_REFINE_ITERATIONS", 3, minimum=0)
MAX_FUNCTIONS_PER_RUN = _env_int("MAX_FUNCTIONS_PER_RUN", 40, minimum=1)

# --- mock API --------------------------------------------------------------
MOCK_API_HOST = _env("MOCK_API_HOST", "127.0.0.1")
MOCK_API_PORT = _env_int("MOCK_API_PORT", 5005, minimum=1024)
MOCK_API_URL = f"http://{MOCK_API_HOST}:{MOCK_API_PORT}"
