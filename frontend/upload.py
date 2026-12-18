"""Module 2 - binary upload and ingest."""

from __future__ import annotations

import streamlit as st

import config
from backend import binary_upload, ghidra_analyzer
from frontend.common import cards, hero, set_active_session
from utils import file_handler


def render() -> None:
    hero(
        "Upload a compiled program",
        "The binary is validated by magic bytes, stored read-only inside its own session and "
        "analysed statically. It is never executed during analysis.",
    )

    st.subheader("Start from a bundled sample")
    samples = binary_upload.sample_binaries()
    if not samples:
        st.caption("Sample binaries are not built yet. Run `bash scripts/build_samples.sh` "
                   "(Windows: `scripts\\build_samples.bat`).")
    else:
        columns = st.columns(len(samples))
        for column, path in zip(columns, samples):
            with column:
                if st.button(f"📦 {path.name}", use_container_width=True):
                    result = binary_upload.load_sample(path.name)
                    if result.ok:
                        set_active_session(result.session_id)
                        st.success(f"Session {result.session_id} created.")
                        st.rerun()
                    st.error(result.error)

    st.divider()
    st.subheader("Upload your own binary")
    uploaded = st.file_uploader(
        "Drag and drop a compiled program (.exe, .elf, .dll, .out)",
        type=["exe", "elf", "dll", "out", "bin"],
        help=f"Maximum {config.MAX_UPLOAD_MB} MB. Scripts and non-executable files are rejected.",
    )

    if uploaded is not None:
        data = uploaded.getvalue()
        columns = st.columns(3)
        columns[0].metric("Filename", uploaded.name)
        columns[1].metric("Size", file_handler.human_size(len(data)))
        columns[2].metric("Type", uploaded.type or "application/octet-stream")

        if st.button("Validate & create session", type="primary"):
            result = binary_upload.upload_binary(uploaded.name, data)
            if not result.ok:
                st.error(f"Rejected: {result.error}")
            else:
                set_active_session(result.session_id)
                st.session_state["just_uploaded"] = result.session_id
                # the sidebar has already rendered for this run, so rerun to show the
                # new session there and render the result cards on the next pass
                st.session_state["upload_report"] = {
                    "format": result.file_format,
                    "architecture": result.architecture,
                    "size": result.size,
                    "sha256": result.sha256,
                    "messages": result.messages,
                }
                st.rerun()

    report = st.session_state.get("upload_report")
    if report:
        cards([
            ("Format", report["format"], "detected from magic bytes"),
            ("Architecture", report["architecture"], "from the binary header"),
            ("Size", file_handler.human_size(report["size"]), "stored read-only"),
            ("SHA-256", report["sha256"][:12] + "…", "integrity fingerprint"),
        ])
        for message in report["messages"]:
            st.success(message)

    session_id = st.session_state.get("just_uploaded")
    if session_id:
        st.divider()
        st.subheader("Next: static analysis")
        status = ghidra_analyzer.engine_status()
        if status["ghidra_configured"]:
            st.success(
                f"Ghidra {status['ghidra_version'] or ''} detected at {status['ghidra_home']}; "
                "this binary will be decompiled with headless analysis."
            )
        else:
            st.warning(ghidra_analyzer.fallback_explanation())
        if st.button("▶ Run analysis now", type="primary"):
            with st.spinner("Analysing the binary…"):
                try:
                    analysis = ghidra_analyzer.analyze(session_id)
                except RuntimeError as exc:
                    st.error(str(exc))
                else:
                    st.success(
                        f"{analysis['function_count']} functions extracted via "
                        f"**{analysis.get('engine', 'unknown')}**."
                    )
                    st.session_state["nav_request"] = "Ghidra Analysis"
                    st.rerun()
