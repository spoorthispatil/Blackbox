"""Analysis history: every session, its stage log and exports."""

from __future__ import annotations

import json

import streamlit as st

from backend import storage
from frontend.common import hero, set_active_session
from utils import file_handler


def render() -> None:
    hero("Analysis history", "Every uploaded binary, its pipeline status and the stage-by-stage log.")
    sessions = storage.list_sessions(limit=200)
    if not sessions:
        st.info("No sessions recorded yet.")
        return

    st.dataframe(sessions, use_container_width=True, hide_index=True)

    labels = {f"{s['filename']} · {s['session_id']}": s["session_id"] for s in sessions}
    choice = st.selectbox("Inspect session", list(labels))
    session_id = labels[choice]
    columns = st.columns([1, 1, 2])
    if columns[0].button("Open this session", type="primary"):
        set_active_session(session_id)
        st.session_state["nav_request"] = "Dashboard"
        st.rerun()
    columns[1].download_button(
        "Export session JSON",
        json.dumps({
            "session": storage.get_session(session_id),
            "analysis": file_handler.load_json(session_id, "analysis.json"),
            "recovered": file_handler.load_json(session_id, "recovered.json"),
            "tests": file_handler.load_json(session_id, "tests.json"),
            "refinement": file_handler.load_json(session_id, "refinement.json"),
            "evaluation": file_handler.load_json(session_id, "evaluation.json"),
        }, indent=2),
        file_name=f"{session_id}-export.json",
        mime="application/json",
    )

    st.subheader("Stage log")
    events = storage.get_events(session_id, limit=60)
    if events:
        st.dataframe(events, use_container_width=True, hide_index=True)
    else:
        st.caption("No events recorded for this session.")
