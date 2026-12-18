"""Shared Streamlit UI helpers: theme, session picker, code panels, cards."""

from __future__ import annotations

import streamlit as st

import config
from backend import binary_upload, storage
from utils import file_handler

CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Space+Grotesk:wght@400;500;600;700&family=Inter:wght@400;500;600&family=JetBrains+Mono:wght@400;500;600;700&display=swap');

/* ============================================================
   BLACKBOX design system (shared with the React console):
   near-black base, one sharp amber signal, mono instrument labels,
   2px corners, corner brackets, LED indicators.
   ============================================================ */
:root {
    --bg: #0a0b0f; --bg-elevated: #0f1117; --bg-card: #13151c; --bg-inset: #07080b;
    --fg: #e6e8ee; --fg-muted: #8a8f9c; --fg-dim: #5a5f6b;
    --accent: #f5a524; --accent-bright: #ffc25a; --accent-glow: rgba(245,165,36,.35);
    --accent-dim: rgba(245,165,36,.12); --accent-soft: rgba(245,165,36,.75);
    --success: #3dd68c; --danger: #ff4d5a; --info: #4ea8ff;
    --border: rgba(255,255,255,.08); --border-strong: rgba(255,255,255,.16); --border-accent: rgba(245,165,36,.5);
    --font-display: 'Space Grotesk', system-ui, sans-serif;
    --font-sans: 'Inter', system-ui, sans-serif;
    --font-mono: 'JetBrains Mono', ui-monospace, Consolas, monospace;
    --radius: 2px;
}

/* ---- canvas: dark base + amber grid + vignette ---- */
.stApp {
    background:
        radial-gradient(ellipse 820px 520px at 50% 0%, rgba(245,165,36,.08), transparent 65%),
        linear-gradient(rgba(245,165,36,.04) 1px, transparent 1px) 0 0 / 48px 48px,
        linear-gradient(90deg, rgba(245,165,36,.04) 1px, transparent 1px) 0 0 / 48px 48px,
        var(--bg);
    background-attachment: fixed;
    color: var(--fg); font-family: var(--font-sans);
}
.stApp::after {content: ""; position: fixed; inset: 0; pointer-events: none; z-index: 0;
    background: radial-gradient(ellipse at center, transparent 45%, rgba(0,0,0,.6) 100%);}
html, body, [class*="css"] {font-family: var(--font-sans);}
.block-container {padding-top: 4.5rem; padding-bottom: 3rem; max-width: 1250px; position: relative; z-index: 1;}
header[data-testid="stHeader"] {background: rgba(10,11,15,.86); backdrop-filter: blur(8px); border-bottom: 1px solid var(--border);}
h1, h2, h3, h4 {font-family: var(--font-display) !important; letter-spacing: -0.02em; color: var(--fg); font-weight: 600;}
h3 {font-size: 1.15rem !important;}
p, li, label, .stMarkdown {color: var(--fg);}
[data-testid="stCaptionContainer"], .stCaption {color: var(--fg-muted) !important;}
hr {border-color: var(--border) !important;}
code, pre, kbd {font-family: var(--font-mono) !important;}
:not(pre) > code {background: var(--accent-dim); color: var(--accent-bright); border-radius: var(--radius); padding: 1px 5px;}
a {color: var(--accent);} a:hover {color: var(--accent-bright);}
::selection {background: var(--accent-dim); color: var(--accent-bright);}
::-webkit-scrollbar {width: 8px; height: 8px;} ::-webkit-scrollbar-track {background: var(--bg-inset);}
::-webkit-scrollbar-thumb {background: var(--border-strong);} ::-webkit-scrollbar-thumb:hover {background: var(--fg-dim);}

/* ---- mono label / LED / bracket primitives ---- */
.bb-label-mono {font-family: var(--font-mono); font-size: 10px; letter-spacing: .18em; text-transform: uppercase; color: var(--fg-muted);}
.bb-led {display: inline-block; width: 6px; height: 6px; border-radius: 50%; background: var(--accent); color: var(--accent);
    box-shadow: 0 0 6px currentColor; animation: bbPulse 1.6s ease-in-out infinite; vertical-align: middle;}
