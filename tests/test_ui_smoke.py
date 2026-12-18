"""Smoke test: every Streamlit page renders without raising an exception."""

from __future__ import annotations

from pathlib import Path

import pytest

pytest.importorskip("streamlit")
from streamlit.testing.v1 import AppTest  # noqa: E402

APP = str(Path(__file__).resolve().parent.parent / "app.py")

PAGES = [
    "Dashboard",
    "Upload Binary",
    "Ghidra Analysis",
    "AI Code Reconstruction",
    "Function Summaries",
    "Probe & Testing",
    "AI Refinement",
    "Black-Box API Testing",
    "Ask AI",
    "Evaluation",
    "Analysis History",
    "Settings",
]


def test_all_pages_render():
    app = AppTest.from_file(APP, default_timeout=60).run()
    assert not app.exception, app.exception
    for page in PAGES:
        app.sidebar.radio(key="nav").set_value(page).run()
        assert not app.exception, f"{page}: {app.exception}"
        assert app.sidebar.radio(key="nav").value == page


def test_dashboard_open_session_keeps_sidebar_in_sync(billing_session):
    """Opening a session from the dashboard must actually select it and show it."""
    app = AppTest.from_file(APP, default_timeout=120).run()
    assert not app.exception, app.exception

    picker = app.selectbox(key="dashboard_open")
    label = next(option for option in picker.options if option.endswith(billing_session[-6:]))
    app = picker.set_value(label).run()
    open_button = next(b for b in app.button if b.label == "Open session")
    app = open_button.click().run()
    assert not app.exception, app.exception

    assert app.session_state["session_id"] == billing_session
    sidebar_choice = app.sidebar.selectbox(key="nav_session").value
    assert sidebar_choice.startswith("billing"), sidebar_choice
    assert any("Current session pipeline" == h.value for h in app.subheader)
    # the opened session stays active while navigating
    app = app.sidebar.radio(key="nav").set_value("AI Code Reconstruction").run()
    assert not app.exception, app.exception
    assert app.session_state["session_id"] == billing_session
