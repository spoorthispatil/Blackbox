"""Module 7 - AI refinement loop.

When the probe finds mismatches, the failing rows (input / original output /
recovered output) are sent to the LLM, which diagnoses the difference and
returns a corrected function.  The corrected version is compiled and re-tested;
versions are appended to ``refinement.json`` and stored as separate files, so the
original reconstruction is never overwritten.
"""

from __future__ import annotations

from backend import function_extractor, probe_engine, storage
from backend.llm_client import LLMError, get_client
from utils import file_handler
from utils.logger import get_logger

log = get_logger("refine")

SYSTEM_PROMPT = """You repair reconstructed C functions so that they match a reference binary's behaviour.
You receive the current recovered code and a list of failing test cases with the reference
output and the output your code produced. Work out the arithmetic or type difference
(truncating integer division, comparison strictness, overflow, sign handling, order of
operations), then return a corrected function.

Rules:
- Keep the same parameter order and count; do not add main(); no file I/O.
- C11, only <stdio.h>, <stdlib.h>, <string.h>, <math.h>.
- Explain the cause of the mismatch precisely in "diagnosis".

Reply with JSON only:
{"diagnosis": "...", "recovered_name": "...", "code": "full corrected function"}"""


def _prompt(item: dict, failures: list[dict], extra_note: str = "") -> str:
    case_lines = [
        f"- inputs {f['input']}: reference={f['original_output']!r} ours={f['recovered_output']!r} "
        f"(status {f.get('status', 'FAIL')})"
        for f in failures[:12]
    ]
    return (
        f"Current recovered code:\n```c\n{item.get('code', '')[:5000]}\n```\n\n"
        f"Decompiled original:\n```c\n{item.get('decompiled', '')[:3000]}\n```\n\n"
        "Failing cases:\n" + "\n".join(case_lines) + extra_note
    )


def refine(session_id: str, original_name: str, max_iterations: int | None = None,
           cases: list[dict] | None = None) -> dict:
    """Run the correction loop and persist the version history."""
    import config

    iterations = config.MAX_REFINE_ITERATIONS if max_iterations is None else max_iterations
    item = None
    for candidate in file_handler.load_json(session_id, "recovered.json", []) or []:
        if candidate.get("original_name") == original_name:
            item = dict(candidate)
            break
    if item is None:
        raise RuntimeError(f"No reconstructed function named {original_name} in this session.")

    fn = function_extractor.get_function(session_id, original_name) or {}
    arity = function_extractor.arity(fn)
    if cases is None:
        from backend import test_generator

        cases = test_generator.generate_cases(fn)

    history: list[dict] = []
    baseline = probe_engine.probe(
        session_id, original_name, item["code"], item["recovered_name"], arity, cases=cases, tag="v0"
    )
    history.append({
        "version": 0,
        "code": item["code"],
        "recovered_name": item["recovered_name"],
        "passed": baseline["passed"],
        "total": baseline["total"],
        "diagnosis": "Initial reconstruction.",
        "changed": False,
    })

    client = get_client()
    note = ""
    if baseline["failed"] == 0:
        note = "All generated cases already match; no refinement was required."
    elif not client.available():
        note = ("Mismatches found, but no LLM provider is configured, so no automatic correction "
                "was attempted. Set LLM_PROVIDER/OPENAI_API_KEY to enable the refine loop.")

    current = item
    for iteration in range(1, iterations + 1):
        if baseline["failed"] == 0 or not client.available():
            break
        last = history[-1]
        if last["passed"] == last["total"]:
            break
        # re-probe the current candidate to collect fresh failures
        probe_result = probe_engine.probe(
            session_id, original_name, current["code"], current["recovered_name"], arity,
            cases=cases, tag=f"v{iteration}_in",
        )
        if probe_result["failed"] == 0:
            break
        try:
            payload = client.complete_json(
                SYSTEM_PROMPT,
                _prompt(current, probe_result["failures"],
                        f"\nIteration {iteration} of {iterations}. Previously attempted diagnosis: "
                        f"{last.get('diagnosis', 'none')}"),
                max_tokens=1600,
            )
        except LLMError as exc:
            note = f"LLM refinement failed: {exc}"
            break

        code = (payload.get("code") or "").strip()
        name = payload.get("recovered_name") or current["recovered_name"]
        diagnosis = payload.get("diagnosis") or "No diagnosis supplied."
        if not code:
            note = "LLM returned no corrected code."
            break
        try:
            probe_engine.compile_recovered(session_id, code, name, arity, tag=f"v{iteration}_out")
        except probe_engine.ProbeError as exc:
            history.append({
                "version": iteration, "code": code, "recovered_name": name,
                "passed": 0, "total": probe_result["total"], "diagnosis": diagnosis,
                "changed": False, "error": str(exc)[:600],
            })
            note = "Corrected code did not compile; the previous version was kept."
            break

        version_dir = file_handler.session_dir(session_id) / "versions"
        version_dir.mkdir(parents=True, exist_ok=True)
        (version_dir / f"v{iteration}.c").write_text(code + "\n", encoding="utf-8")

        candidate_probe = probe_engine.probe(
            session_id, original_name, code, name, arity, cases=cases, tag=f"v{iteration}"
        )
        improved = candidate_probe["passed"] >= history[-1]["passed"]
        history.append({
            "version": iteration,
            "code": code,
            "recovered_name": name,
            "passed": candidate_probe["passed"],
            "total": candidate_probe["total"],
            "diagnosis": diagnosis,
            "changed": improved,
            "rows": candidate_probe["rows"],
        })
        if improved:
            current = {**current, "code": code, "recovered_name": name}
        if candidate_probe["failed"] == 0:
            note = f"Behaviour matched the reference after {iteration} refinement iteration(s)."
            break

    best = max(history, key=lambda h: h["passed"])
    result = {
        "function": original_name,
        "iterations": len(history) - 1,
        "baseline": {"passed": history[0]["passed"], "total": history[0]["total"]},
        "final": {"passed": best["passed"], "total": best["total"],
                  "percent": round(100.0 * best["passed"] / best["total"], 1) if best["total"] else 0.0},
        "best_version": best["version"],
        "history": history,
        "note": note,
        "provider": client.status(),
    }
    file_handler.save_json(session_id, "refinement.json", result)
    storage.log_event(session_id, "refine",
                      f"{original_name}: {history[0]['passed']}/{history[0]['total']} -> "
                      f"{best['passed']}/{best['total']} after {result['iterations']} iteration(s)")
    return result


def latest(session_id: str) -> dict:
    return file_handler.load_json(session_id, "refinement.json", {}) or {}
