"""Module 10 - NLP and performance evaluation view."""

from __future__ import annotations

import json

import pandas as pd
import streamlit as st

from backend import evaluation
from frontend.common import cards, hero, load, select_session


def render() -> None:
    hero(
        "NLP & performance evaluation",
        "Functional equivalence, naming quality, summary similarity, BLEU, Q&A accuracy and "
        "efficiency. Similarity scores describe language quality, never correctness.",
    )
    session_id = select_session()

    if st.button("📊 Evaluate this session", type="primary"):
        with st.spinner("Computing metrics…"):
            result = evaluation.evaluate_session(session_id)
        st.session_state["evaluation"] = result
        st.success("Evaluation complete.")

    result = st.session_state.get("evaluation") or load(session_id, "evaluation.json")
    if not result:
        st.info("Run the evaluation, or open a session that already has probe results.")
        return

    functional = result["functional"]
    cards([
        ("Matching outputs", f"{functional['passed']}/{functional['total']}",
         f"{functional['match_percent']}% of generated cases"),
        ("BLEU-4", str(result["code_quality"].get("bleu", 0.0)), "vs. reference source"),
        ("Summary similarity", str(result["summaries"]["items"][0]["cosine_similarity"]
                                   if result["summaries"]["items"] else 0.0),
         result["summaries"]["method"] or "no reference summary"),
        ("QA accuracy", f"{result['question_answering']['accuracy_percent']}%",
         f"{result['question_answering']['evaluated']} answers scored"),
    ])

    st.subheader("1. Functional equivalence")
    st.write(f"{functional['passed']} of {functional['total']} generated test cases produce identical "
             f"output; {functional['failed']} mismatch.")
    st.caption(functional["note"])

    st.subheader("2. Naming quality")
    if result["naming"]["available"]:
        st.dataframe(result["naming"]["functions"], use_container_width=True, hide_index=True)
    else:
        st.caption("No ground-truth source for this program, so naming quality is not scored.")

    st.subheader("3. Summary quality")
    for item in result["summaries"]["items"]:
        st.markdown(f"**Generated:** {item['recovered_summary']}")
        st.markdown(f"**Reference:** {item['reference_summary']}")
        st.progress(min(1.0, item["cosine_similarity"]), text=f"cosine {item['cosine_similarity']}")
    if not result["summaries"]["items"]:
        st.caption("No reference summary available.")

    st.subheader("4. Code quality")
    columns = st.columns(2)
    with columns[0]:
        st.metric("BLEU-4", result["code_quality"].get("bleu", 0.0))
        st.caption("Token-level n-gram overlap with the reference source; a low score does not mean "
                   "the code behaves differently (see the probe).")
    with columns[1]:
        st.json(result["code_quality"].get("readability", {}))

    st.subheader("5. Question answering")
    qa = result["question_answering"]
    st.write(f"{qa['correct']} correct of {qa['evaluated']} evaluated answers "
             f"({qa['accuracy_percent']}%). {qa['note']}")

    st.subheader("6. Efficiency")
    st.write(f"Automated pipeline time: **{result['efficiency']['pipeline_seconds']} s** for "
             f"{result['efficiency']['functions']} functions. Manual baseline assumption: "
             f"{result['efficiency']['manual_minutes_baseline']} min "
             f"→ **{result['efficiency']['speedup_factor']}×**.")
    st.caption(result["efficiency"]["note"])

    st.subheader("Score summary")
    chart = pd.DataFrame(
        {
            "metric": ["output match %", "name similarity", "summary cosine", "BLEU-4 × 100", "QA accuracy %"],
            "score": [
                functional["match_percent"],
                round(100 * (result["naming"]["functions"][0]["name_similarity"]
                             if result["naming"]["functions"] else 0), 1),
                round(100 * (result["summaries"]["items"][0]["cosine_similarity"]
                             if result["summaries"]["items"] else 0), 1),
                round(100 * result["code_quality"].get("bleu", 0.0), 1),
                qa["accuracy_percent"],
            ],
        }
    )
    st.bar_chart(chart, x="metric", y="score")

    st.divider()
    st.subheader("Across all sessions")
    if st.button("Aggregate all evaluated sessions"):
        st.session_state["aggregate"] = evaluation.aggregate()
    aggregate = st.session_state.get("aggregate")
    if aggregate:
        st.json(aggregate)

    st.download_button(
        "Download evaluation report (Markdown)",
        evaluation.render_report(result),
        file_name=f"{session_id}-evaluation.md",
        mime="text/markdown",
    )
    st.download_button(
        "Download evaluation data (JSON)",
        json.dumps(result, indent=2),
        file_name=f"{session_id}-evaluation.json",
        mime="application/json",
    )
