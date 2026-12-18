"""Module 7 - automated probe and output comparison.

For a selected recovered function this module:

1. compiles the recovered C inside an isolated session sandbox,
2. runs the *original* black-box executable with the same integer arguments,
3. runs the recovered executable with the same arguments,
4. compares stdout and records PASS / FAIL / TIMEOUT / ERROR rows.

The original binary is only ever executed through ``utils.security.run_sandboxed``
(timeout + rlimits + private cwd).  For production use, run it in a container.
"""

from __future__ import annotations

import shutil
import textwrap
import time
from pathlib import Path

import config
from backend import function_extractor, storage, test_generator
from utils import file_handler, security
from utils.logger import get_logger

log = get_logger("probe")

HARNESS_TEMPLATE = """\
/* Auto-generated harness for behavioural comparison.
 * Reads {arity} integer argument(s) from argv, prints the returned integer. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

{includes}

{recovered_code}

int main(int argc, char **argv) {{
    if (argc < {argc_required}) {{
        fprintf(stderr, "usage: %s {usage}\\n", argv[0]);
        return 2;
    }}
{decls}
    printf("%lld\\n", (long long){call});
    return 0;
}}
"""


class ProbeError(RuntimeError):
    pass


def _compiler() -> str | None:
    return shutil.which("gcc") or shutil.which("clang") or shutil.which("cc")


def _includes_for(code: str) -> str:
    needed = []
    if any(fn in code for fn in ("strlen", "strcmp", "strcpy", "strncpy", "strcat")):
        needed.append("#include <string.h>")
    if any(fn in code for fn in ("pow", "sqrt", "fabs", "floor", "ceil")):
        needed.append("#include <math.h>")
    return "\n".join(needed)


def build_harness(recovered_code: str, function_name: str, arity: int) -> str:
    params = ", ".join(f"argv[{i + 1}]" for i in range(arity))
    decls = "\n".join(
        f"    long long arg{i + 1} = strtoll(argv[{i + 1}], NULL, 10);" for i in range(arity)
    )
    call_args = ", ".join(f"arg{i + 1}" for i in range(arity))
    return HARNESS_TEMPLATE.format(
        arity=arity,
        includes=_includes_for(recovered_code),
        recovered_code=textwrap.dedent(recovered_code).strip(),
        argc_required=arity + 1,
        usage=" ".join(f"<int{i + 1}>" for i in range(arity)),
        decls=decls,
        call=f"{function_name}({call_args})",
    )


def _condensed_errors(output: str, limit: int = 8) -> str:
    lines = [ln for ln in (output or "").splitlines() if "error:" in ln]
    if not lines:
        lines = [ln for ln in (output or "").splitlines() if ln.strip()]
    return "\n".join(lines[:limit]) or "no compiler output"


def compile_recovered(session_id: str, recovered_code: str, function_name: str, arity: int,
                      tag: str = "recovered") -> Path:
    compiler = _compiler()
    if compiler is None:
        raise ProbeError("No C compiler found. Install gcc/clang (Windows: MSYS2 or MinGW-w64).")
    workdir = file_handler.session_dir(session_id) / "probe"
    workdir.mkdir(parents=True, exist_ok=True)
    source = workdir / f"{tag}.c"
    source.write_text(build_harness(recovered_code, function_name, arity), encoding="utf-8")
    binary = workdir / tag
    if binary.exists():
        # a stale binary from an earlier probe would mask a compile failure
        binary.unlink()
    proc = security.run_sandboxed(
        [compiler, "-O1", "-std=c11", "-o", str(binary), str(source), "-lm"],
        timeout=60,
        cwd=str(workdir),
    )
    if not binary.exists():
        detail = proc.stderr or proc.stdout or "no compiler output"
        logfile = workdir / f"{tag}-compile.log"
        logfile.write_text(detail, encoding="utf-8")
        raise ProbeError(
            f"The recovered `{function_name}` cannot be compiled on its own, so it cannot be probed.\n\n"
            f"```\n{_condensed_errors(detail)}\n```\n"
            f"Full compiler output: `{logfile}`\n\n"
            "A probe harness compiles exactly one self-contained function, so code that calls another "
            "program function, references an unresolved `DAT_*` global or still uses a Ghidra "
            "pseudo-type will not link. Reconstruct the function again (or fix it in AI Refinement), "
            "and probe the program's logic function rather than `main`."
        )
    binary.chmod(0o755)
    return binary


