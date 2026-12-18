"""Module 8 - black-box API probing and rule inference.

Only the mock API shipped with the project is ever probed.  The workflow is:

1. send a one-factor-at-a-time sweep plus boundary values to the endpoint,
2. record every input/output pair,
3. detect input thresholds where the response changes behaviour,
4. fit a piecewise-linear model over the observed responses,
5. validate the model on inputs held out from the fit,
6. optionally ask the LLM for extra probes and a plain-English hypothesis.

The induced model - not the language model - is what gets validated numerically,
so the reported accuracy is measured, never asserted.
"""

from __future__ import annotations

import json
from itertools import product

import requests

from utils.logger import get_logger

log = get_logger("apiprobe")

ENDPOINT_SPECS: dict[str, dict] = {
    "/api/refund": {
        "description": "Refund policy service (rules undocumented)",
        "target": "refund_amount",
        "params": [
            {"name": "amount", "type": "int", "baseline": 1000,
             "values": [0, 100, 250, 500, 1000, 2000, 5000]},
            {"name": "days", "type": "int", "baseline": 10,
             "values": [0, 1, 15, 29, 30, 31, 45, 60, 61, 90]},
            {"name": "member", "type": "int", "boolean": True, "baseline": 0, "values": [0, 1]},
        ],
    },
    "/api/price": {
        "description": "Order pricing service (rules undocumented)",
        "target": "total",
        "params": [
            {"name": "quantity", "type": "int", "baseline": 10,
             "values": [0, 1, 5, 9, 10, 19, 20, 49, 50, 100]},
            {"name": "unit_price", "type": "int", "baseline": 100,
             "values": [50, 100, 250, 500]},
        ],
    },
}


class ProbeAPIError(RuntimeError):
    pass


# ------------------------------------------------------------------ transport
def check_api(base_url: str, timeout: int = 5) -> tuple[bool, str]:
    try:
        resp = requests.get(f"{base_url.rstrip('/')}/health", timeout=timeout)
        if resp.status_code == 200:
            return True, "Mock API reachable."
        return False, f"Mock API answered HTTP {resp.status_code}."
    except requests.RequestException as exc:
        return False, f"Cannot reach the mock API at {base_url}: {exc}"


def call_api(base_url: str, endpoint: str, params: dict, timeout: int = 10) -> dict:
    try:
        resp = requests.get(f"{base_url.rstrip('/')}{endpoint}", params=params, timeout=timeout)
    except requests.RequestException as exc:
        raise ProbeAPIError(f"Request failed: {exc}") from exc
    if resp.status_code >= 400:
        return {"error": f"HTTP {resp.status_code}", "body": resp.text[:200]}
    try:
        return resp.json()
    except ValueError as exc:
        raise ProbeAPIError(f"Response was not JSON: {resp.text[:200]}") from exc


# ------------------------------------------------------------------ test set
def build_cases(spec: dict, llm_values: dict[str, list[int]] | None = None) -> list[dict]:
    """One-factor-at-a-time sweep (from the baseline) plus a full combinatorial grid."""
    params = spec["params"]
    baseline = {p["name"]: p["baseline"] for p in params}
    cases: list[dict] = []
    seen: set[tuple] = set()

    def add(values: dict) -> None:
        key = tuple(sorted(values.items()))
        if key in seen:
            return
        seen.add(key)
        cases.append(dict(values))

    add(baseline)
    for param in params:
        for value in param["values"]:
            case = dict(baseline)
            case[param["name"]] = value
            add(case)
        for value in (llm_values or {}).get(param["name"], [])[:4]:
            case = dict(baseline)
            case[param["name"]] = int(value)
            add(case)

    # full grid over the first two parameters, capped for request volume. The
    # grid has to be large enough that the held-out refit is not underdetermined.
    first, second = params[0], params[1] if len(params) > 1 else params[0]
    for a, b in product(first["values"], second["values"]):
        case = dict(baseline)
        case[first["name"]] = a
        case[second["name"]] = b
        add(case)
        if len(cases) >= 90:
            break
    return cases


