"""Module 1 - home dashboard."""

from __future__ import annotations

import streamlit as st

from backend import storage
from frontend.blackbox_cube import blackbox_cube
from frontend.common import active_session, cards, hero, load, session_meta, set_active_session
from utils import file_handler


def render() -> None:
    session_id = active_session()
    meta = session_meta(session_id) if session_id else {}

    # hero on the left, the rotating sealed box on the right (dashboard only)
    left, right = st.columns([1.25, 1], gap="large")
    with left:
        hero(
            "Black-Box Reverse Engineering using Generative AI",
            "A sealed binary tells you nothing. Upload a compiled program, recover readable code with "
            "an LLM, verify it against the original binary, and explore it in plain English.",
            flap=["Open the", "box."],
            colors=["#e6e8ee", "#f5a524"],
        )
    with right:
        if meta:
            blackbox_cube(
                top_right="LOCKED",
                bottom_left=str(meta.get("filename", "specimen")),
                bottom_right=f"{meta.get('file_format', '—')} / {file_handler.human_size(int(meta.get('size', 0) or 0))}",
                caption="SPECIMEN 01 · ACTIVE SESSION",
                opened=True,
                key=session_id,
            )
        else:
            blackbox_cube()

    stats = storage.dashboard_stats()
    cards([
        ("Programs analysed", str(stats["programs"]), "binary analysis sessions"),
        ("Functions extracted", str(stats["functions"]), "decompiled functions"),
        ("Test cases passed", str(stats["tests_passed"]), f"of {stats['tests_total']} generated"),
        ("Recovery match rate", f"{stats['success_rate']}%", "behavioural comparison"),
    ])
    cards([
        ("Failed test cases", str(stats["tests_failed"]), "send these to the refine loop"),
        ("Code recovery", "AI + NLP", "Ghidra → LLM → probe → refine"),
        ("Sessions", str(stats["programs"]), "stored in storage/analyses"),
        ("Pipeline", "5 stages", "ingest · analyse · generate · probe · refine"),
    ])

    st.subheader("Quick access")
    columns = st.columns(4)
    shortcuts = [
        ("📤 Upload a binary", "Upload Binary"),
        ("🔬 Run Ghidra analysis", "Ghidra Analysis"),
        ("🧠 Reconstruct code", "AI Code Reconstruction"),
        ("🧪 Probe & compare", "Probe & Testing"),
    ]
    for column, (label, page) in zip(columns, shortcuts):
        with column:
            if st.button(label, use_container_width=True):
                st.session_state["nav_request"] = page
                st.rerun()

    st.subheader("Recent analysis history")
    sessions = storage.list_sessions(limit=8)
    if not sessions:
        st.info("No sessions yet. Open **Upload Binary** or start from a bundled sample.")
    else:
        st.dataframe(
            [
                {
                    "session": s["session_id"],
                    "file": s["filename"],
                    "format": s["file_format"],
                    "functions": s["functions"],
                    "tests": f"{s['tests_passed']}/{s['tests_total']}",
                    "status": s["status"],
                    "created": s["created_at"].replace("T", " "),
                }
                for s in sessions
            ],
            use_container_width=True,
            hide_index=True,
        )
        labels = {f"{s['filename']} · {s['session_id'][-6:]}": s["session_id"] for s in sessions}
        choice = st.selectbox("Open a session", list(labels), key="dashboard_open")
        if st.button("Open session", type="primary"):
            set_active_session(labels[choice])
            st.toast(f"Session opened: {choice}", icon="✅")
            st.rerun()

    session_id = active_session()
    if session_id:
        st.subheader("Current session pipeline")
        meta = session_meta(session_id)
        stages = [
            ("Upload", bool(meta)),
            ("Analysis", bool(load(session_id, "analysis.json"))),
            ("Reconstruction", bool(load(session_id, "recovered.json"))),
            ("Probe", bool(load(session_id, "tests.json"))),
            ("Refinement", bool(load(session_id, "refinement.json"))),
            ("Evaluation", bool(load(session_id, "evaluation.json"))),
        ]
        columns = st.columns(len(stages))
        for column, (name, done) in zip(columns, stages):
            column.markdown(f"{'✅' if done else '⬜'} **{name}**")
        st.caption(f"Active session: {session_id}")