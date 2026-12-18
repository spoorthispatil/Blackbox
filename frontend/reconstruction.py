"""Module 4 - AI code reconstruction view."""

from __future__ import annotations

import json

import streamlit as st

import config
from backend import code_reconstructor, function_extractor
from frontend.common import cards, hero, load, provider_banner, select_session


def render() -> None:
    hero(
        "AI code reconstruction",
        "Decompiled functions are rewritten as readable, commented C with descriptive names. "
        "The model is instructed never to invent behaviour that is not in the decompiled code.",
    )
    session_id = select_session()
    provider_banner()

    analysis = load(session_id, "analysis.json")
    if not analysis:
        st.warning("Run the Ghidra analysis step first.")
        if st.button("Go to Ghidra Analysis"):
            st.session_state["nav_request"] = "Ghidra Analysis"
            st.rerun()
        return

    info = function_extractor.breakdown(session_id)
    if info["disassembly"]:
        st.warning(
            "This session was analysed with `objdump`, so only raw x86 disassembly exists — "
            "there is no decompiled pseudo-C to rewrite and no code was fabricated. Install "
            "Ghidra, set `GHIDRA_HOME` (see README) and analyse the binary again."
        )
    elif info["stubs"]:
        names = ", ".join(f"`{n}`" for n in sorted(set(info["stubs"]))[:5])
        st.caption(
            f"{len(info['logic'])} program function(s) detected; {len(info['stubs'])} compiler/library "
            f"stub(s) skipped as not program logic ({names})."
        )

    candidates = function_extractor.selectable(session_id, limit=config.MAX_FUNCTIONS_PER_RUN)
    labels = {f"{fn['name']} ({fn.get('address') or 'no address'})": fn["name"] for fn in candidates}
    selected = st.multiselect("Functions to reconstruct", list(labels), default=list(labels)[:3])

    columns = st.columns([1, 1, 2])
    if columns[0].button("🧠 Reconstruct selected", type="primary", use_container_width=True):
        if not selected:
            st.warning("Select at least one function.")
        else:
            with st.spinner("Generating readable code…"):
                results = code_reconstructor.reconstruct_session(
                    session_id, [labels[s] for s in selected]
                )
            st.success(f"{len(results)} function(s) reconstructed.")
            st.rerun()

    if columns[1].button("Rebuild all", use_container_width=True):
        with st.spinner("Reconstructing every program function…"):
            code_reconstructor.reconstruct_session(session_id)
        st.rerun()

    items = code_reconstructor.get_recovered(session_id)
    if not items:
        st.info("No reconstructed functions yet.")
        return

    completed = sum(1 for item in items if item.get("code"))
    avg_conf = round(sum(float(item.get("confidence", 0)) for item in items) / len(items), 2)
    cards([
        ("Reconstructed", str(completed), "functions with recovered code"),
        ("Engine", items[0].get("engine", ""), items[0].get("model", "deterministic rules")),
        ("Mean confidence", f"{avg_conf:.2f}", "model self-report, not correctness"),
        ("Summaries", str(sum(1 for i in items if i.get("summary"))), "plain-English explanations"),
    ])

    model_ready = load(session_id, "tests.json")
    st.subheader("Recovered functions")
    for item in items:
        title = f"{item['recovered_name']}  ←  {item['original_name']}   ·   {item.get('engine')}"
        with st.expander(title, expanded=len(items) == 1):
            left, right = st.columns(2)
            with left:
                st.markdown("**Original decompiled code**")
                st.code(item.get("decompiled", ""), language="c", line_numbers=True)
            with right:
                st.markdown("**AI-reconstructed code**")
                st.code(item.get("code", ""), language="c", line_numbers=True)

            st.markdown("**Plain-English summary**")
            st.write(item.get("summary", "—"))
            if item.get("notes"):
                st.caption(item["notes"])

            meta_cols = st.columns(2)
            with meta_cols[0]:
                if item.get("conditions"):
                    st.markdown("**Conditions**")
                    for condition in item["conditions"]:
                        st.markdown(f"- `{condition}`")
                if item.get("calculations"):
                    st.markdown("**Calculations**")
                    for calculation in item["calculations"]:
                        st.markdown(f"- `{calculation}`")
            with meta_cols[1]:
                if item.get("important_variables"):
                    st.markdown("**Important variables**")
                    for variable in item["important_variables"]:
                        st.markdown(f"- `{variable.get('name')}` — {variable.get('role')}")
                if item.get("uncertainties"):
                    st.markdown("**Uncertain / inferred**")
                    for uncertainty in item["uncertainties"]:
                        st.markdown(f"- {uncertainty}")

            st.download_button(
                f"Download {item['recovered_name']}.c",
                item.get("code", ""),
                file_name=f"{item['recovered_name']}.c",
                mime="text/plain",
                key=f"dl-{item['original_name']}",
            )

    st.divider()
    st.subheader("Export")
    columns = st.columns(2)
    columns[0].download_button(
        "Download all recovered code (Markdown)",
        code_reconstructor.export_markdown(session_id),
        file_name=f"{session_id}-recovered.md",
        mime="text/markdown",
        use_container_width=True,
    )
    columns[1].download_button(
        "Download recovered functions (JSON)",
        json.dumps(items, indent=2),
        file_name=f"{session_id}-recovered.json",
        mime="application/json",
        use_container_width=True,
    )
    if model_ready:
        st.caption("Probe results exist for this session — open **Probe & Testing** to verify behaviour.")
