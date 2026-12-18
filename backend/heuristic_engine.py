"""Deterministic (offline) reconstruction engine.

A rule-based source-to-source transformer over Ghidra decompiler output, not a
canned answer:

* resolves the effective signature (Ghidra often exports
  ``undefined calc()`` while the decompiled body header carries the real
  parameter list),
* normalises Ghidra pseudo-types (``undefined4`` -> ``int`` ...),
* detects semantics (products, thresholds, percentage reductions, loops,
  comparisons),
* renames ``param_1`` / ``iVar1`` identifiers by inferred role,
* rebuilds the body (declarations, indentation, brace style) and rewrites
  ``if (1000 < x)`` as ``if (x > 1000)``,
* copies the exact reduction expression the decompiler emitted, so integer
  truncation cannot drift,
* inserts explanatory comments and a plain-English summary.

If no known pattern matches, the function is renamed and reformatted generically
and the summary says semantics were not inferred.
"""

from __future__ import annotations

import re

TYPE_MAP = {
    "undefined4": "int",
    "undefined8": "long long",
    "undefined2": "short",
    "undefined1": "unsigned char",
    "undefined": "int",
    "uint": "unsigned int",
    "ulong": "unsigned long",
    "ulonglong": "unsigned long long",
    "ushort": "unsigned short",
    "uchar": "unsigned char",
    "byte": "unsigned char",
    "longlong": "long long",
    "bool": "int",
    "code": "void *",
}

C_TYPES = {
    "int", "unsigned int", "long", "long long", "unsigned long", "unsigned long long",
    "short", "unsigned short", "char", "unsigned char", "float", "double", "size_t",
    "void", "void *", "int *", "char *", "unsigned int *",
}

DECL_RE = re.compile(r"^([A-Za-z_][A-Za-z0-9_ \*]*?)\s+(\*?[A-Za-z_]\w*)\s*;$")
DECL_INIT_RE = re.compile(r"^([A-Za-z_][A-Za-z0-9_ \*]*?)\s+(\*?[A-Za-z_]\w*)\s*=\s*(.+);$")
ASSIGN_RE = re.compile(r"^([A-Za-z_]\w*)\s*=\s*(.+);$")
NUMBER = r"(-?(?:\d+|0x[0-9a-fA-F]+))"
THRESHOLD_LEFT = re.compile(rf"if\s*\(\s*{NUMBER}\s*([<>])\s*([A-Za-z_]\w*)\s*\)")
THRESHOLD_RIGHT = re.compile(rf"if\s*\(\s*([A-Za-z_]\w*)\s*([<>])\s*{NUMBER}\s*\)")
PERCENT_MUL = re.compile(r"\*\s*(\d+)\s*\)?\s*/\s*(100|1000)\b")
PERCENT_DIV = re.compile(r"\b([A-Za-z_]\w*)\s*-\s*\1\s*/\s*(\d+)")


def normalise_type(type_text: str) -> str:
    cleaned = " ".join((type_text or "int").split())
    return TYPE_MAP.get(cleaned, cleaned)


def clean_identifier(name: str) -> str:
    ident = re.sub(r"[^A-Za-z0-9_]", "_", name or "recovered")
    if not ident or ident[0].isdigit():
        ident = "recovered_" + ident
    return ident


def parse_signature(signature: str) -> tuple[str, str, list[tuple[str, str]]]:
    text = re.sub(r"/\*.*?\*/", " ", signature or "", flags=re.S)
    match = re.search(r"([A-Za-z_][A-Za-z0-9_ \*]*?)\b([A-Za-z_]\w*)\s*\(([^)]*)\)", text)
    if not match:
        return "void", "recovered_function", []
    ret, name, raw_params = match.group(1).strip() or "int", match.group(2), match.group(3).strip()
    params: list[tuple[str, str]] = []
    if raw_params and raw_params != "void":
        for chunk in raw_params.split(","):
            chunk = chunk.strip()
            if not chunk:
                continue
            tokens = chunk.replace("*", " * ").split()
            if len(tokens) == 1:
                params.append(("int", tokens[0]))
            else:
                params.append((normalise_type(" ".join(tokens[:-1])), tokens[-1]))
    return normalise_type(ret), name, params


def effective_signature(signature: str, decompiled: str) -> tuple[str, str, list[tuple[str, str]]]:
    """Ghidra's exported prototype can be `undefined f()`; the body header is better."""
    ret, name, params = parse_signature(signature)
    if params:
        return ret, name, params
    for line in (decompiled or "").splitlines():
        if "(" in line and ")" in line and "{" not in line and ";" not in line:
            body_ret, body_name, body_params = parse_signature(line)
            if body_params:
                return body_ret, body_name, body_params
    return ret, name, params


