"""Module 8 - black-box API probing view."""

from __future__ import annotations

import json

import streamlit as st

import config
from backend import api_probe, storage
from frontend.common import cards, hero, provider_banner
from utils import file_handler


def render() -> None:
    hero(
        "Black-box API testing",
        "Only inputs and outputs are visible. The probe sends boundary inputs, records responses, "
        "induces hidden thresholds and validates the hypothesis on held-out inputs.",
    )
    provider_banner()

    st.subheader("Mock API")
    st.caption(
        "Start it in a second terminal: `python mock_api/server.py` "
        f"(default {config.MOCK_API_URL}). Only this bundled API is probed."
    )
    base_url = st.text_input("API base URL", config.MOCK_API_URL)
    ok, message = api_probe.check_api(base_url)
    st.success(message) if ok else st.error(message)

    endpoint = st.selectbox("Endpoint", list(api_probe.ENDPOINT_SPECS), format_func=lambda e: f"{e} — {api_probe.ENDPOINT_SPECS[e]['description']}")
    spec = api_probe.ENDPOINT_SPECS[endpoint]
    st.caption("Parameters: " + ", ".join(p["name"] for p in spec["params"])
               + f" · response field analysed: `{spec['target']}`")
    use_llm = st.checkbox("Let the LLM propose extra probes and write the hypothesis", value=True)

    session_id = st.session_state.get("session_id") or "api-probe"
    if st.button("🔎 Probe the API", type="primary"):
        with st.spinner("Sending probes and inducing rules…"):
            try:
                result = api_probe.probe_api(base_url, endpoint, use_llm=use_llm)
            except api_probe.ProbeAPIError as exc:
                st.error(str(exc))
            else:
                st.session_state["api_result"] = result
                file_handler.save_json(session_id, "api_probe.json", result)
                storage.log_event(session_id, "api-probe",
                                 f"{endpoint}: {result['requests']} requests, validated={result['validated']}")
                st.rerun()

    result = st.session_state.get("api_result")
    if not result:
        return

    model = result["model"]
    cards([
        ("Requests sent", str(result["requests"]), "one-factor-at-a-time + grid"),
        ("Thresholds found", str(len(model["thresholds"])), ", ".join(
            f"{k}: {v}" for k, v in model["thresholds"].items()) or "none"),
        ("Model fit (R²)", str(model["r_squared"]), "piecewise-linear induction"),
        ("Holdout accuracy", f"{model['holdout']['accuracy_percent']}%",
         f"{model['holdout']['correct']}/{model['holdout']['cases']} unseen inputs"),
    ])

    st.subheader("Inferred hypothesis")
    st.markdown(result["hypothesis"])
    if result.get("llm_hypothesis"):
        st.markdown("**LLM hypothesis (not numerically validated):**")
        st.write(result["llm_hypothesis"])
    if model["holdout"]["examples"]:
        st.markdown("**Validation examples**")
        st.dataframe(
            [{
                "input": json.dumps(e["input"]),
                "actual": e["actual"],
                "predicted": e["predicted"],
                "correct": "✅" if e["correct"] else "❌",
            } for e in model["holdout"]["examples"]],
            use_container_width=True, hide_index=True,
        )

    st.subheader("Observed request/response pairs")
    st.dataframe(
        [{
            "input": json.dumps(row["input"]),
            "response": json.dumps(row["response"])[:160],
        } for row in result["rows"]],
        use_container_width=True, hide_index=True, height=320,
    )
    st.download_button(
        "Download probing report (JSON)",
        json.dumps(result, indent=2),
        file_name=f"{endpoint.strip('/').replace('/', '-')}-probe.json",
        mime="application/json",
    )
    st.caption(result["note"])
