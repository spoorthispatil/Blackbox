"""Module 3 - Ghidra headless analysis with two fallbacks.

Order of preference:

1. **Ghidra headless** (``GHIDRA_HOME`` configured): runs
   ``analyzeHeadless`` with ``scripts/ghidra_headless.py`` as a post-script and
   reads the JSON export it writes.
2. **Pre-extracted Ghidra export** (``sample_programs/decompiled/*.json``) for
   the bundled sample programs, so the demo works on a machine without Ghidra.
3. **objdump fallback**: discovers real function symbols and disassembly for a
   native ELF binary, so uploads still produce function records (clearly marked
   as disassembly, not decompiled C).

Nothing in this module executes the uploaded binary.
"""

from __future__ import annotations

import json
import os
import platform
import shutil
import subprocess
import sys
import time
from pathlib import Path

import config
from backend import storage
from utils import file_handler
from utils.logger import get_logger

log = get_logger("ghidra")

SCRIPT_DIR = Path(__file__).resolve().parent.parent / "scripts"
# Ghidra 11.3+ dropped Jython, so the Java exporter is primary; the Python
# post-script is kept for older Ghidra installations.
EXPORT_JAVA = SCRIPT_DIR / "ExportDecompiled.java"
EXPORT_PYTHON = SCRIPT_DIR / "ghidra_headless.py"


# --------------------------------------------------------------------------
# 1. Ghidra
# --------------------------------------------------------------------------
def ghidra_home() -> Path | None:
    if not config.GHIDRA_HOME:
        return None
    path = Path(config.GHIDRA_HOME)
    return path if path.is_dir() else None


def ghidra_version(home: Path | None = None) -> str:
    home = home or ghidra_home()
    if home is None:
        return ""
    # Ghidra 11.x/12.x ship the properties file at <home>/Ghidra/application.properties;
    # older layouts put it directly in <home>.
    for props in (home / "Ghidra" / "application.properties", home / "application.properties"):
        if not props.exists():
            continue
        for line in props.read_text(encoding="utf-8", errors="ignore").splitlines():
            if line.startswith("application.version="):
                return line.split("=", 1)[1].strip()
    return ""


def fallback_explanation(headers: bool = False) -> str:
    """One paragraph explaining what the app does when Ghidra is unavailable."""
    status = engine_status()
    if status["ghidra_configured"]:
        return (
            f"Ghidra {status['ghidra_version'] or ''} configured at {status['ghidra_home']}; "
            "uploaded binaries are decompiled with headless analysis."
        ).replace("  ", " ")
    reason = "GHIDRA_HOME is not set" if not config.GHIDRA_HOME else "GHIDRA_HOME does not point to a Ghidra folder"
    java = "JAVA_HOME is set" if status["java_home"] else "JAVA_HOME is not set"
    text = (
        f"Ghidra is not configured ({reason}; {java}), so a **fresh upload cannot be decompiled**: "
        "the bundled samples still use their pre-extracted Ghidra exports, and any other "
        "binary falls back to **objdump disassembly**. objdump yields real function symbols and "
        "x86 assembly only — no pseudo-C is produced, so nothing is reconstructed or invented. "
        "Set `GHIDRA_HOME` (and `JAVA_HOME`) in `.env` and restart to enable decompilation; "
        "see README section 2 for the exact toolchain used by this project."
    )
    return text


def _export_script() -> Path:
    return EXPORT_JAVA if EXPORT_JAVA.exists() else EXPORT_PYTHON


def analyze_with_ghidra(session_id: str, binary: Path) -> dict:
    home = ghidra_home()
    if home is None:
        raise RuntimeError(
            "Ghidra is not configured. Set GHIDRA_HOME in .env (e.g. "
            "C:\\ghidra_12.2_PUBLIC_20261016\\ghidra_12.2_PUBLIC) plus JAVA_HOME for JDK 25, "
            "then restart the app."
        )
    support = home / "support"
    analyzer = support / ("analyzeHeadless.bat" if platform.system() == "Windows" else "analyzeHeadless")
    if not analyzer.exists():
        raise RuntimeError(f"analyzeHeadless not found under {support}. Check GHIDRA_HOME.")

    project_dir = Path(config.GHIDRA_PROJECT_DIR)
    project_dir.mkdir(parents=True, exist_ok=True)
    out_json = file_handler.session_dir(session_id) / "ghidra_export.json"
    if out_json.exists():
        out_json.unlink()

    script = _export_script()
    cmd = [
        str(analyzer), str(project_dir), f"bb_{session_id}",
        "-import", str(binary),
        "-scriptPath", str(script.parent),
        "-postScript", script.name, str(out_json),
        "-deleteProject",
        "-analysisTimeoutPerFile", "300",
    ]
    log.info("Running Ghidra: %s", " ".join(cmd))
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=900, check=False)
    if not out_json.exists():
        raise RuntimeError(
            "Ghidra finished without producing an export. "
            f"exit={proc.returncode}\n{proc.stdout[-1500:]}\n{proc.stderr[-1500:]}"
        )
    data = json.loads(out_json.read_text(encoding="utf-8"))
    data["engine"] = "ghidra-headless"
    data["ghidra_version"] = data.get("ghidra_version") or ghidra_version(home)
    data["exporter"] = script.name
    data["ghidra_log_tail"] = (proc.stdout or "")[-600:]
    return data


# --------------------------------------------------------------------------
# 2. Bundled pre-extracted exports
# --------------------------------------------------------------------------
def _bundle_for(binary_name: str) -> Path | None:
    stem = Path(binary_name).stem
    for candidate in (f"{stem}.json", f"{stem}.exe.json"):
        path = config.DECOMPILED_DIR / candidate
        if path.exists():
            return path
    return None


