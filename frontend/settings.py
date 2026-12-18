"""Settings: environment, providers and pipeline limits (read-only, secret-safe)."""

from __future__ import annotations

import os
import shutil

import streamlit as st

import config
from backend import ghidra_analyzer
from backend.llm_client import LLMError, get_client
from frontend.common import cards, hero
from utils import security


def render() -> None:
    hero("Settings", "Environment-driven configuration. Secrets are never displayed or stored in code.")
    client = get_client()
    status = client.status()
    engine = ghidra_analyzer.engine_status()

    cards([
        ("LLM provider", status["provider"], status["model"] if status["ready"] else "offline engine"),
        ("Ghidra", "configured" if engine["ghidra_configured"] else "not configured",
         engine["ghidra_home"] or "bundled exports / objdump fallback"),
        ("Compiler", shutil.which("gcc") or shutil.which("clang") or "none", "needed for probing"),
        ("Upload limit", f"{config.MAX_UPLOAD_MB} MB", f"timeout {config.EXEC_TIMEOUT_SECONDS}s"),
    ])

    st.subheader("Configuration status")
    st.json({
        "llm": status,
        "ghidra": engine,
        "limits": {
            "max_upload_mb": config.MAX_UPLOAD_MB,
            "exec_timeout_seconds": config.EXEC_TIMEOUT_SECONDS,
            "max_refine_iterations": config.MAX_REFINE_ITERATIONS,
            "max_functions_per_run": config.MAX_FUNCTIONS_PER_RUN,
        },
        "tools": {
            "gcc": bool(security.have_tool("gcc")),
            "objdump": bool(security.have_tool("objdump")),
        },
        "paths": {
            "analyses": str(config.ANALYSES_DIR),
            "reports": str(config.REPORTS_DIR),
            "history_db": str(config.HISTORY_DB),
        },
    })

    st.subheader("Connect an LLM (optional)")
    st.markdown(
        "1. Copy `.env.example` to `.env`.\n"
        "2. Set `LLM_PROVIDER=openai` and `OPENAI_API_KEY=sk-...` (or `anthropic` + `ANTHROPIC_API_KEY`).\n"
        "3. Restart Streamlit.\n\n"
        "Without a key the app uses its deterministic rule-based engine, so every module still runs."
    )
    if st.button("Test LLM connection"):
        if not client.available():
            st.warning(status["reason"])
        else:
            try:
                reply = client.complete("You are a connectivity check.", "Reply with the single word: ready", max_tokens=10)
                st.success(f"Provider replied: {reply.text[:60]}")
            except LLMError as exc:
                st.error(str(exc))

    st.subheader("Connect Ghidra (optional)")
    st.markdown(
        "Set in `.env` (Windows examples):\n\n```\n"
        "# Ghidra 12.2 needs JDK 25\n"
        "GHIDRA_HOME=C:\\ghidra_12.2_PUBLIC_20261016\\ghidra_12.2_PUBLIC\n"
        "JAVA_HOME=C:\\Program Files\\Eclipse Adoptium\\jdk-25.0.5.8-hotspot\n\n"
        "# Ghidra 11.3.2 works with JDK 21\n"
        "# GHIDRA_HOME=C:\\ghidra_11.3.2_PUBLIC\n"
        "# JAVA_HOME=C:\\Program Files\\Eclipse Adoptium\\jdk-21.0.13.1-hotspot\n```\n\n"
        "Ghidra 12.2 refuses JDK 17/21; Ghidra 11.3.2 runs on JDK 21. The app calls "
        "`support/analyzeHeadless` with `scripts/ExportDecompiled.java` "
        "(Ghidra 11.3+ has no Jython; `scripts/ghidra_headless.py` is the legacy exporter).\n\n"
        "**Without Ghidra:** bundled samples use their pre-extracted exports; every other "
        "binary falls back to **objdump disassembly** — symbols and assembly only, no pseudo-C, "
        "so nothing is reconstructed. The pages say so explicitly instead of showing invented code."
    )
    st.caption(f"Detected Ghidra version: {engine.get('ghidra_version') or 'not configured'} · "
               f"exporter: {engine.get('exporter') or 'n/a'} · JAVA_HOME: {os.environ.get('JAVA_HOME', 'not set')}")

    st.subheader("Safety")
    st.markdown(
        "- Uploaded files are validated by magic bytes and size, then stored read-only.\n"
        "- Nothing uploaded is executed during analysis.\n"
        "- Probe executions run with a timeout, CPU/memory/file-size limits and a private working "
        "directory. For real-world use, replace `utils/security.run_sandboxed` with a container.\n"
        "- Only analyse programs and APIs you are authorised to inspect."
    )
