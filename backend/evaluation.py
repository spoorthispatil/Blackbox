"""Module 10 - NLP and performance evaluation.

Implements the measures named in the synopsis:

1. functional equivalence (from the probe results),
2. naming quality (exact match + string similarity against reference names),
3. summary quality (embedding-style cosine similarity vs. a reference summary),
4. code quality (BLEU-4 against the reference source and readability counts),
5. question-answering accuracy (from the Q&A log),
6. efficiency (automated pipeline time vs. a manual-analysis baseline).

Similarity scores are reported as language-quality signals only.  They are never
presented as evidence of functional correctness - that comes from the probe.
"""

from __future__ import annotations

import difflib
import json
import math
import re
from collections import Counter

import config
from backend import code_reconstructor, storage
from utils import file_handler

TOKEN_RE = re.compile(r"[A-Za-z_]\w*|\d+|[^\sA-Za-z0-9_]")
IDENT_RE = re.compile(r"[A-Za-z_]\w*")
COMMENT_RE = re.compile(r"/\*.*?\*/|//[^\n]*", re.S)

# Manual-analysis baseline used for the efficiency comparison.
MANUAL_MINUTES_PER_FUNCTION = 30


# ---------------------------------------------------------------- primitives
def tokenize(code: str) -> list[str]:
    return TOKEN_RE.findall(code or "")


def bleu(reference: str, candidate: str, max_n: int = 4) -> float:
    """BLEU-4 with add-one smoothing (pure Python, no NLTK dependency)."""
    ref = tokenize(reference)
    cand = tokenize(candidate)
    if not ref or not cand:
        return 0.0
    log_sum = 0.0
    for n in range(1, max_n + 1):
        ref_ngrams = Counter(tuple(ref[i:i + n]) for i in range(len(ref) - n + 1))
        cand_ngrams = Counter(tuple(cand[i:i + n]) for i in range(len(cand) - n + 1))
        if not cand_ngrams:
            return 0.0
        overlap = sum(min(count, ref_ngrams[gram]) for gram, count in cand_ngrams.items())
        precision = (overlap + 1) / (sum(cand_ngrams.values()) + 1)
        log_sum += math.log(precision)
    brevity = min(1.0, len(cand) / len(ref)) if ref else 0.0
    if brevity == 0:
        return 0.0
    return round(brevity * math.exp(log_sum / max_n), 4)


def cosine_text(a: str, b: str) -> float:
    """Cosine similarity of token-count vectors (embedding-free fallback)."""
    va, vb = Counter(tokenize(a.lower())), Counter(tokenize(b.lower()))
    if not va or not vb:
        return 0.0
    common = set(va) & set(vb)
    dot = sum(va[t] * vb[t] for t in common)
    norm = math.sqrt(sum(v * v for v in va.values())) * math.sqrt(sum(v * v for v in vb.values()))
    return round(dot / norm, 4) if norm else 0.0


def embedding_cosine(a: str, b: str) -> tuple[float, str]:
    """Sentence-embedding cosine when available, token cosine otherwise."""
    try:  # optional dependency, not required for the project to run
        from sentence_transformers import SentenceTransformer, util  # type: ignore

        model = _shared_model(SentenceTransformer)
        emb = model.encode([a, b], convert_to_tensor=True)
        return round(float(util.cos_sim(emb[0], emb[1])), 4), "sentence-transformers"
    except Exception:  # noqa: BLE001 - any import/model failure falls back
        return cosine_text(a, b), "token cosine (fallback)"


_MODEL = None


def _shared_model(cls):  # pragma: no cover - only with the optional dependency
    global _MODEL
    if _MODEL is None:
        _MODEL = cls("all-MiniLM-L6-v2")
    return _MODEL


def name_similarity(original: str, recovered: str) -> float:
    return round(difflib.SequenceMatcher(None, original.lower(), recovered.lower()).ratio(), 3)


def token_overlap(a: str, b: str) -> float:
    ta = {t.lower() for t in re.findall(r"[A-Za-z][A-Za-z0-9]*", a or "")}
    tb = {t.lower() for t in re.findall(r"[A-Za-z][A-Za-z0-9]*", b or "")}
    if not ta or not tb:
        return 0.0
    return round(len(ta & tb) / len(ta | tb), 3)


