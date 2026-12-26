import base64
import html
import io
import os
from collections import Counter

import pandas as pd
import streamlit as st

import charts
import checks
import cleaner
import impact
import loader
import scoring
from datagen import make_messy

st.set_page_config(page_title="CheckKro", page_icon="logo_icon.png" if os.path.exists("logo_icon.png") else "✅", layout="wide")

# ---------- light / dark mode (the button in the top right corner) ----------
LIGHT = """
    color-scheme: light;
    --bg1: #EEF4F8; --bg2: #DDE9F4;
    --card: rgba(255,255,255,0.80); --card-solid: #FFFFFF; --card-line: rgba(255,255,255,0.95);
    --input-bg: #FFFFFF;
    --text: #0B1B3A; --body: #1F2A3C; --muted: #5B6B85;
    --accent: #0A93D0; --accent-hover: #0878AD; --on-accent: #FFFFFF;
    --accent-soft: #DDEFF9; --accent-text: #0A7DB8;
    --track: #E6EEF9; --line: #D5E1F5; --shadow: rgba(40,80,160,0.09);
    --tab: rgba(255,255,255,0.65);
    --hi-fg: #B42318; --hi-bg: #FDECEA; --me-fg: #B45309; --me-bg: #FEF3E2; --lo-fg: #4B5B78; --lo-bg: #EAF0F8;
"""
DARK = """
    color-scheme: dark;
    --bg1: #080D14; --bg2: #0B1320;
    --glow: rgba(32,189,245,0.13);
    --card: rgba(15,23,34,0.92); --card-solid: #0F1722; --card-line: rgba(120,160,200,0.15);
    --input-bg: #101A27;
    --text: #EAF1FA; --body: #B9C6D8; --muted: #8393AA;
    --accent: #20BDF5; --accent-hover: #5CD3FA; --on-accent: #04202C;
    --accent-soft: rgba(32,189,245,0.12); --accent-text: #5CD3FA;
    --track: #172234; --line: #1C2A3D; --shadow: rgba(0,0,0,0.5);
    --tab: rgba(15,23,34,0.7);
    --hi-fg: #F0716B; --hi-bg: #2A1316; --me-fg: #F5B54A; --me-bg: #2A210E; --lo-fg: #9FB0CC; --lo-bg: #172234;
"""


def flip_theme():
    st.session_state["theme"] = "light" if st.session_state.get("theme", "dark") == "dark" else "dark"


mode = st.session_state.get("theme", "dark")
st.markdown(f"<style>:root {{{DARK if mode == 'dark' else LIGHT}}}</style>", unsafe_allow_html=True)

st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap');

.stApp, .stApp p, .stApp label, .stApp li, .stApp h1, .stApp h2, .stApp h3, .stApp h4,
.stApp button, .stApp input, .stApp textarea, .tagline, .verdict-card, .verdict-card div,
.panel, .panel div, .finding, .finding div, .finding span, .scorecard, .scorecard div,
[data-testid="stMetricValue"], [data-testid="stMetricLabel"] {
    font-family: 'Inter', -apple-system, 'Segoe UI', Roboto, sans-serif !important;
}

.stApp {background: linear-gradient(160deg, var(--bg1) 0%, var(--bg2) 100%);}
header[data-testid="stHeader"] {background: transparent;}
[data-testid="stToolbar"], [data-testid="stDecoration"], #MainMenu, footer {display: none !important;}
.block-container {padding-top: 2rem; max-width: 1150px;}

.stApp p, .stApp li {font-size: 0.95rem; line-height: 1.65; color: var(--body);}
.stApp h1, .stApp h2, .stApp h3 {font-weight: 600; letter-spacing: -0.01em; color: var(--text);}
.stApp [data-testid="stCaptionContainer"] p {color: var(--muted);}
.tagline {color: var(--muted); font-size: 1.05rem; margin: 0.3rem 0 1.4rem;}
.logo {width: 340px; max-width: 100%; display: block;}

[data-testid="stMetricLabel"] p {font-size: 0.78rem; font-weight: 500; letter-spacing: 0.06em;
                                 text-transform: uppercase; color: var(--muted);}
[data-testid="stMetricValue"] {font-size: 1.8rem; color: var(--text); font-weight: 700;}
[data-testid="stMetric"], .scorecard {
    background: var(--card); border: 1px solid var(--card-line);
    border-top: 3px solid var(--accent); border-radius: 18px; padding: 16px 20px;
    box-shadow: 0 6px 24px var(--shadow); min-height: 132px; box-sizing: border-box;
}
.scorecard .slabel {font-size: 0.78rem; font-weight: 500; letter-spacing: 0.06em; text-transform: uppercase;
                    color: var(--muted);}
.scorecard .svalue {font-size: 1.8rem; font-weight: 700; color: var(--text); line-height: 1.3;}
.sbar {position: relative; height: 10px; background: var(--track); border-radius: 99px; margin: 8px 0 7px;}
.sfill {height: 100%; border-radius: 99px;}
.scorecard .snote {font-size: 0.78rem; color: var(--muted); line-height: 1.35;}

.verdict-card {display: flex; justify-content: space-between; align-items: center; gap: 24px;
               border-radius: 18px; padding: 16px 24px; margin: 14px 0 18px; color: #FFFFFF;
               box-shadow: 0 8px 24px var(--shadow);}
