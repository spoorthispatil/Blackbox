"""Shared pytest fixtures."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

# Keep test sessions out of the demo database that the UI reads.
os.environ.setdefault("BLACKBOX_STORAGE_DIR", tempfile.mkdtemp(prefix="bb-test-storage-"))

from backend import binary_upload, ghidra_analyzer  # noqa: E402


def _ensure_samples() -> bool:
    if shutil.which("gcc") is None:
        return False
    binary_dir = ROOT / "sample_programs" / "bin"
    if (binary_dir / "billing").exists() or (binary_dir / "billing.exe").exists():
        return True
    script = ROOT / "scripts" / "build_samples.sh"
    result = subprocess.run(["bash", str(script)], capture_output=True, text=True, check=False)
    return result.returncode == 0


@pytest.fixture(scope="session")
def samples_ready() -> bool:
    return _ensure_samples()


@pytest.fixture()
def billing_session(samples_ready: bool) -> str:
    if not samples_ready:
        pytest.skip("gcc is not available to build the sample binaries")
    name = "billing" if (ROOT / "sample_programs" / "bin" / "billing").exists() else "billing.exe"
    upload = binary_upload.load_sample(name)
    assert upload.ok, upload.error
    ghidra_analyzer.analyze(upload.session_id)
    return upload.session_id