def readability(code: str) -> dict:
    idents = IDENT_RE.findall(COMMENT_RE.sub("", code))
    comments = COMMENT_RE.findall(code)
    avg_len = round(sum(len(i) for i in idents) / len(idents), 2) if idents else 0.0
    return {
        "lines": len([ln for ln in code.splitlines() if ln.strip()]),
        "comments": len(comments),
        "identifiers": len(idents),
        "avg_identifier_length": avg_len,
        "unknown_symbols": len(re.findall(r"\b(sub|FUN|DAT|uVar|iVar|param_)\w*", code)),
    }


def ground_truth_for(program: str) -> dict | None:
    path = config.SAMPLE_DIR / "ground_truth.json"
    if not path.exists():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return None
    stem = program.lower().removesuffix(".exe").removesuffix(".elf")
    for key, value in data.items():
        if key.lower() == stem:
            return value
    return None


# ---------------------------------------------------------------- evaluation
def evaluate_session(session_id: str, persist: bool = True) -> dict:
    analysis = file_handler.load_json(session_id, "analysis.json", {}) or {}
    recovered = code_reconstructor.get_recovered(session_id)
    tests = file_handler.load_json(session_id, "tests.json", {}) or {}
    refinement = file_handler.load_json(session_id, "refinement.json", {}) or {}
    qa_log = file_handler.load_json(session_id, "qa.json", []) or []
    gt = ground_truth_for(analysis.get("program", "")) or {}

    functional = {
        "total": tests.get("total", 0),
        "passed": tests.get("passed", 0),
        "failed": tests.get("failed", 0),
        "match_percent": tests.get("match_percent", 0.0),
        "after_refinement": refinement.get("final", {}),
        "note": "Behavioural evidence on the generated inputs only; not a proof of equivalence.",
    }

    primary = next((r for r in recovered if r.get("original_name") == gt.get("function")), recovered[0] if recovered else None)
    naming = {"available": bool(gt and primary), "functions": []}
    summaries = {"available": bool(gt and primary), "method": "", "items": []}
    code_quality = {"available": bool(gt and primary), "bleu": 0.0, "readability": {}}

    if primary and gt:
        param_names = [
            v["name"] for v in primary.get("important_variables", [])
            if v.get("role") == "input parameter"
        ]
        gt_params = gt.get("parameters", [])
        naming["functions"].append({
            "original": gt.get("function", ""),
            "recovered": primary.get("recovered_name", ""),
            "name_similarity": name_similarity(gt.get("function", ""), primary.get("recovered_name", "")),
            "exact_name_match": gt.get("function", "").lower() == primary.get("recovered_name", "").lower(),
            "reference_parameters": gt_params,
            "recovered_parameters": param_names,
            "parameter_overlap": token_overlap(" ".join(gt_params), " ".join(param_names)),
        })
        score, method = embedding_cosine(primary.get("summary", ""), gt.get("reference_summary", ""))
        summaries["method"] = method
        summaries["items"].append({
            "recovered_summary": primary.get("summary", ""),
            "reference_summary": gt.get("reference_summary", ""),
            "cosine_similarity": score,
        })
        code_quality["bleu"] = bleu(gt.get("reference_code", ""), primary.get("code", ""))
        code_quality["readability"] = readability(primary.get("code", ""))
        code_quality["reference_readability"] = readability(gt.get("reference_code", ""))

    evaluated_questions = [q for q in qa_log if isinstance(q.get("correct"), bool)]
    qa_metrics = {
        "asked": len(qa_log),
        "evaluated": len(evaluated_questions),
        "correct": sum(1 for q in evaluated_questions if q["correct"]),
        "accuracy_percent": round(
            100.0 * sum(1 for q in evaluated_questions if q["correct"]) / len(evaluated_questions), 1
        ) if evaluated_questions else 0.0,
        "note": "Mark answers as correct/incorrect on the Ask AI page to populate this metric.",
    }

    manual_minutes = MANUAL_MINUTES_PER_FUNCTION * max(1, len(recovered))
    pipeline_seconds = analysis.get("duration_seconds", 0) + tests.get("duration_seconds", 0)
    efficiency = {
        "functions": len(recovered),
        "pipeline_seconds": round(pipeline_seconds, 2),
        "manual_minutes_baseline": manual_minutes,
        "speedup_factor": round((manual_minutes * 60) / pipeline_seconds, 1) if pipeline_seconds else 0.0,
        "note": "Baseline is an assumption (30 min of manual decompiler reading per function), not a measurement.",
    }

    result = {
        "session_id": session_id,
        "program": analysis.get("program", ""),
        "engine": analysis.get("engine", ""),
        "functions_analysed": analysis.get("function_count", 0),
        "functional": functional,
        "naming": naming,
        "summaries": summaries,
        "code_quality": code_quality,
        "question_answering": qa_metrics,
        "efficiency": efficiency,
    }
    if persist:
        file_handler.save_json(session_id, "evaluation.json", result)
        try:
            file_handler.write_report(session_id, "evaluation.md", render_report(result))
        except OSError:
            pass
    return result


