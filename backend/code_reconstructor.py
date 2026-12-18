"""Module 4 - AI code reconstruction (LLM path + offline engine).

The LLM is asked for a strict JSON object and is explicitly told not to invent
behaviour.  Every reply is validated; if the provider fails, the deterministic
engine is used instead and the substitution is recorded, never hidden.
"""

from __future__ import annotations

import json

from backend import function_extractor, heuristic_engine, storage
from backend.llm_client import LLMError, get_client
from utils import file_handler
from utils.logger import get_logger

log = get_logger("reconstruct")

SYSTEM_PROMPT = """You are a senior reverse-engineering assistant.
You receive one function decompiled by Ghidra (pseudo-C, meaningless symbols).
Rewrite it as readable C that preserves EXACTLY the observed logic.

Hard rules:
- Do not invent behaviour, checks, validation or I/O that is not in the decompiled code.
- Keep the exact arithmetic order and integer types, because truncation matters.
- Rename sub_/FUN_/param_/iVar/uVar identifiers to descriptive names.
- The function must stay self-contained and compile with only <stdio.h>, <stdlib.h>, <string.h>.
- Keep the same parameter order and count. Do not add a main().
- If something is uncertain, describe it in "uncertainties" instead of guessing.

Reply with JSON only:
{"recovered_name": "...", "code": "full function definition", "summary": "plain English",
 "important_variables": [{"name": "...", "role": "..."}],
 "conditions": ["..."], "calculations": ["..."],
 "uncertainties": ["..."], "confidence": 0.0-1.0}"""


def _prompt(fn: dict, program_context: str) -> str:
    return (
        f"Program: {program_context or 'unknown'}\n"
        f"Ghidra signature: {fn.get('signature', '')}\n"
        f"Callers: {', '.join(fn.get('callers', [])[:6]) or 'none recorded'}\n"
        f"Callees: {', '.join(fn.get('callees', [])[:6]) or 'none recorded'}\n\n"
        "Decompiled function:\n```c\n"
        f"{fn.get('decompiled', '')[:6000]}\n```"
    )


def _validate(payload: dict) -> dict:
    if not isinstance(payload, dict):
        raise LLMError("LLM reply was not a JSON object.")
    code = (payload.get("code") or "").strip()
    name = (payload.get("recovered_name") or "").strip()
    if not code or "{" not in code or "}" not in code:
        raise LLMError("LLM reply did not contain a C function body.")
    if not name:
        raise LLMError("LLM reply had no recovered_name.")
    variables = payload.get("important_variables") or []
    if not isinstance(variables, list):
        variables = []
    normalised_vars = []
    for item in variables:
        if isinstance(item, dict):
            normalised_vars.append({"name": str(item.get("name", "")), "role": str(item.get("role", ""))})
        elif isinstance(item, str):
            normalised_vars.append({"name": item, "role": ""})
    try:
        confidence = float(payload.get("confidence", 0.7))
    except (TypeError, ValueError):
        confidence = 0.7
    return {
        "recovered_name": heuristic_engine.clean_identifier(name),
        "code": code,
        "summary": (payload.get("summary") or "").strip(),
        "important_variables": normalised_vars,
        "conditions": [str(c) for c in (payload.get("conditions") or [])],
        "calculations": [str(c) for c in (payload.get("calculations") or [])],
        "uncertainties": [str(c) for c in (payload.get("uncertainties") or [])],
        "engine": "llm",
        "confidence": max(0.0, min(1.0, confidence)),
        "notes": "",
    }


def reconstruct_function(fn: dict, program_context: str = "") -> dict:
    """Reconstruct one function, preferring the LLM when configured."""
    result = None
    client = get_client()
    if client.available():
        try:
            payload = client.complete_json(SYSTEM_PROMPT, _prompt(fn, program_context), max_tokens=1800)
            result = _validate(payload)
            result["model"] = client.model
        except LLMError as exc:
            log.warning("LLM reconstruction failed (%s); using offline engine", exc)
            result = None

    if result is None:
        result = heuristic_engine.reconstruct(fn)
        if client.available():
            result["notes"] = "LLM call failed; offline rule-based engine used instead."
    result["original_name"] = fn.get("name", "")
    result["signature"] = fn.get("signature", "")
    return result


def reconstruct_session(session_id: str, function_names: list[str] | None = None,
                        limit: int | None = None) -> list[dict]:
    """Reconstruct selected (or all usable) functions and persist ``recovered.json``."""
    import config

    analysis = file_handler.load_json(session_id, "analysis.json", {}) or {}
    program = analysis.get("program", "")
    candidates = function_extractor.selectable(session_id, limit=limit or config.MAX_FUNCTIONS_PER_RUN)
    # Raw objdump listings are assembly, not pseudo-C: rewriting them would mean
    # inventing code, so they are reported instead of reconstructed.
    candidates = [fn for fn in candidates if not function_extractor.is_disassembly(fn)]
    if function_names:
        wanted = set(function_names)
        candidates = [fn for fn in candidates if fn.get("name") in wanted] or candidates

    existing = {item["original_name"]: item for item in (file_handler.load_json(session_id, "recovered.json", []) or [])}
    for fn in candidates:
        result = reconstruct_function(fn, program)
        result["address"] = fn.get("address", "")
        result["decompiled"] = fn.get("decompiled", "")
        existing[result["original_name"]] = result
        log.info("Reconstructed %s -> %s (%s)", result["original_name"], result["recovered_name"], result["engine"])

    results = list(existing.values())
    file_handler.save_json(session_id, "recovered.json", results)
    if candidates:
        storage.update_session(session_id, status="reconstructed")
        storage.log_event(session_id, "reconstruction",
                          f"{len(candidates)} function(s) reconstructed via {get_client().status()['provider']}")
    else:
        storage.log_event(session_id, "reconstruction", "no reconstructable C functions in this analysis")
    return results


def get_recovered(session_id: str) -> list[dict]:
    return file_handler.load_json(session_id, "recovered.json", []) or []


def find_recovered(session_id: str, original_name: str) -> dict | None:
    for item in get_recovered(session_id):
        if item.get("original_name") == original_name:
            return item
    return None


def export_markdown(session_id: str) -> str:
    analysis = file_handler.load_json(session_id, "analysis.json", {}) or {}
    blocks = [f"# Recovered code - {analysis.get('program', session_id)}", ""]
    for item in get_recovered(session_id):
        blocks += [
            f"## {item['recovered_name']}  (was `{item['original_name']}`)",
            "",
            item.get("summary", ""),
            "",
            "```c",
            item.get("code", ""),
            "```",
            "",
            f"_Engine: {item.get('engine')} | confidence: {item.get('confidence', 'n/a')}_",
            "",
        ]
    return "\n".join(blocks)


def export_json(session_id: str) -> str:
    return json.dumps(get_recovered(session_id), indent=2)
