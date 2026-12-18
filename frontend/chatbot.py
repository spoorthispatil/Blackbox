"""Module 9 - natural-language Q&A over the recovered code."""

from __future__ import annotations

import streamlit as st

from backend import code_reconstructor, question_answering
from frontend.common import hero, provider_banner, select_session


def render() -> None:
    hero(
        "Ask AI about the recovered program",
        "Answers are grounded in the recovered functions and their summaries. If the program "
        "does not contain the answer, the assistant says so instead of guessing.",
    )
    session_id = select_session()
    provider_banner()

    items = code_reconstructor.get_recovered(session_id)
    if not items:
        st.warning("Reconstruct the code first — the assistant answers from recovered functions.")
        return

    st.markdown("**Suggested questions**")
    columns = st.columns(3)
    for index, question in enumerate(question_answering.SUGGESTED_QUESTIONS):
        if columns[index % 3].button(question, key=f"suggest-{index}", use_container_width=True):
            st.session_state["pending_question"] = question
            st.rerun()

    history = question_answering.history(session_id)
    for entry in history:
        with st.chat_message("user"):
            st.write(entry["question"])
        with st.chat_message("assistant"):
            st.write(entry["answer"])
            st.caption(
                f"engine: {entry.get('engine')} · grounded: {entry.get('grounded')} · "
                f"sources: {', '.join(entry.get('sources') or []) or 'none'}"
            )

    prompt = st.chat_input("Ask about the recovered code…")
    pending = st.session_state.pop("pending_question", None)
    question = prompt or pending
    if question:
        with st.chat_message("user"):
            st.write(question)
        with st.chat_message("assistant"):
            with st.spinner("Retrieving relevant functions…"):
                result = question_answering.ask(session_id, question)
            st.write(result["answer"])
            st.caption(f"sources: {', '.join(result['sources']) or 'none'} · engine: {result['engine']}")
        st.rerun()

    if history:
        with st.expander("Score the answers (feeds the QA accuracy metric)"):
            for index, entry in enumerate(history):
                st.markdown(f"**{index + 1}. {entry['question']}**")
                columns = st.columns([1, 1, 4])
                if columns[0].button("✅ Correct", key=f"ok-{index}"):
                    question_answering.mark_answer(session_id, index, True)
                    st.rerun()
                if columns[1].button("❌ Wrong", key=f"no-{index}"):
                    question_answering.mark_answer(session_id, index, False)
                    st.rerun()
                columns[2].caption(entry["answer"][:180] + ("…" if len(entry["answer"]) > 180 else ""))
