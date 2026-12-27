"""The look of the app: one palette, one stylesheet, one header band.

Everything that styles Streamlit's own elements lives here, so a Streamlit
upgrade that changes a class name is fixed in one file.
"""

import streamlit as st

PALETTE = {
    "primary": "#0284C7",
    "primary_dark": "#0369A1",
    "primary_soft": "#E0F2FE",
    "accent_soft": "#FEF3C7",
    "accent_text": "#92400E",
    "surface": "#F6F8FB",
    "line": "#E2E8F0",
    "text": "#0F172A",
    "muted": "#475569",
    "good": "#16A34A",
    "caution": "#D97706",
    "bad": "#DC2626",
}

MOTION = "160ms cubic-bezier(0.4, 0, 0.2, 1)"

STYLES = f"""
<style>
/* ---------- type and spacing ---------- */
.block-container {{ padding-top: 1.6rem; max-width: 1200px; }}
h1, h2, h3 {{ letter-spacing: -0.015em; }}

/* ---------- header band ---------- */
.hr-hero {{
    background: linear-gradient(120deg, #0284C7 0%, #0EA5E9 55%, #38BDF8 100%);
    color: #FFFFFF;
    border-radius: 14px;
    padding: 1.1rem 1.4rem;
    margin-bottom: 1.1rem;
    box-shadow: 0 10px 24px -14px rgba(2, 132, 199, 0.75);
}}
.hr-hero h1 {{ font-size: 1.45rem; margin: 0; color: #FFFFFF; }}
.hr-hero p {{ margin: 0.25rem 0 0 0; font-size: 0.92rem; opacity: 0.92; }}

/* ---------- tabs as pills ---------- */
.stTabs [data-baseweb="tab-list"] {{ gap: 0.35rem; border-bottom: 1px solid {PALETTE["line"]}; }}
.stTabs [data-baseweb="tab"] {{
    height: 2.4rem;
    padding: 0 1rem;
    border-radius: 8px 8px 0 0;
    transition: background {MOTION}, color {MOTION};
}}
.stTabs [data-baseweb="tab"]:hover {{ background: {PALETTE["surface"]}; }}
.stTabs [aria-selected="true"] {{ background: {PALETTE["primary_soft"]}; }}

/* ---------- buttons ---------- */
.stButton > button, .stDownloadButton > button, .stFormSubmitButton > button {{
    border-radius: 8px;
    transition: transform {MOTION}, box-shadow {MOTION}, background {MOTION};
}}
.stButton > button:hover, .stDownloadButton > button:hover,
.stFormSubmitButton > button:hover {{
    transform: translateY(-1px);
    box-shadow: 0 6px 16px -10px rgba(15, 23, 42, 0.6);
}}
.stButton > button:active, .stFormSubmitButton > button:active {{ transform: translateY(0); }}

/* ---------- cards ---------- */
.hr-cards {{ display: flex; gap: 0.7rem; flex-wrap: wrap; margin: 0.2rem 0 0.6rem 0; }}
.hr-card {{
    flex: 1 1 150px;
    background: #FFFFFF;
    border: 1px solid {PALETTE["line"]};
    border-radius: 12px;
    padding: 0.7rem 0.9rem;
    transition: transform {MOTION}, box-shadow {MOTION};
}}
.hr-card:hover {{
    transform: translateY(-2px);
    box-shadow: 0 10px 22px -16px rgba(15, 23, 42, 0.8);
}}
.hr-card .label {{
    font-size: 0.74rem;
    text-transform: uppercase;
    letter-spacing: 0.06em;
    color: {PALETTE["muted"]};
}}
.hr-card .value {{ font-size: 1.5rem; font-weight: 600; color: {PALETTE["text"]}; }}
.hr-card .note {{ font-size: 0.76rem; color: {PALETTE["muted"]}; }}

/* ---------- score bar ---------- */
.hr-bar {{
    height: 10px;
    background: {PALETTE["line"]};
    border-radius: 999px;
    overflow: hidden;
    margin: 0.1rem 0 0.9rem 0;
}}
.hr-bar > span {{
    display: block;
    height: 100%;
    border-radius: 999px;
    animation: hr-grow 700ms cubic-bezier(0.22, 1, 0.36, 1) both;
}}
@keyframes hr-grow {{ from {{ width: 0; }} }}

/* ---------- chips ---------- */
.hr-chip {{
    display: inline-block;
    padding: 0.15rem 0.6rem;
    margin: 0 0.3rem 0.35rem 0;
    border-radius: 999px;
    font-size: 0.82rem;
    line-height: 1.6;
    border: 1px solid {PALETTE["line"]};
    transition: transform {MOTION};
}}
.hr-chip:hover {{ transform: translateY(-1px); }}
.hr-chip.blue {{ background: {PALETTE["primary_soft"]}; color: #075985; }}
.hr-chip.yellow {{ background: {PALETTE["accent_soft"]}; color: {PALETTE["accent_text"]}; }}
.hr-chip.plain {{ background: {PALETTE["surface"]}; color: {PALETTE["muted"]}; }}

/* ---------- chat ---------- */
.st-key-hr-chat [data-testid="stVerticalBlock"] {{ gap: 0.25rem; }}
.hr-row {{ display: flex; width: 100%; animation: hr-rise 220ms ease-out both; }}
.hr-row.right {{ justify-content: flex-end; }}
@keyframes hr-rise {{ from {{ opacity: 0; transform: translateY(6px); }} }}
.hr-bubble {{
    max-width: 78%;
    padding: 0.5rem 0.8rem;
    border-radius: 12px;
    line-height: 1.45;
    font-size: 0.95rem;
    white-space: pre-wrap;
    overflow-wrap: anywhere;
    border: 1px solid {PALETTE["line"]};
    color: {PALETTE["text"]};
}}
.hr-bubble.question {{
    background: {PALETTE["primary_soft"]};
    border-color: #BAE6FD;
    border-top-right-radius: 3px;
}}
.hr-bubble.answer {{ background: {PALETTE["surface"]}; border-top-left-radius: 3px; }}
.hr-bubble.failed {{
    background: #FEF2F2;
    border-color: #FECACA;
    color: #991B1B;
    border-top-left-radius: 3px;
}}
.hr-note {{ font-size: 0.75rem; color: {PALETTE["muted"]}; margin: 0 0.2rem 0.3rem 0.2rem; }}

/* ---------- typing indicator ---------- */
.hr-typing span {{
    display: inline-block;
    width: 6px;
    height: 6px;
    margin-right: 3px;
    border-radius: 50%;
    background: {PALETTE["muted"]};
    animation: hr-blink 1.1s infinite ease-in-out;
}}
.hr-typing span:nth-child(2) {{ animation-delay: 0.18s; }}
.hr-typing span:nth-child(3) {{ animation-delay: 0.36s; }}
@keyframes hr-blink {{ 0%, 80%, 100% {{ opacity: 0.25; }} 40% {{ opacity: 1; }} }}

/* ---------- respect the reader ---------- */
@media (prefers-reduced-motion: reduce) {{
    * {{ animation: none !important; transition: none !important; }}
}}
</style>
"""

