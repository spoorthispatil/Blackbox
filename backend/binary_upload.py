"""Module 2 - binary upload and analysis sessions.

Handles validation (magic bytes + size + extension), session creation and
storing the binary inside its own session directory.  The file is never
executed here.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from pathlib import Path

import config
from backend import storage
from utils import file_handler, security
from utils.logger import get_logger

log = get_logger("upload")


@dataclass
class UploadResult:
    ok: bool
    session_id: str = ""
    filename: str = ""
    size: int = 0
    file_format: str = ""
    architecture: str = ""
    sha256: str = ""
    binary_path: str = ""
    messages: list[str] = field(default_factory=list)
    error: str = ""


def upload_binary(filename: str, data: bytes, source: str = "upload") -> UploadResult:
    """Validate and store an uploaded binary in a fresh analysis session."""
    safe_name = security.sanitize_filename(filename)
    check = security.validate_binary(safe_name, data, config.MAX_UPLOAD_BYTES)
    if not check.ok:
        log.warning("Rejected upload %s: %s", safe_name, check.reason)
        return UploadResult(False, error=check.reason)

    session_id = file_handler.new_session_id()
    folder = file_handler.session_dir(session_id)
    binary_path = folder / safe_name
    binary_path.write_bytes(data)
    binary_path.chmod(0o444)  # read-only: analysis never needs to modify it

    digest = hashlib.sha256(data).hexdigest()
    storage.create_session(
        session_id, safe_name, len(data), check.format, check.architecture, source=source
    )
    file_handler.save_json(
        session_id,
        "meta.json",
        {
            "session_id": session_id,
            "filename": safe_name,
            "size": len(data),
            "file_format": check.format,
            "architecture": check.architecture,
            "sha256": digest,
            "source": source,
            "binary": safe_name,
            "uploaded_at": file_handler.new_session_id()[:15],
        },
    )
    log.info("Stored %s as session %s", safe_name, session_id)
    return UploadResult(
        True,
        session_id=session_id,
        filename=safe_name,
        size=len(data),
        file_format=check.format,
        architecture=check.architecture,
        sha256=digest,
        binary_path=str(binary_path),
        messages=[
            f"Validated {check.format} binary ({check.architecture}).",
            f"Session {session_id} created; file stored read-only.",
        ],
    )


def sample_binaries() -> list[Path]:
    """Pre-compiled sample programs shipped with the project."""
    if not config.SAMPLE_BIN_DIR.exists():
        return []
    return sorted(
        p for p in config.SAMPLE_BIN_DIR.iterdir()
        if p.is_file() and not p.name.startswith(".") and not p.name.endswith(".c")
    )


def load_sample(name: str) -> UploadResult:
    """Start a session from a bundled sample binary (demo path)."""
    path = config.SAMPLE_BIN_DIR / name
    if not path.exists():
        return UploadResult(False, error=f"Sample binary '{name}' is not built. Run scripts/build_samples.sh")
    return upload_binary(path.name, path.read_bytes(), source=f"sample:{name}")


def session_binary_path(session_id: str) -> Path | None:
    meta = file_handler.load_json(session_id, "meta.json", {}) or {}
    name = meta.get("binary")
    if not name:
        return None
    path = file_handler.session_dir(session_id) / name
    return path if path.exists() else None


def session_summary(session_id: str) -> dict:
    meta = file_handler.load_json(session_id, "meta.json", {}) or {}
    return {
        "meta": meta,
        "analysis": file_handler.load_json(session_id, "analysis.json", {}) or {},
        "recovered": file_handler.load_json(session_id, "recovered.json", []) or [],
        "tests": file_handler.load_json(session_id, "tests.json", {}) or {},
        "refinement": file_handler.load_json(session_id, "refinement.json", {}) or {},
        "qa": file_handler.load_json(session_id, "qa.json", []) or [],
    }