def extract_body(decompiled: str) -> str:
    start = decompiled.find("{")
    if start == -1:
        return ""
    depth = 0
    for idx in range(start, len(decompiled)):
        if decompiled[idx] == "{":
            depth += 1
        elif decompiled[idx] == "}":
            depth -= 1
            if depth == 0:
                return decompiled[start + 1:idx]
    return decompiled[start + 1:]


def _declared_locals(body: str, params: set[str]) -> list[tuple[str, str]]:
    found: list[tuple[str, str]] = []
    for line in body.splitlines():
        match = DECL_RE.match(line.strip())
        if not match:
            continue
        vtype = normalise_type(match.group(1))
        vname = match.group(2).lstrip("*")
        if vname in params or vname in {n for _, n in found}:
            continue
        found.append((vtype, vname))
    return found


def _semantic_pattern(body: str, params: list[str]) -> dict:
    info: dict = {
        "operations": [], "pattern": "generic", "threshold": None,
        "discount_percent": None, "reduction_text": "",
    }
    product_match = None
    for a in params:
        for b in params:
            if a != b and re.search(rf"\b{re.escape(a)}\s*\*\s*{re.escape(b)}\b", body):
                product_match = (a, b)
                break
        if product_match:
            break
    if product_match:
        info["product"] = product_match
        info["operations"].append("multiplication")
        info["pattern"] = "product"

    thr_left = THRESHOLD_LEFT.search(body)
    thr_right = THRESHOLD_RIGHT.search(body)
    if thr_left:
        info["threshold"] = int(thr_left.group(1), 0)
        info["threshold_var"] = thr_left.group(3)
        info["threshold_op"] = ">" if thr_left.group(2) == "<" else "<"
    elif thr_right:
        info["threshold"] = int(thr_right.group(3), 0)
        info["threshold_var"] = thr_right.group(1)
        info["threshold_op"] = thr_right.group(2)
    if info["threshold"] is not None:
        info["operations"].append("conditional check")

    # Two equivalent decompiler spellings of "apply N% off":
    #   t = t - (t * 10) / 100      and      t = t - t / 10
    mul = PERCENT_MUL.search(body)
    div = PERCENT_DIV.search(body)
    if mul:
        amount, base = int(mul.group(1)), int(mul.group(2))
        info["discount_percent"] = round(amount * 100 / base)
        info["reduction_text"] = mul.group(0).strip()
        info["operations"].append("percentage reduction")
    elif div:
        denominator = int(div.group(2))
        info["discount_percent"] = round(100 / denominator) if denominator else None
        info["reduction_text"] = div.group(0).strip()
        info["operations"].append("percentage reduction")

    if re.search(r"\b(for|while)\s*\(", body):
        info["operations"].append("loop")
        if info["pattern"] == "generic":
            info["pattern"] = "loop"

    if re.search(r"\b(strlen|strcmp|strcpy|strcat|sprintf|printf)\s*\(", body):
        info["operations"].append("string handling")
        if info["pattern"] == "generic":
            info["pattern"] = "string"

    if re.search(r"\b[a-zA-Z_]\w*\s*=\s*[a-zA-Z_]\w*\s*%\s*", body):
        info["operations"].append("modulo")
        if info["pattern"] == "generic":
            info["pattern"] = "modulo"

    if info["pattern"] == "generic":
        cmp_match = re.search(r"if\s*\(\s*([A-Za-z_]\w*)\s*([<>]=?)\s*([A-Za-z_]\w*)\s*\)", body)
        if cmp_match and cmp_match.group(1) in params and cmp_match.group(3) in params:
            info["pattern"] = "compare"
            info["compare"] = cmp_match.groups()
            info["operations"].append("comparison")

    if re.search(r"\b[a-zA-Z_]\w*\s*\+=\s*|\b\w+\s*=\s*\w+\s*\+\s*\w+", body) and "multiplication" not in info["operations"]:
        info["operations"].append("addition")
        if info["pattern"] == "generic":
            info["pattern"] = "sum"

    if re.search(r"\b[a-zA-Z_]\w*\s*/\s*[a-zA-Z_0-9]", body) and "percentage reduction" not in info["operations"]:
        info["operations"].append("division")
    return info


def _assignment_target(body: str, pattern: re.Pattern[str], extra: str) -> str | None:
    for line in body.splitlines():
        stripped = line.strip()
        match = pattern.match(stripped)
        if match and extra in stripped:
            return match.group(1)
    return None


