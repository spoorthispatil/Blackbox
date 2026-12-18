"""Module 7 - AI refinement loop view."""

from __future__ import annotations

import streamlit as st

import config
from backend import code_reconstructor, function_extractor, probe_engine, refine_engine
from frontend.common import cards, hero, load, provider_banner, select_session


def render() -> None:
    hero(
        "AI refinement",
        "Failing probe cases are sent back to the model, which diagnoses the difference and "
        "returns a corrected function. Versions are kept; nothing is overwritten.",
    )
    session_id = select_session()
    provider_banner()

    items = [item for item in code_reconstructor.get_recovered(session_id)
             if function_extractor.arity(function_extractor.get_function(session_id, item["original_name"]) or {}) > 0]
    if not items:
        st.warning("Reconstruct a function first.")
        return

    labels = {f"{i['recovered_name']} (was {i['original_name']})": i for i in items}
    choice = st.selectbox("Function to refine", list(labels))
    item = labels[choice]
    iterations = st.slider("Maximum refinement iterations", 0, 5, config.MAX_REFINE_ITERATIONS)

    if st.button("🔁 Run refinement loop", type="primary"):
        with st.spinner("Probing, asking the model for a correction and re-testing…"):
            try:
                result = refine_engine.refine(
                    session_id, item["original_name"], max_iterations=iterations
                )
            except (RuntimeError, probe_engine.ProbeError) as exc:
                st.error(str(exc))
            else:
                st.session_state["refine_result"] = result
                st.rerun()

    result = st.session_state.get("refine_result") or refine_engine.latest(session_id)
    if not result or result.get("function") != item["original_name"]:
        st.info("No refinement run for this function yet.")
        return

    cards([
        ("Baseline", f"{result['baseline']['passed']}/{result['baseline']['total']}", "before correction"),
        ("Best version", f"v{result['best_version']}", "highest pass count"),
        ("After correction", f"{result['final']['passed']}/{result['final']['total']}",
         f"{result['final']['percent']}% match"),
        ("Iterations", str(result["iterations"]), "LLM correction attempts"),
    ])
    if result.get("note"):
        st.info(result["note"])

    for entry in result["history"]:
        title = (f"Version {entry['version']} · {entry['passed']}/{entry['total']} passing"
                 + (" · adopted" if entry.get("changed") else ""))
        with st.expander(title, expanded=entry["version"] == result["best_version"]):
            st.markdown(f"**Diagnosis:** {entry.get('diagnosis', '—')}")
            if entry.get("error"):
                st.error(entry["error"])
            st.code(entry.get("code", ""), language="c", line_numbers=True)

    st.caption("The original reconstruction is preserved in `recovered.json`; corrected versions "
               "are stored under `storage/analyses/<session>/versions/`.")