.bb-led.ok {background: var(--success); color: var(--success); animation: none;}
.bb-led.warn {background: var(--accent); color: var(--accent);} .bb-led.off {background: var(--fg-dim); color: var(--fg-dim); animation: none; box-shadow: none;}
@keyframes bbPulse {0%,100% {opacity: 1;} 50% {opacity: .3;}}
.bb-bracket {position: relative;}
.bb-bracket::before, .bb-bracket::after, .bb-bracket > .bb-b-bl, .bb-bracket > .bb-b-br {
    content: ""; position: absolute; width: 12px; height: 12px; border: 0 solid var(--accent); pointer-events: none;}
.bb-bracket::before {top: -1px; left: -1px; border-top-width: 1px; border-left-width: 1px;}
.bb-bracket::after {top: -1px; right: -1px; border-top-width: 1px; border-right-width: 1px;}
.bb-bracket > .bb-b-bl {bottom: -1px; left: -1px; border-bottom-width: 1px; border-left-width: 1px;}
.bb-bracket > .bb-b-br {bottom: -1px; right: -1px; border-bottom-width: 1px; border-right-width: 1px;}

/* ---- page header (hero) ---- */
.bb-eyebrow {display: flex; align-items: center; gap: 12px; margin: 4px 0 18px 0;}
.bb-eyebrow .rule {height: 1px; width: 80px; background: var(--border-strong);}
.bb-hero-sub {color: var(--fg-muted); font-size: 15px; line-height: 1.65; max-width: 62ch; margin: 2px 0 22px 0;}

/* ---- top status strip ---- */
.bb-strip {display: flex; flex-wrap: wrap; align-items: center; gap: 10px 18px; padding: 8px 0 10px 0; margin: -1.2rem 0 1.2rem 0;
    border-bottom: 1px solid var(--border); font-family: var(--font-mono); font-size: 10px; letter-spacing: .16em; text-transform: uppercase; color: var(--fg-muted);}
.bb-strip b {color: var(--accent); font-weight: 600;} .bb-strip .sep {width: 1px; height: 12px; background: var(--border-strong);}
.bb-strip .grow {flex: 1;} .bb-strip .val {color: var(--fg);}

/* ---- stat cards / panels ---- */
.bb-card {position: relative; background: var(--bg-card); border: 1px solid var(--border); border-radius: var(--radius);
    padding: 16px 18px; height: 100%;}
.bb-card::before, .bb-card::after {content: ""; position: absolute; width: 10px; height: 10px; border: 0 solid var(--accent); pointer-events: none;}
.bb-card::before {top: -1px; left: -1px; border-top-width: 1px; border-left-width: 1px;}
.bb-card::after {bottom: -1px; right: -1px; border-bottom-width: 1px; border-right-width: 1px;}
.bb-card .bb-label {font-family: var(--font-mono); color: var(--fg-muted); font-size: 10px; text-transform: uppercase; letter-spacing: .18em;}
.bb-card .bb-value {font-family: var(--font-display); color: var(--fg); font-size: 1.85rem; font-weight: 600; margin-top: 8px; letter-spacing: -0.03em;}
.bb-card .bb-hint {font-family: var(--font-mono); color: var(--fg-dim); font-size: 10px; letter-spacing: .06em; margin-top: 4px;}
.bb-tag {display: inline-block; padding: 2px 8px; border-radius: var(--radius); font-family: var(--font-mono); font-size: 10px; letter-spacing: .12em;
    text-transform: uppercase; border: 1px solid var(--border-strong); color: var(--fg-muted); background: var(--bg-inset); margin-right: 6px;}
.bb-ok {color: var(--success);} .bb-bad {color: var(--danger);} .bb-warn {color: var(--accent);}