def collect(base_url: str, endpoint: str, spec: dict, cases: list[dict]) -> list[dict]:
    rows = []
    for case in cases:
        response = call_api(base_url, endpoint, case)
        rows.append({
            "input": case,
            "response": response,
            "target": response.get(spec["target"]) if isinstance(response, dict) else None,
            "error": response.get("error") if isinstance(response, dict) else None,
        })
    return rows


# ------------------------------------------------------------------ induction
def detect_thresholds(rows: list[dict], param: str, default: dict, target_field: str) -> list[int]:
    """Find input values where the response slope changes.

    Comparing adjacent probe values alone reports a threshold in a perfectly
    linear region (the response differs between any two inputs).  A real rule
    change shows up as a slope change *across* the candidate value, so compare
    the interval before it with the interval after it.
    """
    sweep = sorted({
        (r["input"][param], r["target"]) for r in rows
        if r.get("target") is not None
        and all(v == default.get(k, v) for k, v in r["input"].items() if k != param)
    })
    if len(sweep) < 3:
        return []

    def slope(left: tuple, right: tuple) -> float:
        (v1, t1), (v2, t2) = left, right
        return 0.0 if v2 == v1 else (float(t2) - float(t1)) / (v2 - v1)

    thresholds: list[int] = []
    for index in range(1, len(sweep) - 1):
        before = slope(sweep[index - 1], sweep[index])
        after = slope(sweep[index], sweep[index + 1])
        reference = max(abs(before), abs(after))
        if reference < 0.5:  # both sides effectively flat (integer noise)
            continue
        if abs(after - before) / reference < 0.25:
            continue
        # A flat interval that suddenly changes means the new tier starts at
        # the *next* probe value, not at the last one still on the old tier.
        candidate = sweep[index + 1][0] if abs(before) < 0.5 else sweep[index][0]
        thresholds.append(int(candidate))

    # A kink between two adjacent probe values makes both sides look like a
    # boundary; the tier really starts at the higher of the pair (9/10 -> 10).
    merged: list[int] = []
    for value in sorted(set(thresholds)):
        if merged and value - merged[-1] == 1:
            merged[-1] = value
        else:
            merged.append(value)
    return merged


def _numeric_terms(case: dict, spec: dict, thresholds: dict[str, list[int]]) -> list[float]:
    """Piecewise-linear basis: value, threshold step, value x step, pairwise products."""
    nums = [p for p in spec["params"] if not p.get("boolean")]
    steps = [(p["name"], t) for p in nums for t in thresholds.get(p["name"], [])]
    idx = {p["name"]: float(case[p["name"]]) for p in nums}
    terms: list[float] = []
    for p in nums:
        x = idx[p["name"]]
        terms.append(x)
        for q, t in steps:
            if q != p["name"]:
                continue
            flag = 1.0 if x >= t else 0.0
            terms.extend([flag, x * flag])
    # a hidden rule may multiply two parameters (e.g. quantity x unit_price)
    for i, a in enumerate(nums):
        for b in nums[i + 1:]:
            product = idx[a["name"]] * idx[b["name"]]
            terms.append(product)
            for q, t in steps:
                terms.append(product * (1.0 if idx[q] >= t else 0.0))
    # cross effects: one parameter scaled by another parameter's threshold
    for p in nums:
        x = idx[p["name"]]
        for q, t in steps:
            if q != p["name"]:
                terms.append(x if idx[q] >= t else 0.0)
    return terms


def _features(case: dict, spec: dict, thresholds: dict[str, list[int]]) -> list[float]:
    bools = [p for p in spec["params"] if p.get("boolean")]
    base_terms = _numeric_terms(case, spec, thresholds)
    feats = [1.0] + base_terms
    for b in bools:
        bit = float(case[b["name"]])
        feats.append(bit)
        feats.extend(bit * t for t in base_terms)
    return feats