def analyze_bundled(session_id: str, binary_name: str) -> dict:
    bundle = _bundle_for(binary_name)
    if bundle is None:
        raise LookupError(f"No bundled Ghidra export for '{binary_name}'.")
    data = json.loads(bundle.read_text(encoding="utf-8"))
    data["engine"] = "ghidra-pre-extracted"
    data["note"] = (
        "Decompilation was produced by Ghidra 12.2 headless and shipped with the project "
        "so the pipeline can be demonstrated without Ghidra installed."
    )
    return data


# --------------------------------------------------------------------------
# 3. objdump fallback
# --------------------------------------------------------------------------
def analyze_with_objdump(session_id: str, binary: Path) -> dict:
    objdump = shutil.which("objdump") or shutil.which("llvm-objdump")
    if not objdump:
        raise RuntimeError("objdump is not installed and Ghidra is not configured.")
    sym = subprocess.run([objdump, "-t", str(binary)], capture_output=True, text=True, check=False)
    dis = subprocess.run([objdump, "-d", "--no-show-raw-insn", str(binary)],
                         capture_output=True, text=True, check=False)
    if dis.returncode != 0:
        raise RuntimeError(f"objdump failed: {dis.stderr[:300]}")

    # Split disassembly into per-symbol chunks.
    chunks: dict[str, list[str]] = {}
    current = ""
    for line in dis.stdout.splitlines():
        if line.endswith(">:"):
            # "00000000000011a9 <main>:" -> "main"
            current = line.strip().rstrip(":").split("<")[-1].rstrip(">")
            chunks[current] = []
        elif current and line.strip():
            chunks[current].append(line.rstrip())

    functions = []
    for name in sorted(set(chunks) & _symbol_names(sym.stdout)) or sorted(chunks):
        if name.startswith("_") and name not in chunks:
            continue
        if name.startswith("."):  # .plt / .init stubs are linker glue, not program logic
            continue
        body = chunks.get(name, [])
        if len(body) < 3:
            continue
        functions.append(
            {
                "name": name,
                "address": "",
                "signature": f"/* disassembly only */ void {name}(void)",
                "decompiled": "\n".join(body[:80]),
                "callers": [],
                "callees": [],
                "is_external": name in {"printf", "atoi", "puts", "scanf"},
                "instruction_count": len(body),
            }
        )

    data = {
        "program": binary.name,
        "language": "x86-64 assembly (AT&T syntax)",
        "engine": "objdump-fallback",
        "note": "Ghidra was unavailable: these are raw disassembly listings, not decompiled C. "
                "Configure GHIDRA_HOME for real decompilation.",
        "functions": functions,
        "call_graph": {},
    }
    if not functions:
        raise RuntimeError("objdump produced no function bodies for this file.")
    return data


def _symbol_names(table_output: str) -> set[str]:
    names = set()
    for line in table_output.splitlines():
        parts = line.split()
        if len(parts) >= 6 and parts[-2] in {"F", ".text"}:
            names.add(parts[-1])
    return names


# --------------------------------------------------------------------------
# Orchestrator
# --------------------------------------------------------------------------
def analyze(session_id: str, binary: Path | None = None) -> dict:
    """Run the best available analysis engine and persist ``analysis.json``."""
    from backend.binary_upload import session_binary_path  # local import avoids a cycle

    binary = binary or session_binary_path(session_id) or (file_handler.session_dir(session_id) / "binary")
    meta = file_handler.load_json(session_id, "meta.json", {}) or {}
    if not Path(binary).exists():
        raise RuntimeError(f"Stored binary not found: {binary}")
    errors: list[str] = []
    engine_used = ""
    started = time.monotonic()

    for label, runner in (
        ("ghidra", lambda: analyze_with_ghidra(session_id, binary)),
        ("bundle", lambda: analyze_bundled(session_id, meta.get("filename", binary.name))),
        ("objdump", lambda: analyze_with_objdump(session_id, binary)),
    ):
        try:
            data = runner()
            engine_used = label
            break
        except Exception as exc:  # noqa: BLE001 - each engine is an independent fallback
            errors.append(f"{label}: {exc}")
            log.warning("Analysis engine %s unavailable: %s", label, exc)
    else:
        raise RuntimeError("No analysis engine available:\n" + "\n".join(errors))

    functions = data.get("functions", [])
    data["function_count"] = len(functions)
    data["session_id"] = session_id
    data["engine_used"] = engine_used
    data["engine_errors"] = errors
    data["duration_seconds"] = round(time.monotonic() - started, 2)
    file_handler.save_json(session_id, "analysis.json", data)
    storage.update_session(session_id, status="analysed", functions=len(functions))
    storage.log_event(session_id, "analysis", f"{len(functions)} functions via {data.get('engine', engine_used)}")
    log.info("Analysis complete for %s: %d functions (%s)", session_id, len(functions), engine_used)
    return data


def engine_status() -> dict:
    home = ghidra_home()
    return {
        "ghidra_home": str(home) if home else "",
        "ghidra_version": ghidra_version(home),
        "ghidra_configured": home is not None,
        "exporter": _export_script().name if home else "",
        "java_home": os.environ.get("JAVA_HOME", ""),
        "java": shutil.which("java") or (
            str(Path(os.environ["JAVA_HOME"]) / "bin" / "java") if os.environ.get("JAVA_HOME") else ""
        ),
        "objdump": bool(shutil.which("objdump")),
        "bundled_samples": sorted(p.stem for p in config.DECOMPILED_DIR.glob("*.json")),
        "python": sys.version.split()[0],
    }