/* ---- sidebar: the console's section rail ---- */
section[data-testid="stSidebar"] {background: var(--bg-elevated); border-right: 1px solid var(--border);}
section[data-testid="stSidebar"] > div {padding-top: 1rem;}
.bb-brand {display: flex; align-items: center; gap: 12px; padding: 4px 0 2px 0;}
.bb-brand .mark {width: 26px; height: 26px; border: 1px solid var(--border-accent); position: relative; flex: 0 0 auto;}
.bb-brand .mark::after {content: ""; position: absolute; inset: 7px; background: var(--accent); box-shadow: 0 0 10px var(--accent-glow);}
.bb-brand .name {font-family: var(--font-display); font-weight: 700; letter-spacing: .14em; font-size: 14px; color: var(--fg); line-height: 1.1;}
.bb-brand .tag {font-family: var(--font-mono); font-size: 8px; letter-spacing: .22em; color: var(--fg-dim); text-transform: uppercase;}
.bb-side-title {font-family: var(--font-mono); font-size: 10px; letter-spacing: .2em; color: var(--fg-muted); text-transform: uppercase; margin: 6px 0 4px 0;}
section[data-testid="stSidebar"] [role="radiogroup"] {display: flex; flex-direction: column; align-items: stretch; gap: 0; width: 100%; counter-reset: bbnav;}
section[data-testid="stSidebar"] [role="radiogroup"] label {
    display: flex; align-items: center; width: 100%; margin: 0; padding: 11px 10px 11px 12px; border-left: 2px solid transparent;
    border-bottom: 1px solid var(--border); border-radius: 0; background: transparent; cursor: pointer;
    transition: background .12s ease, border-color .12s ease; counter-increment: bbnav;}
section[data-testid="stSidebar"] [role="radiogroup"] label > div {flex: 1 1 auto; width: auto; margin: 0;}
section[data-testid="stSidebar"] [role="radiogroup"] label > div > div:first-child {display: none;}
section[data-testid="stSidebar"] [role="radiogroup"] label::before {
    content: counter(bbnav, decimal-leading-zero); font-family: var(--font-mono); font-size: 10px; color: var(--fg-dim); margin-right: 12px; flex: 0 0 auto;}
section[data-testid="stSidebar"] [role="radiogroup"] label p {font-family: var(--font-mono) !important; font-size: 11px !important; letter-spacing: .14em; text-transform: uppercase; color: var(--fg-muted); margin: 0;}
section[data-testid="stSidebar"] [role="radiogroup"] label:hover {background: rgba(255,255,255,.03);}
section[data-testid="stSidebar"] [role="radiogroup"] label:has(input:checked) {background: var(--accent-dim); border-left-color: var(--accent);}
section[data-testid="stSidebar"] [role="radiogroup"] label:has(input:checked) p,
section[data-testid="stSidebar"] [role="radiogroup"] label:has(input:checked)::before {color: var(--accent);}

/* ---- buttons: sharp, mono, amber primary ---- */
.stButton > button, .stDownloadButton > button, [data-testid="stBaseButton-secondary"], [data-testid="stBaseButton-primary"] {
    border-radius: var(--radius) !important; font-family: var(--font-mono) !important; font-size: 11px !important; letter-spacing: .14em;
    text-transform: uppercase; font-weight: 600; transition: all .15s ease;}
.stButton > button[kind="secondary"], .stDownloadButton > button, [data-testid="stBaseButton-secondary"] {
    background: var(--bg-card); border: 1px solid var(--border-strong); color: var(--fg-muted);}
.stButton > button[kind="secondary"]:hover, .stDownloadButton > button:hover, [data-testid="stBaseButton-secondary"]:hover {
    border-color: var(--accent); color: var(--accent); background: var(--accent-dim);}