def _is_discount(info: dict) -> bool:
    return (
        info["pattern"] == "product"
        and info.get("threshold") is not None
        and info.get("discount_percent") is not None
    )


def _infer_names(original_name: str, params: list[tuple[str, str]], locals_: list[tuple[str, str]],
                 info: dict, body: str) -> tuple[str, dict[str, str]]:
    rename: dict[str, str] = {}
    param_names = [name for _, name in params]
    local_names = [name for _, name in locals_]

    if _is_discount(info):
        func_name = "calculate_order_total"
        if len(param_names) >= 2:
            rename[param_names[0]] = "unit_price"
            rename[param_names[1]] = "quantity"
        total_var = _assignment_target(body, ASSIGN_RE, "*")
        if total_var and total_var in local_names:
            rename[total_var] = "total"
    elif info["pattern"] == "product":
        func_name = "calculate_product"
        for idx, pname in enumerate(param_names[:2]):
            rename[pname] = f"value_{idx + 1}"
        product_var = _assignment_target(body, ASSIGN_RE, "*")
        if product_var and product_var in local_names:
            rename[product_var] = "product"
    elif info["pattern"] == "sum":
        func_name = "calculate_sum"
        for idx, pname in enumerate(param_names[:2]):
            rename[pname] = f"addend_{idx + 1}"
    elif info["pattern"] == "compare":
        first, op, second = info["compare"]
        func_name = "max_of_two" if op.startswith("<") else "min_of_two"
        if len(param_names) >= 2:  # keep the recovered parameter order stable
            rename[param_names[0]] = "value_a"
            rename[param_names[1]] = "value_b"
        else:
            rename[first] = "value_a"
            rename[second] = "value_b"
    elif info["pattern"] == "modulo":
        func_name = "compute_remainder"
    elif info["pattern"] == "loop":
        func_name = "compute_running_total"
        if param_names:
            rename[param_names[0]] = "limit"
        counter = re.search(r"for\s*\(\s*(\w+)\s*=", body) or re.search(r"\b(\w+)\s*=\s*\1\s*\+\s*1\b", body)
        if counter:
            rename[counter.group(1)] = "counter"
        accumulator = re.search(r"\b(\w+)\s*=\s*\1\s*\+", body)
        if accumulator and accumulator.group(1) not in rename:
            rename[accumulator.group(1)] = "running_total"
    elif info["pattern"] == "string":
        func_name = "process_text"
    else:
        stem = re.sub(r"^(sub|FUN|fun|fcn)_", "", original_name, flags=re.I)
        stem = re.sub(r"[^A-Za-z0-9_]", "", stem) or "value"
        func_name = clean_identifier(f"recovered_{stem}")

    if original_name == "main":
        # main() is the entry point; naming it after the printf/atoi glue it calls
        # ("process_text") hides what it is. Keep its identity instead.
        func_name = "recovered_main"

    used = set(rename.values())
    for idx, pname in enumerate(param_names, start=1):
        if pname not in rename:
            candidate = f"arg_{idx}"
            while candidate in used:
                candidate += "_"
            used.add(candidate)
            rename[pname] = candidate
    temp_idx = 0
    for _, lname in locals_:
        if lname not in rename:
            temp_idx += 1
            candidate = f"value_{temp_idx}"
            while candidate in used:
                candidate += "_"
            used.add(candidate)
            rename[lname] = candidate
    return clean_identifier(func_name), rename


def _apply_renames(text: str, rename: dict[str, str]) -> str:
    if not rename:
        return text
    pattern = re.compile(r"\b(" + "|".join(re.escape(k) for k in sorted(rename, key=len, reverse=True)) + r")\b")
    return pattern.sub(lambda m: rename[m.group(1)], text)


def _raw_body_lines(body: str) -> list[str]:
    lines = []
    for line in body.splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        stripped = re.sub(r"^/\*.*?\*/$", "", stripped).strip()
        if stripped:
            lines.append(stripped)
    return lines


def _normalise_body_types(lines: list[str]) -> list[str]:
    """Rewrite Ghidra pseudo-types (undefined4, ulong, ...) in body declarations.

    Without this the emitted C does not compile, so the probe step could never
    compare it against the original binary.
    """
    out: list[str] = []
    for line in lines:
        decl = DECL_RE.match(line)
        if decl and normalise_type(decl.group(1)) != decl.group(1):
            line = f"{normalise_type(decl.group(1))} {decl.group(2)};"
        else:
            init = DECL_INIT_RE.match(line)
            if init and normalise_type(init.group(1)) != init.group(1):
                line = f"{normalise_type(init.group(1))} {init.group(2)} = {init.group(3)};"
        out.append(line)
    return out


