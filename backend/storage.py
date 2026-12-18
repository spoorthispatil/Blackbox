"""SQLite history + session metadata store (dashboard, history, evaluation)."""

from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone

import config
from utils.logger import get_logger

log = get_logger("storage")

_SCHEMA = """
CREATE TABLE IF NOT EXISTS sessions (
    session_id   TEXT PRIMARY KEY,
    filename     TEXT NOT NULL,
    file_size    INTEGER NOT NULL DEFAULT 0,
    file_format  TEXT NOT NULL DEFAULT '',
    architecture TEXT NOT NULL DEFAULT '',
    source       TEXT NOT NULL DEFAULT '',
    status       TEXT NOT NULL DEFAULT 'uploaded',
    functions    INTEGER NOT NULL DEFAULT 0,
    tests_total  INTEGER NOT NULL DEFAULT 0,
    tests_passed INTEGER NOT NULL DEFAULT 0,
    created_at   TEXT NOT NULL,
    updated_at   TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS events (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id TEXT NOT NULL,
    stage      TEXT NOT NULL,
    message    TEXT NOT NULL,
    created_at TEXT NOT NULL
);
"""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


@contextmanager
def _conn():
    conn = sqlite3.connect(config.HISTORY_DB)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db() -> None:
    with _conn() as conn:
        conn.executescript(_SCHEMA)


def create_session(session_id: str, filename: str, file_size: int, file_format: str,
                   architecture: str = "", source: str = "") -> None:
    init_db()
    now = _now()
    with _conn() as conn:
        conn.execute(
            "INSERT OR REPLACE INTO sessions (session_id, filename, file_size, file_format, architecture,"
            " source, status, created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?)",
            (session_id, filename, file_size, file_format, architecture, source, "uploaded", now, now),
        )
    log_event(session_id, "upload", f"{filename} ({file_size} bytes, {file_format})")


def update_session(session_id: str, **fields) -> None:
    if not fields:
        return
    allowed = {"status", "functions", "tests_total", "tests_passed", "source", "file_format", "architecture"}
    pairs = {k: v for k, v in fields.items() if k in allowed}
    if not pairs:
        return
    init_db()
    assignments = ", ".join(f"{k} = ?" for k in pairs)
    with _conn() as conn:
        conn.execute(
            f"UPDATE sessions SET {assignments}, updated_at = ? WHERE session_id = ?",
            (*pairs.values(), _now(), session_id),
        )


def log_event(session_id: str, stage: str, message: str) -> None:
    init_db()
    with _conn() as conn:
        conn.execute(
            "INSERT INTO events (session_id, stage, message, created_at) VALUES (?,?,?,?)",
            (session_id, stage, message[:2000], _now()),
        )


def get_events(session_id: str, limit: int = 50) -> list[dict]:
    init_db()
    with _conn() as conn:
        rows = conn.execute(
            "SELECT stage, message, created_at FROM events WHERE session_id = ? ORDER BY id DESC LIMIT ?",
            (session_id, limit),
        ).fetchall()
    return [dict(r) for r in rows]


def list_sessions(limit: int = 50) -> list[dict]:
    init_db()
    with _conn() as conn:
        rows = conn.execute("SELECT * FROM sessions ORDER BY created_at DESC LIMIT ?", (limit,)).fetchall()
    return [dict(r) for r in rows]


def get_session(session_id: str) -> dict | None:
    init_db()
    with _conn() as conn:
        row = conn.execute("SELECT * FROM sessions WHERE session_id = ?", (session_id,)).fetchone()
    return dict(row) if row else None


def dashboard_stats() -> dict:
    init_db()
    with _conn() as conn:
        row = conn.execute(
            "SELECT COUNT(*) AS programs, COALESCE(SUM(functions),0) AS functions,"
            " COALESCE(SUM(tests_total),0) AS tests_total, COALESCE(SUM(tests_passed),0) AS tests_passed"
            " FROM sessions"
        ).fetchone()
    stats = dict(row)
    stats["tests_failed"] = max(0, stats["tests_total"] - stats["tests_passed"])
    stats["success_rate"] = (
        round(100.0 * stats["tests_passed"] / stats["tests_total"], 1) if stats["tests_total"] else 0.0
    )
    return stats


def export_snapshot() -> str:
    data = {"sessions": list_sessions(500)}
    return json.dumps(data, indent=2)