.stButton > button[kind="primary"], [data-testid="stBaseButton-primary"] {
    background: var(--accent); border: 1px solid var(--accent); color: #14100a;}
.stButton > button[kind="primary"]:hover, [data-testid="stBaseButton-primary"]:hover {
    background: var(--accent-bright); border-color: var(--accent-bright); color: #14100a; box-shadow: 0 0 18px var(--accent-glow);}

/* ---- inputs ---- */
[data-baseweb="select"] > div, [data-baseweb="input"], [data-baseweb="textarea"], .stTextInput input, .stNumberInput input, .stTextArea textarea {
    background: var(--bg-inset) !important; border-radius: var(--radius) !important; border-color: var(--border) !important; font-family: var(--font-mono);}
[data-baseweb="select"] > div:hover, [data-baseweb="input"]:focus-within, [data-baseweb="textarea"]:focus-within {border-color: var(--border-accent) !important;}
[data-testid="stWidgetLabel"] p, .stSelectbox label p, .stTextInput label p {font-family: var(--font-mono) !important; font-size: 10px !important; letter-spacing: .16em; text-transform: uppercase; color: var(--fg-muted) !important;}
.stCheckbox label span {font-size: 13px;} [data-baseweb="checkbox"] > div:first-child {border-radius: var(--radius);}

/* ---- upload dropzone ---- */
[data-testid="stFileUploaderDropzone"] {background: var(--bg-inset); border: 1px dashed var(--border-strong); border-radius: var(--radius);}
[data-testid="stFileUploaderDropzone"]:hover {border-color: var(--accent);}

/* ---- expanders / tabs / alerts / metrics / tables ---- */
[data-testid="stExpander"] {background: var(--bg-card); border: 1px solid var(--border); border-radius: var(--radius);}
[data-testid="stExpander"] summary {font-family: var(--font-mono); font-size: 11px; letter-spacing: .08em;}
[data-testid="stExpander"] summary:hover {color: var(--accent);}
.stTabs [data-baseweb="tab-list"] {gap: 0; border-bottom: 1px solid var(--border);}
.stTabs [data-baseweb="tab"] {font-family: var(--font-mono); font-size: 11px; letter-spacing: .14em; text-transform: uppercase; color: var(--fg-muted); border-radius: 0;}
.stTabs [aria-selected="true"] {color: var(--accent) !important;} .stTabs [data-baseweb="tab-highlight"] {background: var(--accent) !important;}
[data-testid="stAlert"], [data-testid="stAlertContainer"] {border-radius: var(--radius) !important; background: var(--bg-card) !important; color: var(--fg) !important;}
[data-testid="stAlert"] {border: 1px solid var(--border); border-left: 2px solid var(--accent);}
[data-testid="stAlert"]:has([data-testid="stAlertContentSuccess"]) {border-left-color: var(--success);}
[data-testid="stAlert"]:has([data-testid="stAlertContentError"]) {border-left-color: var(--danger);}
[data-testid="stMetric"] {background: var(--bg-card); border: 1px solid var(--border); border-radius: var(--radius); padding: 12px 14px;}
[data-testid="stMetricLabel"] p {font-family: var(--font-mono) !important; font-size: 10px !important; letter-spacing: .16em; text-transform: uppercase; color: var(--fg-muted) !important;}
[data-testid="stMetricValue"] {font-family: var(--font-display); letter-spacing: -0.03em;}
[data-testid="stDataFrame"], [data-testid="stCode"], .stCodeBlock {border: 1px solid var(--border); border-radius: var(--radius);}
[data-testid="stProgress"] > div > div > div {background: var(--accent) !important;}
[data-testid="stChatMessage"] {background: var(--bg-card); border: 1px solid var(--border); border-radius: var(--radius);}
[data-testid="stToast"] {border-radius: var(--radius); border: 1px solid var(--border-accent);}
iframe[title="st.iframe"], iframe {color-scheme: normal;}
</style>
"""


def inject_theme() -> None:
    st.markdown(CSS, unsafe_allow_html=True)


# page order drives the "SEC-0n" labels; app.py registers it
PAGE_ORDER: list[str] = []


def set_page_order(names: list[str]) -> None:
    PAGE_ORDER[:] = names


def brand() -> None:
    st.markdown(
        '<div class="bb-brand"><span class="mark"></span><div><div class="name">BLACKBOX</div>'
        '<div class="tag">Reverse engineering lab</div></div></div>',
        unsafe_allow_html=True,
    )


def side_title(text: str) -> None:
    st.markdown(f'<div class="bb-side-title">{text}</div>', unsafe_allow_html=True)


def status_strip(session: dict | None, llm_ready: bool) -> None:
    """Breadcrumb bar above every page, like the console's session header."""
    parts = ['<b>BLACKBOX</b>']
    if session:
        parts += [
            f'<span class="sep"></span><span>SESSION <span class="val">{session["session_id"][-8:].upper()}</span></span>',
            f'<span class="sep"></span><span class="val">{session["filename"]}</span>',
            f'<span class="sep"></span><span>{session["file_format"] or "—"}</span>',
        ]
    else:
        parts.append('<span class="sep"></span><span>NO SESSION</span>')
    led = "ok" if llm_ready else "warn"
    mode = "LLM / LIVE" if llm_ready else "ENGINE / OFFLINE"
    parts.append(f'<span class="grow"></span><span><span class="bb-led {led}"></span>&nbsp; {mode}</span>')
    st.markdown(f'<div class="bb-strip">{"".join(parts)}</div>', unsafe_allow_html=True)


def hero(title: str, subtitle: str, flap: list[str] | None = None, colors: list[str] | None = None) -> None:
    """Page header: SEC label, split-flap title, muted subtitle.

    ``flap`` overrides the rows of tiles (used by the dashboard's "Open the box."); otherwise the
    page title is wrapped into rows of tiles.
    """
    from frontend.splitflap import split_flap, wrap_title

    page = st.session_state.get("nav", "")
    num = (PAGE_ORDER.index(page) + 1) if page in PAGE_ORDER else 1
    st.markdown(
        f'<div class="bb-eyebrow"><span class="bb-led"></span>'
        f'<span class="bb-label-mono">SEC-{num:02d} / {(page or "overview").upper()}</span>'
        f'<span class="rule"></span><span class="bb-label-mono">LIVE SESSION</span></div>',
        unsafe_allow_html=True,
    )
    if flap:
        split_flap(flap, colors=colors, font_size=84, flips_per_char=8)
    else:
        split_flap(wrap_title(title, 24), font_size=40, flips_per_char=6, stagger=0.04, line_delay=250)
    st.markdown(f'<div class="bb-hero-sub">{subtitle}</div>', unsafe_allow_html=True)


def cards(items: list[tuple[str, str, str]]) -> None:
    """items = [(label, value, hint), ...] rendered as a responsive row."""
    columns = st.columns(len(items))
    for column, (label, value, hint) in zip(columns, items):
        with column:
            st.markdown(
                f'<div class="bb-card"><div class="bb-label">{label}</div>'
                f'<div class="bb-value">{value}</div><div class="bb-hint">{hint}</div></div>',
                unsafe_allow_html=True,
            )
    st.write("")


def tags(items: list[str]) -> None:
    st.markdown(" ".join(f'<span class="bb-tag">{i}</span>' for i in items), unsafe_allow_html=True)


def code_panel(title: str, code: str, language: str = "c", height: int | None = None) -> None:
    st.markdown(f'<div class="bb-label-mono" style="margin:8px 0 4px">{title}</div>', unsafe_allow_html=True)
    st.code(code or "(empty)", language=language, line_numbers=True, height=height or 360)


# ------------------------------------------------------------------ sessions
def active_session() -> str | None:
    return st.session_state.get("session_id")


def set_active_session(session_id: str) -> None:
    st.session_state["session_id"] = session_id


def session_label(session: dict) -> str:
    status = session.get("status", "uploaded")
    return f"{session.get('filename', '?')} · {session.get('session_id', '')[-6:]} · {status}"


def session_choices() -> dict[str, str]:
    choices = {session_label(s): s["session_id"] for s in storage.list_sessions(limit=60)}
    # bundled samples are always offered so a fresh install can demo immediately
    for path in binary_upload.sample_binaries():
        label = f"sample:{path.name} (start new session)"
        choices.setdefault(label, f"sample:{path.name}")
    return choices


def select_session() -> str:
    """Ensure an active session exists; render a picker when not."""
    if not st.session_state.get("session_id"):
        st.info("No analysis session selected. Upload a binary, or start from a bundled sample.")
        options = session_choices()
        labels = list(options)
        choice = st.selectbox("Choose a session", labels, key="session_pick")
        if st.button("Use this session", type="primary"):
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
        st.stop()
    return st.session_state["session_id"]


def session_meta(session_id: str) -> dict:
    return file_handler.load_json(session_id, "meta.json", {}) or {}


def load(session_id: str, name: str, default=None):
    return file_handler.load_json(session_id, name, default)


def download_row(filename: str, content: str, mime: str = "text/plain", label: str = "Download") -> None:
    st.download_button(label, content, file_name=filename, mime=mime, use_container_width=True)


def provider_banner() -> None:
    from backend.llm_client import get_client

    status = get_client().status()
    if status["ready"]:
        st.success(f"LLM active: {status['provider']} ({status['model']}).", icon="🤖")
    else:
        st.warning(
            f"Offline mode: {status['reason']} The deterministic engine is used instead; "
            "all features still work.",
            icon="🧩",
        )


def upload_panel() -> None:
    """Upload → analyse → reconstruct, available above every page."""
    from backend import code_reconstructor, function_extractor, ghidra_analyzer

    expanded = not st.session_state.get("session_id")
    with st.expander("Upload a binary — analyse & reconstruct automatically", expanded=expanded):
        st.caption(
            "Pick any compiled program (.exe, .elf, .dll, .out, .bin). It is validated by magic "
            "bytes, stored read-only and analysed statically — it is never executed. Uploading "
            "creates a new session, becomes the active one and reconstructs its functions, "
            "wherever you are in the app."
        )
        uploaded = st.file_uploader(
            "Binary to reconstruct",
            type=["exe", "elf", "dll", "out", "bin"],
            key="global_upload",
            help=f"Maximum {config.MAX_UPLOAD_MB} MB. Scripts and non-executable files are rejected.",
        )
        every = st.checkbox(
            "Reconstruct every recoverable function",
            value=True,
            key="global_upload_all",
            help="Otherwise only the first three logic functions are rewritten.",
        )
        if uploaded is None:
            return
        data = uploaded.getvalue()
        st.caption(f"**{uploaded.name}** · {file_handler.human_size(len(data))}")
        if not st.button("Upload, analyse & reconstruct", type="primary", key="global_upload_run"):
            return

        result = binary_upload.upload_binary(uploaded.name, data)
        if not result.ok:
            st.error(f"Rejected: {result.error}")
            return
        with st.spinner("Running static analysis…"):
            try:
                analysis = ghidra_analyzer.analyze(result.session_id)
            except RuntimeError as exc:
                st.error(f"Analysis failed: {exc}")
                return
        names = None
        if not every:
            usable = [fn["name"] for fn in function_extractor.selectable(result.session_id)
                      if fn.get("name") != "main"][:3]
            names = usable or None
        with st.spinner("Reconstructing the recovered functions…"):
            items = code_reconstructor.reconstruct_session(result.session_id, names)
        set_active_session(result.session_id)
        info = function_extractor.breakdown(result.session_id)
        engine = analysis.get("engine", "unknown")
        if info["disassembly"]:
            # objdump output is machine code, not pseudo-C. Never fabricate C for it.
            st.session_state["upload_result"] = {
                "level": "warning",
                "session_id": result.session_id,
                "message": (
                    f"**{result.filename}** · {analysis.get('function_count', 0)} functions via "
                    f"`{engine}`. This binary could only be disassembled, so there is no "
                    "decompiled pseudo-C to rewrite and nothing was invented. Install Ghidra "
                    "and set `GHIDRA_HOME` (see README) to reconstruct its functions."
                ),
            }
        else:
            recovered = [item for item in items if item.get("code")]
            pairs = ", ".join(f"{i['original_name']} → {i['recovered_name']}" for i in recovered)
            skipped = (
                f" {len(info['stubs'])} compiler/library stub(s) skipped — they are not program logic."
                if info["stubs"] else ""
            )
            st.session_state["upload_result"] = {
                "level": "success",
                "session_id": result.session_id,
                "message": (
                    f"**{result.filename}** · {analysis.get('function_count', 0)} functions via "
                    f"`{engine}` · reconstructed {len(recovered)} of {len(info['logic'])} program "
                    f"function(s){': ' + pairs if pairs else '.'}{skipped}"
                ),
            }
        st.rerun()


def render_upload_result() -> None:
    """Render the outcome of the last upload (already persisted in the session)."""
    from backend import code_reconstructor

    result = st.session_state.pop("upload_result", None)
    if not result:
        return
    renderer = {"warning": st.warning, "error": st.error}.get(result.get("level"), st.success)
    renderer(result["message"])

    items = code_reconstructor.get_recovered(result.get("session_id", ""))
    items = [item for item in items if item.get("code")]
    if not items:
        return
    with st.expander(f"Reconstructed code — {len(items)} function(s)", expanded=len(items) <= 2):
        for item in items:
            st.markdown(f"**{item['recovered_name']}** ← `{item['original_name']}` · "
                        f"engine `{item.get('engine', '')}`")
            st.code(item.get("code", ""), language="c", line_numbers=True)
            if item.get("summary"):
                st.caption(item["summary"])
        if st.button("Open AI Code Reconstruction", key="upload_open_reconstruction"):
            st.session_state["nav_request"] = "AI Code Reconstruction"
            st.rerun()


def require_step(session_id: str, filename: str, message: str, page: str) -> bool:
    if not load(session_id, filename):
        st.warning(message)
        if st.button(f"Go to {page}", type="primary"):
            st.session_state["nav_request"] = page
            st.rerun()
        return False
    return True


MAX_FUNCTIONS = config.MAX_FUNCTIONS_PER_RUN