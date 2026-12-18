"""Module 2 tests: upload validation and session storage."""

from __future__ import annotations

from pathlib import Path

from backend import binary_upload, storage
from utils import security


def test_rejects_plain_text():
    result = binary_upload.upload_binary("notes.txt", b"hello world")
    assert not result.ok
    assert "Not a recognised" in result.error or "Unsupported" in result.error


def test_rejects_empty_file():
    result = security.validate_binary("empty.exe", b"", 1024)
    assert not result.ok


def test_rejects_oversized_file():
    result = security.validate_binary("big.exe", b"MZ" + b"\0" * 200, max_bytes=100)
    assert not result.ok and "limit" in result.reason


def test_rejects_scripts_disguised_as_binaries():
    result = security.validate_binary("payload.sh", b"#!/bin/sh\necho hi", 1024)
    assert not result.ok


def test_filename_sanitised():
    assert security.sanitize_filename("../../etc/passwd") == "passwd"
    assert "/" not in security.sanitize_filename("a/b/c.exe")


def test_accepts_elf_and_creates_session(samples_ready):
    if not samples_ready:
        import pytest

        pytest.skip("sample binaries unavailable")
    data = (Path("sample_programs/bin/billing")).read_bytes()
    result = binary_upload.upload_binary("billing", data)
    assert result.ok
    assert result.file_format == "ELF"
    assert result.architecture.startswith("x86")
    assert Path(result.binary_path).exists()
    assert storage.get_session(result.session_id)["filename"] == "billing"


def test_session_metadata_roundtrip(billing_session):
    summary = binary_upload.session_summary(billing_session)
    assert summary["meta"]["sha256"]
    assert summary["analysis"]["function_count"] >= 1
