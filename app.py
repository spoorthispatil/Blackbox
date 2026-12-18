"""Black-Box Reverse Engineering using Generative AI - Streamlit application.

Run with:  streamlit run app.py
"""

from __future__ import annotations

import streamlit as st

from backend import binary_upload, storage
from frontend import (analysis, api_testing, chatbot, dashboard, evaluation, history,
                      reconstruction, refinement, settings, summaries, testing, upload)
from frontend.common import (active_session, brand, inject_theme, render_upload_result, session_choices,
                             set_active_session, set_page_order, side_title, status_strip, upload_panel)

st.set_page_config(
    page_title="Black-Box Reverse Engineering · GenAI",
    page_icon="◼",
    layout="wide",
    initial_sidebar_state="expanded",
)

PAGES = {
    "Dashboard": dashboard.render,
    "Upload Binary": upload.render,
    "Ghidra Analysis": analysis.render,
    "AI Code Reconstruction": reconstruction.render,
    "Function Summaries": summaries.render,
    "Probe & Testing": testing.render,
    "AI Refinement": refinement.render,
    "Black-Box API Testing": api_testing.render,
    "Ask AI": chatbot.render,
    "Evaluation": evaluation.render,
    "Analysis History": history.render,
    "Settings": settings.render,
}


def main() -> None:
    set_page_order(list(PAGES))
    inject_theme()
    storage.init_db()

    with st.sidebar:
        brand()
        st.divider()
        side_title("Specimen")

        options = session_choices()
        current = active_session()
        if current and storage.get_session(current) is None:
            # the session was deleted or the storage directory was reset
            st.session_state.pop("session_id", None)
            current = None
        labels = ["— none —", *options]
        current_label = next((label for label, sid in options.items() if sid == current), "— none —")
        # A page can open a session (dashboard, history, upload).  A selectbox keeps its
        # own widget value, so mirror the active session here instead of only passing
        # ``index``; otherwise the sidebar keeps showing "— none —" after opening one.
        stored = st.session_state.get("nav_session")
        if stored not in labels or (current is not None and stored != current_label):
            st.session_state["nav_session"] = current_label
        choice = st.selectbox("Analysis session", labels, index=labels.index(current_label), key="nav_session")
        if choice != "— none —" and options.get(choice) != current:
            value = options[choice]
            if value.startswith("sample:"):
                result = binary_upload.load_sample(value.split(":", 1)[1])
                if result.ok:
                    set_active_session(result.session_id)
                    st.rerun()
                st.error(result.error)
            else:
                set_active_session(value)
                st.rerun()

        st.divider()
        side_title("Sections")
        # Pages cannot assign to the radio's own key after it is instantiated, so they
        # queue a request here and the navigation is applied before the widget exists.
        requested = st.session_state.pop("nav_request", None)
        if requested in PAGES:
            st.session_state["nav"] = requested
        page = st.radio("Navigate", list(PAGES), key="nav", label_visibility="collapsed")
        st.divider()
        session = storage.get_session(current) if current else None
        if session:
            st.caption(f"**{session['filename']}**")
            st.caption(f"{session['file_format']} · {session['architecture'] or 'arch n/a'}")
            st.caption(f"status: `{session['status']}`")
            st.caption(f"session: `{session['session_id']}`")
        else:
            st.caption("No session selected.")

    # Every page can start a new analysis without leaving it, and the result is
    # shown in place so the reconstruction is visible wherever the upload happened.
    from backend.llm_client import get_client

    status_strip(session, bool(get_client().status().get("ready")))
    upload_panel()
    render_upload_result()

    PAGES[page]()


if __name__ == "__main__":
    main()