def solve_least_squares(design: list[list[float]], values: list[float]) -> list[float]:
    """Normal equations with Gaussian elimination (no numpy dependency)."""
    n = len(design[0]) if design else 0
    if n == 0:
        return []
    ata = [[sum(row[i] * row[j] for row in design) for j in range(n)] for i in range(n)]
    atb = [sum(row[i] * v for row, v in zip(design, values)) for i in range(n)]
    for i in range(n):  # relative ridge term keeps the system solvable
        ata[i][i] += 1e-9 * max(1.0, ata[i][i])
    for col in range(n):
        pivot = max(range(col, n), key=lambda r: abs(ata[r][col]))
        if abs(ata[pivot][col]) < 1e-12:
            return [0.0] * n
        ata[col], ata[pivot] = ata[pivot], ata[col]
        atb[col], atb[pivot] = atb[pivot], atb[col]
        for row in range(col + 1, n):
            factor = ata[row][col] / ata[col][col]
            if factor == 0:
                continue
            for k in range(col, n):
                ata[row][k] -= factor * ata[col][k]
            atb[row] -= factor * atb[col]
    solution = [0.0] * n
    for i in reversed(range(n)):
        total = atb[i] - sum(ata[i][j] * solution[j] for j in range(i + 1, n))
        solution[i] = total / ata[i][i] if abs(ata[i][i]) > 1e-12 else 0.0
    return solution


def _dot(a: list[float], b: list[float]) -> float:
    return sum(x * y for x, y in zip(a, b))


def r_squared(actual: list[float], predicted: list[float]) -> float:
    if not actual:
        return 0.0
    mean = sum(actual) / len(actual)
    ss_tot = sum((a - mean) ** 2 for a in actual)
    ss_res = sum((a - p) ** 2 for a, p in zip(actual, predicted))
    return round(1 - ss_res / ss_tot, 3) if ss_tot else 0.0


def induce(rows: list[dict], spec: dict) -> dict:
    usable = [r for r in rows if isinstance(r.get("target"), (int, float))]
    if len(usable) < 4:
        raise ProbeAPIError("Not enough successful responses to induce a model.")
    defaults = {p["name"]: p["baseline"] for p in spec["params"]}
    thresholds = {
        p["name"]: detect_thresholds(usable, p["name"], defaults, spec["target"])
        for p in spec["params"] if not p.get("boolean")
    }
    design = [_features(r["input"], spec, thresholds) for r in usable]
    targets = [float(r["target"]) for r in usable]
    coef = solve_least_squares(design, targets)
    predicted = [_dot(row, coef) for row in design]
    overall_r2 = r_squared(targets, predicted)

    # holdout validation: every 4th observation, refit on the rest
    train = [i for i in range(len(usable)) if i % 4 != 0]
    test = [i for i in range(len(usable)) if i % 4 == 0]
    holdout = {"cases": len(test), "correct": 0, "accuracy_percent": 0.0, "max_error": 0.0, "examples": []}
    if len(train) >= len(coef) and test:
        train_coef = solve_least_squares([design[i] for i in train], [targets[i] for i in train])
        max_error = 0.0
        correct = 0
        for i in test:
            p = _dot(design[i], train_coef)
            actual = targets[i]
            error = abs(p - actual)
            max_error = max(max_error, error)
            tolerance = max(1.0, abs(actual) * 0.02)
            ok = error <= tolerance
            correct += 1 if ok else 0
            if len(holdout["examples"]) < 6:
                holdout["examples"].append({
                    "input": usable[i]["input"], "actual": actual,
                    "predicted": round(p, 2), "correct": ok,
                })
        holdout.update({
            "correct": correct,
            "accuracy_percent": round(100.0 * correct / len(test), 1),
            "max_error": round(max_error, 2),
        })

    return {
        "thresholds": {k: v for k, v in thresholds.items() if v},
        "coefficients": [round(c, 4) for c in coef],
        "r_squared": overall_r2,
        "holdout": holdout,
        "target": spec["target"],
        "usable_rows": len(usable),
    }


