"""Shared custom styles for the scientific, light SecureMed interface."""

import streamlit as st


def apply_theme() -> None:
    """Apply layout refinements on top of Streamlit's configured light theme."""
    st.markdown(
        """
        <style>
        :root {
            --page: #FFFFFF;
            --surface: #F8FAFC;
            --primary: #2563EB;
            --text: #1E293B;
            --muted: #64748B;
            --border: #E2E8F0;
            --success: #15803D;
            --error: #B91C1C;
        }
        html, body, [data-testid="stAppViewContainer"], .stApp {
            background: var(--page);
            color: var(--text);
            font-family: Inter, ui-sans-serif, system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
        }
        [data-testid="stHeader"] { background: var(--page); }
        section[data-testid="stSidebar"] {
            width: 260px !important;
            min-width: 260px !important;
            background: var(--surface);
            border-right: 1px solid var(--border);
        }
        section[data-testid="stSidebar"] > div:first-child {
            width: 260px !important;
            padding-top: 1.1rem;
        }
        [data-testid="stSidebar"] [data-testid="stVerticalBlock"] { gap: .45rem; }
        .block-container { max-width: 1440px; padding: 1rem 1.75rem .8rem; }
        h1, h2, h3, p, label { color: var(--text); }
        h1 { font-size: 1.75rem !important; line-height: 1.25 !important; font-weight: 650 !important; }
        h2 { font-size: 1.08rem !important; line-height: 1.35 !important; font-weight: 620 !important; }
        h3 { font-size: .98rem !important; line-height: 1.35 !important; font-weight: 600 !important; }
        [data-testid="stCaptionContainer"] { color: var(--muted); }
        .sidebar-brand { padding: .25rem .25rem .8rem; border-bottom: 1px solid var(--border); }
        .sidebar-brand strong { display: block; color: var(--text); font-size: 1rem; font-weight: 650; }
        .sidebar-brand span { color: var(--muted); font-size: .84rem; }
        .sidebar-section { margin: .55rem .25rem .15rem; color: var(--muted); font-size: .76rem; font-weight: 600; }
        [data-testid="stSidebar"] div.stButton > button {
            min-height: 2.05rem;
            padding: .35rem .65rem;
            text-align: left;
            border-radius: 6px;
            font-size: .88rem;
        }
        div.stButton > button {
            min-height: 2.25rem;
            padding: .4rem .8rem;
            border: 1px solid var(--border);
            border-radius: 6px;
            color: var(--text);
            background: var(--page);
            font-size: .9rem;
            font-weight: 550;
        }
        div.stButton > button:hover { border-color: var(--primary); color: var(--primary); }
        div.stButton > button[kind="primary"] {
            color: #FFFFFF;
            background: var(--primary);
            border-color: var(--primary);
        }
        div[data-testid="stButton"] > button[data-testid="baseButton-primary"] {
            color: #FFFFFF !important;
        }
        div.stButton > button:disabled { color: var(--muted); background: var(--surface); }
        .stage-objective { color: var(--muted); margin: -.35rem 0 .1rem; }
        .implementation-note {
            margin: .3rem 0 .5rem;
            padding-left: .65rem;
            border-left: 2px solid var(--border);
            color: var(--muted);
            font-size: .82rem;
        }
        .section-heading { margin: .55rem 0 .3rem; }
        .section-heading h2 { margin: 0; }
        .section-heading p { margin: .16rem 0 0; color: var(--muted); font-size: .84rem; }
        .actor-node {
            min-height: 74px;
            padding: .7rem .8rem;
            border: 1px solid var(--border);
            border-radius: 6px;
            background: var(--page);
        }
        .actor-node strong { display: block; margin-bottom: .15rem; font-size: .92rem; }
        .actor-node span { color: var(--muted); font-size: .82rem; }
        .process-step {
            padding: .55rem .65rem;
            border: 1px solid var(--border);
            border-radius: 6px;
            background: var(--surface);
            text-align: center;
            font-size: .86rem;
            line-height: 1.35;
        }
        .process-arrow { padding-top: .35rem; color: var(--muted); text-align: center; }
        .threat-note {
            margin-top: .55rem;
            padding: .55rem .7rem;
            border-top: 1px solid var(--border);
            color: var(--muted);
            font-size: .84rem;
        }
        .result-placeholder {
            padding: .7rem .8rem;
            border: 1px solid var(--border);
            border-radius: 6px;
            color: var(--muted);
            font-size: .86rem;
        }
        .result-placeholder strong { display: block; margin-bottom: .2rem; color: var(--text); }
        .result-success { color: var(--success); }
        .result-error { color: var(--error); }
        [data-testid="stProgressBar"] > div > div { background: var(--primary); }
        [data-testid="stMetric"] {
            padding: .65rem .75rem;
            border: 1px solid var(--border);
            border-radius: 6px;
            background: var(--page);
        }
        [data-testid="stDataFrame"] { border: 1px solid var(--border); border-radius: 6px; }
        hr { border-color: var(--border); }
        </style>
        """,
        unsafe_allow_html=True,
    )
