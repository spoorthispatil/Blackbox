"""Module 3 - Ghidra binary analysis view."""

from __future__ import annotations

import json

import streamlit as st

from backend import function_extractor, ghidra_analyzer
from frontend.common import cards, hero, load, select_session, session_meta


def render() -> None:
    hero(
        "Binary analysis",
        "Ghidra headless decompilation (11.3.2 + JDK 21, or 12.2 + JDK 25), with a bundled "
        "pre-extracted export and an objdump fallback so the pipeline always has a path forward.",
    )

    session_id = select_session()
    meta = session_meta(session_id)
    status = ghidra_analyzer.engine_status()

    cards([
        ("Binary", meta.get("filename", "?"), meta.get("file_format", "")),
        ("Architecture", meta.get("architecture", "unknown"), "from file header"),
        ("Ghidra", status["ghidra_version"] or "configured" if status["ghidra_configured"]
         else "not configured",
         status["ghidra_home"] or "using bundled exports / objdump"),
        ("objdump", "available" if status["objdump"] else "missing", "disassembly fallback only"),
    ])

    if not status["ghidra_configured"]:
        st.warning(ghidra_analyzer.fallback_explanation())

    columns = st.columns([1, 1, 2])
    if columns[0].button("▶ Run analysis", type="primary", use_container_width=True):
        with st.spinner("Running analysis…"):
            try:
                result = ghidra_analyzer.analyze(session_id)
            except RuntimeError as exc:
                st.error(str(exc))
            else:
                st.success(f"{result['function_count']} functions via {result.get('engine')}.")
                st.rerun()

    analysis = load(session_id, "analysis.json")
    if not analysis:
        st.info("No analysis yet for this session.")
        return

    if analysis.get("engine") == "objdump-fallback":
        st.warning(
            "**Engine fallback: objdump disassembly.** This session has real function symbols and "
            "x86 assembly, but no decompiled C — code reconstruction is therefore unavailable "
            "and nothing was fabricated. Install Ghidra and set `GHIDRA_HOME` + `JAVA_HOME` "
            "(README section 2), then run the analysis again to get pseudo-C."
        )
    elif analysis.get("engine") == "ghidra-pre-extracted":
        st.caption(
            "Engine: bundled Ghidra export for this sample. Any binary without a bundled export "
            "needs `GHIDRA_HOME` configured, otherwise it falls back to objdump disassembly."
        )
    elif analysis.get("note"):
        st.caption(analysis["note"])
    if analysis.get("engine_errors"):
        with st.expander("Engine fallback log"):
            for error in analysis["engine_errors"]:
                st.text(error)

    functions = function_extractor.load_functions(session_id, include_noise=True)
    user_functions = function_extractor.load_functions(session_id)
    cards([
        ("Functions detected", str(analysis.get("function_count", 0)), "all symbols"),
        ("Program logic", str(len(user_functions)), "excluding compiler start-up code"),
        ("Engine", analysis.get("engine", ""), analysis.get("engine_used", "")),
        ("Duration", f"{analysis.get('duration_seconds', 0)} s", "static analysis"),
    ])

    st.subheader("Detected functions")
    st.dataframe(
        [function_extractor.summary_row(fn) for fn in functions],
        use_container_width=True, hide_index=True,
    )

    st.subheader("Raw decompiled output")
    names = [fn.get("name", "") for fn in functions]
    selected = st.selectbox("Function", names)
    fn = next((f for f in functions if f.get("name") == selected), None)
    if fn:
        st.caption(f"Address: {fn.get('address') or 'n/a'} · signature: `{fn.get('signature')}`")
        st.code(fn.get("decompiled", ""), language="c", line_numbers=True)

    st.download_button(
        "Download analysis JSON",
        json.dumps(analysis, indent=2),
        file_name=f"{session_id}-analysis.json",
        mime="application/json",
    )