def _hypothesis_text(model: dict, spec: dict) -> str:
    target = spec["target"]
    lines = [f"Observed rules for `{target}`:"]
    for param, values in model["thresholds"].items():
        lines.append(f"- `{param}` has behaviour changes at {', '.join(str(v) for v in values)}.")
    if not model["thresholds"]:
        lines.append("- No step changes were detected on any single parameter sweep.")
    if model["r_squared"] >= 0.9:
        lines.append(
            f"- The response is explained by a piecewise-linear model "
            f"(R² = {model['r_squared']} over {model['usable_rows']} observations), "
            "with one term per parameter and one term per detected threshold."
        )
    else:
        lines.append(
            f"- A piecewise-linear model fits only partly (R² = {model['r_squared']}); the service "
            "probably combines parameters non-linearly, so the hypothesis is tentative."
        )
    if model["holdout"]["cases"]:
        lines.append(
            f"- On {model['holdout']['cases']} held-out inputs the induced model predicted "
            f"{model['holdout']['correct']} within tolerance ({model['holdout']['accuracy_percent']}%)."
        )
    return "\n".join(lines)


# ------------------------------------------------------------------ entry point
def probe_api(base_url: str, endpoint: str, use_llm: bool = True, save_path=None) -> dict:
    spec = ENDPOINT_SPECS.get(endpoint)
    if spec is None:
        raise ProbeAPIError(f"Unknown endpoint '{endpoint}'. Known: {', '.join(ENDPOINT_SPECS)}")
    ok, message = check_api(base_url)
    if not ok:
        raise ProbeAPIError(message)

    from backend.llm_client import LLMError, get_client

    client = get_client()
    llm_values: dict[str, list[int]] = {}
    llm_hypothesis = ""
    if use_llm and client.available():
        try:
            payload = client.complete_json(
                "You design black-box probes for an undocumented HTTP API. JSON only.",
                f"Endpoint {endpoint} with parameters "
                + ", ".join(f"{p['name']}({p['type']})" for p in spec["params"])
                + f" returning a field '{spec['target']}'.\n"
                'Suggest up to 4 extra integer values per parameter that would reveal hidden '
                'thresholds. Format: {"values": {"<param>": [1,2,3]}}',
            )
            llm_values = {k: [int(v) for v in vals][:4]
                          for k, vals in (payload.get("values") or {}).items()
                          if isinstance(vals, list)}
        except (LLMError, ValueError, TypeError) as exc:
            log.warning("LLM probe generation skipped: %s", exc)

    cases = build_cases(spec, llm_values)
    rows = collect(base_url, endpoint, spec, cases)
    model = induce(rows, spec)
    hypothesis = _hypothesis_text(model, spec)

    if use_llm and client.available():
        try:
            sample = "\n".join(
                f"input={r['input']} -> {r['response']}" for r in rows[:25]
            )
            llm_hypothesis = client.complete(
                "You infer hidden business rules from observed HTTP API responses. "
                "Be precise about thresholds and formulas, and state uncertainty.",
                f"Endpoint {endpoint}. Observations:\n{sample}\n\n"
                f"Write the inferred rule as short plain English with the exact conditions.",
                max_tokens=500,
            ).text.strip()
        except LLMError as exc:
            log.warning("LLM hypothesis failed: %s", exc)

    result = {
        "endpoint": endpoint,
        "description": spec["description"],
        "target": spec["target"],
        "requests": len(rows),
        "rows": rows,
        "model": model,
        "hypothesis": hypothesis,
        "llm_hypothesis": llm_hypothesis,
        "llm_extra_values": llm_values,
        "validated": model["holdout"]["accuracy_percent"] >= 90.0,
        "note": "Only the bundled mock API is probed. Validation uses inputs held out from the fit.",
    }
    if save_path is not None:
        save_path.write_text(json.dumps(result, indent=2), encoding="utf-8")
    return result
