"""Module 5 - NLP function summarisation.

Produces a plain-English explanation per recovered function.  With an LLM the
summary is generated from the recovered code and its decompiled original; in
offline mode the deterministic engine's explanation is reused, and the summary
is always stored next to the code it describes.
"""

from __future__ import annotations

from backend import code_reconstructor, heuristic_engine
from backend.llm_client import LLMError, get_client
from utils import file_handler
from utils.logger import get_logger

log = get_logger("summarizer")

SYSTEM_PROMPT = """You explain decompiled programs to a reader who cannot see the code.
Write 2-4 plain-English sentences describing what the function does: its inputs, the
calculation or decision it makes, the boundaries involved, and what it returns.
Only describe behaviour visible in the code. If something cannot be determined, say so.
No markdown, no bullet points, no code."""


def summarize_function(item: dict) -> dict:
    client = get_client()
    if client.available():
        prompt = (
            f"Recovered function:\n```c\n{item.get('code', '')[:5000]}\n```\n\n"
            f"Original decompiled code:\n```c\n{item.get('decompiled', '')[:4000]}\n```"
        )
        try:
            reply = client.complete(SYSTEM_PROMPT, prompt, max_tokens=400)
            return {"summary": reply.text.strip(), "engine": "llm"}
        except LLMError as exc:
            log.warning("Summary LLM failed: %s", exc)
    # offline: reuse the deterministic explanation for the decompiled function
    heuristic = heuristic_engine.reconstruct(
        {"name": item.get("original_name", ""), "signature": item.get("signature", ""),
         "decompiled": item.get("decompiled", "")}
    )
    return {"summary": heuristic["summary"], "engine": "heuristic", "conditions": heuristic["conditions"],
            "calculations": heuristic["calculations"], "important_variables": heuristic["important_variables"]}


def summarize_session(session_id: str) -> list[dict]:
    """Attach summaries to every recovered function and persist them."""
    items = code_reconstructor.get_recovered(session_id)
    for item in items:
        if not item.get("summary") or item.get("summary_engine") is None and not item.get("summary"):
            enriched = summarize_function(item)
            item["summary"] = enriched["summary"]
            item["summary_engine"] = enriched["engine"]
        else:
            item.setdefault("summary_engine", item.get("engine", "heuristic"))
    file_handler.save_json(session_id, "recovered.json", items)
    return items


def summary_table(session_id: str) -> list[dict]:
    return [
        {
            "original": item.get("original_name", ""),
            "recovered": item.get("recovered_name", ""),
            "summary": item.get("summary", ""),
            "engine": item.get("summary_engine", item.get("engine", "")),
        }
        for item in code_reconstructor.get_recovered(session_id)
    ]
