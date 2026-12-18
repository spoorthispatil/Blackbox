"""Module 9 - natural-language question answering over recovered code.

Retrieval first, generation second:

1. score every recovered function against the question (summary + identifiers),
2. pass the top functions' summaries and code to the LLM as the only context,
3. if no LLM is configured, answer from the retrieved function metadata with an
   explicit grounding statement.

The answer is refused when retrieval finds nothing relevant, so the assistant
does not invent program behaviour.
"""

from __future__ import annotations

import re
from datetime import datetime, timezone

from backend import code_reconstructor, evaluation
from backend.llm_client import LLMError, get_client
from utils import file_handler
from utils.logger import get_logger

log = get_logger("qa")

STOPWORDS = {
    "what", "does", "this", "the", "a", "an", "is", "are", "of", "to", "in", "how",
    "which", "when", "why", "for", "and", "or", "it", "its", "with", "do", "program",
    "function", "code", "recovered", "explain", "used", "use", "happens", "there",
}

SYSTEM_PROMPT = """You answer questions about a program recovered from a compiled binary.
Use ONLY the provided function summaries and code. If the answer is not in the context,
say plainly that the analysed program does not contain that information. Never guess,
never describe behaviour that is not visible in the context. Cite function names.
Keep the answer under 150 words."""


def _keywords(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-z_][a-z0-9_]*", text.lower()) if w not in STOPWORDS and len(w) > 2}


# Words that ask about the recovered code in general rather than naming a symbol.
META_TERMS = {
    "variable", "variables", "parameter", "parameters", "argument", "arguments",
    "condition", "conditions", "calculation", "calculations", "summary", "summaries",
    "overview", "purpose", "behaviour", "behavior", "logic", "important",
}


def _word_match(query_word: str, doc_word: str) -> bool:
    """Match a question word against an identifier or code token.

    Exact equality is too strict for questions: ``price`` should reach
    ``unit_price`` and ``calculate`` should reach ``calculate_order_total``.
    """
    if query_word == doc_word:
        return True
    if len(query_word) < 4:
        return False
    return doc_word.startswith(query_word) or doc_word.endswith(query_word)


def _meta_answer(recovered: list[dict], q_words: set[str], top_k: int) -> list[dict]:
    """Generic questions map onto the functions that actually have that metadata."""
    wants_variables = bool(q_words & {"variable", "variables", "parameter", "parameters",
                                      "argument", "arguments", "important"})
    wants_conditions = bool(q_words & {"condition", "conditions", "boundary", "boundaries"})

    def rank(item: dict) -> tuple[int, int, int]:
        return (
            len(item.get("conditions", [])) if wants_conditions else 0,
            len(item.get("important_variables", [])) if wants_variables else 0,
            len(item.get("summary", "")),
        )

    return sorted(recovered, key=rank, reverse=True)[:top_k]


def retrieve(question: str, recovered: list[dict], top_k: int = 3) -> list[dict]:
    q_words = _keywords(question)
    if q_words <= META_TERMS:
        # "What does this function do?" has no symbol in it; answer from the
        # recovered functions rather than refusing a perfectly answerable question.
        return _meta_answer(recovered, q_words, top_k)

    scored = []
    for item in recovered:
        haystack = " ".join([
            item.get("recovered_name", ""),
            item.get("original_name", ""),
            item.get("summary", ""),
            " ".join(v.get("name", "") for v in item.get("important_variables", [])),
            " ".join(item.get("conditions", [])),
            " ".join(item.get("calculations", [])),
            item.get("code", "")[:1200],
        ])
        doc_words = _keywords(haystack)
        overlap = sum(1 for word in q_words if any(_word_match(word, doc) for doc in doc_words))
        if overlap == 0:
            continue
        score = overlap + evaluation.cosine_text(question, haystack)
        scored.append((score, item))
    scored.sort(key=lambda pair: pair[0], reverse=True)
    return [item for _, item in scored[:top_k]]


def _offline_answer(question: str, hits: list[dict]) -> str:
    if not hits:
        return ("The analysed program does not contain information that answers this question. "
                "Try asking about a function name, a threshold, or a calculation you can see on "
                "the reconstruction page.")
    parts = []
    for item in hits:
        conditions = ", ".join(item.get("conditions", [])) or "no explicit boundary conditions detected"
        parts.append(
            f"`{item['recovered_name']}` (was `{item['original_name']}`): {item.get('summary', '').strip()} "
            f"Conditions: {conditions}."
        )
    return ("Based on the recovered functions in this session:\n\n- " + "\n- ".join(parts) +
            "\n\nThis answer is grounded in the function summaries generated from the decompiled code.")


