"""Normalisation of analysis output into per-function records (Module 3/4).

Thin layer over ``analysis.json``: filters compiler start-up noise, normalises
Ghidra signatures and exposes the function list used by every later module.
"""

from __future__ import annotations

import re

from utils import file_handler

KEYWORDS = re.compile(r"\b(if|else|for|while|switch|case|return|do|break|continue|sizeof)\b")
# Functions the compiler/linker adds that the user did not write.
STARTUP_PREFIXES = ("_start", "__libc", "_init", "_fini", "frame_dummy", "register_tm", "deregister_tm",
                    "__do_global", "_IO_", "stdio", "call_weak", "atexit", "__cxa", "stdout", "printf",
                    "atoi", "puts", "scanf", "exit", "abort", "_dl_", "__gmon", "_itm_", "__gmon_start")

# Imported/thunked C library entry points Ghidra lists next to real program logic.
LIBC_FUNCTIONS = {"strtol", "strtoul", "atoi", "atol", "printf", "puts", "putchar", "scanf", "malloc",
                  "free", "memcpy", "memset", "strlen", "strcmp", "strcpy", "__stack_chk_fail",
                  "__printf_chk", "__isoc99_scanf", "exit", "abort"}


THUNK_CALL = re.compile(r"\(\s*\*\s*\(code \*\)")


def is_thunk(fn: dict) -> bool:
    """PLT-style stubs Ghidra names FUN_<address>: a single indirect call, no logic."""
    body = [line for line in (fn.get("decompiled") or "").splitlines() if line.strip()]
    return bool(THUNK_CALL.search("\n".join(body))) and len(body) <= 6


def is_noise(fn: dict) -> bool:
    """Compiler start-up code, imported libc thunks and empty stubs."""
    name = fn.get("name", "")
    if is_startup_noise(name) or name in LIBC_FUNCTIONS:
        return True
    if is_thunk(fn):
        return True
    return len((fn.get("decompiled") or "").strip()) < 40


def is_startup_noise(name: str) -> bool:
    lowered = name.lower()
    if any(lowered.startswith(p.lower()) for p in STARTUP_PREFIXES):
        return True
    return lowered.startswith("sub_") is False and lowered.startswith("__")


def load_functions(session_id: str, include_noise: bool = False, limit: int | None = None) -> list[dict]:
    analysis = file_handler.load_json(session_id, "analysis.json", {}) or {}
    functions = analysis.get("functions", [])
    selected = functions if include_noise else [f for f in functions if not is_noise(f)]
    if not selected:  # everything looked like noise - keep the list usable
        selected = functions
    if limit:
        selected = selected[:limit]
    return selected


DISASM_LINE = re.compile(r"^\s*[0-9a-fA-F]+:\s*\S")


def is_disassembly(fn: dict) -> bool:
    """True when the body is raw objdump output rather than decompiled C."""
    lines = [line for line in (fn.get("decompiled") or "").splitlines() if line.strip()]
    if not lines:
        return False
    hits = sum(1 for line in lines if DISASM_LINE.match(line))
    return hits / len(lines) > 0.6


def breakdown(session_id: str) -> dict:
    """Split the analysed functions into program logic, library stubs and disassembly."""
    analysis = file_handler.load_json(session_id, "analysis.json", {}) or {}
    functions = analysis.get("functions", [])
    logic: list[str] = []
    stubs: list[str] = []
    assembly: list[str] = []
    for fn in functions:
        name = fn.get("name", "?")
        if is_disassembly(fn):
            assembly.append(name)
        elif is_noise(fn):
            stubs.append(name)
        else:
            logic.append(name)
    return {
        "total": len(functions),
        "logic": logic,
        "stubs": stubs,
        "disassembly": assembly,
    }


def get_function(session_id: str, name: str) -> dict | None:
    for fn in load_functions(session_id, include_noise=True):
        if fn.get("name") == name:
            return fn
    return None


def arity(fn: dict) -> int:
    """Number of integer parameters a decompiled function takes.

    Ghidra's exported prototype is sometimes ``undefined f()`` while the body
    header carries the real parameter list, so the effective signature is used.
    """
    from backend import heuristic_engine

    _ret, _name, params = heuristic_engine.effective_signature(
        fn.get("signature", ""), fn.get("decompiled", "")
    )
    if params:
        return len(params)
    match = re.search(r"\(([^)]*)\)", fn.get("signature", ""))
    if not match:
        return 0
    return len([p for p in match.group(1).split(",") if p.strip() and p.strip() != "void"])


def has_loop(fn: dict) -> bool:
    body = fn.get("decompiled", "")
    return any(k in body for k in ("for (", "while (", "do {"))


def summary_row(fn: dict) -> dict:
    body = fn.get("decompiled", "")
    return {
        "name": fn.get("name", "?"),
        "address": fn.get("address", ""),
        "arity": arity(fn),
        "lines": len([ln for ln in body.splitlines() if ln.strip()]),
        "calls": ", ".join(fn.get("callees", [])[:4]),
        "loop": has_loop(fn),
    }


def selectable(session_id: str, limit: int | None = None) -> list[dict]:
    """Functions that are plausible user logic (non-empty body)."""
    return [fn for fn in load_functions(session_id, limit=limit) if len(fn.get("decompiled", "").strip()) > 10]
