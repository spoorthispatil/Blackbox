"""Module 5 - NLP function summaries."""

from __future__ import annotations

import streamlit as st

from backend import code_reconstructor, summarizer
from frontend.common import hero, provider_banner, select_session


def render() -> None:
    hero(
        "Function summaries",
        "Plain-English explanations of what each recovered function does, generated from the "
        "decompiled logic and kept next to the code they describe.",
    )
    session_id = select_session()
    provider_banner()

    items = code_reconstructor.get_recovered(session_id)
    if not items:
        st.warning("Reconstruct the code first so summaries have something to explain.")
        return

    if st.button("📝 Generate / refresh all summaries", type="primary"):
        with st.spinner("Writing explanations…"):
            summarizer.summarize_session(session_id)
        st.success("Summaries updated.")
        st.rerun()

    st.dataframe(summarizer.summary_table(session_id), use_container_width=True, hide_index=True)

    st.subheader("Read a summary")
    names = [f"{item['recovered_name']} (was {item['original_name']})" for item in items]
    choice = st.selectbox("Function", names)
    item = items[names.index(choice)]
    st.markdown(f"> {item.get('summary') or 'No summary generated yet.'}")
    columns = st.columns(2)
    with columns[0]:
        st.markdown("**Recovered code**")
        st.code(item.get("code", ""), language="c")
    with columns[1]:
        st.markdown("**Important variables**")
        for variable in item.get("important_variables", []):
            st.markdown(f"- `{variable.get('name')}` — {variable.get('role')}")
        if item.get("conditions"):
            st.markdown("**Conditions**")
            for condition in item["conditions"]:
                st.markdown(f"- `{condition}`")
        st.caption(f"Summary engine: {item.get('summary_engine', item.get('engine'))}")