.verdict-card .label {font-size: 0.72rem; letter-spacing: 0.1em; text-transform: uppercase; opacity: 0.85;}
.verdict-card .big {font-size: 1.35rem; font-weight: 800;}
.verdict-card .reason {text-align: left; max-width: 60%; font-size: 0.95rem;}
.verdict-card .reason b {font-weight: 800;}
.verdict-card .rhead {font-weight: 700; font-size: 1.02rem; margin-bottom: 4px;}
.verdict-card ul {margin: 0; padding-left: 1.1rem;}
.verdict-card ul li {color: #FFFFFF; font-size: 0.93rem; line-height: 1.5; margin: 2px 0;}
.verdict-card .rmore {opacity: 0.85; font-size: 0.85rem; margin-top: 4px;}

.panel {background: var(--card); border: 1px solid var(--card-line);
        border-radius: 18px; padding: 16px 20px; box-shadow: 0 6px 24px var(--shadow);
        margin-bottom: 14px;}
.ptitle {font-weight: 600; color: var(--text); margin-bottom: 8px;}
.brow {display: flex; align-items: center; gap: 10px; margin: 8px 0; font-size: 0.9rem; color: var(--body);}
.blabel {width: 140px; flex: none; overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
         font-weight: 700; color: var(--text);}
.btrack {flex: 1; background: var(--track); border-radius: 99px; height: 9px;}
.bfill {height: 9px; border-radius: 99px;}
.bcount {width: 30px; text-align: right; color: var(--muted);}

.finding {background: var(--card); border: 1px solid var(--card-line);
          border-radius: 16px; padding: 14px 18px; margin: 12px 0 4px;
          box-shadow: 0 4px 18px var(--shadow);}
.fhead {display: flex; flex-wrap: wrap; align-items: center; gap: 10px; margin-bottom: 6px;}
.pill {font-size: 0.7rem; font-weight: 700; letter-spacing: 0.06em; text-transform: uppercase;
       padding: 3px 10px; border-radius: 99px;}
.pill-hi {color: var(--hi-fg); background: var(--hi-bg);}
.pill-me {color: var(--me-fg); background: var(--me-bg);}
.pill-lo {color: var(--lo-fg); background: var(--lo-bg);}
.ftitle {font-weight: 600; color: var(--text);}
.fcol {color: var(--text); font-weight: 700; font-family: ui-monospace, Menlo, monospace; font-size: 0.85rem;
       background: var(--accent-soft); padding: 2px 9px; border-radius: 7px;}
.faff {margin-left: auto; color: var(--muted); font-size: 0.88rem;}
.frow {font-size: 0.92rem; color: var(--body); margin: 3px 0;}
.frow b {color: var(--text); font-weight: 700;}

.tbl {overflow-x: auto; background: var(--card); border: 1px solid var(--card-line);
      border-radius: 16px; padding: 6px 12px; margin-bottom: 14px;}
.tbl table {border-collapse: collapse; width: 100%; font-size: 0.88rem;}
.tbl th {text-align: left; color: var(--muted); font-size: 0.72rem; text-transform: uppercase;
         letter-spacing: 0.06em; padding: 9px 10px; border-bottom: 1px solid var(--line); white-space: nowrap;}
.tbl td {padding: 8px 10px; border-bottom: 1px solid var(--line); color: var(--body);}
.tbl td.cn {font-weight: 700; color: var(--text);}

div[data-baseweb="tab-list"] {gap: 8px; background: transparent;}
button[data-baseweb="tab"] {background: var(--tab); border: 1px solid var(--line);
                            border-radius: 999px; padding: 6px 18px; height: auto;}
button[data-baseweb="tab"][aria-selected="true"] {background: var(--accent); border-color: var(--accent);}
button[data-baseweb="tab"][aria-selected="true"] p {color: var(--on-accent);}
div[data-baseweb="tab-highlight"], div[data-baseweb="tab-border"] {display: none;}

[data-testid="stExpander"] {background: var(--card); border: 1px solid var(--card-line);
                            border-radius: 14px; overflow: hidden;}
[data-testid="stExpander"] details {border: none;}
[data-testid="stExpander"] summary p {font-size: 0.9rem; font-weight: 500; color: var(--accent-text);}
[data-testid="stExpander"] summary svg {color: var(--accent-text);}

.stButton > button, .stDownloadButton > button {background: var(--accent); color: var(--on-accent); border: none;
                                                border-radius: 12px; padding: 0.55rem 1.3rem;}
.stButton > button p, .stDownloadButton > button p {color: var(--on-accent);}
.stButton > button:hover, .stDownloadButton > button:hover {background: var(--accent-hover);}

/* the light / dark button, fixed in the top right corner */
.st-key-theme_toggle {position: fixed; top: 0.9rem; right: 1.1rem; z-index: 1000000; width: auto !important;}
.st-key-theme_toggle button {width: 44px; height: 44px; min-height: 44px; padding: 0; border-radius: 50%;
                             background: var(--card-solid); border: 1px solid var(--line);
                             box-shadow: 0 6px 18px var(--shadow);}
.st-key-theme_toggle button p {color: var(--text); font-size: 1.15rem; line-height: 1; margin: 0;}
.st-key-theme_toggle button:hover {background: var(--accent-soft); border-color: var(--accent);}

/* Streamlit's own widgets, restyled so they follow the button and not the device */
[data-testid="stWidgetLabel"] p {color: var(--muted);}
[data-baseweb="input"], [data-baseweb="base-input"], [data-baseweb="textarea"], [data-baseweb="select"] > div {
    background: var(--input-bg) !important; border-color: var(--line) !important; color: var(--text) !important;
}
[data-baseweb="input"] input, [data-baseweb="select"] input, [data-baseweb="select"] div {color: var(--text) !important;}
[data-baseweb="select"] svg {fill: var(--muted) !important;}
[data-baseweb="popover"] > div, [data-baseweb="popover"] ul, [role="listbox"] {
    background: var(--card-solid) !important; color: var(--body) !important;
}
[data-baseweb="popover"] li, [role="option"] {color: var(--body) !important; background: transparent !important;}
[data-baseweb="popover"] li:hover, [role="option"]:hover, [role="option"][aria-selected="true"] {
    background: var(--accent-soft) !important;
}
[data-testid="stSliderTickBarMin"], [data-testid="stSliderTickBarMax"] {color: var(--muted);}
[data-testid="stThumbValue"] {color: var(--text);}
[data-testid="stSlider"] [role="slider"] {background-color: var(--accent) !important;}

[data-testid="stFileUploader"] section {background: var(--card); border: 1.5px dashed var(--accent);
                                        border-radius: 18px;}
[data-testid="stFileUploader"] small, [data-testid="stFileUploader"] section span,
[data-testid="stFileUploaderFile"] {color: var(--muted);}
[data-testid="stFileUploaderDropzone"] button {background: var(--accent); color: var(--on-accent); border: none;
                                               border-radius: 10px;}
[data-testid="stFileUploaderDropzone"] button p {color: var(--on-accent);}

[data-testid="stAlert"], [data-testid="stAlert"] > div {
    background: var(--card-solid) !important; border-radius: 14px; color: var(--body);
}
[data-testid="stAlert"] {border: 1px solid var(--line);}
[data-testid="stAlert"] p {color: var(--body) !important;}

/* ---------- landing page ---------- */
.logo {margin: 0.4rem 0 0.5rem;}
.tagline {margin: 0.5rem 0 2.2rem;}
.or-line {display: flex; align-items: center; gap: 14px; margin: 0.9rem 0 0.7rem;
          color: var(--muted); font-size: 0.85rem; letter-spacing: 0.08em; text-transform: uppercase;}
.or-line::before, .or-line::after {content: ""; flex: 1; height: 1px; background: var(--line);}

/* ---------- premium SaaS design ---------- */
.stApp {background: radial-gradient(900px 440px at 90% -6%, var(--glow, rgba(10,147,208,0.10)), transparent 62%),
                    linear-gradient(165deg, var(--bg1) 0%, var(--bg2) 100%);}
.block-container {max-width: 1200px; padding: 0.6rem 2rem 3rem;}

/* navigation */
.nav {display: flex; align-items: center; justify-content: space-between; height: 58px;
      padding-right: 64px; border-bottom: 1px solid var(--line); margin-bottom: 2.4rem;}
.nav .logo {width: 150px; margin: 0; display: block;}
.nav-links {display: flex; gap: 28px; align-items: center;}
.nav-links a {color: var(--muted) !important; text-decoration: none !important; font-size: 0.9rem;
              font-weight: 500; transition: color 0.15s;}
.nav-links a:hover {color: var(--text) !important;}
.st-key-theme_toggle {top: 1rem !important;
                      right: max(1.1rem, calc((100vw - min(100vw, 1200px)) / 2 + 2rem)) !important;}

/* hero */
.eyebrow {color: var(--accent-text); font-size: 0.74rem; font-weight: 700; letter-spacing: 0.16em; margin-bottom: 1rem;}
.hero-title {font-size: clamp(2rem, 3.8vw, 3.2rem); font-weight: 700; line-height: 1.1; letter-spacing: -0.025em;
             color: var(--text); margin: 0 0 1.2rem;}
.hero-title .grad {background: linear-gradient(90deg, var(--accent), var(--accent-hover));
                   -webkit-background-clip: text; background-clip: text; -webkit-text-fill-color: transparent;}
.hero-sub {color: var(--body); font-size: 1.05rem; line-height: 1.7; max-width: 33rem; margin: 0 0 1.7rem;}
.chips {display: flex; flex-wrap: wrap; gap: 10px;}
.chip {border: 1px solid var(--card-line); background: var(--accent-soft); color: var(--accent-text);
       border-radius: 999px; padding: 6px 14px; font-size: 0.82rem; font-weight: 600;}
.hero-file {font-size: 1.7rem; font-weight: 700; letter-spacing: -0.015em; color: var(--text);
            margin-bottom: 0.5rem; word-break: break-word;}

/* the upload card (the right-hand hero column) */
[data-testid="stHorizontalBlock"]:has([data-testid="stFileUploader"]) {align-items: center; gap: 3rem;}
[data-testid="stColumn"]:has([data-testid="stFileUploader"]),
[data-testid="column"]:has([data-testid="stFileUploader"]) {
    background: linear-gradient(180deg, rgba(255,255,255,0.05), rgba(255,255,255,0)), var(--card);
    border: 1px solid var(--card-line); border-radius: 22px; padding: 26px 26px 24px;
    box-shadow: 0 22px 60px var(--shadow);
}
.card-title {font-size: 1.15rem; font-weight: 700; color: var(--text);}
.card-sub {color: var(--muted); font-size: 0.9rem; margin: 0.25rem 0 1.1rem;}
[data-testid="stFileUploader"] section {padding: 1.5rem 1.2rem; border-radius: 16px;
    background: color-mix(in srgb, var(--accent) 6%, transparent);
    border-color: color-mix(in srgb, var(--accent) 55%, transparent); transition: border-color 0.18s, background 0.18s;}
[data-testid="stFileUploader"] section:hover {border-color: var(--accent);
    background: color-mix(in srgb, var(--accent) 10%, transparent);}
[data-testid="stFileUploaderDropzone"] svg {color: var(--accent-text);}
[data-testid="stColumn"]:has([data-testid="stFileUploader"]) .stButton > button,
[data-testid="column"]:has([data-testid="stFileUploader"]) .stButton > button {
    width: 100%; background: transparent; border: 1px solid var(--line); color: var(--text);
}
[data-testid="stColumn"]:has([data-testid="stFileUploader"]) .stButton > button p,
[data-testid="column"]:has([data-testid="stFileUploader"]) .stButton > button p {color: var(--text);}
[data-testid="stColumn"]:has([data-testid="stFileUploader"]) .stButton > button:hover,
[data-testid="column"]:has([data-testid="stFileUploader"]) .stButton > button:hover {
    border-color: var(--accent); background: var(--accent-soft);
}

/* features, how it works and footer */
.section {margin-top: 4.5rem;}
.section-label {color: var(--accent-text); font-size: 0.74rem; font-weight: 700; letter-spacing: 0.16em; margin-bottom: 0.5rem;}
.section-title {font-size: 1.75rem; font-weight: 700; letter-spacing: -0.02em; color: var(--text); margin-bottom: 1.5rem;}
.feature-grid, .steps {display: grid; grid-template-columns: repeat(3, 1fr); gap: 18px;}
.feature {background: var(--card); border: 1px solid var(--card-line); border-radius: 18px; padding: 24px;
          transition: transform 0.18s, border-color 0.18s, box-shadow 0.18s;}
.feature:hover {transform: translateY(-3px); border-color: color-mix(in srgb, var(--accent) 55%, transparent);
                box-shadow: 0 16px 44px var(--shadow);}
.icon-badge {width: 44px; height: 44px; border-radius: 12px; background: var(--accent-soft); color: var(--accent-text);
             display: flex; align-items: center; justify-content: center; margin-bottom: 16px;}
.icon-badge svg {width: 22px; height: 22px; stroke: currentColor; fill: none; stroke-width: 1.8;
                 stroke-linecap: round; stroke-linejoin: round;}
.feature-title {font-size: 1.05rem; font-weight: 700; color: var(--text); margin-bottom: 0.45rem;}
.feature-text {color: var(--muted); font-size: 0.92rem; line-height: 1.65;}
.step {display: flex; gap: 14px; align-items: flex-start;}
.step-num {flex: none; width: 34px; height: 34px; border-radius: 50%; border: 1px solid var(--accent);
           color: var(--accent-text); font-weight: 700; display: flex; align-items: center; justify-content: center;}
.step-title {font-weight: 700; color: var(--text); margin-bottom: 0.25rem;}
.step-text {color: var(--muted); font-size: 0.92rem; line-height: 1.6;}
.footer {margin-top: 5rem; padding: 1.4rem 0 0.4rem; border-top: 1px solid var(--line); display: flex;
         justify-content: space-between; align-items: center; gap: 16px; flex-wrap: wrap;}
.foot-brand {color: var(--text); font-weight: 700;}
.foot-brand span {color: var(--muted); font-weight: 400; margin-left: 10px; font-size: 0.88rem;}
.foot-links {display: flex; gap: 22px;}
.foot-links a {color: var(--muted) !important; text-decoration: none !important; font-size: 0.9rem;}
.foot-links a:hover {color: var(--accent-text) !important;}

/* the same polish on the results page */
.panel, .finding, .scorecard, [data-testid="stMetric"] {transition: border-color 0.18s, box-shadow 0.18s;}
.panel:hover, .finding:hover, .scorecard:hover, [data-testid="stMetric"]:hover {
    border-color: color-mix(in srgb, var(--accent) 45%, transparent);
}

/* tablet and phone */
@media (max-width: 900px) {
    .feature-grid, .steps {grid-template-columns: 1fr;}
    [data-testid="stHorizontalBlock"]:has([data-testid="stFileUploader"]) {flex-wrap: wrap; gap: 1.6rem;}
    [data-testid="stHorizontalBlock"]:has([data-testid="stFileUploader"]) > [data-testid="stColumn"],
    [data-testid="stHorizontalBlock"]:has([data-testid="stFileUploader"]) > [data-testid="column"] {
        min-width: 100% !important; flex: 1 1 100% !important;
    }
}
@media (max-width: 700px) {
    .nav-links {display: none;}
    .nav {height: 52px; margin-bottom: 1.4rem;}
    .section {margin-top: 3rem;}
}
@media (max-width: 640px) {.st-key-theme_toggle {right: 0.9rem !important;}}

/* ---------- results dashboard v2 ---------- */
/* a larger, calmer type scale */
.stApp p, .stApp li {font-size: 1rem; line-height: 1.65;}
.nav-links a {font-size: 1rem;}
.eyebrow {font-size: 0.85rem;}
.hero-sub {font-size: 1.15rem;}
.chip {font-size: 0.92rem; padding: 7px 16px;}
.hero-file {font-size: 2.1rem;}
.card-title {font-size: 1.4rem;}
.card-sub {font-size: 1.02rem;}
.or-line {font-size: 0.95rem;}
[data-testid="stFileUploaderDropzoneInstructions"] span {font-size: 1.05rem !important;}
[data-testid="stFileUploaderDropzoneInstructions"] small {font-size: 0.92rem !important;}
.section-label {font-size: 0.85rem;}
.section-title {font-size: 2rem;}
.feature-title {font-size: 1.2rem;}
.feature-text, .step-text {font-size: 1rem;}
.step-title {font-size: 1.1rem;}
.foot-links a {font-size: 1rem;}
.foot-brand span {font-size: 0.95rem;}
[data-testid="stExpander"] summary p {font-size: 1rem;}
.brow {font-size: 1rem;}
.ptitle {font-size: 1.1rem;}
.frow {font-size: 1rem;}
.ftitle {font-size: 1.12rem;}
.fcol, .faff {font-size: 0.95rem;}
.pill {font-size: 0.78rem;}
.tbl table {font-size: 0.98rem;}
.tbl th {font-size: 0.82rem;}

/* navigation: the theme button sits inside the bar, so it lines up with the logo and links */
[data-testid="stHorizontalBlock"]:has(.nav) {align-items: center; border-bottom: 1px solid var(--line); margin-bottom: 2.4rem;}
.nav {border-bottom: 0 !important; padding-right: 0 !important; margin: 0 !important;}
.st-key-theme_toggle {position: static !important; width: auto !important; display: flex; justify-content: flex-end;}

/* navigation row: the logo, the links and the theme button share one centre line */
[data-testid="stHorizontalBlock"]:has(.nav) {align-items: center !important; padding-bottom: 12px;}
[data-testid="stHorizontalBlock"]:has(.nav) .st-key-theme_toggle {position: static !important; transform: none !important;}
[data-testid="stHorizontalBlock"]:has(.nav) > [data-testid="stColumn"]:last-child,
[data-testid="stHorizontalBlock"]:has(.nav) > [data-testid="column"]:last-child {align-items: flex-end;}
.nav {height: auto !important; min-height: 0 !important; padding: 8px 0 !important;}
.nav-links {align-items: center; line-height: 1;}
.nav .logo {display: block;}
.st-key-theme_toggle {margin-top: 14px;}

/* the result card: score meter beside the verdict */
.result-hero {position: relative; overflow: hidden; display: flex; align-items: center; gap: 40px;
              background: var(--card); border: 1px solid var(--card-line); border-radius: 22px;
              padding: 30px 36px 30px 42px; margin: 8px 0 22px; box-shadow: 0 10px 34px var(--shadow);}
.rh-edge {position: absolute; left: 0; top: 0; bottom: 0; width: 6px;}
.rh-score {flex: none; text-align: center;}
.ring {width: 150px; height: 150px; border-radius: 50%; display: flex; align-items: center; justify-content: center;}
.ring-in {width: 116px; height: 116px; border-radius: 50%; background: var(--card-solid); display: flex;
          flex-direction: column; align-items: center; justify-content: center; line-height: 1.05;}
.rnum {font-size: 3rem; font-weight: 800; color: var(--text); letter-spacing: -0.03em;}
.rden {font-size: 0.9rem; color: var(--muted); margin-top: 4px;}
.rh-label {margin-top: 12px; font-size: 0.85rem; font-weight: 600; letter-spacing: 0.1em; color: var(--muted);}
.rh-body {flex: 1; min-width: 0;}
.vpill {display: inline-block; color: #FFFFFF; font-size: 0.95rem; font-weight: 800; letter-spacing: 0.06em;
        padding: 8px 18px; border-radius: 999px; margin-bottom: 14px;}
.rh-body .rhead {font-size: 1.5rem; font-weight: 700; color: var(--text); margin-bottom: 10px; letter-spacing: -0.01em;}
.rh-body ul {margin: 0; padding-left: 1.2rem;}
.rh-body li {color: var(--body); font-size: 1.08rem; line-height: 1.7; margin: 4px 0;}
.rh-body li b {color: var(--text);}
.rh-body .rmore {color: var(--muted); font-size: 1rem; margin-top: 8px;}
.rh-note {margin-top: 14px; color: var(--muted); font-size: 0.95rem;}

/* summary cards */
.kpi-grid {display: grid; grid-template-columns: repeat(4, 1fr); gap: 18px; margin: 0 0 24px;}
.kpi {background: var(--card); border: 1px solid var(--card-line); border-radius: 18px; padding: 20px 22px;
      box-shadow: 0 6px 24px var(--shadow);}
.kpi-label {font-size: 0.85rem; font-weight: 600; letter-spacing: 0.07em; text-transform: uppercase; color: var(--muted);}
.kpi-value {font-size: 2.1rem; font-weight: 700; color: var(--text); line-height: 1.3; margin: 4px 0;}
.kpi-sub {font-size: 0.95rem; color: var(--muted); line-height: 1.6;}
.dot {display: inline-block; width: 9px; height: 9px; border-radius: 50%; margin: 0 6px 1px 0; vertical-align: middle;}
.dot-cr {background: #C2331F;} .dot-hi {background: var(--hi-fg);} .dot-me {background: var(--me-fg);} .dot-lo {background: var(--lo-fg);}
.sevchip {margin-right: 14px; white-space: nowrap;}

/* finding cards */
.pill-cr {background: #C2331F; color: #FFFFFF;}
.finding-cr {border-left: 3px solid #C2331F;}
.finding-hi {border-left: 3px solid var(--hi-fg);}
.finding-me {border-left: 3px solid var(--me-fg);}
.finding-lo {border-left: 3px solid var(--lo-fg);}
.impact {margin-top: 12px; padding: 12px 16px; border-radius: 12px; background: var(--accent-soft);
         border-left: 3px solid var(--accent);}
.impact-label {font-size: 0.78rem; font-weight: 700; letter-spacing: 0.1em; text-transform: uppercase;
               color: var(--accent-text); margin-bottom: 3px;}
.impact-text {font-size: 1.02rem; color: var(--text); line-height: 1.6;}
.tech {color: var(--muted); font-size: 0.95rem;}

@media (max-width: 900px) {.kpi-grid {grid-template-columns: repeat(2, 1fr);}}
@media (max-width: 700px) {
    [data-testid="stHorizontalBlock"]:has(.nav) {flex-direction: row !important; flex-wrap: nowrap !important; margin-bottom: 1.4rem;}
    [data-testid="stHorizontalBlock"]:has(.nav) > [data-testid="stColumn"]:last-child,
    [data-testid="stHorizontalBlock"]:has(.nav) > [data-testid="column"]:last-child {flex: 0 0 52px !important; min-width: 52px !important;}
    [data-testid="stHorizontalBlock"]:has(.nav) > [data-testid="stColumn"]:first-child,
    [data-testid="stHorizontalBlock"]:has(.nav) > [data-testid="column"]:first-child {flex: 1 1 auto !important; min-width: 0 !important;}
}
@media (max-width: 640px) {
    .result-hero {flex-direction: column; align-items: flex-start; gap: 20px; padding: 22px 22px 22px 30px;}
    .ring {width: 124px; height: 124px;} .ring-in {width: 96px; height: 96px;} .rnum {font-size: 2.4rem;}
    .rh-body .rhead {font-size: 1.3rem;}
    .kpi {padding: 14px 16px;} .kpi-value {font-size: 1.6rem;}
    .hero-file {font-size: 1.6rem;} .section-title {font-size: 1.6rem;}
}

/* ---------- landing page v3 ---------- */
.hero-title {font-size: clamp(2.3rem, 3.7vw, 3.1rem); line-height: 1.1; letter-spacing: -0.03em; font-weight: 800;}
.hero-title .hl {display: block; text-wrap: balance;}
.hero-sub {max-width: 34rem;}
.chips {margin-bottom: 1.8rem;}

/* example result under the headline */
.preview {background: var(--card); border: 1px solid var(--card-line); border-radius: 18px; padding: 16px 22px 18px;
          max-width: 34rem; box-shadow: 0 8px 26px var(--shadow);}
.preview-tag {font-size: 0.75rem; font-weight: 700; letter-spacing: 0.14em; color: var(--muted); margin-bottom: 12px;}
.preview-row {display: flex; align-items: center; gap: 22px;}
.ring.ring-sm {width: 96px; height: 96px; flex: none;}
.ring.ring-sm .ring-in {width: 74px; height: 74px;}
.ring.ring-sm .rnum {font-size: 2rem;}
.ring.ring-sm .rden {font-size: 0.72rem; margin-top: 2px;}
.vpill.sm {font-size: 0.78rem; padding: 6px 14px; margin-bottom: 8px;}
.preview-line {color: var(--body); font-size: 1rem; line-height: 1.5;}
.preview-line b {color: var(--text);}
.preview-line.muted {color: var(--muted); font-size: 0.92rem;}

/* the drag-and-drop area */
[data-testid="stFileUploaderDropzone"] {padding: 1.6rem 1.2rem !important; gap: 0.8rem !important;}
[data-testid="stFileUploaderDropzone"] svg {display: none !important;}
[data-testid="stFileUploaderDropzone"]::before {content: ""; flex: none; width: 44px; height: 44px; border-radius: 12px;
    background: var(--accent-soft) url("data:image/svg+xml;utf8,<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' fill='none' stroke='%2320BDF5' stroke-width='1.7' stroke-linecap='round' stroke-linejoin='round'><path d='M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8z'/><path d='M14 3v5h5'/><path d='M9 13h6M9 17h6'/></svg>") center / 24px no-repeat;}
[data-testid="stFileUploaderDropzoneInstructions"] span {font-size: 1.02rem !important; font-weight: 600; color: var(--text);}
[data-testid="stFileUploaderDropzoneInstructions"] small {display: none !important;}
[data-testid="stFileUploaderDropzone"] button {white-space: nowrap; box-shadow: 0 8px 22px color-mix(in srgb, var(--accent) 35%, transparent);}
.upload-hint {color: var(--muted); font-size: 0.95rem; text-align: center; margin: -0.2rem 0 0.3rem;}
@media (max-width: 900px) {
    .feature-grid {grid-template-columns: repeat(2, 1fr);}
    .feature-grid .feature:last-child {grid-column: 1 / -1;}
    .steps {grid-template-columns: repeat(3, 1fr);}
}
@media (max-width: 700px) {.steps {grid-template-columns: 1fr;}}
@media (max-width: 560px) {.feature-grid {grid-template-columns: 1fr;}}
@media (max-width: 640px) {
    [data-testid="stFileUploaderDropzone"] {flex-direction: column !important; align-items: center !important; text-align: center;}
    [data-testid="stFileUploaderDropzone"] button {width: 100%;}
    .hero-title {font-size: 2.2rem;}
    .preview {padding: 14px 16px 16px;}
    .preview-row {gap: 14px;}
    .ring.ring-sm {width: 80px; height: 80px;} .ring.ring-sm .ring-in {width: 62px; height: 62px;} .ring.ring-sm .rnum {font-size: 1.6rem;}
}

/* ---------- cleaning interface ---------- */
.clean-intro {color: var(--body); font-size: 1.05rem; line-height: 1.65; margin: 4px 0 6px;}

/* each fix is a card: the tick box, then real before and after examples */
[data-testid="stVerticalBlockBorderWrapper"]:has([data-testid="stCheckbox"]):not(:has([data-testid="stVerticalBlockBorderWrapper"])) {
    border: 1px solid var(--card-line) !important; border-radius: 16px !important; background: var(--card);
    padding: 6px 8px; transition: border-color 0.18s, background 0.18s;
}
[data-testid="stVerticalBlockBorderWrapper"]:has([data-testid="stCheckbox"]):not(:has([data-testid="stVerticalBlockBorderWrapper"])):hover {
    border-color: color-mix(in srgb, var(--accent) 45%, transparent) !important;
}
[data-testid="stVerticalBlockBorderWrapper"]:has([data-testid="stCheckbox"] input:checked):not(:has([data-testid="stVerticalBlockBorderWrapper"])) {
    border-color: color-mix(in srgb, var(--accent) 70%, transparent) !important;
    background: color-mix(in srgb, var(--accent) 7%, var(--card));
}
[data-testid="stCheckbox"] label p {font-size: 1.08rem; font-weight: 600; color: var(--text);}
.ba {display: flex; flex-wrap: wrap; align-items: center; gap: 8px 10px; margin: 0 0 4px 30px;}
.ba-before, .ba-after {font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 0.9rem;
                       padding: 3px 10px; border-radius: 8px;}
.ba-before {background: var(--hi-bg); color: var(--hi-fg);}
.ba-after {background: color-mix(in srgb, #22B07D 16%, transparent); color: #22B07D; margin-right: 12px;}
.ba-arrow {color: var(--muted);}
.fix-note {color: var(--muted); font-size: 0.95rem; line-height: 1.55; margin: 0 0 4px 30px;}
.fix-note.warn {color: var(--me-fg);}

/* what will happen if you apply the ticked fixes */
.plan-grid {display: grid; grid-template-columns: repeat(3, 1fr); gap: 14px; margin: 16px 0 8px;}
.plan-stat {background: var(--card); border: 1px solid var(--card-line); border-radius: 14px; padding: 14px 18px;}
.plan-label {font-size: 0.8rem; font-weight: 600; letter-spacing: 0.08em; text-transform: uppercase; color: var(--muted);}
.plan-value {font-size: 1.6rem; font-weight: 700; color: var(--text); margin-top: 2px;}
.plan-value .to {color: var(--accent-text);}

/* the Apply button and the downloads */
.st-key-apply_fixes button {min-height: 3.2rem; padding: 0 30px; font-size: 1.05rem; font-weight: 700;
    box-shadow: 0 10px 26px color-mix(in srgb, var(--accent) 35%, transparent);}
.st-key-dl_clean button {width: 100%; min-height: 3.5rem; font-size: 1.1rem; font-weight: 700;
    background: var(--accent) !important; color: var(--on-accent) !important; border: 0 !important;
    box-shadow: 0 12px 30px color-mix(in srgb, var(--accent) 40%, transparent);}
.st-key-dl_clean button p {color: var(--on-accent) !important; font-weight: 700;}
.st-key-dl_log button {width: 100%; min-height: 3.5rem; background: transparent !important;
    border: 1px solid var(--line) !important; color: var(--text) !important;}
.st-key-dl_log button p {color: var(--text) !important;}

/* original versus cleaned */
.compare {display: grid; grid-template-columns: 1fr auto 1fr; gap: 16px; align-items: stretch; margin: 10px 0 18px;}
.cmp {background: var(--card); border: 1px solid var(--card-line); border-radius: 18px; padding: 18px 24px;}
.cmp.after {border-color: color-mix(in srgb, var(--accent) 65%, transparent);
            box-shadow: 0 10px 30px var(--shadow);}
.cmp-tag {font-size: 0.8rem; font-weight: 700; letter-spacing: 0.12em; color: var(--muted);}
.cmp.after .cmp-tag {color: var(--accent-text);}
.cmp-score {font-size: 2.6rem; font-weight: 800; color: var(--text); line-height: 1.15; margin: 4px 0 8px;}
.cmp-score small {font-size: 1rem; font-weight: 500; color: var(--muted);}
.cmp-row {display: flex; justify-content: space-between; gap: 12px; color: var(--body); font-size: 1rem;
          padding: 7px 0; border-top: 1px solid var(--line);}
.cmp-row b {color: var(--text);}
.cmp-mid {display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 6px;
          color: var(--accent-text); font-weight: 700; text-align: center;}
.cmp-mid .big {font-size: 1.8rem; line-height: 1;}
.delta {display: inline-block; border-radius: 999px; padding: 2px 12px; font-size: 0.95rem; font-weight: 700;
        background: color-mix(in srgb, #22B07D 18%, transparent); color: #22B07D; margin-left: 10px; vertical-align: middle;}

/* the change log */
.logbox {background: var(--card); border: 1px solid var(--card-line); border-radius: 16px; padding: 6px 20px 8px; margin: 18px 0 12px;}
.log-head {font-size: 1.1rem; font-weight: 700; color: var(--text); padding: 12px 0 6px;}
.logrow {display: flex; align-items: center; gap: 12px; padding: 11px 0; border-top: 1px solid var(--line); font-size: 1rem;}
.log-a {color: var(--text);}
.log-col {background: var(--accent-soft); color: var(--accent-text); border-radius: 8px; padding: 2px 10px; font-size: 0.92rem;}
.log-n {margin-left: auto; font-weight: 700; color: var(--text);}
.kept-note {color: var(--muted); font-size: 0.95rem; margin: 6px 0 14px;}

@media (max-width: 760px) {
    .plan-grid {grid-template-columns: 1fr;}
    .compare {grid-template-columns: 1fr;}
    .cmp-mid {flex-direction: row; justify-content: center; padding: 2px 0;}
    .cmp-mid .big {transform: rotate(90deg);}
}

/* ---------- the logo is a button that goes back to the first page ---------- */
.st-key-home_btn button {width: 150px; height: 36px; min-height: 0; padding: 0;
    background: transparent no-repeat left center / contain; transition: opacity 0.15s;}
.st-key-home_btn button, .st-key-home_btn button:hover, .st-key-home_btn button:focus, .st-key-home_btn button:active {
    background-color: transparent !important; border: 0 !important; box-shadow: none !important;}
.st-key-home_btn button:hover {opacity: 0.85;}
.nav-links {margin-left: auto;}
[data-testid="stHorizontalBlock"]:has(.nav) [data-testid="stMarkdown"] {margin-bottom: 0 !important;}
.st-key-theme_toggle {margin-top: 0 !important;}
@media (max-width: 700px) {
    [data-testid="stHorizontalBlock"]:has(.nav) > [data-testid="stColumn"]:nth-child(2),
    [data-testid="stHorizontalBlock"]:has(.nav) > [data-testid="column"]:nth-child(2) {display: none;}
}

/* ---------- mobile view ---------- */
@media (max-width: 640px) {
    .block-container {padding: 1rem 0.9rem 3rem;}
    .tagline {font-size: 0.95rem; margin-bottom: 1rem;}
    .logo {width: 240px;}

    [data-testid="stHorizontalBlock"]:has([data-testid="stMetric"]) {flex-wrap: wrap; gap: 0.6rem;}
    [data-testid="stHorizontalBlock"]:has([data-testid="stMetric"]) > [data-testid="stColumn"],
    [data-testid="stHorizontalBlock"]:has([data-testid="stMetric"]) > [data-testid="column"] {
        flex: 1 1 calc(50% - 0.6rem) !important;
        min-width: calc(50% - 0.6rem) !important;
        width: calc(50% - 0.6rem) !important;
    }
    [data-testid="stMetric"], .scorecard {padding: 12px 14px; min-height: 0;}
    [data-testid="stMetricValue"] {font-size: 1.3rem;}
    .scorecard .svalue {font-size: 1.3rem;}

    .verdict-card {flex-direction: column; align-items: flex-start; gap: 8px; padding: 14px 18px;}
    .verdict-card .reason {text-align: left; max-width: 100%;}
    .verdict-card .big {font-size: 1.15rem;}

    .panel {padding: 14px 16px;}
    .blabel {width: 96px;}
    .finding {padding: 12px 14px;}
    .faff {margin-left: 0; width: 100%;}
    button[data-baseweb="tab"] {padding: 5px 12px;}
    .stButton > button, .stDownloadButton > button {width: 100%;}
    .st-key-theme_toggle button {width: 44px;}
}
</style>
""", unsafe_allow_html=True)

TITLES = {
    "missing_values": "Missing values",
    "structural_missing": "Blank by design",
    "disguised_missing": "Placeholder values (like N/A)",
    "possible_placeholders": "Possible placeholders (like unknown or -)",
    "expected_negatives": "Negative values that look like refunds",
    "possible_negative_values": "Negative values (refunds or errors?)",
    "exact_duplicates": "Duplicate rows",
    "duplicate_ids": "Repeated IDs",
    "extra_whitespace": "Extra spaces",
    "inconsistent_case": "Inconsistent spelling or case",
    "numeric_as_text": "Numbers stored as text",
    "mixed_types": "Text mixed into numbers",
    "impossible_values": "Impossible values",
    "extreme_outliers": "Unusual values (possible outliers)",
    "future_dates": "Dates in the future",
    "date_order": "Dates in the wrong order",
    "suspicious_rate": "Suspiciously high rate",
    "constant_column": "Column never changes",
    "all_unique_column": "Every value is unique",
    "messy_column_name": "Messy column name",
    "date_gaps": "Missing days in the data",
    "rare_categories": "Rare values (possible typos)",
}
SEV = {"high": ("hi", "High"), "medium": ("me", "Medium"), "low": ("lo", "Low")}
VERDICT_STYLE = {
    "SAFE TO ANALYZE": "linear-gradient(135deg, #27B5A5, #0F8F97)",
    "USE WITH CAUTION": "linear-gradient(135deg, #F5B54A, #E08A1E)",
    "DO NOT USE UNTIL FIXED": "linear-gradient(135deg, #F0716B, #D6453F)",
}
BAR = {"SAFE TO ANALYZE": "#22B07D", "USE WITH CAUTION": "#E08A1E", "DO NOT USE UNTIL FIXED": "#D6453F"}


def esc(x):
    return html.escape(str(x))


def bold_cols(text, columns):
    """Escape text and make any 'column name' in quotes bold."""
    out = html.escape(str(text))
    for c in sorted(map(str, columns), key=len, reverse=True):
        out = out.replace(html.escape(f"'{c}'"), f"<b>{html.escape(c)}</b>")
    return out


def table_html(frame):
    """A simple styled table where the 'column' column is bold."""
    head = "".join(f"<th>{esc(c)}</th>" for c in frame.columns)
    body = ""
    for _, row in frame.iterrows():
        cells = "".join(
            f'<td class="cn">{esc(v)}</td>' if c == "column" else f"<td>{esc(v)}</td>"
            for c, v in zip(frame.columns, row.values))
        body += f"<tr>{cells}</tr>"
    return f'<div class="tbl"><table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>'


def title_of(check):
    return TITLES.get(check, check.replace("_", " ").capitalize())


def plain(f):
    """One easy sentence about a finding, with the column and the key words in bold."""
    col = f"<b>{esc(f.column)}</b>"
    pct = f"{f.pct:g}%"
    sentences = {
        "missing_values": f"{col} information is <b>missing</b> in {pct} of rows",
        "structural_missing": f"{col} is <b>blank by design</b> in some rows",
        "disguised_missing": f"{col} has <b>placeholder values</b> (like N/A) in {pct} of rows",
        "possible_placeholders": f"{col} has <b>possible placeholders</b> in {pct} of rows (they may be real answers)",
        "expected_negatives": f"{col} has <b>negative values</b> that match refunds or returns (expected)",
        "possible_negative_values": f"{col} has <b>negative values</b> in {pct} of rows (refunds or errors?)",
        "exact_duplicates": f"<b>{f.count:,} duplicate rows</b> were found",
        "duplicate_ids": f"{col} has <b>repeated IDs</b>",
        "extra_whitespace": f"{col} has <b>extra spaces</b> in some values",
        "inconsistent_case": f"{col} is <b>spelled inconsistently</b> in some rows",
        "numeric_as_text": f"{col} holds numbers saved as <b>text</b>",
        "mixed_types": f"{col} has <b>text mixed into numbers</b>",
        "impossible_values": f"{col} has <b>impossible values</b> in {pct} of rows",
        "extreme_outliers": f"{col} has <b>unusual values</b> (possible outliers, not confirmed errors)",
        "future_dates": f"{col} has <b>dates in the future</b>",
        "date_order": f"{col} has <b>dates in the wrong order</b>",
        "suspicious_rate": f"{col} has a <b>suspiciously high rate</b> ({pct})",
        "constant_column": f"{col} <b>never changes</b>",
        "all_unique_column": f"{col} has <b>no repeated values</b>",
        "messy_column_name": f"{col} has a <b>messy column name</b>",
        "date_gaps": f"{col} has <b>missing days</b>",
        "rare_categories": f"{col} has <b>rare values</b> (possible typos)",
    }
    return sentences.get(f.check, f"<b>{esc(title_of(f.check))}</b> in {col}")


def affected(f):
    return f"{f.count:,} rows ({f.pct}%)" if f.count else "Column-level issue"


def bars(rows, colors):
    """rows: list of (label, value, color). Draws simple horizontal bars."""
    top = max([v for _, v, _ in rows] + [1])
    out = ""
    for label, value, color in rows:
        out += (f'<div class="brow"><div class="blabel">{esc(label)}</div>'
                f'<div class="btrack"><div class="bfill" style="width:{value / top * 100:.0f}%;background:{color};"></div></div>'
                f'<div class="bcount">{value}</div></div>')
    return out


def logo_html(theme):
    """The logo with dark letters for light mode, and light letters for dark mode."""
    def encode(path):
        with open(path, "rb") as fh:
            return base64.b64encode(fh.read()).decode()
    if not os.path.exists("logo_clean.png"):
        return "<h1>CheckKro</h1>"
    path = "logo_dark.png" if theme == "dark" and os.path.exists("logo_dark.png") else "logo_clean.png"
    return f'<img class="logo" src="data:image/png;base64,{encode(path)}" alt="CheckKro">'


@st.cache_data(show_spinner="Checking your file...")
def analyse(df):
    findings = checks.run_checkup(df)
    cleaned, log = cleaner.clean(df)
    after = checks.run_checkup(cleaned)
    return findings, cleaned, log, after


# ---------- page sections: navigation, hero, features, how it works, footer ----------
ICONS = {
    "checks": '<svg viewBox="0 0 24 24"><path d="M9 11l3 3L22 4"/><path d="M21 12v7a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h11"/></svg>',
    "anomaly": '<svg viewBox="0 0 24 24"><polyline points="3 12 7 12 10 4 14 20 17 12 21 12"/></svg>',
    "score": '<svg viewBox="0 0 24 24"><path d="M12 3l8 3v6c0 5-3.5 8-8 9-4.5-1-8-4-8-9V6l8-3z"/><path d="M9 12l2 2 4-4"/></svg>',
}
REPO = "https://github.com/disha-jais/CheckKro"


def go_home():
    """The logo: back to the first page, keeping the light or dark choice."""
    st.session_state["sample"] = False
    st.session_state.pop("applied", None)
    st.session_state["upload_n"] = st.session_state.get("upload_n", 0) + 1     # a fresh upload box drops a loaded file


def render_nav():
    """The bar at the top. Its links are filled in later, once we know whether a file is loaded."""
    logo_col, links_col, toggle_col = st.columns([4, 9, 1], vertical_alignment="center")
    with logo_col:
        st.button("CheckKro home", key="home_btn", on_click=go_home, help="Back to the start page")
    with links_col:
        slot = st.empty()
    with toggle_col:
        st.button("🌙" if mode == "light" else "☀️", key="theme_toggle", on_click=flip_theme,
                  help="Switch between light and dark mode")
    return slot


def fill_nav(slot, with_sections):
    """Features and How it works only exist on the first page, so the links are shown only there.
    The same text block carries the logo picture for the home button."""
    import re as _re
    picture = _re.search(r'src="([^"]+)"', logo_html(mode))
    style = ""
    if picture:
        style = ('<style>.st-key-home_btn button {background-image: url("' + picture.group(1) + '") !important; '
                 'color: transparent !important; font-size: 0 !important;} '
                 '.st-key-home_btn button p {display: none;}</style>')
    links = '<a href="#features">Features</a><a href="#how-it-works">How it works</a>' if with_sections else ""
    slot.markdown(
        f'{style}<div class="nav"><div class="nav-links">{links}<a href="{REPO}" target="_blank">GitHub</a></div></div>',
        unsafe_allow_html=True,
    )


def render_landing_sections():
    st.markdown(
        '<div class="section" id="features"><div class="section-label">FEATURES</div>'
        '<div class="section-title">Everything you need to trust your data</div><div class="feature-grid">'
        f'<div class="feature"><div class="icon-badge">{ICONS["checks"]}</div>'
        '<div class="feature-title">Data Quality Checks</div>'
        '<div class="feature-text">Missing values, duplicates, formatting issues and invalid data, '
        'checked the way an analyst would.</div></div>'
        f'<div class="feature"><div class="icon-badge">{ICONS["anomaly"]}</div>'
        '<div class="feature-title">Anomaly Detection</div>'
        '<div class="feature-text">Outliers, suspicious patterns and unusual values, labelled as possible '
        'issues and never as confirmed errors.</div></div>'
        f'<div class="feature"><div class="icon-badge">{ICONS["score"]}</div>'
        '<div class="feature-title">Data Trust Score</div>'
        '<div class="feature-text">A clear score out of 100 and a plain-language verdict on whether '
        'your data is safe to analyze.</div></div></div></div>',
        unsafe_allow_html=True,
    )
    st.markdown(
        '<div class="section" id="how-it-works"><div class="section-label">HOW IT WORKS</div>'
        '<div class="section-title">From file to verdict in three steps</div><div class="steps">'
        '<div class="step"><div class="step-num">1</div><div><div class="step-title">Upload</div>'
        '<div class="step-text">Drop in a CSV, TSV or TXT file, or try the built-in sample.</div></div></div>'
        '<div class="step"><div class="step-num">2</div><div><div class="step-title">Review</div>'
        '<div class="step-text">See the trust score, the verdict and what each problem does to your numbers.</div></div></div>'
        '<div class="step"><div class="step-num">3</div><div><div class="step-title">Clean</div>'
        '<div class="step-text">Pick the safe fixes, review them, and download the result with a change log.</div></div></div>'
        '</div></div>',
        unsafe_allow_html=True,
    )


def render_footer():
    st.markdown(
        '<div class="footer"><div class="foot-brand">CheckKro<span>Know if your data is safe to analyze.</span></div>'
        f'<div class="foot-links"><a href="{REPO}#readme" target="_blank">About</a>'
        f'<a href="{REPO}" target="_blank">GitHub</a></div></div>',
        unsafe_allow_html=True,
    )


nav_slot = render_nav()
hero_left, hero_right = st.columns([1.3, 1], gap="large")
with hero_right:
    card_head = st.empty()
    uploaded = st.file_uploader("Upload a CSV file", type=["csv", "tsv", "txt"], label_visibility="collapsed",
                                key=f"upload_{st.session_state.get('upload_n', 0)}")
    if uploaded is None:
        st.markdown('<div class="upload-hint">Supports CSV, TSV and TXT files up to 200 MB</div>', unsafe_allow_html=True)
        st.markdown('<div class="or-line"><span>or</span></div>', unsafe_allow_html=True)
        if st.button("Try with a sample messy file"):
            st.session_state["sample"] = True
    else:
        st.session_state["sample"] = False

df, notes, problem_message = None, [], None
if uploaded is not None:
    try:
        df, notes = loader.read_upload(uploaded.getvalue(), uploaded.name)
    except loader.FileProblem as problem:
        problem_message = f"**{problem.title}**\n\n{problem.help}"
    except Exception as err:
        problem_message = ("**Something went wrong while reading this file.**\n\n"
                           f"({type(err).__name__}) Try saving it again as a plain CSV, then upload it again.")
elif st.session_state.get("sample"):
    df = make_messy()

with hero_left:
    if df is None:
        st.markdown(
            '<div class="hero-copy"><div class="eyebrow">YOUR DATA QUALITY COMPANION</div>'
            '<div class="hero-title"><span class="hl">Don’t analyze bad data.</span>'
            '<span class="hl grad">Know your data first.</span></div>'
            '<div class="hero-sub">Upload your dataset. CheckKro scans for hidden data quality issues and tells you '
            'whether your data is ready for analysis.</div>'
            f'<div class="chips"><span class="chip">{len(TITLES)} quality checks</span>'
            '<span class="chip">CSV, TSV and TXT files</span></div>'
            '<div class="preview"><div class="preview-tag">EXAMPLE RESULT</div><div class="preview-row">'
            f'<div class="ring ring-sm" style="background:conic-gradient({BAR["SAFE TO ANALYZE"]} 86%, var(--track) 0);">'
            '<div class="ring-in"><span class="rnum">86</span><span class="rden">/ 100</span></div></div>'
            '<div class="preview-text">'
            f'<span class="vpill sm" style="background:{VERDICT_STYLE["SAFE TO ANALYZE"]};">SAFE TO ANALYZE</span>'
            '<div class="preview-line"><b>No serious issues.</b> Worth a look: 2 minor notes</div>'
            '<div class="preview-line muted">1,248 rows and 12 columns checked</div>'
            '</div></div></div></div>',
            unsafe_allow_html=True,
        )
    else:
        shown_name = uploaded.name if uploaded is not None else "Built-in sample file"
        st.markdown(
            '<div class="hero-copy"><div class="eyebrow">ANALYZING</div>'
            f'<div class="hero-file">{esc(shown_name)}</div>'
            f'<div class="hero-sub">{len(df):,} row{"s" if len(df) != 1 else ""} and {df.shape[1]} '
            f'column{"s" if df.shape[1] != 1 else ""}</div></div>',
            unsafe_allow_html=True,
        )

fill_nav(nav_slot, df is None)
if df is None:
    card_head.markdown('<div class="card-title">Check your data</div>'
                       '<div class="card-sub">Drop a file below and get a trust score in seconds.</div>',
                       unsafe_allow_html=True)
else:
    card_head.markdown('<div class="card-title">Check another file</div>', unsafe_allow_html=True)
    st.markdown("""<style>
    [data-testid="stColumn"]:has([data-testid="stFileUploader"]),
    [data-testid="column"]:has([data-testid="stFileUploader"]) {padding: 18px 22px 16px !important;}
    [data-testid="stFileUploader"] section {padding: 0.9rem 1rem !important;}
    </style>""", unsafe_allow_html=True)

if problem_message:
    st.error(problem_message)
    render_landing_sections()
    render_footer()
    st.stop()
for note in notes:
    st.info(note)
# the hero already says which file is being analyzed, so there is no extra bar for the sample file
if df is None:
    render_landing_sections()
    render_footer()
    st.stop()
if df.shape[0] == 0 or df.shape[1] == 0:
    st.warning("This file has no rows to check. Upload a file that contains data.")
    st.stop()

findings, cleaned, log, after = analyse(df)
score = scoring.trust_score(findings)
verdict = scoring.verdict(score, findings)
n_sev = {s: sum(f.severity == s for f in findings) for s in ("high", "medium", "low")}
n_high = n_sev["high"]
affected_cols = Counter(f.column for f in findings if f.column != "(all columns)")

# ---------- dashboard: the result, v2 (score meter, verdict, four summary cards, two panels) ----------
import rowflags


def tier(f):
    """A label on top of the three scoring levels: a High finding that touches a fifth of the rows or more is Critical."""
    return "critical" if f.severity == "high" and f.pct >= 20 else f.severity


TIER = {"critical": ("cr", "Critical", "#C2331F"), "high": ("hi", "High", "#D6453F"),
        "medium": ("me", "Medium", "#E08A1E"), "low": ("lo", "Low", "#8CA0BF")}
n_tier = Counter(tier(f) for f in findings)


@st.cache_data(show_spinner=False)
def exact_rows(df, key):
    """How many rows have at least one problem, and whether that number is exact."""
    from types import SimpleNamespace
    items = [SimpleNamespace(check=c, column=col, detail=d, count=n) for c, col, d, n in key]
    return rowflags.affected_rows(df, items)


ring_color = BAR[verdict]
band_note = {
    "SAFE TO ANALYZE": f"Safe to analyze: {scoring.SAFE_MIN} and above",
    "USE WITH CAUTION": f"Use with caution: {scoring.CAUTION_MIN} to {scoring.SAFE_MIN - 1}",
    "DO NOT USE UNTIL FIXED": f"Do not use until fixed: below {scoring.CAUTION_MIN}",
}[verdict]
if scoring.explain(findings)["capped"]:
    band_note = f"Capped at {scoring.BLOCKED_MAX} because of a serious issue"

serious = [f for f in findings if f.severity == "high"]
worth_a_look = [f for f in findings if f.severity == "medium"]
if not findings:
    reason = '<div class="rhead">No problems found.</div>'
else:
    if serious:
        head = "1 issue needs your attention" if len(serious) == 1 else f"{len(serious)} issues need your attention"
        shown_items, rest = serious[:4], len(serious) - 4
    elif worth_a_look:
        head = "No serious issues. Worth a look:"
        shown_items, rest = worth_a_look[:3], len(worth_a_look) - 3
    else:
        head, shown_items, rest = "No serious issues. Only minor notes.", [], 0
    reason = f'<div class="rhead">{esc(head)}</div>'
    if shown_items:
        reason += "<ul>" + "".join(f"<li>{plain(f)}</li>" for f in shown_items) + "</ul>"
    if rest > 0:
        reason += f'<div class="rmore">and {rest} more in the Findings tab</div>'
meter = max(0, min(score, 100))
st.markdown(
    '<div class="result-hero">'
    f'<div class="rh-edge" style="background:{ring_color};"></div>'
    f'<div class="rh-score"><div class="ring" style="background:conic-gradient({ring_color} {meter}%, var(--track) 0);">'
    f'<div class="ring-in"><span class="rnum">{score}</span><span class="rden">out of 100</span></div></div>'
    '<div class="rh-label">TRUST SCORE</div></div>'
    f'<div class="rh-body"><span class="vpill" style="background:{VERDICT_STYLE[verdict]};">{esc(verdict)}</span>'
    f'{reason}<div class="rh-note">{esc(band_note)}</div></div></div>',
    unsafe_allow_html=True,
)

# rows with at least one problem: the exact number (the app traces which rows each finding is about)
key = tuple((f.check, f.column, f.detail, f.count) for f in findings if f.check in rowflags.ROW_LEVEL)
rows_hit, rows_exact = exact_rows(df, key)
rows_pct = rows_hit / len(df) * 100
status_word, status_sub = {
    "SAFE TO ANALYZE": ("Good", "Ready to analyze"),
    "USE WITH CAUTION": ("Fair", "Review before you rely on it"),
    "DO NOT USE UNTIL FIXED": ("Poor", "Fix the issues first"),
}[verdict]
sev_chips = "".join(
    f'<span class="sevchip"><span class="dot dot-{css}"></span>{n_tier[name]} {label}</span>'
    for name, (css, label, _) in TIER.items() if n_tier[name])


def kpi(label, value, sub):
    return (f'<div class="kpi"><div class="kpi-label">{label}</div>'
            f'<div class="kpi-value">{value}</div><div class="kpi-sub">{sub}</div></div>')


st.markdown(
    '<div class="kpi-grid">'
    + kpi("Total rows", f"{len(df):,}", f"{df.shape[1]} columns")
    + kpi("Issues detected", f"{len(findings)}", sev_chips if findings else "Nothing to report")
    + kpi("Rows affected", f"{rows_hit:,}" if rows_exact else f"{rows_hit:,}+",
          (f"{rows_pct:.1f}% of all rows have at least one problem" if rows_exact
           else f"at least {rows_pct:.1f}% of all rows") if rows_hit else "No row-level problems found")
    + kpi("Data quality",
          f'<span class="dot" style="background:{ring_color};width:11px;height:11px;"></span>{status_word}', status_sub)
    + '</div>',
    unsafe_allow_html=True,
)

# ---------- dashboard: breakdown panels ----------
left, right = st.columns(2)
with left:
    rows = [(label, n_tier[name], color) for name, (css, label, color) in TIER.items()]
    st.markdown(f'<div class="panel"><div class="ptitle">Findings by severity</div>{bars(rows, None)}</div>',
                unsafe_allow_html=True)
with right:
    top_cols = [(c, n, "var(--accent)") for c, n in affected_cols.most_common(5)]
    body = bars(top_cols, None) if top_cols else '<div class="frow">No column has problems.</div>'
    st.markdown(f'<div class="panel"><div class="ptitle">Columns needing attention</div>{body}</div>',
                unsafe_allow_html=True)

tab_findings, tab_score, tab_overview, tab_charts, tab_clean = st.tabs(
    ["Findings", "Score explained", "Overview", "Charts", "Clean the file"])

# ---------- findings ----------
with tab_findings:
    show = st.radio("Show", ["All", "Critical", "High", "Medium", "Low"], horizontal=True, label_visibility="collapsed")
    shown = [f for f in findings if show == "All" or tier(f) == show.lower()]
    if not findings:
        st.success("No problems found.")
    elif not shown:
        st.info("No findings at this severity.")
    for f in shown:
        css, label, _ = TIER[tier(f)]
        effect = impact.impact(df, f)
        impact_html = (f'<div class="impact"><div class="impact-label">Impact on your numbers</div>'
                       f'<div class="impact-text">{bold_cols(effect, df.columns)}</div></div>') if effect else ""
        st.markdown(
            f'<div class="finding finding-{css}"><div class="fhead">'
            f'<span class="pill pill-{css}">{label}</span>'
            f'<span class="ftitle">{esc(title_of(f.check))}</span>'
            f'<span class="fcol">{esc(f.column)}</span>'
            f'<span class="faff">{esc(affected(f))}</span></div>'
            f'<div class="frow"><b>Why it matters:</b> {bold_cols(f.why, df.columns)}</div>'
            f'<div class="frow"><b>Suggested action:</b> {bold_cols(f.suggestion, df.columns)}</div>'
            f'{impact_html}</div>',
            unsafe_allow_html=True,
        )
        with st.expander("Technical details"):
            st.markdown(f'<div class="frow tech">{bold_cols(f.detail, df.columns)}</div>', unsafe_allow_html=True)

# ---------- score explained ----------
with tab_score:
    pen = scoring.PENALTY
    st.markdown("**How the score is calculated.** The score starts at 100. Every finding takes points off, "
                "depending on its severity:")
    info = scoring.explain(findings)
    for s in ("high", "medium", "low"):
        line = f"- {info['counts'][s]} {s} finding(s) x {pen[s]} points = **-{info['lost'][s]}**"
        if s == "low" and info["counts"]["low"] * pen["low"] > info["lost"]["low"]:
            line += f" (small notes are capped at {scoring.LOW_CAP} points in total)"
        st.markdown(line)
    if info["ignored"]:
        st.markdown(f"- {info['ignored']} note(s) about things that look expected (blanks that follow a rule, "
                    "refunds) do not reduce the score.")
    if info["capped"]:
        st.markdown(f"- A serious issue is present, so the score is capped at **{scoring.BLOCKED_MAX}** "
                    "and cannot reach 'safe'.")
    st.markdown(f"Result: **{score} / 100**.")
    costly = sorted([f for f in findings if f.check not in scoring.NO_PENALTY],
                    key=lambda f: -pen[f.severity])[:5]
    if costly:
        st.markdown("**What lowers it most:**")
        for f in costly:
            st.markdown(f"- -{pen[f.severity]}: {title_of(f.check)} in **{f.column}**")
    st.markdown("**What the verdict means:**")
    st.markdown(f"- **Safe to analyze:** score of {scoring.SAFE_MIN} or more.\n"
                f"- **Use with caution:** score of {scoring.CAUTION_MIN} to {scoring.SAFE_MIN - 1}.\n"
                f"- **Do not use until fixed:** anything below {scoring.CAUTION_MIN}.")
    st.caption("The score is a simple rule-based heuristic: fixed penalties by severity, with small notes capped "
               "and 'blank by design' notes ignored. It is not a statistical probability and does not guarantee "
               "that the data is right or wrong. A serious issue caps the score below 'safe', so the number and "
               "the verdict always agree.")

# ---------- overview ----------
with tab_overview:
    ov = checks.overview(df)
    ov["example"] = ov["example"].astype(str)
    st.subheader("Columns")
    st.markdown(table_html(ov), unsafe_allow_html=True)
    cov = checks.date_coverage(df)
    if len(cov) > 0:
        st.subheader("Date coverage")
        st.markdown(table_html(cov), unsafe_allow_html=True)

# ---------- charts ----------
with tab_charts:
    charts.TEAL = "#20BDF5" if mode == "dark" else "#0A93D0"
    charts.render_charts(df, cleaned)

# ---------- clean ----------
@st.cache_data(show_spinner="Applying the fixes...")
def apply_fixes(df, chosen):
    cleaned_sel, log_sel = cleaner.apply(df, list(chosen))
    return cleaned_sel, log_sel, checks.run_checkup(cleaned_sel)


@st.cache_data(show_spinner="Finding the duplicate rows...")
def review_duplicates(df, other_fixes):
    return cleaner.duplicate_review(df, list(other_fixes))


def file_signature(frame):
    sample = pd.concat([frame.head(100), frame.tail(100)]).astype(str)
    return (len(frame), tuple(map(str, frame.columns)), int(pd.util.hash_pandas_object(sample, index=False).sum()))


LOG_TEXT = {"trimmed spaces": "Trimmed extra spaces",
            "placeholder -> missing": "Turned placeholders into blanks",
            "possible placeholder -> missing": "Turned doubtful placeholders into blanks",
            "removed duplicate rows": "Removed duplicate rows"}


def fix_examples(step, frame, limit=3):
    """A few real before and after values for a fix."""
    kind, _, col = step["id"].partition("::")
    if kind not in ("trim", "blank", "maybe") or col not in frame.columns:
        return []
    s = frame[col]
    if kind == "trim":
        padded = s[s.map(lambda v: isinstance(v, str) and v != v.strip())]
        return [(v, v.strip()) for v in padded.drop_duplicates().head(limit)]
    mask = cleaner._sure_mask(s) if kind == "blank" else cleaner._mask(s, checks.MAYBE_PLACEHOLDERS)
    return [(v, None) for v in s[mask].drop_duplicates().head(limit)]


def examples_html(pairs):
    return '<div class="ba">' + "".join(
        f'<span class="ba-before">{esc(repr(before))}</span><span class="ba-arrow">&rarr;</span>'
        f'<span class="ba-after">{"blank" if after is None else esc(repr(after))}</span>'
        for before, after in pairs) + "</div>"


def plan_stat(label, value):
    return f'<div class="plan-stat"><div class="plan-label">{label}</div><div class="plan-value">{value}</div></div>'


with tab_clean:
    st.markdown('<div class="clean-intro">Review what will change, tick the fixes you want, then click <b>Apply</b>. '
                'Nothing changes until you do, and your original file is never modified.</div>', unsafe_allow_html=True)
    steps = cleaner.plan(df)
    if not steps:
        st.info("Nothing needed the safe fixes. Your file stays exactly as it is.")
    else:
        st.subheader("1. Choose the fixes")
        chosen = []
        for step in steps:
            recommended = step.get("default", True)
            where = "" if step["column"] == "(all columns)" else f" in `{step['column']}`"
            with st.container(border=True):
                if st.checkbox(f"{step['action'].split(' (')[0]}{where} · {step['rows']:,} rows",
                               value=recommended, key=f"fix_{step['id']}"):
                    chosen.append(step["id"])
                examples = fix_examples(step, df)
                if examples:
                    st.markdown(examples_html(examples), unsafe_allow_html=True)
                else:
                    st.markdown(f'<div class="fix-note">{esc(step["example"])}</div>', unsafe_allow_html=True)
                if not recommended:
                    st.markdown('<div class="fix-note warn">Off by default: these may be real answers. '
                                'Tick it only if they mean "no data" in this column.</div>', unsafe_allow_html=True)
        removed = sum(s["rows"] for s in steps if s["id"] == "duplicates" and s["id"] in chosen)
        blanked = sum(s["rows"] for s in steps if s["id"].startswith(("blank::", "maybe::")) and s["id"] in chosen)
        trimmed = sum(s["rows"] for s in steps if s["id"].startswith("trim::") and s["id"] in chosen)
        st.markdown('<div class="plan-grid">'
                    + plan_stat("Rows", f'{len(df):,} <span class="to">&rarr;</span> {len(df) - removed:,}')
                    + plan_stat("Values turned blank", f"{blanked:,}")
                    + plan_stat("Values trimmed", f"{trimmed:,}") + '</div>', unsafe_allow_html=True)
        st.caption(f"Applying every fix would give a trust score of {scoring.trust_score(after)} / 100. "
                   "Duplicate counts assume the other ticked fixes are applied too.")

        if any(s["id"] == "duplicates" for s in steps):
            with st.expander("Review the duplicate rows before deleting them"):
                review = review_duplicates(df, tuple(c for c in chosen if c != "duplicates"))
                if review.empty:
                    st.write("With the ticked fixes, no rows are exact copies, so none would be deleted.")
                else:
                    copies = review.groupby("copy_of_row").size().sort_values(ascending=False)
                    st.markdown(
                        f"**{len(review):,} rows** would be deleted. Each one is an exact copy of an earlier row, "
                        "and the first copy is always kept. Row numbers match your file when opened in Excel "
                        "(row 1 is the header).")
                    most = int(copies.iloc[0])
                    st.markdown(f"The most copied row is **row {int(copies.index[0]):,}**, "
                                f"which has {most:,} extra cop{'y' if most == 1 else 'ies'}.")
                    if "duplicates" not in chosen:
                        st.caption("The duplicates fix is not ticked, so these rows will be kept.")
                    shown = review.head(50).astype(object).where(lambda x: x.notna(), "")
                    st.markdown(table_html(shown), unsafe_allow_html=True)
                    if len(review) > 50:
                        st.caption(f"Showing the first 50 of {len(review):,} rows. Download the file to see all of them.")
                    st.download_button("Download the duplicate rows (CSV)", review.to_csv(index=False).encode("utf-8"),
                                       file_name="duplicate_rows.csv", mime="text/csv", key="dl_dups")

        sig = file_signature(df)
        if st.button("Apply selected fixes", disabled=not chosen, key="apply_fixes", type="primary"):
            st.session_state["applied"] = {"sig": sig, "chosen": tuple(chosen)}
        applied = st.session_state.get("applied")
        if applied and applied["sig"] == sig:
            st.subheader("2. Result")
            if set(applied["chosen"]) != set(chosen):
                st.info("Your ticks changed since you clicked Apply. Click Apply again to update the result.")
            result, result_log, result_findings = apply_fixes(df, applied["chosen"])
            new_score = scoring.trust_score(result_findings)
            new_key = tuple((f.check, f.column, f.detail, f.count) for f in result_findings if f.check in rowflags.ROW_LEVEL)
            new_hit, new_exact = exact_rows(result, new_key)
            changed = int(result_log["rows_affected"].sum())
            gain = new_score - score
            st.markdown(
                '<div class="compare">'
                '<div class="cmp"><div class="cmp-tag">ORIGINAL FILE</div>'
                f'<div class="cmp-score">{score}<small> / 100</small></div>'
                f'<div class="cmp-row"><span>Rows</span><b>{len(df):,}</b></div>'
                f'<div class="cmp-row"><span>Issues detected</span><b>{len(findings)}</b></div>'
                f'<div class="cmp-row"><span>Rows with a problem</span><b>{rows_hit:,}{"" if rows_exact else "+"}</b></div></div>'
                f'<div class="cmp-mid"><div class="big">&rarr;</div><div>{changed:,}<br>values<br>changed</div></div>'
                '<div class="cmp after"><div class="cmp-tag">CLEANED FILE</div>'
                f'<div class="cmp-score">{new_score}<small> / 100</small>'
                f'{f"<span class=delta>{gain:+d}</span>" if gain else ""}</div>'
                f'<div class="cmp-row"><span>Rows</span><b>{len(result):,}</b></div>'
                f'<div class="cmp-row"><span>Issues detected</span><b>{len(result_findings)}</b></div>'
                f'<div class="cmp-row"><span>Rows with a problem</span><b>{new_hit:,}{"" if new_exact else "+"}</b></div></div>'
                '</div>', unsafe_allow_html=True)
            d1, d2 = st.columns([3, 2])
            d1.download_button("Download cleaned file (CSV)", result.to_csv(index=False).encode("utf-8"),
                               file_name="cleaned.csv", mime="text/csv", key="dl_clean", type="primary")
            d2.download_button("Download change log (CSV)", result_log.to_csv(index=False).encode("utf-8"),
                               file_name="change_log.csv", mime="text/csv", key="dl_log")
            st.markdown('<div class="kept-note">Your original file was not changed. The cleaned file is a separate copy.</div>',
                        unsafe_allow_html=True)
            if len(result_log) == 0:
                st.info("The ticked fixes did not change anything.")
            else:
                rows_html = "".join(
                    f'<div class="logrow"><span class="log-a">{esc(LOG_TEXT.get(r.action, r.action))}</span>'
                    f'<span class="log-col">{esc(r.column)}</span><span class="log-n">{r.rows_affected:,}</span></div>'
                    for r in result_log.itertuples())
                st.markdown(f'<div class="logbox"><div class="log-head">Change log</div>{rows_html}</div>',
                            unsafe_allow_html=True)
            with st.expander("Preview the cleaned data (first 50 rows)"):
                preview = result.head(50).astype(object).where(lambda x: x.notna(), "(blank)")
                st.markdown(table_html(preview), unsafe_allow_html=True)

st.caption("CheckKro uses rule-based checks. Nothing in your file is changed without a logged record.")

render_footer()
