"""Module 6 - automated probe and testing."""

from __future__ import annotations

import json

import streamlit as st

import config
from backend import code_reconstructor, function_extractor, probe_engine, test_generator
from frontend.common import cards, hero, load, select_session


def render() -> None:
    hero(
        "Probe & testing",
        "The recovered code and the original binary are compiled/run on identical integer inputs "
        "in an isolated sandbox, then their outputs are compared.",
    )
    session_id = select_session()
    # main() is process-entry glue (argc/argv + printf); the harness feeds integers
    # through argv, so probing it compares unrelated things and its recovered body
    # references libc calls and globals that cannot be linked on their own.
    items = [item for item in code_reconstructor.get_recovered(session_id)
             if item.get("original_name") != "main"
             and function_extractor.arity(function_extractor.get_function(session_id, item["original_name"]) or {}) > 0]
    if not items:
        st.warning(
            "No probeable function for this session. The probe needs the program's logic function "
            "(`main` is only argument/stdio glue). Reconstruct that function, then come back."
        )
        return

    labels = {f"{i['recovered_name']} (was {i['original_name']})": i for i in items}
    choice = st.selectbox("Function under test", list(labels))
    item = labels[choice]
    fn = function_extractor.get_function(session_id, item["original_name"]) or {}
    arity = function_extractor.arity(fn)

    cards([
        ("Function", item["recovered_name"], item["original_name"]),
        ("Parameters", str(arity), "integer inputs read from argv"),
        ("Timeout", f"{config.EXEC_TIMEOUT_SECONDS} s", "per execution"),
        ("Compiler", probe_engine._compiler() or "not found", "for both harnesses"),
    ])

    with st.expander("Generated test inputs"):
        cases = test_generator.generate_cases(fn)
        st.dataframe(
            [{"inputs": ", ".join(str(v) for v in c["inputs"]), "source": c["label"]} for c in cases],
            use_container_width=True, hide_index=True,
        )
        st.caption(test_generator.coverage_note(cases))

    if st.button("🧪 Run comparison", type="primary"):
        with st.spinner("Compiling the recovered function and running both programs…"):
            try:
                result = probe_engine.probe(
                    session_id, item["original_name"], item["code"], item["recovered_name"], arity
                )
            except probe_engine.ProbeError as exc:
                st.error(str(exc))
            else:
                st.success(f"{result['passed']}/{result['total']} test cases match.")
                st.rerun()

    stored = load(session_id, "tests.json")
    result = stored if stored and stored.get("function") == item["original_name"] else None

    if not result:
        st.info("No probe results for this function yet.")
    else:
        cards([
            ("Test cases", str(result["total"]), "generated automatically"),
            ("Passed", str(result["passed"]), "identical stdout"),
            ("Failed", str(result["failed"]), "mismatch / timeout / error"),
            ("Match rate", f"{result['match_percent']}%", "behavioural evidence"),
        ])
        st.dataframe(
            [
                {
                    "Input": row["input_text"],
                    "Original Output": row["original_output"],
                    "Recovered Output": row["recovered_output"],
                    "Status": row["status"],
                }
                for row in result["rows"]
            ],
            use_container_width=True, hide_index=True,
        )
        st.bar_chart({"cases": [result["passed"], result["failed"]]})
        st.caption(result.get("note", ""))
        st.download_button(
            "Download test results (CSV)",
            "input,original_output,recovered_output,status\n" + "\n".join(
                f'"{r["input_text"]}","{r["original_output"]}","{r["recovered_output"]}",{r["status"]}'
                for r in result["rows"]
            ),
            file_name=f"{session_id}-probe.csv",
            mime="text/csv",
        )
        if result["failed"]:
            st.warning("Mismatches found — open **AI Refinement** to correct the recovered code.")