def _merge_declarations(lines: list[str]) -> list[str]:
    merged: list[str] = []
    idx = 0
    while idx < len(lines):
        decl = DECL_RE.match(lines[idx])
        if decl and idx + 1 < len(lines):
            assign = ASSIGN_RE.match(lines[idx + 1])
            if assign and assign.group(1) == decl.group(2).lstrip("*"):
                merged.append(f"{decl.group(1)} {decl.group(2)} = {assign.group(2)};")
                idx += 2
                continue
        merged.append(lines[idx])
        idx += 1
    return merged


def _indent(lines: list[str], base: int = 1) -> list[str]:
    out: list[str] = []
    depth = base
    for line in lines:
        remainder = line[1:] if line.startswith("}") else line
        if line.startswith("}"):
            depth = max(base - 1, depth - 1)
        out.append("    " * depth + line)
        depth = max(base, depth + remainder.count("{") - remainder.count("}"))
    return out


def _comment_for(line: str, info: dict) -> str | None:
    stripped = line.strip()
    if stripped.startswith("if ") and stripped.endswith("{"):
        if _is_discount(info):
            return (f"/* bulk discount: once the total exceeds {info['threshold']}, "
                    f"reduce it by {info['discount_percent']}% */")
        if info.get("threshold") is not None:
            return f"/* boundary check against {info['threshold']} */"
        return "/* conditional branch recovered from the decompiled code */"
    if re.match(r"(for|while)\s*\(", stripped):
        return "/* loop over the input range */"
    if re.search(r"\b(strlen|strcmp|strcpy|strcat|sprintf)\s*\(", stripped):
        return "/* string handling */"
    return None


def _add_comments(lines: list[str], info: dict) -> list[str]:
    out: list[str] = []
    for line in lines:
        cleaned = line
        match = THRESHOLD_LEFT.search(cleaned)
        if match:
            value, op, var = match.group(1), match.group(2), match.group(3)
            flipped = ">" if op == "<" else "<"
            cleaned = cleaned.replace(match.group(0), f"if ({var} {flipped} {value})")
        comment = _comment_for(cleaned, info)
        if comment:
            indent = line[: len(line) - len(line.lstrip())]
            out.append(indent + comment)
        out.append(cleaned)
    return out


def _summary(info: dict, func_name: str, rename: dict[str, str]) -> str:
    inverse = {v: k for k, v in rename.items()}
    if _is_discount(info):
        a, b = info["product"]
        percent = info["discount_percent"]
        reduction = info.get("reduction_text") or f"total * {percent} / 100"
        return (
            f"This function multiplies {rename.get(a, a)} by {rename.get(b, b)} to compute the order total. "
            f"If the total is strictly greater than {info['threshold']}, it reduces the total by {percent}% "
            f"and returns the adjusted amount; below that threshold the total is returned unchanged. "
            f"The decompiled code performs the reduction as `{reduction}`, which uses integer division, so "
            f"the discount is truncated rather than rounded. The reconstruction keeps that exact expression, "
            f"which is what makes the boundary cases agree with the original binary."
        )
    if info["pattern"] == "product":
        return (f"This function multiplies {inverse.get('value_1', 'its first argument')} by "
                f"{inverse.get('value_2', 'its second argument')} and returns the product.")
    if info["pattern"] == "compare":
        first, op, second = info["compare"]
        which = "larger" if op.startswith("<") else "smaller"
        return (f"This function compares {rename.get(first, first)} with {rename.get(second, second)} "
                f"and returns the {which} of the two values.")
    if info["pattern"] == "loop":
        return ("This function starts an accumulator at zero, loops while the counter is below the "
                "given limit, adds each counter value to the accumulator, and returns the final sum. "
                "The loop bound is exclusive, so the last value added is one less than the limit.")
    sentences = [f"This function ({func_name}) was reconstructed from decompiled code."]
    if info["operations"]:
        sentences.append("The detected operations are: " + ", ".join(info["operations"]) + ".")
    if info.get("threshold") is not None:
        sentences.append(f"It compares a value against the constant {info['threshold']}.")
    sentences.append("The precise intent could not be inferred with confidence from the decompiled code alone.")
    return " ".join(sentences)