BOUNDARY_TERMS = {"zero", "negative", "boundary", "edge", "large", "overflow", "minimum", "maximum"}


def _boundary_answer(session_id: str, question: str) -> dict | None:
    """Answer boundary questions from measured probe rows rather than from prose."""
    terms = _keywords(question)
    if not (terms & BOUNDARY_TERMS):
        return None
    tests = file_handler.load_json(session_id, "tests.json", {}) or {}
    rows = tests.get("rows") or []
    if not rows:
        return None
    if "negative" in terms:
        matching = [r for r in rows if any(v < 0 for v in r["input"])]
    elif "zero" in terms:
        matching = [r for r in rows if 0 in r["input"]]
    else:
        matching = rows[:4]
    if not matching:
        return None
    subset = matching[:4]
    examples = "; ".join(
        f"inputs ({', '.join(str(v) for v in r['input'])}) → output {r['original_output']}"
        for r in subset
    )
    passed = sum(1 for r in subset if r["status"] == "PASS")
    answer = (
        f"Measured behaviour of `{tests.get('recovered_name') or tests.get('function')}` on these inputs: "
        f"{examples}. {passed} of {len(subset)} of these cases produced identical output in the "
        "original binary and the recovered code. This comes from the recorded probe results, not from "
        "reading the source."
    )
    return {
        "answer": answer,
        "sources": [tests.get("recovered_name") or tests.get("function", "")],
        "engine": "probe-observation",
        "grounded": True,
    }


def _stamped(session_id: str, question: str, entry: dict) -> dict:
    return {
        "session_id": session_id,
        "question": question,
        "asked_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        **entry,
    }


def _record(session_id: str, entry: dict) -> None:
    history = file_handler.load_json(session_id, "qa.json", []) or []
    history.append(entry)
    file_handler.save_json(session_id, "qa.json", history)


def ask(session_id: str, question: str, record: bool = True) -> dict:
    recovered = code_reconstructor.get_recovered(session_id)
    if not recovered:
        return {
            "answer": "No recovered functions are available yet. Run the analysis and reconstruction steps first.",
            "sources": [], "engine": "none", "grounded": False,
        }

    measured = _boundary_answer(session_id, question)
    if measured:
        entry = _stamped(session_id, question, measured)
        if record:
            _record(session_id, entry)
        return entry

    hits = retrieve(question, recovered)
    client = get_client()
    engine = "heuristic"
    answer = ""
    if client.available() and hits:
        context = "\n\n".join(
            f"Function: {h['recovered_name']} (original {h['original_name']})\n"
            f"Summary: {h.get('summary', '')}\nCode:\n{h.get('code', '')[:2500]}"
            for h in hits
        )
        try:
            reply = client.complete(
                SYSTEM_PROMPT,
                f"Question: {question}\n\nContext:\n{context}",
                max_tokens=500,
            )
            answer, engine = reply.text.strip(), "llm"
        except LLMError as exc:
            log.warning("QA LLM failed: %s", exc)
    if not answer:
        answer = _offline_answer(question, hits)

    entry = _stamped(session_id, question, {
        "answer": answer,
        "sources": [h["recovered_name"] for h in hits],
        "engine": engine,
        "grounded": bool(hits),
    })
    if record:
        _record(session_id, entry)
    return entry


def history(session_id: str) -> list[dict]:
    return file_handler.load_json(session_id, "qa.json", []) or []


def mark_answer(session_id: str, index: int, correct: bool) -> bool:
    history = file_handler.load_json(session_id, "qa.json", []) or []
    if not (0 <= index < len(history)):
        return False
    history[index]["correct"] = bool(correct)
    file_handler.save_json(session_id, "qa.json", history)
    return True


SUGGESTED_QUESTIONS = [
    "What does this function do?",
    "How does the program calculate the final price?",
    "Which function applies the discount?",
    "What happens when the input is zero?",
    "Explain the conditions used in this program.",
    "Which variables are important?",
]