def _reference_binary(session_id: str) -> Path:
    from backend.binary_upload import session_binary_path  # local import avoids a cycle

    path = session_binary_path(session_id)
    if path is None:
        raise ProbeError("No original binary stored for this session.")
    ref = file_handler.session_dir(session_id) / "probe" / "original"
    ref.parent.mkdir(parents=True, exist_ok=True)
    if not ref.exists():
        shutil.copy2(path, ref)
        ref.chmod(0o755)
    return ref


def _normalise(output: str) -> str:
    """Keep the first line of stdout: start-up noise should not hide a match."""
    return output.strip().splitlines()[0].strip() if output.strip() else ""


def run_case(original: Path, recovered: Path, inputs: list[int]) -> dict:
    args = [str(i) for i in inputs]
    orig = security.run_sandboxed([str(original), *args], timeout=config.EXEC_TIMEOUT_SECONDS)
    rec = security.run_sandboxed([str(recovered), *args], timeout=config.EXEC_TIMEOUT_SECONDS)

    if orig.timed_out or rec.timed_out:
        status = "TIMEOUT"
    elif not orig.ok or not rec.ok:
        status = "ERROR"
    elif _normalise(orig.stdout) == _normalise(rec.stdout):
        status = "PASS"
    else:
        status = "FAIL"

    return {
        "input": inputs,
        "input_text": ", ".join(args),
        "original_output": _normalise(orig.stdout) or (orig.error or orig.stderr or ""),
        "recovered_output": _normalise(rec.stdout) or (rec.error or rec.stderr or ""),
        "status": status,
        "original_rc": orig.returncode,
        "recovered_rc": rec.returncode,
        "original_error": orig.error or orig.stderr,
        "recovered_error": rec.error or rec.stderr,
    }


def probe(session_id: str, function_name: str, recovered_code: str, recovered_name: str,
          arity: int, cases: list[dict] | None = None, tag: str = "recovered") -> dict:
    """Compile + run the full comparison and persist ``tests.json``."""
    started = time.monotonic()
    original = _reference_binary(session_id)
    recovered = compile_recovered(session_id, recovered_code, recovered_name, arity, tag=tag)

    if cases is None:
        fn = function_extractor.get_function(session_id, function_name) or {}
        cases = test_generator.generate_cases(fn)
    if not cases:
        raise ProbeError("No test cases generated for this function.")

    rows = [run_case(original, recovered, c["inputs"]) for c in cases]
    passed = sum(1 for r in rows if r["status"] == "PASS")
    failures = [r for r in rows if r["status"] != "PASS"]
    result = {
        "function": function_name,
        "recovered_name": recovered_name,
        "arity": arity,
        "tag": tag,
        "rows": rows,
        "total": len(rows),
        "passed": passed,
        "failed": len(rows) - passed,
        "match_percent": round(100.0 * passed / len(rows), 1),
        "failures": [
            {"input": f["input"], "original_output": f["original_output"],
             "recovered_output": f["recovered_output"], "status": f["status"]}
            for f in failures
        ],
        "note": test_generator.coverage_note(cases),
        "duration_seconds": round(time.monotonic() - started, 2),
    }
    file_handler.save_json(session_id, "tests.json", result)
    storage.update_session(session_id, tests_total=result["total"], tests_passed=passed)
    storage.log_event(
        session_id, "probe",
        f"{function_name}: {passed}/{result['total']} cases match ({result['match_percent']}%)",
    )
    log.info("Probe %s: %d/%d passed", function_name, passed, result["total"])
    return result


def compile_only(recovered_code: str, recovered_name: str, arity: int) -> tuple[bool, str]:
    """Lightweight syntax/semantic compile check used before probing."""
    compiler = _compiler()
    if compiler is None:
        return False, "No C compiler available."
    import tempfile

    with tempfile.TemporaryDirectory(prefix="bb-compile-") as tmp:
        src = Path(tmp) / "check.c"
        src.write_text(build_harness(recovered_code, recovered_name, arity), encoding="utf-8")
        proc = security.run_sandboxed(
            [compiler, "-fsyntax-only", "-std=c11", str(src)], timeout=30, cwd=tmp
        )
        if proc.ok:
            return True, "Compiles cleanly."
        return False, (proc.stderr or proc.error or "compile failed")[:1500]