def _build_discount_code(ret: str, func_name: str, params: list[tuple[str, str]],
                         rename: dict[str, str], info: dict, accumulator: str, body: str) -> str:
    """Rebuild the function when the decompiler overwrites an argument in place.

    Ghidra often emits ``param_1 = param_1 * param_2;`` and keeps using
    ``param_1``. A readable version needs a real local, so the first assignment
    becomes a declaration and later uses of the argument become that local.
    """
    first, second = info["product"]
    initial = {first: rename.get(first, first), second: rename.get(second, second)}
    lines: list[str] = []
    declared = False
    for raw in body.splitlines():
        stripped = raw.strip()
        if not stripped:
            continue
        assign = ASSIGN_RE.match(stripped)
        if not declared and assign and assign.group(1) == accumulator and "*" in assign.group(2):
            expression = _apply_renames(assign.group(2), initial)
            lines.append(f"int total = {expression};")
            declared = True
            continue
        if declared:
            stripped = _apply_renames(stripped, {accumulator: "total"})
        lines.append(stripped)

    remaining = {name: new for name, new in rename.items() if name != accumulator}
    lines = [_apply_renames(line, remaining) for line in lines]
    param_decls = ", ".join(
        f"{normalise_type(ptype)} {rename.get(pname, pname)}" for ptype, pname in params
    ) or "void"
    body_lines = _add_comments(_indent(lines), info)
    return "\n".join([f"{ret} {func_name}({param_decls}) {{", *body_lines, "}"])


def reconstruct(fn: dict) -> dict:
    """Apply the rule-based engine to one decompiled function."""
    signature = fn.get("signature", "") or ""
    decompiled = fn.get("decompiled", "") or ""
    original_name = fn.get("name", "") or "func"
    ret, _sig_name, params = effective_signature(signature, decompiled)
    if not signature:
        signature = f"{ret} {original_name}(void)"
    body = extract_body(decompiled)
    param_names = [n for _, n in params]
    locals_ = _declared_locals(body, set(param_names))
    info = _semantic_pattern(body, param_names)
    func_name, rename = _infer_names(original_name, params, locals_, info, body)

    accumulator = _assignment_target(body, ASSIGN_RE, "*")
    if _is_discount(info) and accumulator in param_names:
        code = _build_discount_code(ret, func_name, params, rename, info, accumulator, body)
    else:
        renamed_body = _apply_renames(body, rename)
        lines = _normalise_body_types(_merge_declarations(_raw_body_lines(renamed_body)))
        param_decls = ", ".join(
            f"{normalise_type(ptype)} {rename.get(pname, pname)}" for ptype, pname in params
        ) or "void"
        header = f"{ret} {func_name}({param_decls}) {{"
        body_lines = _add_comments(_indent(lines), info)
        code = "\n".join([header, *body_lines, "}"]) if body_lines else f"{header}\n    return 0;\n}}"

    variables = [
        {"name": rename.get(pname, pname), "original": pname,
         "role": "input parameter", "type": normalise_type(ptype)}
        for ptype, pname in params
    ]
    variables += [
        {"name": rename.get(lname, lname), "original": lname,
         "role": "local value", "type": normalise_type(ltype)}
        for ltype, lname in locals_
    ]
    if _is_discount(info) and accumulator in param_names:
        variables.append({"name": "total", "original": accumulator,
                          "role": "accumulated order total", "type": "int"})

    conditions = []
    if info.get("threshold") is not None:
        threshold_var = info.get("threshold_var", "")
        if _is_discount(info) and threshold_var == accumulator:
            # the compared value is the product, which the rebuilt code stores in `total`
            threshold_var = "total"
        else:
            threshold_var = rename.get(threshold_var, threshold_var) or "value"
        conditions.append(f"{threshold_var} {info.get('threshold_op', '>')} {info['threshold']}")
    calculations = []
    if info.get("product"):
        a, b = info["product"]
        calculations.append(f"{rename.get(a, a)} * {rename.get(b, b)}")
    if _is_discount(info):
        calculations.append(f"{info['reduction_text']} (integer division, truncating)")

    uncertainties = []
    if info["pattern"] == "generic":
        uncertainties.append("No familiar semantic pattern matched this function; names are structural only.")
    if re.search(r"\bDAT_|_DAT_", body):
        uncertainties.append("Global data references (DAT_*) were not resolved.")

    return {
        "original_name": original_name,
        "recovered_name": func_name,
        "signature": signature,
        "code": code,
        "summary": _summary(info, func_name, rename),
        "important_variables": variables,
        "conditions": conditions,
        "calculations": calculations,
        "uncertainties": uncertainties,
        "engine": "heuristic",
        "confidence": 0.55 if info["pattern"] == "generic" else 0.8,
        "notes": "Generated by the offline rule-based engine (no LLM configured).",
    }
