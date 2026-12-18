"""Filesystem helpers shared by the backend modules."""

from __future__ import annotations

import json
import shutil
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from config import ANALYSES_DIR, REPORTS_DIR


def new_session_id() -> str:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    return f"{stamp}-{uuid.uuid4().hex[:6]}"


def session_dir(session_id: str) -> Path:
    path = ANALYSES_DIR / session_id
    path.mkdir(parents=True, exist_ok=True)
    return path


def save_json(session_id: str, name: str, payload: Any) -> Path:
    path = session_dir(session_id) / name
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    return path


def load_json(session_id: str, name: str, default: Any = None) -> Any:
    path = session_dir(session_id) / name
    if not path.exists():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return default


def list_sessions() -> list[dict]:
    """Return all sessions, newest first, with their meta.json summary."""
    items: list[dict] = []
    for meta_path in sorted(ANALYSES_DIR.glob("*/meta.json"), reverse=True):
        try:
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            continue
        meta["session_id"] = meta_path.parent.name
        items.append(meta)
    return items


def human_size(num_bytes: int) -> str:
    size = float(num_bytes)
    for unit in ("B", "KB", "MB", "GB"):
        if size < 1024 or unit == "GB":
            return f"{size:.0f} {unit}" if unit == "B" else f"{size:.1f} {unit}"
        size /= 1024
    return f"{size:.1f} GB"


def write_report(session_id: str, name: str, content: str) -> Path:
    path = REPORTS_DIR / f"{session_id}-{name}"
    path.write_text(content, encoding="utf-8")
    return path


def copy_into_session(session_id: str, src: Path, dst_name: str) -> Path:
    dst = session_dir(session_id) / dst_name
    if src.resolve() != dst.resolve():
        shutil.copy2(src, dst)
    return dst
