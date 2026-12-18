"""Module 6 - automatic test-input generation.

Test cases are derived from the recovered signature (arity) and always include
normal values, boundaries around 1000/0/1, zero, negatives, large values and
overflow-adjacent values.  When an LLM is configured it may add extra cases,
but the deterministic set is always present so testing never depends on a model.
"""

from __future__ import annotations

import itertools

from backend import function_extractor
from backend.llm_client import LLMError, get_client
from utils.logger import get_logger

log = get_logger("testgen")

# Values chosen around the boundaries that break naive reconstructions.
BASE_VALUES = [0, 1, 2, 10, 11, 50, 91, 100, 101, 200, 300, 1000, 1001, -1, -5, -100, 65536]

REQUIRED_CASES = [(200, 6), (10, 100), (11, 91), (0, 0), (1, 1), (50, 21), (-5, 300), (1000, 1)]


def _cap_arity(arity: int) -> int:
    return max(1, min(arity, 4))


def generate_cases(fn: dict, max_cases: int = 48, use_llm: bool = True) -> list[dict]:
    """Return a list of {'inputs': [...], 'label': str} dicts."""
    arity = _cap_arity(function_extractor.arity(fn))
    cases: list[dict] = []
    seen: set[tuple] = set()

    def add(values: tuple[int, ...], label: str) -> None:
        key = tuple(int(v) for v in values)
        if key in seen or len(cases) >= max_cases:
            return
        seen.add(key)
        cases.append({"inputs": list(key), "label": label})

    # 1. locked demonstration cases from the synopsis (padded/truncated to arity)
    for case in REQUIRED_CASES:
        padded = tuple(case[:arity]) + tuple(1 for _ in range(arity - len(case))) if arity > len(case) else tuple(case[:arity])
        add(padded, "specification")

    # 2. deterministic boundary grid
    if arity == 1:
        for v in BASE_VALUES:
            add((v,), "boundary")
    else:
        for first in (0, 1, 10, 11, 50, 200, 1000, -5, 65536, 46341):
            for second in (0, 1, 6, 21, 91, 100, 300, 1, 2, 46341):
                add((first, second) + tuple(1 for _ in range(arity - 2)), "grid")
                if len(cases) >= max_cases:
                    break

    # 3. optional LLM-proposed extras
    if use_llm and len(cases) < max_cases:
        client = get_client()
        if client.available():
            try:
                payload = client.complete_json(
                    "You design black-box software test cases. Respond with JSON only.",
                    "Function signature: " + fn.get("signature", "") + "\nDecompiled body:\n"
                    + fn.get("decompiled", "")[:1500]
                    + f'\n\nPropose up to 8 integer input tuples for this function, focusing on '
                      f"boundaries and edge cases. Arity is {arity}. Format: "
                      '{"cases": [[1, 2], [0, 0]]}',
                )
                for item in payload.get("cases", [])[:8]:
                    if isinstance(item, (list, tuple)) and len(item) >= arity:
                        add(tuple(int(x) for x in item[:arity]), "llm")
            except (LLMError, ValueError, TypeError) as exc:
                log.warning("LLM case generation skipped: %s", exc)

    return cases


def csv_of(cases: list[dict]) -> str:
    lines = ["input,label"]
    for case in cases:
        lines.append(",".join(str(v) for v in case["inputs"]) + "," + case["label"])
    return "\n".join(lines)


def coverage_note(cases: list[dict]) -> str:
    labels = {c["label"] for c in cases}
    return (
        f"{len(cases)} cases generated (sources: {', '.join(sorted(labels))}). "
        "Passing these cases is behavioural evidence for the tested inputs only; it is not proof "
        "of functional equivalence."
    )
