"""Security helpers: uploaded-binary validation and sandboxed execution.

Uploaded executables are untrusted.  They are validated by magic bytes (never
by file extension alone) and are *never* run on the host interpreter thread:
every execution goes through :func:`run_sandboxed`, which enforces a timeout,
CPU/memory/file-size rlimits and a throw-away working directory.

For a real deployment replace ``run_sandboxed`` with a container, firejail or a
dedicated VM.  The interface is deliberately one function so that swap is local.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path

from utils.logger import get_logger

# `resource` and preexec_fn only exist on POSIX (Linux/macOS).  On Windows we
# skip the rlimits and rely on the timeout + throw-away working directory.
IS_POSIX = os.name == "posix"
if IS_POSIX:
    import resource

log = get_logger("security")

# executable magic -> human readable format
MAGIC = [
    (b"\x7fELF", "ELF"),
    (b"MZ", "PE"),          # .exe / .dll
    (b"\xca\xfe\xba\xbe", "MACHO"),
    (b"\xcf\xfa\xed\xfe", "MACHO"),
]
ALLOWED_EXTENSIONS = {".exe", ".elf", ".dll", ".out", ".bin", ""}
DANGEROUS_EXTENSIONS = {".py", ".sh", ".bat", ".ps1", ".js", ".php", ".rb"}


@dataclass
class ValidationResult:
    ok: bool
    format: str = ""
    architecture: str = ""
    reason: str = ""


def detect_format(data: bytes) -> str:
    for magic, name in MAGIC:
        if data.startswith(magic):
            return name
    return ""


def validate_binary(filename: str, data: bytes, max_bytes: int) -> ValidationResult:
    """Validate an uploaded executable without trusting its name."""
    if not data:
        return ValidationResult(False, reason="The uploaded file is empty.")
    if len(data) > max_bytes:
        return ValidationResult(False, reason=f"File is larger than the {max_bytes // (1024 * 1024)} MB limit.")
    suffix = Path(filename).suffix.lower()
    if suffix in DANGEROUS_EXTENSIONS:
        return ValidationResult(False, reason=f"'{suffix}' is a script type, not a compiled binary.")
    if suffix not in ALLOWED_EXTENSIONS:
        return ValidationResult(False, reason=f"Unsupported extension '{suffix}'. Use .exe, .elf or .dll.")

    fmt = detect_format(data)
    if not fmt:
        return ValidationResult(
            False,
            reason="Not a recognised compiled executable (expected ELF or PE magic bytes).",
        )

    arch = ""
    if fmt == "ELF" and len(data) > 20:
        # e_machine is a little-endian uint16 at offset 18 for both classes.
        machine = int.from_bytes(data[18:20], "big" if data[5] == 2 else "little")
        arch = {0x3E: "x86-64", 0x03: "x86", 0x28: "ARM", 0xB7: "AArch64"}.get(machine, f"ELF machine {machine}")
    elif fmt == "PE" and len(data) > 0x3C:
        pe_off = int.from_bytes(data[0x3C:0x40], "little")
        if pe_off + 6 <= len(data) and data[pe_off:pe_off + 4] == b"PE\0\0":
            machine = int.from_bytes(data[pe_off + 4:pe_off + 6], "little")
            arch = {0x014C: "x86", 0x8664: "x86-64", 0xAA64: "ARM64"}.get(machine, f"PE machine {machine:#x}")

    return ValidationResult(True, format=fmt, architecture=arch or "unknown")


def sanitize_filename(filename: str) -> str:
    """Strip directory components and dangerous characters from a filename."""
    name = Path(filename).name
    cleaned = "".join(ch if ch.isalnum() or ch in "._-" else "_" for ch in name)
    return cleaned.lstrip(".")[:120] or "upload.bin"


def _limits(timeout: int):
    def _apply() -> None:  # pragma: no cover - runs in the child process
        if not IS_POSIX:
            return
        resource.setrlimit(resource.RLIMIT_CPU, (timeout, timeout + 1))
        resource.setrlimit(resource.RLIMIT_AS, (512 * 1024 * 1024, 512 * 1024 * 1024))
        resource.setrlimit(resource.RLIMIT_FSIZE, (1 * 1024 * 1024, 1 * 1024 * 1024))
        resource.setrlimit(resource.RLIMIT_NOFILE, (32, 32))
        os.setsid()

    return _apply


@dataclass
class ExecResult:
    ok: bool
    stdout: str = ""
    stderr: str = ""
    returncode: int | None = None
    timed_out: bool = False
    error: str = ""


def run_sandboxed(argv: list[str], timeout: int = 5, cwd: str | None = None, stdin: str | None = None) -> ExecResult:
    """Run a command with a timeout, rlimits and a private working directory."""
    workdir = cwd or tempfile.mkdtemp(prefix="bb-sandbox-")
    if IS_POSIX:
        env = {"PATH": "/usr/local/bin:/usr/bin:/bin", "LANG": "C", "HOME": workdir}
        extra = {"preexec_fn": _limits(timeout)}
    else:
        env = {k: v for k, v in os.environ.items() if k in ("PATH", "SystemRoot", "COMSPEC", "PATHEXT")}
        env["TEMP"] = env["TMP"] = workdir
        extra = {}
    try:
        proc = subprocess.run(
            argv,
            input=(stdin or ""),
            capture_output=True,
            text=True,
            timeout=timeout,
            cwd=workdir,
            env=env,
            check=False,
            **extra,
        )
        return ExecResult(
            ok=proc.returncode == 0,
            stdout=proc.stdout.strip(),
            stderr=proc.stderr.strip(),
            returncode=proc.returncode,
        )
    except subprocess.TimeoutExpired:
        return ExecResult(False, timed_out=True, error=f"Execution exceeded {timeout}s and was killed.")
    except (OSError, ValueError) as exc:
        return ExecResult(False, error=f"Could not execute: {exc}")
    finally:
        if cwd is None:
            shutil.rmtree(workdir, ignore_errors=True)


def have_tool(name: str) -> bool:
    return shutil.which(name) is not None