HERO = """
<div class="hr-hero">
  <h1>HireReady</h1>
  <p>Resume and job-fit copilot: analyse, optimise for ATS, write and review.</p>
</div>
"""


def load() -> None:
    """Called once at the top of every redraw."""
    st.markdown(STYLES, unsafe_allow_html=True)


def hero() -> None:
    st.markdown(HERO, unsafe_allow_html=True)


def cards(items: list[tuple[str, str, str]]) -> None:
    """One row of metric cards: label, value and a small note under each."""
    blocks = "".join(
        f'<div class="hr-card"><div class="label">{label}</div>'
        f'<div class="value">{value}</div><div class="note">{note}</div></div>'
        for label, value, note in items
    )
    st.markdown(f'<div class="hr-cards">{blocks}</div>', unsafe_allow_html=True)


def score_colour(score: int, good: int = 80, fair: int = 60) -> str:
    if score >= good:
        return PALETTE["good"]
    return PALETTE["caution"] if score >= fair else PALETTE["bad"]


def score_bar(score: int) -> None:
    width = max(0, min(score, 100))
    st.markdown(
        f'<div class="hr-bar"><span style="width:{width}%;'
        f'background:{score_colour(score)};"></span></div>',
        unsafe_allow_html=True,
    )


def typing() -> None:
    st.markdown(
        '<div class="hr-typing"><span></span><span></span><span></span></div>',
        unsafe_allow_html=True,
    )