def render_report(result: dict) -> str:
    functional = result["functional"]
    code = result["code_quality"]
    lines = [
        f"# Evaluation report - {result['program'] or result['session_id']}",
        "",
        f"- Analysis engine: {result['engine']}",
        f"- Functions analysed: {result['functions_analysed']}",
        "",
        "## 1. Functional equivalence",
        f"- Matching test cases: {functional['passed']} / {functional['total']} "
        f"({functional['match_percent']}%)",
        f"- Mismatches: {functional['failed']}",
        f"- {functional['note']}",
        "",
        "## 2. Naming quality",
    ]
    for item in result["naming"]["functions"] or [{"recovered": "n/a"}]:
        lines.append(
            f"- `{item.get('recovered', '')}` vs original `{item.get('original', '')}`: "
            f"similarity {item.get('name_similarity', 0)}, parameter overlap {item.get('parameter_overlap', 0)}"
        )
    if not result["naming"]["available"]:
        lines.append("- No ground-truth source available for this program.")
    lines += ["", "## 3. Summary quality"]
    for item in result["summaries"]["items"]:
        lines.append(f"- Cosine similarity ({result['summaries']['method']}): {item['cosine_similarity']}")
    if not result["summaries"]["items"]:
        lines.append("- No reference summary available for this program.")
    lines += [
        "",
        "## 4. Code quality",
        f"- BLEU-4 against reference source: {code.get('bleu', 0.0)}",
        f"- Readability (recovered): {code.get('readability', {})}",
        "",
        "## 5. Question answering",
        f"- Correct answers: {result['question_answering']['correct']} / "
        f"{result['question_answering']['evaluated']} evaluated "
        f"({result['question_answering']['accuracy_percent']}%)",
        "",
        "## 6. Efficiency",
        f"- Automated pipeline time: {result['efficiency']['pipeline_seconds']} s",
        f"- Manual baseline assumption: {result['efficiency']['manual_minutes_baseline']} min",
        f"- Speed-up factor: {result['efficiency']['speedup_factor']}x",
        "",
        "_Similarity scores describe language quality only. Functional correctness is judged by the probe._",
    ]
    return "\n".join(lines)


def evaluate_all() -> list[dict]:
    rows = []
    for session in storage.list_sessions(limit=100):
        evaluation = file_handler.load_json(session["session_id"], "evaluation.json")
        if evaluation:
            rows.append(evaluation)
    return rows


def aggregate() -> dict:
    rows = evaluate_all()
    done = [r for r in rows if r["functional"]["total"]]
    return {
        "programs": len(rows),
        "tested_programs": len(done),
        "avg_match": round(sum(r["functional"]["match_percent"] for r in done) / len(done), 1) if done else 0.0,
        "avg_bleu": round(
            sum(r["code_quality"]["bleu"] for r in rows if r["code_quality"]["available"])
            / max(1, sum(1 for r in rows if r["code_quality"]["available"])), 4
        ),
        "avg_summary_similarity": round(
            sum(item["cosine_similarity"] for r in rows for item in r["summaries"]["items"])
            / max(1, sum(len(r["summaries"]["items"]) for r in rows)), 4
        ),
        "qa_accuracy": round(
            sum(r["question_answering"]["correct"] for r in rows)
            / max(1, sum(r["question_answering"]["evaluated"] for r in rows)) * 100, 1
        ),
    }
