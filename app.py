"""XPLMS — Experience Point Learning Management System."""

from __future__ import annotations

import base64
import html
import io
import hashlib
import json
import os
import random
import re
import secrets
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import bcrypt
import pandas as pd
import plotly.express as px
import streamlit as st
import streamlit.components.v1 as components
from PIL import Image
from pydantic import BaseModel, Field

try:
    from docx import Document
    from openai import OpenAI
    from pptx import Presentation
    from pypdf import PdfReader
except ImportError:  # Features remain unavailable until requirements are installed.
    Document = OpenAI = Presentation = PdfReader = None

try:
    # Neon Postgres + Neon Object Storage behind a supabase-py compatible API.
    from neon_db import Client, create_client
except ImportError:  # pragma: no cover
    Client = Any
    create_client = None


class GeneratedQuestion(BaseModel):
    question: str
    options: list[str] = Field(min_length=4, max_length=4)
    correct_index: int = Field(ge=0, le=3)
    explanation: str


class GeneratedQuiz(BaseModel):
    title: str
    questions: list[GeneratedQuestion] = Field(min_length=1, max_length=20)


QUIZ_BANK_DISTRIBUTION = {"easy": 40, "medium": 100, "hard": 60}
DAILY_QUIZ_DISTRIBUTION = {"easy": 2, "medium": 4, "hard": 4}


LOGO_PATH = Path(__file__).parent / "assets" / "xplms-logo.png"
AFJ_LOGO_PATH = Path(__file__).parent / "assets" / "afj.jpeg"
BADGE_ASSET_DIR = Path(__file__).parent / "assets" / "badges"
CHAMPION_BADGE_PATH = BADGE_ASSET_DIR / "battle-champion.png"
CHAMPION_BADGE_DATA = base64.b64encode(
    CHAMPION_BADGE_PATH.read_bytes()
).decode("ascii")
BADGE_IMAGE_PATHS = {
    "xp": {
        "Rookie": BADGE_ASSET_DIR / "xp-rookie.png",
        "Explorer": BADGE_ASSET_DIR / "xp-explorer.png",
        "Expert": BADGE_ASSET_DIR / "xp-expert.png",
        "Legend": BADGE_ASSET_DIR / "xp-legend.png",
    },
    "streak": {
        "Rookie": BADGE_ASSET_DIR / "streak-rookie-flame.png",
        "Explorer": BADGE_ASSET_DIR / "streak-explorer-flame.png",
        "Expert": BADGE_ASSET_DIR / "streak-expert-flame.png",
        "Legend": BADGE_ASSET_DIR / "streak-legend-flame.png",
    },
}
BADGE_IMAGE_DATA = {
    family: {
        name: base64.b64encode(
            (BADGE_ASSET_DIR / "login" / f"{path.stem}.webp").read_bytes()
        ).decode("ascii")
        for name, path in paths.items()
    }
    for family, paths in BADGE_IMAGE_PATHS.items()
}
LOGIN_BADGE_IMAGE_DATA = BADGE_IMAGE_DATA
LOGO_IMAGE = Image.open(LOGO_PATH)
LOGO_DATA = base64.b64encode(LOGO_PATH.read_bytes()).decode("ascii")
BATTLE_REALTIME_COMPONENT = components.declare_component(
    "xplms_battle_realtime",
    path=str(Path(__file__).parent / "battle_realtime_component"),
)

st.set_page_config(
    page_title="XPLMS",
    page_icon=LOGO_IMAGE,
    layout="wide",
    initial_sidebar_state="expanded",
)

st.markdown(
    """
    <style>
    [data-testid="stToolbar"],
    [data-testid="stToolbarActions"],
    [data-testid="stStatusWidget"],
    [data-testid="stDecoration"],
    [data-testid="stDeployButton"],
    [data-testid="stAppDeployButton"],
    [data-testid="stManageAppButton"],
    [data-testid="manage-app-button"],
    [class*="viewerBadge_container"],
    [class*="viewerBadge_link"],
    .stDeployButton,
    .stAppDeployButton,
    #MainMenu {
        display: none !important;
        visibility: hidden !important;
        height: 0 !important;
    }

    [data-testid="stHeader"] {
        display: none !important;
        visibility: hidden !important;
        height: 0 !important;
        min-height: 0 !important;
        background: transparent !important;
        pointer-events: none !important;
    }

    [data-testid="stExpandSidebarButton"],
    [data-testid="collapsedControl"] {
        display: flex !important;
        visibility: visible !important;
        position: fixed !important;
        top: 0.75rem !important;
        left: 0.75rem !important;
        z-index: 1000000 !important;
        pointer-events: auto !important;
    }

    [data-testid="stExpandSidebarButton"],
    [data-testid="collapsedControl"] button {
        width: 2.75rem !important;
        height: 2.75rem !important;
        min-height: 2.75rem !important;
        padding: 0.45rem !important;
        border: 1px solid #c4d1df !important;
        border-radius: 12px !important;
        background: #ffffff !important;
        box-shadow: 0 4px 14px rgba(23,35,58,.14) !important;
    }

    [data-testid="stAppViewContainer"] .block-container {
        padding-top: 0.5rem !important;
    }
    </style>
    """,
    unsafe_allow_html=True,
)

BRAND = "#1F5DAA"
CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=DM+Sans:wght@400;500;600;700&family=Manrope:wght@600;700;800&display=swap');
:root { --ink:#17233a; --muted:#5f6b7a; --brand:#1f5daa; --brand-dark:#154b8c; --cyan:#12a9c4; --gold:#f2a900; --coral:#ef6a67; --soft:#f3f7fc; --line:#d3dce6; }
html, body, [class*="css"] { font-family:'DM Sans',sans-serif; color:var(--ink); }
h1,h2,h3 { font-family:'Manrope',sans-serif !important; letter-spacing:-.035em; }
[data-testid="stAppViewContainer"] {
  background:
    radial-gradient(circle at 92% 8%,rgba(18,169,196,.10),transparent 24rem),
    radial-gradient(circle at 8% 92%,rgba(242,169,0,.09),transparent 22rem),
    #f3f7fc;
}
[data-testid="stMainBlockContainer"] p,
[data-testid="stMainBlockContainer"] label,
[data-testid="stMainBlockContainer"] [data-testid="stMarkdownContainer"] { color:var(--ink); }
[data-testid="stMainBlockContainer"] [data-testid="stCaptionContainer"] { color:var(--muted); }
[data-testid="stSidebar"] {
  background:linear-gradient(180deg,#ffffff 0%,#f1f7ff 68%,#eefaf9 100%);
  border-right:1px solid #cbd9e8;
}
[data-testid="stSidebar"] [data-testid="stMarkdownContainer"],
[data-testid="stSidebar"] [data-testid="stMarkdownContainer"] p,
[data-testid="stSidebar"] label,
[data-testid="stSidebar"] .stCaption { color:#252525 !important; }
[data-testid="stSidebar"] .stRadio label {
  padding:.48rem .55rem; font-weight:600; border-radius:9px; color:#252525 !important;
}
[data-testid="stSidebar"] .stRadio label:hover { background:#dcecff; }
[data-testid="stSidebar"] .stRadio label:has(input:checked) {
  background:linear-gradient(90deg,#dcecff,#e5f8f7);
  box-shadow:inset 4px 0 0 var(--brand);
}
[data-testid="stSidebar"] .stRadio label p,
[data-testid="stSidebar"] .stRadio label span { color:#252525 !important; }
[data-testid="stSidebar"] hr { border-color:#d3dce6; }
[data-testid="stSidebar"] [data-baseweb="select"] > div {
  background:#fff !important; border-color:#aaa !important; color:#171717 !important;
}
[data-testid="stSidebar"] [data-baseweb="select"] span { color:#171717 !important; }
[data-testid="stSidebar"] [data-baseweb="select"] svg { fill:#171717; }
.block-container { max-width:1440px; padding:1.8rem 2.2rem 4rem; }
.topline { color:var(--brand); font-weight:700; text-transform:uppercase; letter-spacing:.12em; font-size:.72rem; }
.hero {
  background:
    linear-gradient(118deg,rgba(255,255,255,.98) 0%,rgba(246,250,255,.98) 62%,rgba(235,247,250,.98) 100%);
  color:var(--ink);
  border:1px solid #cbd9e8;
  border-radius:16px;
  padding:20px 24px;
  margin-bottom:20px;
  box-shadow:0 8px 24px rgba(31,93,170,.08);
  position:relative;
  overflow:hidden;
}
.hero:before {
  content:"";
  position:absolute;
  left:0;
  top:18px;
  bottom:18px;
  width:4px;
  border-radius:0 6px 6px 0;
  background:linear-gradient(180deg,var(--brand),var(--cyan));
}
.hero:after {
  content:"";
  position:absolute;
  width:190px;
  height:190px;
  border-radius:50%;
  right:-86px;
  top:-108px;
  background:radial-gradient(circle,rgba(18,169,196,.11),rgba(31,93,170,.035) 56%,transparent 58%);
}
.hero-inner {
  display:flex;
  align-items:center;
  justify-content:space-between;
  gap:24px;
  position:relative;
  z-index:1;
}
.hero-title { display:flex; align-items:center; min-width:0; }
.hero-title:before {
  content:"";
  width:9px;
  height:34px;
  flex:0 0 auto;
  margin-right:16px;
  border-radius:999px;
  background:linear-gradient(180deg,var(--brand),var(--cyan));
  box-shadow:0 0 0 5px rgba(31,93,170,.07);
}
.hero-brand {
  flex:0 0 auto;
  text-align:center;
  min-width:98px;
  padding:7px 10px 6px;
  border:1px solid rgba(31,93,170,.13);
  border-radius:13px;
  background:rgba(255,255,255,.72);
  box-shadow:0 4px 14px rgba(23,35,58,.055);
  backdrop-filter:blur(5px);
}
.hero-brand img { display:block; width:54px; height:54px; object-fit:contain; margin:0 auto 2px; }
.hero-mode {
  display:inline-flex;
  align-items:center;
  justify-content:center;
  min-height:24px;
  padding:4px 7px;
  border:1px solid #b9c9df;
  border-radius:999px;
  background:#edf4ff;
  color:#174f96;
  font-size:.52rem;
  font-weight:900;
  line-height:1.05;
  letter-spacing:.055em;
  white-space:nowrap;
  margin:4px auto 0;
}
.hero-mode.special { background:#ecf9f1; border-color:#a8dac0; color:#17653b; }
.hero-mode.extra-special { background:#fff4d7; border-color:#e5c468; color:#765000; }
.hero-mode.paused { background:#fff0f0; border-color:#e5abab; color:#9b2525; }
.hero-identity {
  color:#40516a;
  font-size:.65rem;
  font-weight:800;
  letter-spacing:.045em;
  white-space:nowrap;
}
/* Battle arena */
.st-key-battle_matchup { border:1px solid #c9d8eb; border-radius:18px; padding:14px 18px;
  background:linear-gradient(120deg,#0d2f5f,#174f96 50%,#0d2f5f); box-shadow:0 10px 24px rgba(13,47,95,.16); }
.battle-matchup-grid { display:grid; grid-template-columns:minmax(0,1fr) auto minmax(0,1fr);
  align-items:center; gap:14px; color:#fff; text-align:center; }
.battle-player-name { font-size:.73rem; font-weight:800; letter-spacing:.06em; }
.battle-player-score { font-size:2rem; line-height:1; font-weight:900; margin-top:5px; }
.battle-versus { width:42px; height:42px; border-radius:50%; display:grid; place-items:center;
  background:#fff; color:#174f96; font-size:.75rem; font-weight:900; box-shadow:0 4px 12px rgba(0,0,0,.18); }
.st-key-battle_question_stage { margin-top:12px; border:1px solid #704b83; border-radius:17px;
  padding:22px 24px; min-height:118px; display:flex; align-items:center;
  background:linear-gradient(145deg,#30183f,#512052); box-shadow:0 9px 22px rgba(48,24,63,.16); }
.st-key-battle_question_stage p,.st-key-battle_question_stage h3 { width:100%; margin:0 !important;
  text-align:center; color:#fff !important; font-size:1.12rem; line-height:1.55; font-weight:700; }
.st-key-battle_answer_arena [data-testid="stHorizontalBlock"] { gap:10px; }
.st-key-battle_answer_arena [data-testid="column"] { min-width:0; }
.st-key-battle_answer_arena button { width:100%; min-height:178px; padding:18px 13px !important;
  border:2px solid transparent !important; border-radius:14px !important; color:#fff !important;
  font-size:1rem !important; font-weight:800 !important; line-height:1.35 !important;
  white-space:normal !important; box-shadow:0 7px 16px rgba(23,35,58,.14) !important;
  transition:transform .15s ease,box-shadow .15s ease,border-color .15s ease !important; }
.st-key-battle_answer_arena [data-testid="column"]:nth-child(1) button { background:#2f76b5 !important; }
.st-key-battle_answer_arena [data-testid="column"]:nth-child(2) button { background:#25a0a9 !important; }
.st-key-battle_answer_arena [data-testid="column"]:nth-child(3) button { background:#f2a91f !important; }
.st-key-battle_answer_arena [data-testid="column"]:nth-child(4) button { background:#d84f70 !important; }
.st-key-battle_answer_arena button:hover { transform:translateY(-3px); border-color:#fff !important;
  box-shadow:0 12px 22px rgba(23,35,58,.22) !important; }
.battle-selected-answer { margin:10px 0 4px; padding:9px 12px; border-radius:10px;
  background:#e8f2ff; border:1px solid #9fc1eb; color:#123f78; text-align:center; font-weight:800; }
[class*="st-key-leave_battle_"] button { background:#c62828 !important;
  border-color:#c62828 !important; color:#fff !important; font-weight:800 !important; }
[class*="st-key-leave_battle_"] button:hover { background:#a71919 !important;
  border-color:#a71919 !important; }
[class*="st-key-cancel_challenge_"] button { background:#c62828 !important;
  border-color:#c62828 !important; color:#fff !important; font-weight:800 !important; }
[class*="st-key-cancel_challenge_"] button:hover { background:#a71919 !important;
  border-color:#a71919 !important; }
[data-testid="stTable"] td,[data-testid="stTable"] th { white-space:normal !important;
  overflow-wrap:anywhere !important; vertical-align:top !important; }
.hero h1 {
  color:var(--ink);
  margin:0;
  font-size:1.72rem;
  line-height:1.12;
  font-weight:800;
  letter-spacing:-.045em;
}
.hero p { color:#536174 !important; margin:0; }
.metric-card,.panel { background:linear-gradient(145deg,#fff,#f8fbff); border:1px solid var(--line); border-top:4px solid var(--brand); border-radius:18px; padding:18px 20px;
  box-shadow:0 4px 14px rgba(0,0,0,.045); }
.metric-card:nth-child(3n+2) { border-top-color:var(--cyan); }
.metric-card:nth-child(3n) { border-top-color:var(--gold); }
.metric-label { color:var(--muted); font-size:.79rem; font-weight:700; text-transform:uppercase; letter-spacing:.06em; }
.metric-value { color:#17233a; font-family:'Manrope'; font-size:1.7rem; font-weight:800; margin:.15rem 0; }
.metric-note { color:var(--muted); font-size:.82rem; }
.badge-grid {
  display:grid;
  grid-template-columns:repeat(4,minmax(0,1fr));
  gap:14px;
  margin:.5rem 0 1rem;
}
.badge-card {
  position:relative;
  overflow:hidden;
  min-width:0;
  padding:14px 12px 13px;
  text-align:center;
  background:linear-gradient(150deg,#fff 10%,#eef6ff 100%);
  border:1px solid #c8d8eb;
  border-top:4px solid var(--brand);
  border-radius:18px;
  box-shadow:0 5px 16px rgba(31,93,170,.08);
}
.badge-card:nth-child(2) { border-top-color:#12a7a0; }
.badge-card:nth-child(3) { border-top-color:#3988dc; }
.badge-card:nth-child(4) { border-top-color:#8b62b6; }
.badge-card img {
  display:block;
  width:min(100%,150px);
  aspect-ratio:1;
  object-fit:contain;
  margin:0 auto 8px;
  filter:drop-shadow(0 5px 7px rgba(16,37,67,.17));
}
.badge-card.locked img { filter:grayscale(.92); opacity:.3; }
.badge-card.locked { background:#f6f8fb; border-color:#d8dee7; }
.badge-name { color:var(--ink); font-size:.92rem; font-weight:800; text-transform:uppercase; }
.badge-requirement { color:var(--muted); font-size:.76rem; margin:3px 0 8px; }
.badge-status {
  display:inline-block;
  padding:3px 9px;
  color:#126543;
  background:#dcf5e9;
  border:1px solid #a8dfc7;
  border-radius:999px;
  font-size:.68rem;
  font-weight:800;
  letter-spacing:.05em;
}
.badge-card.locked .badge-status {
  color:#687487;
  background:#eef1f5;
  border-color:#d7dce4;
}
.login-badges {
  margin:10px auto 14px;
  padding:10px 11px;
  background:linear-gradient(145deg,rgba(255,255,255,.92),rgba(235,245,255,.92));
  border:1px solid #c9d9eb;
  border-radius:16px;
  box-shadow:0 5px 18px rgba(31,93,170,.07);
}
.login-badge-row {
  display:grid;
  grid-template-columns:repeat(4,minmax(0,1fr));
  gap:7px;
}
.login-badge-row + .login-badge-row { margin-top:7px; }
.login-badge-item {
  min-width:0;
  padding:4px;
  background:#fff;
  border:1px solid #dce5ef;
  border-radius:12px;
}
.login-badge-item img {
  display:block;
  width:100%;
  max-width:72px;
  aspect-ratio:1;
  object-fit:contain;
  margin:auto;
  filter:drop-shadow(0 3px 4px rgba(18,42,76,.13));
}
.login-copyright {
  margin:12px 0 0;
  color:#6b7788;
  font-size:.76rem;
  font-weight:500;
  line-height:1.4;
  letter-spacing:.01em;
  text-align:center;
}
.katex-display {
  overflow-x:auto;
  overflow-y:hidden;
  padding:.2rem 0;
}
.quiz-question {
  margin:1rem 0 .35rem;
  padding:14px 16px;
  background:#fff;
  border:1px solid var(--line);
  border-left:4px solid var(--brand);
  border-radius:14px;
}
.result-grid { display:grid; grid-template-columns:repeat(3,minmax(0,1fr)); gap:14px; }
.result-card { background:#fff; border:1px solid var(--line); border-top:4px solid var(--brand);
  border-radius:16px; padding:17px 18px; box-shadow:0 4px 14px rgba(31,93,170,.07); }
.result-card:nth-child(3n+2) { border-top-color:var(--cyan); }
.result-card:nth-child(3n) { border-top-color:var(--gold); }
.result-title { color:var(--ink); font-weight:800; font-size:.86rem; letter-spacing:.035em; }
.result-mark { color:var(--brand-dark); font-family:'Manrope'; font-size:1.8rem; font-weight:800; margin:.3rem 0; }
.result-meta { color:var(--muted); font-size:.78rem; text-transform:uppercase; letter-spacing:.04em; }
.pill { display:inline-block; border-radius:999px; padding:4px 9px; font-size:.73rem; font-weight:700;
  color:#174c87; background:#e8f1fc; border:1px solid #b8d2ef; }
.brand { font-family:'Manrope'; font-size:1.35rem; font-weight:800; letter-spacing:-.04em; color:#17233a; }
.brandmark { display:inline-grid; place-items:center; width:29px; height:29px; margin-right:8px; border-radius:9px;
  background:var(--brand); color:white; }
.userbox { background:linear-gradient(120deg,#e7f1ff,#e6f8f6); border:1px solid #bdd6ed; color:#17233a; padding:12px; border-radius:14px; margin:14px 0 8px; }
.userbox b { color:#17233a !important; }
.userbox small { color:#5f6b7a !important; }
.empty { text-align:center; padding:44px 20px; color:var(--muted); background:white; border:1px dashed #ccd0dc; border-radius:18px; }
.stButton > button, .stDownloadButton > button { border-radius:10px; font-weight:700; min-height:2.65rem; color:#171717; border-color:#bdbdb9; background:#fff; }
.stButton > button p, .stDownloadButton > button p { color:#171717 !important; }
.stButton > button:hover, .stDownloadButton > button:hover { color:var(--brand); border-color:var(--brand); }
.stButton > button[kind="primary"] { background:var(--brand) !important; border-color:var(--brand) !important; color:white !important; }
.stButton > button[kind="primary"] p { color:white !important; }
.stButton > button[kind="primary"]:hover { background:var(--brand-dark) !important; border-color:var(--brand-dark) !important; color:white !important; }

/* Segmented filters: white unselected tabs, blue selected tab, readable labels. */
[data-testid="stSegmentedControl"] > div { background:white !important; border:1px solid #b8b8b4 !important; }
[data-testid="stSegmentedControl"] button,
[data-testid="stBaseButton-segmented_control"] {
  background:white !important; border-color:#d4d4d0 !important; color:#171717 !important;
}
[data-testid="stSegmentedControl"] button:hover,
[data-testid="stBaseButton-segmented_control"]:hover {
  background:#edf4fc !important; color:#154b8c !important;
}
[data-testid="stSegmentedControl"] button p,
[data-testid="stSegmentedControl"] button span,
[data-testid="stBaseButton-segmented_control"] p,
[data-testid="stBaseButton-segmented_control"] span { color:#171717 !important; }
[data-testid="stSegmentedControl"] button[aria-pressed="true"],
[data-testid="stBaseButton-segmented_control"][aria-pressed="true"] {
  background:var(--brand) !important; border-color:var(--brand) !important;
}
[data-testid="stSegmentedControl"] button[aria-pressed="true"] p,
[data-testid="stSegmentedControl"] button[aria-pressed="true"] span,
[data-testid="stBaseButton-segmented_control"][aria-pressed="true"] p,
[data-testid="stBaseButton-segmented_control"][aria-pressed="true"] span { color:white !important; }

/* Form controls must stay light even when the OS or Streamlit defaults are dark. */
[data-testid="stFileUploader"] { border-radius:14px; background:white !important; color:#171717 !important; }
[data-testid="stFileUploaderDropzone"],
[data-testid="stFileUploaderDropzone"] > div {
  background:#fafafa !important; border-color:#b8b8b4 !important; color:#171717 !important;
}
[data-testid="stFileUploaderDropzone"] p,
[data-testid="stFileUploaderDropzone"] span,
[data-testid="stFileUploaderDropzone"] small { color:#363636 !important; }
[data-testid="stFileUploaderDropzone"] button {
  background:white !important; border:1px solid #9b9b97 !important; color:#171717 !important;
}
[data-testid="stFileUploaderDropzone"] button p { color:#171717 !important; }
[data-baseweb="input"] > div, [data-baseweb="textarea"] > div,
[data-testid="stTextInput"] > div > div, [data-testid="stTextArea"] > div > div {
  background:white !important; color:#171717 !important;
}
[data-baseweb="input"] input, [data-baseweb="textarea"] textarea,
[data-testid="stTextInput"] input, [data-testid="stTextArea"] textarea {
  background:white !important; color:#171717 !important; -webkit-text-fill-color:#171717 !important;
  border-color:#aaa !important; caret-color:var(--brand);
}
[data-baseweb="input"] input::placeholder, [data-baseweb="textarea"] textarea::placeholder { color:#737373 !important; opacity:1; }
[data-baseweb="tab-list"] { background:#e8f0f9; border-radius:12px; padding:4px; gap:3px; }
[data-testid="stAlert"] { color:#171717; }
[data-testid="stAlert"] p, [data-testid="stAlert"] span { color:#171717 !important; }
[aria-disabled="true"], button:disabled { opacity:1 !important; }
button:disabled, button:disabled p, button:disabled span {
  background:#efefed !important; color:#686868 !important; border-color:#d3d3cf !important;
}
[data-testid="stDataFrame"] { border:1px solid var(--line); border-radius:14px; overflow:hidden; }

/* Final accessibility layer: never rely on hover to reveal wording. */
[data-testid="stHeader"],
[data-testid="stToolbar"],
[data-testid="stDecoration"] { background:#fff !important; color:#171717 !important; }
[data-testid="stHeader"] * { color:#171717 !important; }
[data-testid="stAppViewContainer"],
[data-testid="stMain"],
[data-testid="stMainBlockContainer"] { color:#171717 !important; }
[data-testid="stMainBlockContainer"] label,
[data-testid="stMainBlockContainer"] label *,
[data-testid="stMainBlockContainer"] p,
[data-testid="stMainBlockContainer"] span { text-shadow:none !important; }
[data-testid="stSidebar"] [data-testid="stCaptionContainer"],
[data-testid="stSidebar"] [data-testid="stCaptionContainer"] *,
[data-testid="stSidebar"] small { color:#5b5b57 !important; opacity:1 !important; }
[data-testid="stImage"] {
  width:100% !important;
  display:flex !important;
  justify-content:center !important;
  margin-left:auto !important;
  margin-right:auto !important;
  text-align:center !important;
}
[data-testid="stImage"] img {
  display:block !important;
  margin-left:auto !important;
  margin-right:auto !important;
}

/* A collapsed preference must never make desktop navigation disappear. */
@media(min-width:701px){
  [class*="st-key-mobile_navigation_"] {
    display:none !important;
  }
  [data-testid="stVerticalBlockBorderWrapper"]:has(.mobile-nav-marker) {
    display:none !important;
  }
  section[data-testid="stSidebar"] {
    display:block !important;
    visibility:visible !important;
    min-width:280px !important;
    width:280px !important;
    transform:translateX(0) !important;
  }
}

/* Native buttons, form buttons and segmented button groups. */
button[kind="secondary"],
button[kind="tertiary"],
button[kind="segmented_control"],
[data-testid*="BaseButton-secondary"],
[data-testid*="BaseButton-tertiary"],
[data-testid*="BaseButton-segmented"] {
  background:#fff !important;
  color:#171717 !important;
  border-color:#aaa9a4 !important;
}
button[kind="secondary"] *,
button[kind="tertiary"] *,
button[kind="segmented_control"] *,
[data-testid*="BaseButton-secondary"] *,
[data-testid*="BaseButton-tertiary"] *,
[data-testid*="BaseButton-segmented"] * { color:#171717 !important; opacity:1 !important; }
button[kind="primary"],
[data-testid*="BaseButton-primary"] {
  background:#1f5daa !important; color:#fff !important; border-color:#1f5daa !important;
}
button[kind="primary"] *,
[data-testid*="BaseButton-primary"] * { color:#fff !important; opacity:1 !important; }
button[kind="segmented_control"][aria-pressed="true"],
button[kind="segmented_control"][aria-checked="true"],
[data-testid*="BaseButton-segmented"][aria-pressed="true"],
[data-testid*="BaseButton-segmented"][aria-checked="true"] {
  background:#1f5daa !important; border-color:#1f5daa !important;
}
button[kind="segmented_control"][aria-pressed="true"] *,
button[kind="segmented_control"][aria-checked="true"] *,
[data-testid*="BaseButton-segmented"][aria-pressed="true"] *,
[data-testid*="BaseButton-segmented"][aria-checked="true"] * { color:#fff !important; }

/* Tabs and menu wording. */
[data-baseweb="tab-list"] { background:#e8f0f9 !important; border:1px solid #cfdeed; }
[data-baseweb="tab"] { color:#2b2b29 !important; opacity:1 !important; }
[data-baseweb="tab"] * { color:#2b2b29 !important; opacity:1 !important; }
[data-baseweb="tab"][aria-selected="true"],
[data-baseweb="tab"][aria-selected="true"] {
  background:#fff !important; border-radius:9px; box-shadow:0 2px 8px rgba(31,93,170,.12);
}
[data-baseweb="tab"][aria-selected="true"],
[data-baseweb="tab"][aria-selected="true"] * { color:#154b8c !important; font-weight:700; }

/* Every field has a light surface and a dark value/placeholder. */
input, textarea, [contenteditable="true"],
[data-baseweb="select"] > div {
  background:#fff !important; color:#171717 !important; -webkit-text-fill-color:#171717 !important;
}
input::placeholder, textarea::placeholder { color:#696965 !important; opacity:1 !important; }
[data-baseweb="select"] *, [role="option"], [role="option"] * {
  color:#171717 !important; opacity:1 !important;
}
[role="listbox"], [role="option"] { background:#fff !important; }

@media(max-width:700px){
  .st-key-battle_matchup { padding:12px 10px; border-radius:14px; }
  .battle-matchup-grid { gap:7px; }
  .battle-player-name { font-size:.6rem; }
  .battle-player-score { font-size:1.55rem; }
  .battle-versus { width:34px; height:34px; font-size:.65rem; }
  .st-key-battle_question_stage { min-height:100px; padding:17px 14px; }
  .st-key-battle_question_stage p,.st-key-battle_question_stage h3 { font-size:.95rem; }
  .st-key-battle_answer_arena [data-testid="stHorizontalBlock"] {
    display:grid !important; grid-template-columns:repeat(2,minmax(0,1fr)); gap:8px;
  }
  .st-key-battle_answer_arena [data-testid="column"] { width:100% !important; }
  .st-key-battle_answer_arena button {
    min-height:132px; padding:12px 9px !important; font-size:.86rem !important;
  }
  /* Keep Streamlit chrome hidden, but restore the mobile sidebar opener for Admin. */
  [data-testid="stHeader"] {
    display:none !important;
    visibility:hidden !important;
    height:0 !important;
    min-height:0 !important;
    background:transparent !important;
  }
  [data-testid="stHeader"] [data-testid="stToolbar"],
  [data-testid="stHeader"] [data-testid="stToolbarActions"],
  [data-testid="stHeader"] [data-testid="stStatusWidget"],
  [data-testid="stHeader"] [data-testid="stDeployButton"] {
    display:none !important;
  }
  [data-testid="collapsedControl"],
  [data-testid="stExpandSidebarButton"] {
    display:flex !important;
    visibility:visible !important;
    position:fixed !important;
    top:.7rem !important;
    left:.7rem !important;
    z-index:1000000 !important;
  }
  [data-testid="collapsedControl"] button,
  [data-testid="stExpandSidebarButton"] {
    width:2.75rem !important;
    height:2.75rem !important;
    min-height:2.75rem !important;
    padding:.45rem !important;
    border:1px solid #c4d1df !important;
    border-radius:12px !important;
    background:#fff !important;
    box-shadow:0 4px 14px rgba(23,35,58,.14) !important;
  }
  [data-testid="collapsedControl"] button *,
  [data-testid="collapsedControl"] svg,
  [data-testid="stExpandSidebarButton"] *,
  [data-testid="stExpandSidebarButton"] svg {
    color:#17233a !important;
    fill:#17233a !important;
  }
  body:has(.student-sidebar-marker) .block-container {
    padding:.35rem 0.72rem 4.5rem !important;
  }
  .hero {
    padding:13px 14px;
    margin-bottom:12px;
    border-radius:13px;
  }
  .hero:before { top:12px; bottom:12px; width:3px; }
  .hero-title:before {
    width:6px;
    height:27px;
    margin-right:11px;
    box-shadow:0 0 0 4px rgba(31,93,170,.06);
  }
  .hero h1 { font-size:1.3rem; line-height:1.15; }
  body:has(.student-sidebar-marker) .hero {
    padding:15px 16px;
    margin-bottom:12px;
    border-radius:13px;
  }
  body:has(.student-sidebar-marker) .hero h1 {
    font-size:1.42rem;
    line-height:1.18;
  }
  .hero-inner { gap:10px; }
  .hero-brand { min-width:78px; padding:5px 7px 4px; border-radius:11px; }
  .hero-brand img { width:46px; height:46px; }
  .hero-mode { min-height:21px; padding:3px 6px; font-size:.46rem; }
  .hero-identity { font-size:.58rem; max-width:110px; overflow:hidden; text-overflow:ellipsis; }
  body:has(.student-sidebar-marker) .hero p {
    font-size:.88rem;
    line-height:1.4;
  }
  body:has(.student-sidebar-marker) .topline { font-size:.64rem; }
  body:has(.student-sidebar-marker) .metric-card,
  body:has(.student-sidebar-marker) .panel {
    padding:13px 14px;
    border-radius:13px;
  }
  body:has(.student-sidebar-marker) .metric-value { font-size:1.32rem; }
  body:has(.student-sidebar-marker) [data-testid="stVerticalBlockBorderWrapper"] {
    border-radius:13px !important;
  }
  body:has(.student-sidebar-marker) [data-testid="stPlotlyChart"] {
    background:#fff;
    border:1px solid var(--line);
    border-radius:13px;
    overflow:hidden;
  }
  body:has(.student-sidebar-marker) [data-testid="stDataFrame"] {
    font-size:.78rem;
  }
  .result-grid { grid-template-columns:1fr; gap:10px; }
  .badge-grid { grid-template-columns:repeat(2,minmax(0,1fr)); gap:9px; }
  .badge-card { padding:10px 7px 11px; border-radius:14px; }
  .badge-card img { width:min(100%,112px); margin-bottom:6px; }
  .badge-name { font-size:.78rem; }
  .badge-requirement { font-size:.68rem; }
  body:has(.student-sidebar-marker) button {
    min-height:2.75rem;
    font-size:.88rem;
  }
  body:has(.student-sidebar-marker) [data-testid="stSegmentedControl"] {
    overflow-x:auto;
    scrollbar-width:none;
  }
  body:has(.student-sidebar-marker) [data-testid="stSegmentedControl"] > div {
    min-width:max-content;
  }

  .block-container { padding:.35rem .9rem 4.5rem !important; }
  [data-testid="stVerticalBlockBorderWrapper"]:has(.mobile-nav-marker) {
    display:flex !important;
    margin-bottom:.25rem;
  }
  [class*="st-key-mobile_navigation_"] {
    display:block !important;
    margin-top:0 !important;
    padding-top:0 !important;
  }
  [class*="st-key-mobile_navigation_"] [data-baseweb="select"],
  [class*="st-key-mobile_navigation_"] [data-baseweb="select"] > div,
  [class*="st-key-mobile_navigation_"] [data-baseweb="select"] > div > div {
    background-color:#17834d !important;
    border-color:#17834d !important;
    color:#fff !important;
  }
  [class*="st-key-mobile_navigation_"] [data-baseweb="select"] span,
  [class*="st-key-mobile_navigation_"] [data-baseweb="select"] input {
    color:#fff !important;
    -webkit-text-fill-color:#fff !important;
  }
  [class*="st-key-mobile_navigation_"] [data-baseweb="select"] svg {
    fill:#fff !important;
  }
  [data-testid="stVerticalBlockBorderWrapper"]:has(.mobile-nav-marker)
  [data-testid="stHorizontalBlock"] {
    display:flex !important;
    flex-direction:row !important;
    flex-wrap:nowrap !important;
    gap:.55rem !important;
  }
  [data-testid="stVerticalBlockBorderWrapper"]:has(.mobile-nav-marker)
  [data-testid="stColumn"] {
    min-width:0 !important;
  }
  [class*="st-key-mobile_sign_out_"] button {
    background:#c62828 !important;
    border-color:#c62828 !important;
    color:#fff !important;
  }
  [class*="st-key-mobile_sign_out_"] button *,
  [class*="st-key-mobile_sign_out_"] button p {
    color:#fff !important;
  }
  [class*="st-key-mobile_sign_out_"] button:hover {
    background:#a91f1f !important;
    border-color:#a91f1f !important;
  }
  [data-testid="stVerticalBlockBorderWrapper"]:has(.mobile-nav-marker)
  [data-baseweb="select"],
  [data-testid="stVerticalBlockBorderWrapper"]:has(.mobile-nav-marker)
  [data-baseweb="select"] > div,
  [data-testid="stVerticalBlockBorderWrapper"]:has(.mobile-nav-marker)
  [data-baseweb="select"] > div > div {
    background-color:#17834d !important;
    border-color:#17834d !important;
    color:#fff !important;
    box-shadow:none !important;
  }
  [data-testid="stVerticalBlockBorderWrapper"]:has(.mobile-nav-marker)
  [data-baseweb="select"] span,
  [data-testid="stVerticalBlockBorderWrapper"]:has(.mobile-nav-marker)
  [data-baseweb="select"] input {
    color:#fff !important;
    -webkit-text-fill-color:#fff !important;
    background:transparent !important;
  }
  [data-testid="stVerticalBlockBorderWrapper"]:has(.mobile-nav-marker)
  [data-baseweb="select"] svg {
    fill:#fff !important;
  }
  .hero { padding:20px; border-radius:17px; }
  .hero h1 { font-size:1.55rem; }
  .metric-value { font-size:1.4rem; }
}
</style>
"""
st.markdown(CSS, unsafe_allow_html=True)


DEMO_STUDENTS = pd.DataFrame(
    [
        {"student_id": "S24001", "name": "Alya Sofea", "programme": "Digital Technology", "cohort": "2024", "email": "alya@example.edu", "XPTEAM": "J1T2(A)"},
        {"student_id": "S24002", "name": "Haziq Amir", "programme": "Digital Technology", "cohort": "2024", "email": "haziq@example.edu", "XPTEAM": "J1T2(A)"},
        {"student_id": "S24003", "name": "Mei Lin", "programme": "Information Systems", "cohort": "2024", "email": "meilin@example.edu"},
        {"student_id": "S24004", "name": "Arjun Kumar", "programme": "Information Systems", "cohort": "2024", "email": "arjun@example.edu"},
        {"student_id": "S24005", "name": "Nur Iman", "programme": "Digital Technology", "cohort": "2024", "email": "iman@example.edu"},
    ]
)
DEMO_PROGRESS = pd.DataFrame(
    [
        {"student_id": "S24001", "assignment": 87, "pb": 82, "task": 94, "xp": 2460, "badge": 8},
        {"student_id": "S24002", "assignment": 81, "pb": 78, "task": 89, "xp": 2180, "badge": 7},
        {"student_id": "S24003", "assignment": 92, "pb": 91, "task": 86, "xp": 2720, "badge": 10},
        {"student_id": "S24004", "assignment": 74, "pb": 80, "task": 77, "xp": 1840, "badge": 5},
        {"student_id": "S24005", "assignment": 88, "pb": 85, "task": 91, "xp": 2530, "badge": 9},
    ]
)
EMPTY_MATERIALS = pd.DataFrame(
    columns=[
        "id", "title", "course", "chapter", "material_type", "type",
        "file_path", "student_visible", "quiz_source", "uploaded_at",
    ]
)


def db() -> Client | None:
    if create_client is None:
        return None
    if "_supabase_client" in st.session_state:
        return st.session_state["_supabase_client"]
    try:
        database_url = st.secrets.get("DATABASE_URL")
        if not database_url:
            return None
        client = create_client(
            database_url,
            s3_endpoint=st.secrets.get("NEON_S3_ENDPOINT"),
            s3_region=st.secrets.get("NEON_S3_REGION"),
            s3_access_key_id=st.secrets.get("NEON_S3_ACCESS_KEY_ID"),
            s3_secret_access_key=st.secrets.get("NEON_S3_SECRET_ACCESS_KEY"),
        )
        st.session_state["_supabase_client"] = client
        return client
    except Exception:
        return None


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt(rounds=12)).decode("utf-8")


def valid_password(password: str) -> bool:
    return (
        len(password) >= 10
        and any(c.isupper() for c in password)
        and any(c.islower() for c in password)
        and any(c.isdigit() for c in password)
    )


SESSION_QUERY_KEY = "xplms_session"
SESSION_LIFETIME_DAYS = 30


def user_from_account(account: dict[str, Any]) -> dict[str, Any]:
    """Convert a database account into the app's session identity."""
    return {
        "name": account["full_name"],
        "email": account.get("email"),
        "role": (
            "Admin" if account.get("role") == "lecturer"
            else str(account.get("role", "student")).title()
        ),
        "id": str(account["id"]),
        "no_matrik": account.get("NO MATRIK"),
        "must_change_password": account.get("must_change_password", False),
    }


def create_persistent_session(user_id: str) -> None:
    """Create a revocable bearer token so browser refresh keeps the login."""
    token = secrets.token_urlsafe(48)
    token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()
    expires_at = datetime.now(ZoneInfo("UTC")) + timedelta(
        days=SESSION_LIFETIME_DAYS
    )
    db().table("app_sessions").insert({
        "user_id": user_id,
        "token_hash": token_hash,
        "expires_at": expires_at.isoformat(),
    }).execute()
    st.query_params[SESSION_QUERY_KEY] = token


def restore_persistent_session() -> bool:
    """Restore an active app account from the refresh-safe URL token."""
    token = str(st.query_params.get(SESSION_QUERY_KEY, "")).strip()
    if not token or not db():
        return False
    try:
        token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()
        sessions = (
            db().table("app_sessions")
            .select("user_id,expires_at,revoked_at")
            .eq("token_hash", token_hash).limit(1).execute().data
        )
        session = sessions[0] if sessions else None
        expiry = pd.to_datetime(
            session.get("expires_at") if session else None,
            errors="coerce", utc=True,
        )
        if (
            not session or session.get("revoked_at")
            or pd.isna(expiry)
            or expiry.to_pydatetime() <= datetime.now(ZoneInfo("UTC"))
        ):
            st.query_params.pop(SESSION_QUERY_KEY, None)
            return False
        accounts = (
            db().table("app_users")
            .select('id,email,full_name,role,"NO MATRIK",active,must_change_password')
            .eq("id", session["user_id"]).eq("active", True)
            .limit(1).execute().data
        )
        if not accounts:
            st.query_params.pop(SESSION_QUERY_KEY, None)
            return False
        st.session_state.user = user_from_account(accounts[0])
        st.cache_data.clear()
        return True
    except Exception:
        return False


def sign_out() -> None:
    """Revoke the current persistent token and clear local app state."""
    token = str(st.query_params.get(SESSION_QUERY_KEY, "")).strip()
    if token and db():
        try:
            token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()
            db().table("app_sessions").update({
                "revoked_at": datetime.now(ZoneInfo("UTC")).isoformat()
            }).eq("token_hash", token_hash).execute()
        except Exception:
            pass
    st.query_params.pop(SESSION_QUERY_KEY, None)
    st.session_state.clear()
    st.rerun()


def is_demo() -> bool:
    """Keep preview sessions completely isolated from Supabase."""
    user = st.session_state.get("user", {})
    return user.get("id") == "demo"


def is_admin_student_preview() -> bool:
    """True when an administrator is viewing the app as a real student."""
    user = st.session_state.get("user", {})
    return (
        user.get("role") == "Admin"
        and st.session_state.get("admin_preview_role") == "Student"
    )


def current_user() -> dict[str, Any]:
    """Return the effective student during preview without replacing the admin."""
    if is_admin_student_preview():
        preview_user = st.session_state.get("preview_student_user")
        if preview_user:
            return preview_user
    return st.session_state.get("user", {})


def is_read_only_session() -> bool:
    return is_demo() or is_admin_student_preview()


def clear_student_preview_state() -> None:
    """Discard temporary preview identity, answers and form widget state."""
    removable_prefixes = (
        "daily_answer_",
        "daily_quiz_",
        "student_xp_request",
        "preview_",
    )
    for key in list(st.session_state):
        if str(key).startswith(removable_prefixes):
            del st.session_state[key]


def ensure_preview_student() -> dict[str, Any] | None:
    selected_id = st.session_state.get("admin_preview_student_id")
    existing = st.session_state.get("preview_student_user")
    if existing and (
        selected_id is None or str(existing.get("id")) == str(selected_id)
    ):
        return existing
    client = db()
    if not client:
        return None
    try:
        rows = (
            client.table("app_users")
            .select('id,full_name,username,email,role,active,"NO MATRIK"')
            .eq("role", "student")
            .eq("active", True)
            .execute()
            .data
        )
        candidates = [
            row for row in rows
            if str(row.get("NO MATRIK") or "").strip()
        ]
        if not candidates:
            return None
        selected = next(
            (
                row for row in candidates
                if str(row.get("id")) == str(selected_id)
            ),
            candidates[0],
        )
        st.session_state.admin_preview_student_id = selected["id"]
        preview_user = {
            "id": selected["id"],
            "name": selected.get("full_name") or selected.get("username") or "Student",
            "username": selected.get("username"),
            "email": selected.get("email"),
            "role": "Student",
            "no_matrik": selected.get("NO MATRIK"),
            "preview_only": True,
        }
        st.session_state.preview_student_user = preview_user
        return preview_user
    except Exception:
        return None


@st.cache_data(ttl=30, show_spinner=False)
def _cached_table_rows(name: str) -> list[dict[str, Any]]:
    """Keep shared Supabase reads out of Streamlit's frequent reruns."""
    client = db()
    if not client:
        raise RuntimeError("Supabase is unavailable.")
    return client.table(name).select("*").execute().data or []


@st.cache_data(ttl=30, show_spinner=False)
def _cached_student_rows(name: str, matric: str) -> list[dict[str, Any]]:
    """Cache a single student's record without transferring the full table."""
    client = db()
    if not client:
        raise RuntimeError("Supabase is unavailable.")
    return (
        client.table(name)
        .select("*")
        .eq("NO MATRIK", matric)
        .limit(1)
        .execute()
        .data
        or []
    )


@st.cache_data(ttl=20, show_spinner=False)
def _cached_filtered_rows(
    name: str, column: str, value: str
) -> list[dict[str, Any]]:
    """Cache short-lived user-scoped lists such as XP history and requests."""
    client = db()
    if not client:
        raise RuntimeError("Supabase is unavailable.")
    return (
        client.table(name)
        .select("*")
        .eq(column, value)
        .execute()
        .data
        or []
    )


def invalidate_table_cache(*table_names: str) -> None:
    """Invalidate only mutated Supabase tables instead of every app cache."""
    for table_name in set(table_names):
        try:
            _cached_table_rows.clear(table_name)
        except Exception:
            _cached_table_rows.clear()
            break
    if table_names:
        try:
            _cached_filtered_rows.clear()
            _cached_student_rows.clear()
        except Exception:
            pass


def refresh_after_mutation(*table_names: str) -> None:
    """Show a database mutation immediately with a targeted page rerun."""
    invalidate_table_cache(*table_names)
    st.rerun()


@st.cache_data(ttl=540, show_spinner=False)
def _cached_material_url(file_path: str) -> str:
    """Reuse signed material URLs instead of signing every file on each rerun."""
    client = db()
    if not client:
        raise RuntimeError("Supabase is unavailable.")
    signed = client.storage.from_("materials").create_signed_url(file_path, 600)
    url = signed.get("signedURL") or signed.get("signedUrl")
    if not url:
        raise ValueError("No signed material URL returned.")
    return str(url)


def fetch_table(name: str, fallback: pd.DataFrame) -> tuple[pd.DataFrame, bool]:
    if is_demo():
        return fallback.copy(), False
    if db():
        try:
            rows = _cached_table_rows(name)
            return (pd.DataFrame(rows), True) if rows else (fallback.copy(), True)
        except Exception:
            pass
    return fallback.copy(), False


def fetch_student_row(
    name: str, matric: Any, fallback: pd.DataFrame
) -> tuple[pd.DataFrame, bool]:
    """Fetch one student's row instead of transferring the whole table."""
    if is_demo():
        return fallback.head(1).copy(), False
    if db() and matric:
        try:
            rows = _cached_student_rows(name, str(matric))
            return pd.DataFrame(rows), True
        except Exception:
            pass
    return fallback.head(0).copy(), False


def fetch_filtered_table(
    name: str,
    column: str,
    value: Any,
    fallback: pd.DataFrame | None = None,
) -> tuple[pd.DataFrame, bool]:
    """Fetch only matching rows for student-scoped histories."""
    fallback = fallback if fallback is not None else pd.DataFrame()
    if is_demo():
        return fallback.copy(), False
    if db() and value is not None:
        try:
            rows = _cached_filtered_rows(name, column, str(value))
            return pd.DataFrame(rows), True
        except Exception:
            pass
    return fallback.copy(), False


def upsert_rows(name: str, frame: pd.DataFrame) -> tuple[bool, str]:
    if is_read_only_session():
        return False, "Preview mode is read-only. No Supabase data was changed."
    client = db()
    if not client:
        return False, "Supabase is unavailable. No data was changed."
    try:
        clean = frame.where(pd.notna(frame), None).to_dict("records")
        client.table(name).upsert(clean).execute()
        invalidate_table_cache(name)
        return True, f"{len(clean)} records saved."
    except Exception as exc:
        return False, f"Could not save records: {exc}"


def upload_file(bucket: str, path: str, data: bytes, content_type: str) -> tuple[bool, str]:
    if is_read_only_session():
        return False, "Preview mode is read-only. No file was uploaded."
    client = db()
    if not client:
        return False, "Supabase storage is unavailable."
    try:
        client.storage.from_(bucket).upload(path, data, {"content-type": content_type, "upsert": "true"})
        return True, path
    except Exception as exc:
        return False, str(exc)


def extract_material_text(filename: str, data: bytes) -> str:
    extension = filename.lower().rsplit(".", 1)[-1]
    if extension == "pdf" and PdfReader:
        return "\n".join(page.extract_text() or "" for page in PdfReader(io.BytesIO(data)).pages)
    if extension == "docx" and Document:
        document = Document(io.BytesIO(data))
        return "\n".join(paragraph.text for paragraph in document.paragraphs)
    if extension == "pptx" and Presentation:
        presentation = Presentation(io.BytesIO(data))
        return "\n".join(
            shape.text
            for slide in presentation.slides
            for shape in slide.shapes
            if hasattr(shape, "text")
        )
    if extension in {"txt", "md", "csv"}:
        return data.decode("utf-8", errors="ignore")
    raise ValueError("Quiz generation supports PDF, DOCX, PPTX, TXT, MD and CSV materials.")


def sanitize_quiz_text(value: Any) -> str:
    """Remove control characters that PostgreSQL text/JSON cannot store."""
    text = str(value or "").replace("\x00", "")
    return re.sub(r"[\x01-\x08\x0b\x0c\x0e-\x1f\x7f]", "", text).strip()


def openai_api_key() -> str:
    """Read the server-side key without ever exposing it in the interface."""
    return str(
        st.secrets.get("OPENAI_API_KEY", "")
        or os.getenv("OPENAI_API_KEY", "")
    ).strip()


def generate_chapter_quiz_bank(
    materials: pd.DataFrame,
    chapter: int,
    discard_existing: bool = False,
    question_counts: dict[str, int] | None = None,
) -> tuple[bool, str]:
    api_key = openai_api_key()
    if not api_key or OpenAI is None:
        return (
            False,
            "OPENAI_API_KEY is unavailable to the app. Add it to Streamlit "
            "Secrets and restart the app.",
        )
    client = db()
    try:
        source_sections = []
        for _, material in materials.iterrows():
            file_path = str(material["file_path"])
            data = client.storage.from_("materials").download(file_path)
            extracted = sanitize_quiz_text(
                extract_material_text(file_path, data)
            )
            if extracted:
                source_sections.append(
                    f"### {sanitize_quiz_text(material.get('title', Path(file_path).name))}\n"
                    f"{extracted}"
                )
        source_text = sanitize_quiz_text("\n\n".join(source_sections))
        if len(source_text) < 200:
            return (
                False,
                "The selected materials do not contain enough readable text. "
                "Use PDF, DOCX, PPTX, TXT, MD or CSV source files.",
            )
        source_text = source_text[:100_000]
        openai_client = OpenAI(api_key=api_key)
        model = str(
            st.secrets.get("OPENAI_QUIZ_MODEL", "")
            or os.getenv("OPENAI_QUIZ_MODEL", "")
            or "gpt-5.6-luna"
        )
        requested_counts = {
            difficulty: max(0, int(count))
            for difficulty, count in (
                question_counts or QUIZ_BANK_DISTRIBUTION
            ).items()
            if difficulty in QUIZ_BANK_DISTRIBUTION
        }
        if not any(requested_counts.values()):
            return False, "Enter at least one question to generate."
        material_ids = materials["id"].astype(int).tolist()
        draft_rows = (
            client.table("quizzes")
            .select("*")
            .eq("chapter", int(chapter))
            .eq("status", "draft")
            .eq("generated_by_ai", True)
            .order("created_at", desc=True)
            .execute()
            .data
        )
        if discard_existing:
            for draft in draft_rows:
                if not draft.get("reviewed_at"):
                    client.table("quizzes").delete().eq(
                        "id", draft["id"]
                    ).execute()
            draft_rows = []
        quiz_row = next(
            (
                draft for draft in draft_rows
                if not draft.get("reviewed_at")
            ),
            None,
        )
        if quiz_row is None:
            quiz_row = client.table("quizzes").insert({
                "material_id": material_ids[0],
                "source_material_ids": material_ids,
                "chapter": int(chapter),
                "title": f"C{chapter} AI question bank",
                "instructions": (
                    "Daily set: 2 easy, 4 medium and 4 hard questions."
                ),
                "xp_reward": 1,
                "passing_score": 60,
                "status": "draft",
                "target_question_count": sum(requested_counts.values()),
                "generated_by_ai": True,
                "created_by": st.session_state.user["id"],
            }).execute().data[0]

        quiz_id = int(quiz_row["id"])
        existing_rows = (
            client.table("quiz_questions")
            .select("id,position,difficulty,question")
            .eq("quiz_id", quiz_id)
            .order("position")
            .execute()
            .data
        )
        normalized_questions = {
            re.sub(r"\W+", " ", sanitize_quiz_text(row["question"]).lower())
            .strip()
            for row in existing_rows
        }
        starting_total = len(existing_rows)
        next_position = max(
            [int(row.get("position", 0)) for row in existing_rows],
            default=0,
        ) + 1

        for difficulty, requested_count in requested_counts.items():
            remaining = requested_count
            stalled_attempts = 0
            while remaining:
                batch_size = min(20, remaining)
                recent_questions = [
                    row["question"] for row in existing_rows[-120:]
                ]
                response = openai_client.responses.parse(
                    model=model,
                    input=[
                        {
                            "role": "system",
                            "content": (
                                "Create fair educational multiple-choice questions "
                                "using only the supplied study material. Every question "
                                "must have four plausible options, exactly one correct "
                                "answer, and a concise explanation. Format every "
                                "mathematical expression as valid LaTeX wrapped in single "
                                "dollar delimiters. Use structures such as "
                                "$\\frac{x+1}{x-2}$, $\\sqrt{x-2}$, $x^{2}$ and "
                                "$(f\\circ g)(x)$. Do not flatten fractions or roots, "
                                "and do not use Unicode math symbols as substitutes for "
                                "LaTeX. Do not use trick questions, outside knowledge, "
                                "duplicates, or near-duplicates."
                            ),
                        },
                        {
                            "role": "user",
                            "content": (
                                f"CHAPTER C{chapter} STUDY MATERIAL:\n{source_text}"
                            ),
                        },
                        {
                            "role": "user",
                            "content": (
                                f"Create exactly {batch_size} {difficulty.upper()} "
                                "questions. Avoid these existing questions:\n"
                                f"{json.dumps(recent_questions, ensure_ascii=False)}"
                            ),
                        },
                    ],
                    text_format=GeneratedQuiz,
                )
                generated = response.output_parsed
                unique_batch: list[GeneratedQuestion] = []
                for item in generated.questions:
                    item.question = sanitize_quiz_text(item.question)
                    item.options = [
                        sanitize_quiz_text(option) for option in item.options
                    ]
                    item.explanation = sanitize_quiz_text(item.explanation)
                    normalized = re.sub(
                        r"\W+", " ", item.question.lower()
                    ).strip()
                    valid = (
                        normalized
                        and normalized not in normalized_questions
                        and len(item.options) == 4
                        and all(item.options)
                        and len(set(item.options)) == 4
                        and bool(item.explanation)
                    )
                    if valid:
                        normalized_questions.add(normalized)
                        unique_batch.append(item)
                if not unique_batch:
                    stalled_attempts += 1
                    if stalled_attempts >= 3:
                        saved_total = len(existing_rows)
                        return (
                            False,
                            f"Generation paused after adding "
                            f"{saved_total - starting_total} question(s). "
                            f"OpenAI repeatedly returned duplicate "
                            f"{difficulty} questions. Click Generate again to resume "
                            "without paying to regenerate saved questions.",
                        )
                    continue

                rows_to_save = []
                for item in unique_batch[:remaining]:
                    rows_to_save.append({
                        "quiz_id": quiz_id,
                        "position": next_position,
                        "difficulty": difficulty,
                        "question": item.question,
                        "options": item.options,
                        "correct_index": item.correct_index,
                        "explanation": item.explanation,
                    })
                    next_position += 1
                inserted = (
                    client.table("quiz_questions")
                    .insert(rows_to_save)
                    .execute()
                    .data
                )
                existing_rows.extend(inserted or rows_to_save)
                remaining -= len(rows_to_save)
                stalled_attempts = 0

        final_total = len(existing_rows)
        client.table("quizzes").update({
            "target_question_count": final_total,
            "source_material_ids": material_ids,
            "material_id": material_ids[0],
            "reviewed_at": None,
            "reviewed_by": None,
        }).eq("id", quiz_id).execute()
        added_text = ", ".join(
            f"{count} {difficulty}"
            for difficulty, count in requested_counts.items()
            if count
        )
        return (
            True,
            f"Added {sum(requested_counts.values())} question(s) to the C{chapter} "
            f"draft bank ({added_text}). The bank now contains {final_total} questions.",
        )
    except Exception as exc:
        return (
            False,
            "Generation paused safely. All previously saved questions remain "
            f"in Supabase and the next attempt will resume. Details: {exc}",
        )


def metric(label: str, value: str, note: str = "") -> None:
    note_html = f'<div class="metric-note">{note}</div>' if note else ""
    st.markdown(
        f'<div class="metric-card"><div class="metric-label">{label}</div>'
        f'<div class="metric-value">{value}</div>{note_html}</div>',
        unsafe_allow_html=True,
    )


def polish_chart(fig: Any) -> Any:
    """Keep Plotly typography readable regardless of the active Streamlit theme."""
    fig.update_layout(
        font=dict(family="DM Sans, sans-serif", color="#242424", size=13),
        title_font=dict(family="Manrope, sans-serif", color="#171717"),
        legend=dict(font=dict(color="#242424")),
        hoverlabel=dict(
            bgcolor="#ffffff",
            bordercolor="#1f5daa",
            font=dict(family="DM Sans, sans-serif", color="#171717", size=13),
        ),
    )
    fig.update_xaxes(
        tickfont=dict(color="#3f3f3f"),
        title_font=dict(color="#3f3f3f"),
        linecolor="#cfcfcb",
        gridcolor="#e9e9e6",
        zerolinecolor="#cfcfcb",
    )
    fig.update_yaxes(
        tickfont=dict(color="#3f3f3f"),
        title_font=dict(color="#3f3f3f"),
        linecolor="#cfcfcb",
        gridcolor="#e9e9e6",
        zerolinecolor="#cfcfcb",
    )
    return fig


def heading(eyebrow: str, title: str, copy: str = "") -> None:
    identity = html.escape(str(st.session_state.get("header_identity", "")))
    mode = html.escape(str(st.session_state.get("header_mode", "")))
    mode_class = html.escape(
        str(st.session_state.get("header_mode_class", "")), quote=True
    )
    mode_badge = (
        f'<span class="hero-mode {mode_class}">{mode}</span>' if mode else ""
    )
    st.markdown(
        f'<div class="hero"><div class="hero-inner">'
        f'<div class="hero-title"><h1>{html.escape(title.upper())}</h1></div>'
        f'<div class="hero-brand"><img src="data:image/png;base64,{LOGO_DATA}" '
        f'alt="XPLMS"><div class="hero-identity">{identity}</div>{mode_badge}</div>'
        f'</div></div>',
        unsafe_allow_html=True,
    )


def centered_image(path: Path, width: int, caption: str = "") -> None:
    """Render an image in a stable centred wrapper on desktop and mobile."""
    mime = "image/png" if path.suffix.lower() == ".png" else "image/jpeg"
    encoded = base64.b64encode(path.read_bytes()).decode("ascii")
    caption_html = (
        f'<div style="margin-bottom:7px;color:#5f6b7a;font-size:.68rem;'
        f'font-weight:800;letter-spacing:.14em">{caption}</div>'
        if caption
        else ""
    )
    st.markdown(
        f'<div style="width:100%;text-align:center">{caption_html}'
        f'<img src="data:{mime};base64,{encoded}" alt="" '
        f'style="display:block;width:{width}px;max-width:100%;height:auto;'
        f'margin:0 auto"></div>',
        unsafe_allow_html=True,
    )


def sync_navigation(source_key: str, active_key: str) -> None:
    st.session_state[active_key] = st.session_state[source_key]


def sync_admin_preview(source_key: str) -> None:
    selected_role = st.session_state[source_key]
    st.session_state.admin_preview_role = selected_role
    if selected_role == "Admin":
        clear_student_preview_state()


def sync_preview_student(source_key: str) -> None:
    """Apply the administrator's chosen student preview identity."""
    selected_id = st.session_state.get(source_key)
    if selected_id is None:
        return
    clear_student_preview_state()
    st.session_state.admin_preview_student_id = selected_id


def preview_student_choices() -> tuple[list[Any], dict[Any, str]]:
    """Return active student accounts and readable preview labels."""
    try:
        rows = _cached_table_rows("app_users")
    except Exception:
        return [], {}
    students = [
        row for row in rows
        if str(row.get("role", "")).lower() == "student"
        and bool(row.get("active", True))
        and str(row.get("NO MATRIK") or "").strip()
    ]
    students.sort(
        key=lambda row: (
            str(row.get("full_name") or row.get("username") or "").lower(),
            str(row.get("NO MATRIK") or ""),
        )
    )
    try:
        background_rows = _cached_table_rows("stud_background")
    except Exception:
        background_rows = []
    background_by_matric = {
        str(row.get("NO MATRIK")): row
        for row in background_rows
        if str(row.get("NO MATRIK") or "").strip()
    }
    identifiers = [row["id"] for row in students]
    labels = {}
    for row in students:
        matric = str(row.get("NO MATRIK"))
        background = background_by_matric.get(matric, {})
        nickname = (
            background.get("NICKNAME PELAJAR")
            or background.get("nickname")
            or row.get("full_name")
            or row.get("username")
            or "Student"
        )
        student_class = (
            background.get("KELAS")
            or background.get("class")
            or "—"
        )
        labels[row["id"]] = (
            f"{nickname} · {student_class} · {matric}"
        ).upper()
    return identifiers, labels


def preview_student_selector(widget_key: str) -> None:
    """Render a synchronized student selector for Admin preview mode."""
    identifiers, labels = preview_student_choices()
    if not identifiers:
        st.warning("No active student account is available for preview.")
        return
    selected_id = st.session_state.get("admin_preview_student_id")
    if selected_id not in identifiers:
        selected_id = identifiers[0]
        st.session_state.admin_preview_student_id = selected_id
    if st.session_state.get(widget_key) != selected_id:
        st.session_state[widget_key] = selected_id
    st.selectbox(
        "STUDENT TO PREVIEW",
        identifiers,
        format_func=lambda value: labels[value],
        key=widget_key,
        on_change=sync_preview_student,
        args=(widget_key,),
        help="Choose the student whose workspace and data you want to review.",
    )


def sidebar(role: str, name: str) -> str:
    with st.sidebar:
        if role == "Student":
            st.markdown('<span class="student-sidebar-marker"></span>', unsafe_allow_html=True)
        centered_image(LOGO_PATH, 112)
        st.markdown(
            f'<div class="userbox"><b>{name}</b><br><small>{role} workspace</small></div>',
            unsafe_allow_html=True,
        )
        if is_demo():
            roles = ["Student", "Admin"]
            selected_role = st.selectbox(
                "Demo workspace",
                roles,
                index=roles.index(role),
                help="Preview XPLMS from a different role.",
            )
            if selected_role != role:
                st.session_state.user.update(
                    {"name": f"Demo {selected_role}", "role": selected_role}
                )
                st.rerun()
        elif st.session_state.user.get("role") == "Admin":
            preview_roles = ["Admin", "Student"]
            selected_preview = st.selectbox(
                "Preview workspace",
                preview_roles,
                index=preview_roles.index(role),
                help="Preview another workspace without changing your administrator account.",
            )
            if selected_preview != role:
                st.session_state.admin_preview_role = selected_preview
                if selected_preview == "Admin":
                    clear_student_preview_state()
                st.rerun()
            if selected_preview == "Student":
                preview_student_selector("sidebar_admin_preview_student")
        menus = {
            "Student": [
                "Profile", "Materials", "Results", "Leaderboard 1",
                "Leaderboard 2", "Quiz", "Battle", "Battle Champions",
                "XP: Journey", "XP: SOP", "XP: Request", "Reward",
            ],
            "Admin": [
                "User access",
                "CRUD",
                "Material",
                "Quiz",
                "Battle preview",
                "Award XP",
                "XP Mode",
                "SOP",
                "Student record",
                "Analysis background",
                "Analysis student",
                "Analysis class",
                "Analysis results",
                "Analysis XP",
                "Analysis battle",
                "Reward",
            ],
        }
        labels = {item: item.upper() for items in menus.values() for item in items}
        active_key = f"active_page_{role.lower()}"
        if st.session_state.get(active_key) not in menus[role]:
            st.session_state[active_key] = menus[role][0]
        sidebar_key = f"sidebar_page_{role.lower()}"
        if st.session_state.get(sidebar_key) not in menus[role]:
            st.session_state[sidebar_key] = st.session_state[active_key]
        st.radio(
            "Navigation",
            menus[role],
            format_func=lambda x: labels[x],
            label_visibility="collapsed",
            key=sidebar_key,
            on_change=sync_navigation,
            args=(sidebar_key, active_key),
        )
        st.divider()
        centered_image(AFJ_LOGO_PATH, 62, "EMPOWERED BY")
        if st.button("Sign out", use_container_width=True):
            sign_out()
    return st.session_state[active_key]


def mobile_navigation(role: str, current_page: str) -> str:
    menus = {
        "Student": [
            "Profile", "Materials", "Results", "Leaderboard 1",
            "Leaderboard 2", "Quiz", "Battle", "Battle Champions",
            "XP: Journey", "XP: SOP", "XP: Request", "Reward",
        ],
        "Admin": [
            "User access", "CRUD", "Material", "Quiz", "Battle preview",
            "Award XP", "XP Mode", "SOP",
            "Student record", "Analysis background", "Analysis results",
            "Analysis student", "Analysis class", "Analysis XP",
            "Analysis battle", "Reward",
        ],
    }
    active_key = f"active_page_{role.lower()}"
    if st.session_state.get(active_key) not in menus[role]:
        st.session_state[active_key] = current_page
    mobile_key = f"mobile_page_{role.lower()}"
    if st.session_state.get(mobile_key) not in menus[role]:
        st.session_state[mobile_key] = st.session_state[active_key]
    with st.container(key=f"mobile_navigation_{role.lower()}"):
        st.markdown('<span class="mobile-nav-marker"></span>', unsafe_allow_html=True)
        if (
            st.session_state.user.get("role") == "Admin"
            and not is_demo()
        ):
            preview_key = "mobile_admin_preview_role"
            preview_roles = ["Admin", "Student"]
            if st.session_state.get(preview_key) not in preview_roles:
                st.session_state[preview_key] = role
            st.selectbox(
                "WORKSPACE PREVIEW",
                preview_roles,
                format_func=lambda value: f"VIEW {value.upper()} WORKSPACE",
                key=preview_key,
                on_change=sync_admin_preview,
                args=(preview_key,),
                help="Switch between the administrator and student views.",
            )
            if st.session_state.get("admin_preview_role") == "Student":
                preview_student_selector("mobile_admin_preview_student")
        with st.container(
            horizontal=True,
            horizontal_alignment="left",
            vertical_alignment="center",
            gap="small",
        ):
            if st.button(
                "SIGN OUT",
                key=f"mobile_sign_out_{role.lower()}",
                width="content",
            ):
                sign_out()
            st.selectbox(
                "PAGE",
                menus[role],
                format_func=str.upper,
                key=mobile_key,
                on_change=sync_navigation,
                args=(mobile_key, active_key),
                label_visibility="collapsed",
                width="stretch",
            )
    return st.session_state[active_key]


def login() -> None:
    left, centre, right = st.columns([1, 1.15, 1])
    with centre:
        st.markdown("<div style='height:6vh'></div>", unsafe_allow_html=True)
        centered_image(LOGO_PATH, 132)
        badge_rows = []
        for family in ("xp", "streak"):
            badges = "".join(
                f'<div class="login-badge-item"><img '
                f'src="data:image/webp;base64,{LOGIN_BADGE_IMAGE_DATA[family][name]}" '
                f'alt="{html.escape(f"{family} {name} badge")}"></div>'
                for name in ("Rookie", "Explorer", "Expert", "Legend")
            )
            badge_rows.append(f'<div class="login-badge-row">{badges}</div>')
        st.markdown(
            f'<div class="login-badges">{"".join(badge_rows)}</div>',
            unsafe_allow_html=True,
        )
        client = db()
        if not client:
            st.error("XPLMS server access is not configured. Add DATABASE_URL to Streamlit secrets.")
            return
        try:
            existing_users = client.table("app_users").select("id", count="exact").limit(1).execute()
            user_count = existing_users.count or 0
        except Exception:
            st.error("The app_users table is not available. Run supabase_migration_002_app_users.sql first.")
            return

        if user_count == 0:
            st.info("Create the first XPLMS administrator. This setup appears only while no application users exist.")
            with st.form("bootstrap_admin"):
                full_name = st.text_input("Administrator name")
                email = st.text_input("Administrator email")
                password = st.text_input("New password", type="password")
                confirm = st.text_input("Confirm password", type="password")
                if st.form_submit_button("Create administrator", type="primary"):
                    if not full_name.strip() or "@" not in email:
                        st.error("Enter a valid name and email.")
                    elif password != confirm:
                        st.error("The passwords do not match.")
                    elif not valid_password(password):
                        st.error("Use at least 10 characters with uppercase, lowercase and a number.")
                    else:
                        try:
                            client.table("app_users").insert({
                                "email": email.strip().lower(),
                                "username": email.strip().lower(),
                                "full_name": full_name.strip(),
                                "role": "admin",
                                "NO MATRIK": None,
                                "password_hash": hash_password(password),
                                "active": True,
                                "must_change_password": False,
                            }).execute()
                            st.success("Administrator created. Sign in below.")
                            st.rerun()
                        except Exception as exc:
                            st.error(f"Administrator could not be created: {exc}")
            return

        with st.container(border=True):
            username = st.text_input("Username")
            password = st.text_input("Password", type="password")
            if st.button("Sign in", type="primary", use_container_width=True):
                try:
                    rows = (
                        client.table("app_users")
                        .select('id,email,username,full_name,role,"NO MATRIK",password_hash,active,must_change_password')
                        .ilike("username", username.strip())
                        .limit(1)
                        .execute()
                        .data
                    )
                    account = rows[0] if rows else None
                    if (
                        not account
                        or not account.get("active")
                        or not bcrypt.checkpw(
                            password.encode("utf-8"),
                            account["password_hash"].encode("utf-8"),
                        )
                    ):
                        raise ValueError("Invalid credentials")
                    st.session_state.user = user_from_account(account)
                    try:
                        create_persistent_session(str(account["id"]))
                    except Exception:
                        st.session_state.session_migration_required = True
                    client.table("app_users").update(
                        {"last_login_at": datetime.now().isoformat()}
                    ).eq("id", account["id"]).execute()
                    st.rerun()
                except Exception:
                    st.error("We couldn't sign you in. Check your username and password.")
            st.markdown(
                '<div class="login-copyright">'
                '&copy; 2026 AFJ Analytics. All Rights Reserved.'
                "</div>",
                unsafe_allow_html=True,
            )


def merged_students() -> tuple[pd.DataFrame, bool]:
    students, live_a = fetch_table("stud_background", DEMO_STUDENTS)
    progress, live_b = fetch_table("stud_progress", DEMO_PROGRESS)
    xp, live_c = fetch_table(
        "stud_xp", DEMO_PROGRESS[["student_id", "xp"]].copy()
    )
    key = next((x for x in ["NO MATRIK", "student_id", "stud_id", "id"] if x in students.columns and x in progress.columns), None)
    if not key:
        return students, live_a
    merged = students.merge(progress, on=key, how="left")
    xp_key = next((x for x in ["NO MATRIK", "student_id", "stud_id", "id"] if x in merged.columns and x in xp.columns), None)
    if xp_key:
        merged = merged.merge(xp, on=xp_key, how="left")
    team_columns = [
        column for column in ["XPTEAM_x", "XPTEAM", "XPTEAM_y"]
        if column in merged.columns
    ]
    if team_columns:
        team = merged[team_columns[0]]
        for column in team_columns[1:]:
            team = team.combine_first(merged[column])
        merged["XPTEAM"] = team.fillna("Unassigned").astype(str)
        merged = merged.drop(
            columns=[column for column in ["XPTEAM_x", "XPTEAM_y"] if column in merged.columns]
        )
    if "XP" in merged.columns:
        merged["xp"] = pd.to_numeric(merged["XP"], errors="coerce").fillna(0)
        merged = merged.drop(columns=["XP"])
    return merged, live_a and live_b and live_c


def student_identity(user: dict[str, Any]) -> tuple[str, str]:
    """Return the student's preferred nickname and class."""
    matric = user.get("no_matrik")
    matched, _ = fetch_student_row(
        "stud_background", matric, DEMO_STUDENTS
    )
    if not matched.empty:
        row = matched.iloc[0]
        nickname = ""
        for column in ["NICKNAME PELAJAR", "nickname", "NAMA PELAJAR", "name"]:
            value = row.get(column)
            if pd.notna(value) and str(value).strip():
                nickname = str(value).strip()
                break
        student_class = row.get("KELAS", row.get("class", row.get("cohort", "—")))
        return (
            nickname or str(user.get("name", "Student")),
            "—" if pd.isna(student_class) else str(student_class),
        )
    return str(user.get("name", "Student")), "—"


def student_xpteam(user: dict[str, Any]) -> str:
    """Return the student's assigned XP team for page-header context."""
    matched, _ = fetch_student_row(
        "stud_background", user.get("no_matrik"), DEMO_STUDENTS
    )
    if matched.empty:
        return "—"
    value = matched.iloc[0].get("XPTEAM")
    return "—" if pd.isna(value) or not str(value).strip() else str(value)


def xp_mode_status(user: dict[str, Any]) -> dict[str, Any]:
    """Return today's XP mode, multiplier and class eligibility."""
    today = datetime.now(ZoneInfo("Asia/Kuala_Lumpur")).date().isoformat()
    schedule, live = fetch_table("xp_mode_schedule", pd.DataFrame())
    mode = "normal"
    selected_classes: list[str] = []
    if live and not schedule.empty and "mode_date" in schedule.columns:
        today_rows = schedule[
            schedule["mode_date"].astype(str) == today
        ]
        if not today_rows.empty:
            row = today_rows.iloc[0]
            mode = str(row.get("mode") or "normal").lower()
            raw_classes = row.get("selected_classes") or []
            if isinstance(raw_classes, str):
                raw_classes = [
                    value.strip().strip('"')
                    for value in raw_classes.strip("{}").split(",")
                    if value.strip()
                ]
            selected_classes = [str(value) for value in raw_classes]
    _, student_class = student_identity(user)
    allowed = mode == "normal" or student_class in selected_classes
    return {
        "date": today,
        "mode": mode,
        "label": mode.replace("_", " ").upper(),
        "selected_classes": selected_classes,
        "student_class": student_class,
        "allowed": allowed,
        "multiplier": 2 if mode == "extra_special" else 1,
        "configured": live,
    }


def render_student_xp_mode_banner(status: dict[str, Any]) -> None:
    """Explain today's XP availability without blocking non-XP pages."""
    if status["mode"] == "normal":
        return
    if not status["allowed"]:
        st.error(
            f"{status['label']} MODE · XP activities are locked today for "
            f"class {status['student_class']}. Your streak is paused today and "
            "will continue from its previous count on the next eligible day."
        )
    elif status["multiplier"] == 2:
        st.success(
            f"EXTRA SPECIAL MODE · Class {status['student_class']} is "
            "eligible today. Every new XP award is doubled automatically."
        )
    else:
        st.info(
            f"SPECIAL MODE · Class {status['student_class']} is eligible "
            "for normal XP collection today."
        )


ASSESSMENT_COLUMNS = [
    "C1C2",
    "C5",
    "C8",
    "C9C10",
    "INDIVIDUAL ASSIGNMENT",
    "GROUP ASSIGNMENT",
    "UPS 1",
    "UPS 2",
    "UPS 3",
    # Demo/legacy compatibility; live XPLMS uses the assessment fields above.
    "assignment",
    "pb",
    "task",
]

BADGE_LEVELS = [
    (200, "Rookie"),
    (500, "Explorer"),
    (1000, "Expert"),
    (2000, "Legend"),
]
STREAK_BADGE_LEVELS = [
    (7, "Rookie"),
    (14, "Explorer"),
    (21, "Expert"),
    (28, "Legend"),
]


def streak_summary() -> tuple[pd.DataFrame, bool]:
    return fetch_table(
        "student_streak_summary",
        pd.DataFrame([
            {
                "NO MATRIK": "S24001",
                "current_streak": 8,
                "longest_streak": 8,
                "last_activity_date": "2026-07-30",
            },
            {
                "NO MATRIK": "S24002",
                "current_streak": 3,
                "longest_streak": 5,
                "last_activity_date": "2026-07-30",
            },
        ]),
    )


def badge_name_for_xp(xp: Any) -> str:
    value = float(pd.to_numeric(pd.Series([xp]), errors="coerce").fillna(0).iloc[0])
    earned = [name for threshold, name in BADGE_LEVELS if value >= threshold]
    return earned[-1] if earned else "None"


def progress_standings(
    assessment: str,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Rank one assessment on its own; never combine unrelated marks."""
    merged, _ = merged_students()
    if merged.empty or assessment not in merged.columns:
        return pd.DataFrame(), pd.DataFrame()
    matric_col = next(
        (c for c in ["NO MATRIK", "student_id", "stud_id"] if c in merged.columns),
        None,
    )
    name_col = next(
        (c for c in ["NICKNAME PELAJAR", "nickname", "NAMA PELAJAR", "name"] if c in merged.columns),
        None,
    )
    class_col = next(
        (c for c in ["KELAS", "CLASS", "class", "cohort"] if c in merged.columns),
        None,
    )
    if not matric_col:
        return pd.DataFrame(), pd.DataFrame()
    marks = pd.to_numeric(merged[assessment], errors="coerce")
    individual = pd.DataFrame({
        "Student": merged[name_col].fillna("Unknown").astype(str) if name_col else merged[matric_col].astype(str),
        "NO MATRIK": merged[matric_col].astype(str),
        "Class": merged[class_col].fillna("Unassigned").astype(str) if class_col else "Unassigned",
        "Mark": marks,
    }).dropna(subset=["Mark"])
    individual["Rank"] = individual["Mark"].rank(method="min", ascending=False).astype(int)
    individual = individual.sort_values(["Rank", "Student"])
    classes = (
        individual.groupby("Class", dropna=False)
        .agg(
            Students=("NO MATRIK", "nunique"),
            **{
                "Average mark": ("Mark", "mean"),
                "Results available": ("Mark", "count"),
            },
        )
        .reset_index()
    )
    if not classes.empty:
        classes["Rank"] = classes["Average mark"].rank(method="min", ascending=False).astype(int)
        classes = classes.sort_values(["Rank", "Class"])
    return individual, classes


def add_group_rank(
    frame: pd.DataFrame,
    xp_column: str,
    rank_column: str,
) -> pd.DataFrame:
    """Rank groups by XP average first, then streak average."""
    if frame.empty:
        frame[rank_column] = pd.Series(dtype="int64")
        return frame
    ordered = frame.sort_values(
        [xp_column, "Streak Average"],
        ascending=[False, False],
        kind="stable",
    )
    ranks: dict[Any, int] = {}
    previous: tuple[float, float] | None = None
    current_rank = 0
    for position, (index, row) in enumerate(ordered.iterrows(), start=1):
        key = (
            round(float(row[xp_column]), 10),
            round(float(row["Streak Average"]), 10),
        )
        if key != previous:
            current_rank = position
            previous = key
        ranks[index] = current_rank
    frame[rank_column] = frame.index.map(ranks).astype(int)
    return frame


def add_individual_xp_rank(
    frame: pd.DataFrame,
    xp_column: str,
    rank_column: str,
) -> pd.DataFrame:
    """Rank students by XP first and current streak second."""
    if frame.empty:
        frame[rank_column] = pd.Series(dtype="int64")
        return frame
    ordered = frame.sort_values(
        [xp_column, "Current Streak"],
        ascending=[False, False],
        kind="stable",
    )
    ranks: dict[Any, int] = {}
    previous: tuple[float, float] | None = None
    current_rank = 0
    for position, (index, row) in enumerate(ordered.iterrows(), start=1):
        key = (
            round(float(row[xp_column]), 10),
            round(float(row["Current Streak"]), 10),
        )
        if key != previous:
            current_rank = position
            previous = key
        ranks[index] = current_rank
    frame[rank_column] = frame.index.map(ranks).astype(int)
    return frame


def render_leaderboard_rank_rules() -> None:
    """Show the shared XP leaderboard ranking hierarchy."""
    st.subheader("LEADERBOARD RANK RULES")
    st.dataframe(
        pd.DataFrame([
            {
                "Leaderboard": "Individual",
                "1st criterion": "XP",
                "2nd criterion": "Current streak",
            },
            {
                "Leaderboard": "Class",
                "1st criterion": "XP average",
                "2nd criterion": "Streak average",
            },
            {
                "Leaderboard": "XP Team",
                "1st criterion": "XP average",
                "2nd criterion": "Streak average",
            },
        ]),
        hide_index=True,
        width="stretch",
    )


def leaderboard_data(
    month: str | None = None,
    week: str | None = None,
) -> tuple[pd.DataFrame, pd.DataFrame, list[str], str]:
    """Build fair individual and class rankings from the XP ledger."""
    merged, _ = merged_students()
    events, _ = fetch_table("xp_events", pd.DataFrame())
    earned_badges, badges_live = fetch_table("student_badges", pd.DataFrame())
    streaks, _ = streak_summary()
    current_month = datetime.now(ZoneInfo("Asia/Kuala_Lumpur")).strftime("%Y-%m")
    available_months = [current_month]
    if not events.empty and "created_at" in events.columns:
        event_dates = pd.to_datetime(events["created_at"], errors="coerce", utc=True)
        event_months = (
            event_dates.dt.tz_convert("Asia/Kuala_Lumpur")
            .dt.strftime("%Y-%m")
            .dropna()
            .unique()
            .tolist()
        )
        available_months = sorted(set([*event_months, current_month]), reverse=True)
    selected_month = month if month in available_months else available_months[0]
    if merged.empty:
        return pd.DataFrame(), pd.DataFrame(), available_months, selected_month

    matric_col = next(
        (column for column in ["NO MATRIK", "student_id", "stud_id"] if column in merged.columns),
        None,
    )
    name_col = next(
        (
            column
            for column in [
                "NICKNAME PELAJAR", "nickname", "NAMA PELAJAR", "name", "student_name"
            ]
            if column in merged.columns
        ),
        None,
    )
    class_col = next(
        (column for column in ["KELAS", "CLASS", "class", "cohort"] if column in merged.columns),
        None,
    )
    if not matric_col:
        return pd.DataFrame(), pd.DataFrame(), available_months, selected_month

    individuals = pd.DataFrame({
        "NO MATRIK": merged[matric_col].astype(str),
        "Student": (
            merged[name_col].fillna("Unknown").astype(str)
            if name_col
            else merged[matric_col].astype(str)
        ),
        "Class": (
            merged[class_col].fillna("Unassigned").astype(str)
            if class_col
            else "Unassigned"
        ),
        "XPTEAM": (
            merged["XPTEAM"].replace("", "Unassigned").fillna("Unassigned").astype(str)
            if "XPTEAM" in merged.columns
            else "Unassigned"
        ),
    })
    overall_values = (
        merged["xp"]
        if "xp" in merged.columns
        else pd.Series(0, index=merged.index)
    )
    individuals["Overall XP"] = pd.to_numeric(
        overall_values, errors="coerce"
    ).fillna(0)

    monthly_xp = pd.Series(dtype=float)
    if not events.empty and {"NO MATRIK", "points", "created_at"}.issubset(events.columns):
        event_dates = pd.to_datetime(events["created_at"], errors="coerce", utc=True)
        local_event_dates = event_dates.dt.tz_convert("Asia/Kuala_Lumpur")
        event_month = local_event_dates.dt.strftime("%Y-%m")
        month_mask = event_month == selected_month
        month_events = events[month_mask].copy()
        if week and week != "ALL WEEKS":
            week_dates = re.findall(r"\d{4}-\d{2}-\d{2}", week)
            if len(week_dates) == 2:
                start_date = date.fromisoformat(week_dates[0])
                end_date = date.fromisoformat(week_dates[1])
                local_days = local_event_dates.loc[month_events.index].dt.date
                month_events = month_events[
                    (local_days >= start_date) & (local_days <= end_date)
                ]
        month_events["points"] = pd.to_numeric(month_events["points"], errors="coerce").fillna(0)
        monthly_xp = month_events.groupby("NO MATRIK")["points"].sum()
    individuals["Monthly XP"] = (
        individuals["NO MATRIK"].map(monthly_xp).fillna(0)
    )

    if (
        badges_live
        and not earned_badges.empty
        and {"NO MATRIK", "badge_name", "xp_threshold"}.issubset(earned_badges.columns)
    ):
        xp_badges = earned_badges.copy()
        if "badge_family" in xp_badges.columns:
            xp_badges = xp_badges[xp_badges["badge_family"] == "xp"]
        permanent_badges = (
            xp_badges.sort_values("xp_threshold")
            .groupby("NO MATRIK", as_index=True)["badge_name"]
            .last()
        )
        individuals["Badge"] = (
            individuals["NO MATRIK"].map(permanent_badges).fillna("None")
        )
    else:
        individuals["Badge"] = individuals["Overall XP"].map(badge_name_for_xp)
    if not streaks.empty and {"NO MATRIK", "current_streak"}.issubset(streaks.columns):
        streak_map = streaks.set_index("NO MATRIK")["current_streak"]
        individuals["Current Streak"] = pd.to_numeric(
            individuals["NO MATRIK"].map(streak_map), errors="coerce"
        ).fillna(0).astype(int)
    else:
        individuals["Current Streak"] = 0
    individuals = add_individual_xp_rank(
        individuals, "Monthly XP", "Monthly Rank"
    )
    individuals = add_individual_xp_rank(
        individuals, "Overall XP", "Overall Rank"
    )
    if (
        badges_live
        and not earned_badges.empty
        and {"NO MATRIK", "badge_family", "badge_name", "streak_threshold"}.issubset(
            earned_badges.columns
        )
    ):
        permanent_streak_badges = (
            earned_badges[earned_badges["badge_family"] == "streak"]
            .sort_values("streak_threshold")
            .groupby("NO MATRIK", as_index=True)["badge_name"]
            .last()
        )
        individuals["Streak Badge"] = (
            individuals["NO MATRIK"].map(permanent_streak_badges).fillna("None")
        )
    else:
        individuals["Streak Badge"] = individuals["Current Streak"].map(
            lambda days: (
                [
                    name for threshold, name in STREAK_BADGE_LEVELS
                    if int(days) >= threshold
                ][-1]
                if any(
                    int(days) >= threshold
                    for threshold, _ in STREAK_BADGE_LEVELS
                )
                else "None"
            )
        )

    classes = (
        individuals.groupby("Class", dropna=False)
        .agg(
            Students=("NO MATRIK", "nunique"),
            **{
                "Monthly XP Total": ("Monthly XP", "sum"),
                "Monthly XP Average": ("Monthly XP", "mean"),
                "Overall XP Total": ("Overall XP", "sum"),
                "Overall XP Average": ("Overall XP", "mean"),
                "Streak Average": ("Current Streak", "mean"),
            },
        )
        .reset_index()
    )
    classes = add_group_rank(classes, "Monthly XP Average", "Monthly Rank")
    classes = add_group_rank(classes, "Overall XP Average", "Overall Rank")
    classes["Class Badge"] = classes["Overall XP Average"].map(badge_name_for_xp)
    return individuals, classes, available_months, selected_month


def xp_week_options(month: str) -> list[str]:
    """Return Monday-Sunday week filters clipped to the selected month."""
    try:
        year, month_number = (int(part) for part in month.split("-", 1))
        month_start = date(year, month_number, 1)
    except (TypeError, ValueError):
        return ["ALL WEEKS"]
    next_month = (
        date(year + 1, 1, 1)
        if month_number == 12 else date(year, month_number + 1, 1)
    )
    month_end = next_month - timedelta(days=1)
    options = ["ALL WEEKS"]
    cursor = month_start
    week_number = 1
    while cursor <= month_end:
        week_end = min(cursor + timedelta(days=6 - cursor.weekday()), month_end)
        options.append(
            f"WEEK {week_number} · {cursor.isoformat()} – {week_end.isoformat()}"
        )
        cursor = week_end + timedelta(days=1)
        week_number += 1
    return options


def progress_page() -> None:
    heading("", "Results")
    user = current_user()
    progress, _ = fetch_student_row(
        "stud_progress", user.get("no_matrik"), DEMO_PROGRESS
    )
    row = progress.iloc[0] if not progress.empty else None
    if row is None:
        st.info("No progress record is linked to this account.")
        return
    score_columns = [
        c for c in [
            "C1C2", "C5", "C8", "C9C10",
            "INDIVIDUAL ASSIGNMENT", "GROUP ASSIGNMENT",
            "UPS 1", "UPS 2", "UPS 3",
            "assignment", "pb", "task",
        ]
        if c in row.index
    ]
    results = []
    for column in score_columns:
        value = pd.to_numeric(pd.Series([row[column]]), errors="coerce").iloc[0]
        zone_column = f"{column}_ZONE"
        mark = None if pd.isna(value) else float(value)
        results.append({
            "Component": column.replace("_", " "),
            "Mark": mark,
            "Zone": row.get(zone_column, "—") if not pd.isna(row.get(zone_column, None)) else "—",
            "Status": "Available" if mark is not None else "Pending",
        })
    completed = [item["Mark"] for item in results if item["Mark"] is not None]
    if not completed:
        st.info("Marks have not been published yet.")
    cards = []
    for item in results:
        mark_text = "—" if item["Mark"] is None else f"{item['Mark']:.1f}"
        cards.append(
            '<div class="result-card">'
            f'<div class="result-title">{html.escape(str(item["Component"]).upper())}</div>'
            f'<div class="result-mark">{mark_text}</div>'
            f'<div class="result-meta">{html.escape(str(item["Zone"]).upper())} · '
            f'{html.escape(str(item["Status"]).upper())}</div></div>'
        )
    st.markdown(
        f'<div class="result-grid">{"".join(cards)}</div>',
        unsafe_allow_html=True,
    )


def _legacy_profile_page() -> None:
    heading("Student information", "My profile", "View the background information linked to your matric number.")
    background, _ = fetch_table("stud_background", DEMO_STUDENTS)
    user = st.session_state.get("user", {})
    if user.get("no_matrik") and "NO MATRIK" in background.columns:
        own = background[background["NO MATRIK"] == user["no_matrik"]]
        row = own.iloc[0] if not own.empty else None
    else:
        row = background.iloc[0] if not background.empty else None
    if row is None:
        st.info("No student background record is linked to this account.")
        return

    name = row.get(
        "NICKNAME PELAJAR",
        row.get("nickname", row.get("NAMA PELAJAR", row.get("name", user.get("name", "—")))),
    )
    matric = row.get("NO MATRIK", row.get("student_id", user.get("no_matrik", "—")))
    student_class = row.get("KELAS", row.get("cohort", "—"))
    system = row.get("SISTEM", row.get("programme", "—"))
    a, b, c, d = st.columns(4)
    with a: metric("Student name", str(name), "Registered name")
    with b: metric("No Matrik", str(matric), "Student identifier")
    with c: metric("Class", str(student_class), "Current class")
    with d: metric("System", str(system), "Academic system")

    hidden = {"id", "created_at", "updated_at"}
    details = [
        {
            "Field": str(column).replace("_", " ").title(),
            "Information": "—" if pd.isna(value) else str(value),
        }
        for column, value in row.items()
        if column not in hidden
    ]
    st.subheader("Student background")
    st.dataframe(pd.DataFrame(details), hide_index=True, width="stretch")
    st.subheader("Change password")
    st.caption("Your new password is stored as a secure hash. It cannot be viewed by Admin.")
    with st.form("student_change_password"):
        current_password = st.text_input("Current password", type="password")
        new_password = st.text_input("New password", type="password")
        confirm_password = st.text_input("Confirm new password", type="password")
        if st.form_submit_button("Change password", type="primary"):
            if is_demo():
                st.success("Password change is disabled in demo mode.")
            elif new_password != confirm_password:
                st.error("The new passwords do not match.")
            elif not valid_password(new_password):
                st.error("Use at least 10 characters with uppercase, lowercase and a number.")
            else:
                client = db()
                account = (
                    client.table("app_users")
                    .select("password_hash")
                    .eq("id", user["id"])
                    .single()
                    .execute()
                    .data
                )
                if not account or not bcrypt.checkpw(
                    current_password.encode("utf-8"),
                    account["password_hash"].encode("utf-8"),
                ):
                    st.error("The current password is incorrect.")
                else:
                    client.table("app_users").update({
                        "password_hash": hash_password(new_password),
                        "must_change_password": False,
                        "password_changed_at": datetime.now().isoformat(),
                    }).eq("id", user["id"]).execute()
                    st.success("Password changed successfully.")


def profile_page() -> None:
    heading("", "Profile")
    user = current_user()
    background, _ = fetch_student_row(
        "stud_background", user.get("no_matrik"), DEMO_STUDENTS
    )
    row = background.iloc[0] if not background.empty else None

    profile_tab, password_tab = st.tabs(["PROFILE", "CHANGE PASSWORD"])
    with profile_tab:
        if row is None:
            st.info("No student background record is linked to this account.")
        else:
            name = row.get(
                "NICKNAME PELAJAR",
                row.get("NAMA PELAJAR", row.get("name", user.get("name", "—"))),
            )
            full_name = row.get(
                "NAMA PELAJAR",
                row.get("name", user.get("name", "—")),
            )
            matric = row.get("NO MATRIK", user.get("no_matrik", "—"))
            values = [
                ("NAMA PELAJAR", full_name),
                ("NICKNAME PELAJAR", name),
                ("No Matrik", matric),
                ("Class", row.get("KELAS", row.get("cohort", "—"))),
                ("System", row.get("SISTEM", row.get("programme", "—"))),
                ("PKA", row.get("PKA", "—")),
            ]
            hidden = {
                "id", "created_at", "updated_at", "JANTINA", "jantina",
                "JANTINA PELAJAR", "gender", "GENDER",
            }
            represented = {
                "NICKNAME PELAJAR", "NAMA PELAJAR", "name",
                "NO MATRIK", "student_id", "KELAS", "cohort",
                "SISTEM", "programme", "PKA",
            }
            values.extend(
                (
                    str(field).replace("_", " "),
                    value,
                )
                for field, value in row.items()
                if field not in hidden and field not in represented
            )
            for start in range(0, len(values), 3):
                columns = st.columns(3)
                for column, (label, value) in zip(
                    columns, values[start:start + 3]
                ):
                    with column:
                        metric(
                            str(label).upper(),
                            "—" if pd.isna(value) else str(value).upper(),
                        )

    with password_tab:
        with st.form("student_change_password_tabs"):
            current_password = st.text_input("Current password", type="password")
            new_password = st.text_input("New password", type="password")
            confirm_password = st.text_input("Confirm new password", type="password")
            if st.form_submit_button("Change password", type="primary"):
                if is_read_only_session():
                    st.info(
                        "Preview mode: the password change was discarded."
                    )
                elif new_password != confirm_password:
                    st.error("The new passwords do not match.")
                elif not valid_password(new_password):
                    st.error("Use at least 10 characters with uppercase, lowercase and a number.")
                else:
                    client = db()
                    account = (
                        client.table("app_users").select("password_hash")
                        .eq("id", user["id"]).single().execute().data
                    )
                    if not account or not bcrypt.checkpw(
                        current_password.encode("utf-8"),
                        account["password_hash"].encode("utf-8"),
                    ):
                        st.error("The current password is incorrect.")
                    else:
                        client.table("app_users").update({
                            "password_hash": hash_password(new_password),
                            "must_change_password": False,
                            "password_changed_at": datetime.now().isoformat(),
                        }).eq("id", user["id"]).execute()
                        st.success("Password changed successfully.")


XP_REQUEST_TYPES = [
    "consultation",
    "class_participation",
    "commitment",
    "study_group",
    "extra_practice",
    "quiz_correction",
]
XP_DAILY_REQUEST_QUOTAS = {
    "study_group": 2,
    "extra_practice": 2,
}


def xp_requests_today(claims: pd.DataFrame, claim_type: str) -> int:
    if (
        claims.empty
        or not {"claim_type", "created_at"}.issubset(claims.columns)
    ):
        return 0
    dates = pd.to_datetime(claims["created_at"], errors="coerce", utc=True)
    malaysia_dates = dates.dt.tz_convert("Asia/Kuala_Lumpur").dt.date
    today = datetime.now(ZoneInfo("Asia/Kuala_Lumpur")).date()
    return int(
        (
            (claims["claim_type"].astype(str) == claim_type)
            & (malaysia_dates == today)
        ).sum()
    )


def _legacy_xp_badge_page() -> None:
    heading(
        "Recognition request",
        "XP",
        "Request XP for a verified learning activity.",
    )
    user = st.session_state.get("user", {})
    claims, live = fetch_table("xp_claims", pd.DataFrame())
    if live and "NO MATRIK" in claims.columns:
        claims = claims[claims["NO MATRIK"].astype(str) == str(user.get("no_matrik"))]
    history, history_live = fetch_table("xp_events", pd.DataFrame())
    if history_live and "NO MATRIK" in history.columns:
        history = history[history["NO MATRIK"].astype(str) == str(user.get("no_matrik"))]
    individuals, _, _, _ = leaderboard_data()
    own = individuals[
        individuals["NO MATRIK"].astype(str) == str(user.get("no_matrik"))
    ] if not individuals.empty else pd.DataFrame()
    current_xp = int(own.iloc[0]["Overall XP"]) if not own.empty else 0

    request_tab, list_tab, history_tab, badge_tab = st.tabs(
        ["REQUEST XP", "MY XP REQUEST", "MY XP HISTORY", "MY BADGE"]
    )
    with request_tab:
        st.write(
            "Submit evidence for consultation, class participation, commitment or "
            "a study group, or extra practice such as past-year questions. "
            "An Admin will review the request."
        )
        with st.form("xp_proof_claim", clear_on_submit=True):
            claim_type = st.selectbox(
                "XP type",
                XP_REQUEST_TYPES,
                format_func=lambda value: value.replace("_", " ").title(),
            )
            quota = XP_DAILY_REQUEST_QUOTAS.get(claim_type)
            if quota:
                used = xp_requests_today(claims, claim_type)
                st.caption(f"Daily quota: {used}/{quota} requests used today.")
            title = st.text_input("Request title")
            description = st.text_area("Describe the activity and what you learned")
            proof = st.file_uploader("Proof image (optional)", type=["jpg", "jpeg", "png", "webp"])
            if st.form_submit_button("Send for approval", type="primary"):
                if not title.strip() or not description.strip():
                    st.error("Complete the title and description.")
                elif quota and xp_requests_today(claims, claim_type) >= quota:
                    st.error(
                        f"Daily quota reached: maximum {quota} "
                        f"{claim_type.replace('_', ' ')} requests per day."
                    )
                elif is_demo():
                    st.success("Demo request submitted for Admin approval.")
                else:
                    client = db()
                    path = None
                    if proof:
                        path = f"{user['id']}/{datetime.now().timestamp()}-{proof.name}"
                        ok, result = upload_file("xp-proofs", path, proof.getvalue(), proof.type)
                        if not ok:
                            st.error(result)
                            st.stop()
                    try:
                        client.table("xp_claims").insert({
                            "student_user_id": user["id"],
                            "NO MATRIK": user["no_matrik"],
                            "claim_type": claim_type,
                            "title": title.strip(),
                            "description": description.strip(),
                            "proof_path": path,
                            "status": "pending",
                        }).execute()
                        st.success("Request submitted. An Admin will review it.")
                    except Exception as exc:
                        st.error(f"Request could not be submitted: {exc}")
    with list_tab:
        if claims.empty:
            st.info("No XP requests submitted yet.")
        else:
            visible = [
                column for column in
                ["created_at", "claim_type", "title", "status", "admin_note"]
                if column in claims.columns
            ]
            st.dataframe(
                claims[visible].sort_values("created_at", ascending=False),
                hide_index=True, width="stretch",
            )
    with history_tab:
        if history.empty:
            st.info("No XP has been recorded yet.")
        else:
            visible = [
                c for c in ["created_at", "rule_code", "points", "reason", "award_mode", "source_id"]
                if c in history.columns
            ]
            st.dataframe(
                history[visible].sort_values("created_at", ascending=False),
                hide_index=True, width="stretch",
            )
    with badge_tab:
        thresholds = BADGE_LEVELS
        captured = [(points, badge) for points, badge in thresholds if current_xp >= points]
        next_badge = next(((points, badge) for points, badge in thresholds if current_xp < points), None)
        a, b = st.columns(2)
        with a: metric("Current XP", f"{current_xp:,}", "Overall cumulative")
        with b:
            metric(
                "Current badge",
                captured[-1][1] if captured else "None",
                f"{len(captured)} captured",
            )
        if next_badge:
            remaining = next_badge[0] - current_xp
            st.subheader(f"{remaining:,} XP to {next_badge[1]}")
            previous = captured[-1][0] if captured else 0
            span = next_badge[0] - previous
            st.progress(min(1.0, max(0.0, (current_xp - previous) / span)))
        else:
            st.success("All current badges captured.")
        if captured:
            st.dataframe(
                pd.DataFrame(captured, columns=["XP threshold", "Badge"]),
                hide_index=True, width="stretch",
            )


def _legacy_student_leaderboard_page() -> None:
    heading(
        "Healthy competition",
        "Leaderboard",
        "Compare monthly and overall XP, plus academic progress.",
    )
    _, _, months, default_month = leaderboard_data()
    selected_month = st.selectbox(
        "XP month",
        months,
        index=months.index(default_month),
    )
    individuals, classes, _, _ = leaderboard_data(selected_month)
    if individuals.empty:
        st.info("Leaderboard data is not available.")
        return
    user = st.session_state.user
    own_matric = str(user.get("no_matrik", ""))
    own = individuals[individuals["NO MATRIK"].astype(str) == own_matric]
    if own.empty and is_demo():
        own = individuals.head(1)
    if not own.empty:
        row = own.iloc[0]
        badge_thresholds = BADGE_LEVELS
        captured = [
            badge for threshold, badge in badge_thresholds
            if float(row["Overall XP"]) >= threshold
        ]
        a, b, c, d = st.columns(4)
        with a: metric("Monthly XP", f"{int(row['Monthly XP']):,}", selected_month)
        with b: metric("Overall XP", f"{int(row['Overall XP']):,}", "Cumulative")
        with c: metric("Badges captured", str(len(captured)), row["Badge"])
        with d: metric("Monthly rank", f"#{int(row['Monthly Rank'])}", selected_month)
        st.subheader("Captured badges")
        if captured:
            badge_columns = st.columns(len(captured))
            for column, badge in zip(badge_columns, captured):
                with column:
                    st.markdown(
                        f'<div class="metric-card" style="text-align:center">'
                        f'<div class="metric-value">✓</div><b>{badge}</b>'
                        f'<div class="metric-note">Captured</div></div>',
                        unsafe_allow_html=True,
                    )
        else:
            st.info("No badges captured yet. The first badge unlocks at 200 overall XP.")

    xp_tab, progress_tab = st.tabs(["XP leaderboard", "Progress leaderboard"])
    with xp_tab:
        st.subheader(f"Individual · {selected_month}")
        monthly = individuals.sort_values(
            ["Monthly Rank", "Overall Rank", "Student"]
        )[
            [
                "Monthly Rank", "Student", "NO MATRIK", "Class",
                "Monthly XP", "Overall XP", "Badge",
            ]
        ]
        st.dataframe(monthly, hide_index=True, width="stretch")
        st.subheader("Individual · Overall")
        overall = individuals.sort_values(["Overall Rank", "Student"])[
            [
                "Overall Rank", "Student", "NO MATRIK", "Class",
                "Overall XP", "Monthly XP", "Badge",
            ]
        ]
        st.dataframe(overall, hide_index=True, width="stretch")
        st.subheader(f"Class · {selected_month}")
        class_monthly = classes.sort_values(["Monthly Rank", "Class"])[
            [
                "Monthly Rank", "Class", "Students", "Monthly XP Average",
                "Monthly XP Total", "Overall XP Average", "Class Badge",
            ]
        ]
        st.dataframe(class_monthly, hide_index=True, width="stretch")
        st.subheader("Class · Overall")
        class_overall = classes.sort_values(["Overall Rank", "Class"])[
            [
                "Overall Rank", "Class", "Students", "Overall XP Average",
                "Overall XP Total", "Monthly XP Average", "Class Badge",
            ]
        ]
        st.dataframe(class_overall, hide_index=True, width="stretch")
    with progress_tab:
        merged, _ = merged_students()
        assessments = [c for c in ASSESSMENT_COLUMNS if c in merged.columns]
        if not assessments:
            st.info("No assessment results are available.")
        else:
            selected_assessment = st.selectbox(
                "Assessment", assessments, key="student_progress_leaderboard_assessment"
            )
            progress, class_progress = progress_standings(selected_assessment)
            st.caption("Each assessment is ranked independently. Different assessments are never averaged together.")
            st.subheader(f"Individual · {selected_assessment}")
            st.dataframe(progress, hide_index=True, width="stretch")
            st.subheader(f"Class · {selected_assessment}")
            st.caption("Classes are ranked by the median mark for this assessment.")
            st.dataframe(class_progress, hide_index=True, width="stretch")


def request_xp_page() -> None:
    heading("", "XP: Request")
    user = current_user()
    mode_status = xp_mode_status(user)
    claims, live = fetch_filtered_table(
        "xp_claims", "NO MATRIK", user.get("no_matrik")
    )

    request_tab, list_tab = st.tabs(["REQUEST XP", "MY XP REQUEST"])
    with request_tab:
        if not mode_status["allowed"]:
            st.error(
                f"XP requests are locked today for class "
                f"{mode_status['student_class']} under {mode_status['label']} mode."
            )
        elif mode_status["multiplier"] == 2:
            st.success(
                "Extra Special mode is active. Approved XP from today's "
                "request will be doubled automatically."
            )
        claim_type = st.selectbox(
            "XP type",
            XP_REQUEST_TYPES,
            format_func=lambda value: value.replace("_", " ").title(),
            key="student_xp_request_type",
        )
        with st.form("student_xp_request", clear_on_submit=True):
            quota = XP_DAILY_REQUEST_QUOTAS.get(claim_type)
            if quota:
                used = xp_requests_today(claims, claim_type)
                st.caption(f"Daily quota: {used}/{quota} requests used today.")
            title = st.text_input("Request title")
            description = st.text_area("Describe the activity")
            requested_points = None
            if claim_type == "quiz_correction":
                requested_points = st.number_input(
                    "Requested XP",
                    min_value=1,
                    max_value=1000,
                    value=1,
                    step=1,
                    help=(
                        "Propose the XP value for this correction. Admin may "
                        "change it during review."
                    ),
                )
            proof = st.file_uploader(
                "Proof image (optional)", type=["jpg", "jpeg", "png", "webp"]
            )
            if st.form_submit_button(
                "Send for approval",
                type="primary",
                disabled=not mode_status["allowed"],
            ):
                if not title.strip() or not description.strip():
                    st.error("Complete the title and description.")
                elif quota and xp_requests_today(claims, claim_type) >= quota:
                    st.error(
                        f"Daily quota reached: maximum {quota} "
                        f"{claim_type.replace('_', ' ')} requests per day."
                    )
                elif is_read_only_session():
                    st.success(
                        "Preview request completed locally and discarded. "
                        "No student or Supabase record was changed."
                    )
                else:
                    client = db()
                    path = None
                    if proof:
                        path = f"{user['id']}/{datetime.now().timestamp()}-{proof.name}"
                        ok, result = upload_file(
                            "xp-proofs", path, proof.getvalue(), proof.type
                        )
                        if not ok:
                            st.error(result)
                            st.stop()
                    try:
                        client.table("xp_claims").insert({
                            "student_user_id": user["id"],
                            "NO MATRIK": user["no_matrik"],
                            "claim_type": claim_type,
                            "title": title.strip(),
                            "description": description.strip(),
                            "requested_points": (
                                int(requested_points)
                                if claim_type == "quiz_correction" else None
                            ),
                            "proof_path": path,
                            "status": "pending",
                        }).execute()
                        st.success("Request submitted for Admin review.")
                    except Exception as exc:
                        st.error(f"Request could not be submitted: {exc}")
    with list_tab:
        if claims.empty:
            st.info("No XP requests submitted yet.")
        else:
            visible = [
                column for column in
                [
                    "created_at", "claim_type", "title", "requested_points",
                    "status", "admin_note",
                ]
                if column in claims.columns
            ]
            st.dataframe(
                claims[visible].sort_values("created_at", ascending=False),
                hide_index=True, width="stretch",
            )


def admin_xp_mode_page() -> None:
    heading("", "XP MODE")
    schedule, live = fetch_table("xp_mode_schedule", pd.DataFrame())
    background, _ = fetch_table("stud_background", DEMO_STUDENTS)
    classes = (
        sorted(
            background["KELAS"].dropna().astype(str).str.strip()
            .loc[lambda values: values != ""].unique().tolist()
        )
        if not background.empty and "KELAS" in background.columns
        else []
    )
    malaysia_today = datetime.now(
        ZoneInfo("Asia/Kuala_Lumpur")
    ).date()
    selected_date = st.date_input(
        "Mode date", value=malaysia_today,
        key="admin_xp_mode_date",
    )
    existing = pd.DataFrame()
    if live and not schedule.empty and "mode_date" in schedule.columns:
        existing = schedule[
            schedule["mode_date"].astype(str) == selected_date.isoformat()
        ]
    existing_mode = (
        str(existing.iloc[0].get("mode", "normal"))
        if not existing.empty else "normal"
    )
    existing_classes = (
        existing.iloc[0].get("selected_classes") or []
        if not existing.empty else []
    )
    if isinstance(existing_classes, str):
        existing_classes = [
            value.strip().strip('"')
            for value in existing_classes.strip("{}").split(",")
            if value.strip()
        ]
    mode_labels = {
        "normal": "NORMAL",
        "special": "SPECIAL",
        "extra_special": "EXTRA SPECIAL",
    }
    with st.container(border=True):
        mode = st.radio(
            "XP mode",
            list(mode_labels),
            index=list(mode_labels).index(existing_mode),
            format_func=lambda value: mode_labels[value],
            horizontal=True,
            key=f"admin_xp_mode_value_{selected_date.isoformat()}",
        )
        selected_classes = st.multiselect(
            "Classes allowed to collect XP",
            classes,
            default=[
                value for value in existing_classes if value in classes
            ],
            help=(
                "Ignored in Normal mode. Special modes lock every class that "
                "is not selected."
            ),
            key=f"admin_xp_mode_classes_{selected_date.isoformat()}",
        )
        if mode == "normal":
            st.info("All classes collect XP at the standard value.")
        elif mode == "special":
            st.info(
                "Selected classes collect standard XP. All other classes are locked."
            )
        else:
            st.warning(
                "Selected classes receive double XP for every new event. "
                "All other classes are locked."
            )
        if st.button(
            "Save XP mode",
            type="primary",
            key=f"save_xp_mode_{selected_date.isoformat()}",
        ):
            if mode != "normal" and not selected_classes:
                st.error("Select at least one class for a Special mode.")
            elif not live:
                st.warning(
                    "Run supabase_migration_022_daily_xp_modes.sql before "
                    "saving an XP mode."
                )
            else:
                try:
                    db().table("xp_mode_schedule").upsert({
                        "mode_date": selected_date.isoformat(),
                        "mode": mode,
                        "selected_classes": (
                            selected_classes if mode != "normal" else []
                        ),
                        "configured_by": st.session_state.user["id"],
                        "updated_at": datetime.now().isoformat(),
                    }, on_conflict="mode_date").execute()
                    refresh_after_mutation("xp_mode_schedule")
                except Exception as exc:
                    st.error(f"XP mode could not be saved: {exc}")

    st.subheader("Mode schedule")
    if schedule.empty:
        st.info("No XP mode schedule is recorded. Normal mode applies by default.")
    else:
        columns = [
            column for column in (
                "mode_date", "mode", "selected_classes", "updated_at"
            ) if column in schedule.columns
        ]
        st.dataframe(
            schedule[columns].sort_values("mode_date", ascending=False),
            hide_index=True, width="stretch",
        )


def render_xp_streak_sop() -> None:
    sop = pd.DataFrame([
        {
            "XP event": "Consultation",
            "Method": "Admin manual award / Student request → Admin approval",
            "Points": "15 XP default",
            "Daily request quota": "—",
        },
        {
            "XP event": "Class participation",
            "Method": "Admin manual award / Student request → Admin approval",
            "Points": "10 XP default",
            "Daily request quota": "—",
        },
        {
            "XP event": "Commitment",
            "Method": "Admin manual award / Student request → Admin approval",
            "Points": "10 XP default",
            "Daily request quota": "—",
        },
        {
            "XP event": "Study group",
            "Method": "Student request → Admin approval",
            "Points": "5 XP default",
            "Daily request quota": "2 per day",
        },
        {
            "XP event": "Extra practice",
            "Method": "Student request → Admin approval",
            "Points": "15 XP default",
            "Daily request quota": "2 per day",
        },
        {
            "XP event": "Quiz correction",
            "Method": "Admin manual award / Student request → Admin approval",
            "Points": "No default; student proposes and Admin confirms",
            "Daily request quota": "—",
        },
        {
            "XP event": "Completed in-app quiz set",
            "Method": "Automatic",
            "Points": "5 XP for completing all 10 questions",
            "Daily request quota": "—",
        },
        {
            "XP event": "Correct quiz answer",
            "Method": "Automatic bonus",
            "Points": "1 XP per correct answer (maximum 10 XP)",
            "Daily request quota": "—",
        },
        {
            "XP event": "Quiz battle",
            "Method": "Automatic after both players complete all 10 questions",
            "Points": (
                "Loss 5 XP · Draw 8 XP · Win 10 XP · Early cancellation 0 XP; "
                "opponent with 6 wins receives winner XP"
            ),
            "Daily request quota": "Same opponent once per day",
        },
    ])
    st.table(sop)
    st.subheader("XP MODE SOP")
    st.table(
        pd.DataFrame([
            {
                "Mode": "Normal",
                "Eligible classes": "All classes",
                "XP value": "Standard (1×)",
            },
            {
                "Mode": "Special",
                "Eligible classes": "Admin-selected classes only",
                "XP value": "Standard (1×)",
            },
            {
                "Mode": "Extra Special",
                "Eligible classes": "Admin-selected classes only",
                "XP value": "Double (2×) for every new XP event",
            },
        ])
    )
    st.caption(
        "In Special modes, unselected classes cannot submit XP requests, "
        "attempt XP quizzes or battles, receive manual XP or receive "
        "approved-request XP."
    )
    st.subheader("STREAK SOP")
    streak_sop = pd.DataFrame([
        {
            "Qualifying activity": "In-app quiz",
            "Daily requirement": "Complete at least 1 full quiz set",
            "Streak date": "Quiz completion date",
        },
        {
            "Qualifying activity": "Extra practice",
            "Daily requirement": "At least 1 request approved by Admin",
            "Streak date": "Original request date",
        },
        {
            "Qualifying activity": "Consultation",
            "Daily requirement": "At least 1 positive consultation XP event",
            "Streak date": "Award date / original request date",
        },
        {
            "Qualifying activity": "Battle",
            "Daily requirement": "Complete at least 1 Battle and receive Battle XP",
            "Streak date": "Battle completion date",
        },
    ])
    st.table(streak_sop)
    st.markdown(
        "- One qualifying activity is enough to capture the streak day; additional "
        "qualifying activities on the same date do not add extra days.\n"
        "- Streak days must be consecutive **eligible** Malaysia calendar dates.\n"
        "- When Special or Extra Special mode blocks a student's class, that date "
        "pauses the streak: it adds no day and does not reset the count. The next "
        "eligible qualifying activity continues from the previous count.\n"
        "- Today remains available until the day ends. If an eligible completed day "
        "is missed, the current streak resets to **0**.\n"
        "- Streak badges already captured remain permanent after a streak reset."
    )


def render_badge_sop() -> None:
    badges = pd.DataFrame(
        [
            {
                "Badge family": family,
                "Badge": badge,
                "Requirement": (
                    f"{threshold} overall XP"
                    if family == "XP" else f"{threshold}-day streak"
                ),
            }
            for family, levels in [
                ("XP", BADGE_LEVELS),
                ("Streak", STREAK_BADGE_LEVELS),
            ]
            for threshold, badge in levels
        ]
    )
    st.table(badges)
    st.info(
        "XP and Streak badges are captured permanently when their threshold is "
        "first reached. Later XP deductions or a streak reset do not remove an "
        "earned badge. A streak day requires either one completed in-app quiz set, "
        "one approved Extra practice request, one positive Consultation XP event, "
        "or one completed Battle with Battle XP."
    )


def sop_page(title: str = "SOP") -> None:
    heading("", title)
    xp_tab, badge_tab = st.tabs(["XP & STREAK SOP", "BADGE SOP"])
    with xp_tab:
        render_xp_streak_sop()
    with badge_tab:
        render_badge_sop()


def render_badge_cards(
    family: str,
    levels: list[tuple[int, str]],
    captured_names: set[str],
    unit: str,
) -> None:
    """Render a responsive, visual badge progression grid."""
    cards = []
    for threshold, badge in levels:
        captured = badge in captured_names
        state_class = "" if captured else " locked"
        status = "CAPTURED" if captured else "LOCKED"
        requirement = f"{threshold:,} {unit}"
        image_data = BADGE_IMAGE_DATA[family][badge]
        cards.append(
            f'<div class="badge-card{state_class}">'
            f'<img src="data:image/webp;base64,{image_data}" '
            f'alt="{html.escape(f"{family} {badge} badge")}">'
            f'<div class="badge-name">{html.escape(badge)}</div>'
            f'<div class="badge-requirement">{html.escape(requirement)}</div>'
            f'<span class="badge-status">{status}</span>'
            "</div>"
        )
    st.markdown(
        f'<div class="badge-grid">{"".join(cards)}</div>',
        unsafe_allow_html=True,
    )


def highlight_current_rows(
    frame: pd.DataFrame, current_mask: pd.Series
) -> pd.io.formats.style.Styler:
    """Highlight the signed-in student's associated leaderboard rows."""
    mask = current_mask.reindex(frame.index, fill_value=False)
    return frame.style.apply(
        lambda row: (
            [
                "background-color: #d9f1ea; color: #102543; font-weight: 700"
            ]
            * len(row)
            if bool(mask.loc[row.name])
            else [""] * len(row)
        ),
        axis=1,
    )


def highlight_current_class_column(
    frame: pd.DataFrame, current_class: str
) -> pd.io.formats.style.Styler:
    """Highlight the signed-in student's class in a transposed matrix."""
    return frame.style.apply(
        lambda column: (
            [
                "background-color: #d9f1ea; color: #102543; font-weight: 700"
            ]
            * len(column)
            if str(column.name) == current_class
            else [""] * len(column)
        ),
        axis=0,
    )


def my_xp_page() -> None:
    heading("", "XP: Journey")
    user = current_user()
    xp_record, _ = fetch_student_row(
        "stud_xp",
        user.get("no_matrik"),
        pd.DataFrame([{"NO MATRIK": "S24001", "XP": 2460}]),
    )
    current_xp = 0
    if not xp_record.empty:
        xp_value = xp_record.iloc[0].get(
            "XP", xp_record.iloc[0].get("xp", 0)
        )
        numeric_xp = pd.to_numeric(xp_value, errors="coerce")
        current_xp = int(numeric_xp) if pd.notna(numeric_xp) else 0
    history, history_live = fetch_filtered_table(
        "xp_events", "NO MATRIK", user.get("no_matrik")
    )
    earned, earned_live = fetch_filtered_table(
        "student_badges", "NO MATRIK", user.get("no_matrik")
    )
    streaks, _ = fetch_student_row(
        "student_streak_summary",
        user.get("no_matrik"),
        pd.DataFrame([{"NO MATRIK": "S24001", "current_streak": 8}]),
    )
    current_streak = 0
    if not streaks.empty:
        streak_value = pd.to_numeric(
            streaks.iloc[0].get("current_streak", 0), errors="coerce"
        )
        current_streak = int(streak_value) if pd.notna(streak_value) else 0
    if earned_live and not earned.empty:
        if "badge_family" in earned.columns:
            xp_names = set(
                earned.loc[earned["badge_family"] == "xp", "badge_name"].astype(str)
            )
            streak_names = set(
                earned.loc[
                    earned["badge_family"] == "streak", "badge_name"
                ].astype(str)
            )
        else:
            xp_names = set(earned.get("badge_name", pd.Series(dtype=str)).astype(str))
            streak_names: set[str] = set()
    else:
        xp_names = {
            badge for threshold, badge in BADGE_LEVELS
            if current_xp >= threshold
        }
        streak_names = {
            badge for threshold, badge in STREAK_BADGE_LEVELS
            if current_streak >= threshold
        }

    history_tab, xp_tab, streak_tab, team_tab = st.tabs(
        ["XP HISTORY", "MY XP", "MY STREAK", "XPTEAM"]
    )
    with history_tab:
        if history.empty:
            st.info("No XP has been recorded yet.")
        else:
            visible = [
                c for c in
                [
                    "created_at", "rule_code", "base_points", "mode_multiplier",
                    "points", "xp_mode", "reason", "award_mode",
                ]
                if c in history.columns
            ]
            st.dataframe(
                history[visible].sort_values("created_at", ascending=False),
                hide_index=True, width="stretch",
            )
    with xp_tab:
        captured_xp = [
            (threshold, badge) for threshold, badge in BADGE_LEVELS
            if badge in xp_names
        ]
        current_badge = captured_xp[-1][1] if captured_xp else "None"
        next_xp = next(
            (
                (threshold, badge) for threshold, badge in BADGE_LEVELS
                if badge not in xp_names
            ),
            None,
        )
        a, b, c = st.columns(3)
        with a: metric("Current XP", f"{current_xp:,}")
        with b: metric("Current XP badge", current_badge)
        with c:
            metric(
                "Next XP badge",
                (
                    f"{max(0, next_xp[0] - current_xp):,} XP"
                    if next_xp else "Complete"
                ),
                next_xp[1] if next_xp else "All levels captured",
            )
        st.subheader("XP badge checklist")
        render_badge_cards("xp", BADGE_LEVELS, xp_names, "XP")
    with streak_tab:
        captured_streak = [
            (threshold, badge) for threshold, badge in STREAK_BADGE_LEVELS
            if badge in streak_names
        ]
        current_streak_badge = (
            captured_streak[-1][1] if captured_streak else "None"
        )
        next_streak = next(
            (
                (threshold, badge) for threshold, badge in STREAK_BADGE_LEVELS
                if badge not in streak_names
            ),
            None,
        )
        a, b, c = st.columns(3)
        with a: metric("Current streak", f"{current_streak} days")
        with b: metric("Current streak badge", current_streak_badge)
        with c:
            metric(
                "Next streak badge",
                (
                    f"{max(0, next_streak[0] - current_streak)} days"
                    if next_streak else "Complete"
                ),
                next_streak[1] if next_streak else "All levels captured",
            )
        st.subheader("Streak badge checklist")
        render_badge_cards(
            "streak", STREAK_BADGE_LEVELS, streak_names, "days"
        )
    with team_tab:
        individuals, _, _, _ = leaderboard_data()
        class_options = (
            sorted(individuals["Class"].dropna().astype(str).unique())
            if not individuals.empty else []
        )
        own = individuals[
            individuals["NO MATRIK"].astype(str)
            == str(user.get("no_matrik") or "")
        ] if not individuals.empty else pd.DataFrame()
        own_class = str(own.iloc[0]["Class"]) if not own.empty else "ALL"
        selected_class = st.selectbox(
            "Class", ["ALL", *class_options],
            index=(
                ["ALL", *class_options].index(own_class)
                if own_class in class_options else 0
            ),
            key="xp_journey_xpteam_class",
        )
        members = individuals.copy()
        if selected_class != "ALL" and not members.empty:
            members = members[members["Class"].astype(str) == selected_class]
        if members.empty:
            st.info("No XPTEAM members are available.")
        else:
            display = members[[
                "XPTEAM", "Student", "Class", "Overall XP",
            ]].sort_values(["XPTEAM", "Student"])
            st.dataframe(
                highlight_current_rows(
                    display,
                    members.loc[display.index, "NO MATRIK"].astype(str)
                    == str(user.get("no_matrik") or ""),
                ),
                hide_index=True,
                width="stretch",
                height=420,
            )


def _legacy_student_leaderboard_combined_page() -> None:
    heading("", "Leaderboard")
    user = current_user()
    current_matric = str(user.get("no_matrik") or "")
    individuals, _, months, default_month = leaderboard_data()
    merged, _ = merged_students()
    excluded = {
        "UPS 1", "UPS 2", "UPS 3",
        "INDIVIDUAL ASSIGNMENT", "GROUP ASSIGNMENT",
    }
    assessments = [
        c for c in ASSESSMENT_COLUMNS
        if c in merged.columns and c not in excluded
    ]
    own_identity = individuals[
        individuals["NO MATRIK"].astype(str) == current_matric
    ] if not individuals.empty else pd.DataFrame()
    current_class = (
        str(own_identity.iloc[0]["Class"]) if not own_identity.empty else ""
    )
    current_team = (
        str(own_identity.iloc[0]["XPTEAM"]) if not own_identity.empty else ""
    )
    class_options = (
        sorted(
            individuals["Class"].dropna().astype(str).unique().tolist()
        )
        if not individuals.empty and "Class" in individuals.columns
        else []
    )

    earned_badges, badges_live = fetch_table(
        "student_badges", pd.DataFrame()
    )
    badge_columns = [
        f"{family_name} {badge.upper()}"
        for family_name in ("XP", "STREAK")
        for _, badge in (
            BADGE_LEVELS
            if family_name == "XP"
            else STREAK_BADGE_LEVELS
        )
    ]
    badge_matrix = (
        pd.DataFrame({
            "Class": sorted(
                individuals["Class"].fillna("Unassigned")
                .astype(str).unique().tolist()
            )
        })
        if not individuals.empty and "Class" in individuals.columns
        else pd.DataFrame(columns=["Class"])
    )
    badge_history = pd.DataFrame()
    if (
        badges_live
        and not earned_badges.empty
        and {"NO MATRIK", "badge_name"}.issubset(earned_badges.columns)
        and not individuals.empty
    ):
        badge_rows = earned_badges.copy()
        badge_rows["NO MATRIK"] = badge_rows["NO MATRIK"].astype(str)
        student_classes = individuals[[
            "NO MATRIK", "Student", "Class"
        ]].drop_duplicates().copy()
        student_classes["NO MATRIK"] = student_classes["NO MATRIK"].astype(str)
        badge_rows = badge_rows.merge(
            student_classes,
            on="NO MATRIK",
            how="left",
        )
        family = (
            badge_rows["badge_family"].fillna("xp").astype(str).str.upper()
            if "badge_family" in badge_rows.columns
            else pd.Series("XP", index=badge_rows.index)
        )
        badge_rows["Badge"] = (
            family + " " + badge_rows["badge_name"].astype(str).str.upper()
        )
        badge_history = badge_rows.copy()
        badge_counts = (
            badge_rows.pivot_table(
                index="Class",
                columns="Badge",
                values="NO MATRIK",
                aggfunc="nunique",
                fill_value=0,
            )
            .reset_index()
        )
        badge_matrix = badge_matrix.merge(
            badge_counts, on="Class", how="left"
        )
    for column in badge_columns:
        if column not in badge_matrix.columns:
            badge_matrix[column] = 0
    if not badge_matrix.empty:
        badge_matrix[badge_columns] = (
            badge_matrix[badge_columns].fillna(0).astype(int)
        )
    badge_matrix = badge_matrix[["Class", *badge_columns]]

    (
        test_individual_tab,
        xp_individual_tab,
        streak_tab,
        badge_tab,
        badge_class_tab,
        test_class_tab,
        xp_class_tab,
        xp_team_tab,
    ) = st.tabs([
        "TEST", "XP", "STREAK", "BADGE", "BADGE (CLASS)",
        "TEST (CLASS)", "XP (CLASS)", "XP (TEAM)",
    ])

    with test_individual_tab:
        selected_class = st.selectbox(
            "Class",
            ["ALL", *class_options],
            key="student_leaderboard_test_individual_class",
        )
        assessment = st.selectbox(
            "Test",
            assessments,
            key="student_leaderboard_test_individual",
        ) if assessments else None
        individual_progress, _ = (
            progress_standings(assessment)
            if assessment else (pd.DataFrame(), pd.DataFrame())
        )
        if selected_class != "ALL" and not individual_progress.empty:
            individual_progress = individual_progress[
                individual_progress["Class"].astype(str) == selected_class
            ]
        if individual_progress.empty:
            st.info("Individual test leaderboard is not available.")
        else:
            display = individual_progress[[
                "NO MATRIK", "Rank", "Student", "Class", "Mark",
            ]]
            current_mask = display["NO MATRIK"].astype(str) == current_matric
            display = display.drop(columns=["NO MATRIK"])
            st.dataframe(
                highlight_current_rows(display, current_mask),
                hide_index=True, width="stretch",
            )

    with xp_individual_tab:
        selected_class = st.selectbox(
            "Class",
            ["ALL", *class_options],
            key="student_leaderboard_xp_individual_class",
        )
        selected_month = st.selectbox(
            "XP month",
            months,
            index=months.index(default_month),
            key="student_leaderboard_xp_individual_month",
        )
        xp_individuals, _, _, _ = leaderboard_data(selected_month)
        if selected_class != "ALL" and not xp_individuals.empty:
            xp_individuals = xp_individuals[
                xp_individuals["Class"].astype(str) == selected_class
            ]
        if xp_individuals.empty:
            st.info("Individual XP leaderboard is not available.")
        else:
            display = xp_individuals[[
                "NO MATRIK", "Monthly Rank", "Overall Rank", "Student", "Class",
                "Monthly XP", "Overall XP", "Badge",
            ]].sort_values(["Monthly Rank", "Overall Rank", "Student"])
            current_mask = display["NO MATRIK"].astype(str) == current_matric
            display = display.drop(columns=["NO MATRIK"])
            st.dataframe(
                highlight_current_rows(display, current_mask),
                hide_index=True, width="stretch",
            )

    with streak_tab:
        selected_class = st.selectbox(
            "Class",
            ["ALL", *class_options],
            key="student_leaderboard_streak_class",
        )
        streak_individuals = individuals
        if selected_class != "ALL" and not streak_individuals.empty:
            streak_individuals = streak_individuals[
                streak_individuals["Class"].astype(str) == selected_class
            ]
        if streak_individuals.empty:
            st.info("Individual streak leaderboard is not available.")
        else:
            display = streak_individuals[[
                "NO MATRIK", "Student", "Class",
                "Current Streak", "Streak Badge",
            ]].copy()
            display["Rank"] = display["Current Streak"].rank(
                method="min", ascending=False
            ).astype(int)
            display = display[[
                "NO MATRIK", "Rank", "Student", "Class",
                "Current Streak", "Streak Badge",
            ]].sort_values(["Rank", "Student"])
            current_mask = display["NO MATRIK"].astype(str) == current_matric
            display = display.drop(columns=["NO MATRIK"])
            st.dataframe(
                highlight_current_rows(display, current_mask),
                hide_index=True, width="stretch",
            )

    with badge_tab:
        selected_class = st.selectbox(
            "Class",
            ["ALL", *class_options],
            key="student_leaderboard_badge_class",
        )
        if selected_class != "ALL" and not badge_history.empty:
            badge_history = badge_history[
                badge_history["Class"].astype(str) == selected_class
            ]
        if badge_history.empty:
            st.info("No student badge achievements are recorded.")
        else:
            achieved_column = (
                "earned_at"
                if "earned_at" in badge_history.columns
                else None
            )
            display_columns = [
                "NO MATRIK", "Student", "Class", "Badge",
            ]
            if achieved_column:
                display_columns.append(achieved_column)
            display = badge_history[display_columns].copy()
            if achieved_column:
                display = display.rename(
                    columns={achieved_column: "Achieved at"}
                )
                achieved_at = pd.to_datetime(
                    display["Achieved at"], errors="coerce", utc=True
                )
                display["_achieved_sort"] = achieved_at
                display["Achieved at"] = (
                    achieved_at.dt.tz_convert("Asia/Kuala_Lumpur")
                    .dt.strftime("%Y-%m-%d %H:%M")
                    .fillna("—")
                )
                display = display.sort_values(
                    "_achieved_sort", ascending=False
                ).drop(columns=["_achieved_sort"])
            current_mask = (
                display["NO MATRIK"].astype(str) == current_matric
            )
            display = display.drop(columns=["NO MATRIK"])
            st.dataframe(
                highlight_current_rows(display, current_mask),
                hide_index=True,
                width="stretch",
            )

    with badge_class_tab:
        if badge_matrix.empty:
            st.info("Class badge matrix is not available.")
        else:
            display = (
                badge_matrix.set_index("Class")
                .transpose()
                .rename_axis("Badge")
                .reset_index()
            )
            st.dataframe(
                highlight_current_class_column(display, current_class),
                hide_index=True, width="stretch",
            )

    with test_class_tab:
        assessment = st.selectbox(
            "Test",
            assessments,
            key="student_leaderboard_test_class",
        ) if assessments else None
        _, class_progress = (
            progress_standings(assessment)
            if assessment else (pd.DataFrame(), pd.DataFrame())
        )
        if class_progress.empty:
            st.info("Class test leaderboard is not available.")
        else:
            display = class_progress[[
                "Rank", "Class", "Students", "Average mark",
            ]]
            st.dataframe(
                highlight_current_rows(
                    display, display["Class"].astype(str) == current_class
                ),
                hide_index=True, width="stretch",
            )

    with xp_class_tab:
        selected_month = st.selectbox(
            "XP month",
            months,
            index=months.index(default_month),
            key="student_leaderboard_xp_class_month",
        )
        _, xp_classes, _, _ = leaderboard_data(selected_month)
        if xp_classes.empty:
            st.info("Class XP leaderboard is not available.")
        else:
            display = xp_classes[[
                "Monthly Rank", "Overall Rank", "Class", "Students",
                "Streak Average",
                "Monthly XP Average", "Monthly XP Total",
                "Overall XP Average", "Overall XP Total",
            ]].sort_values(["Monthly Rank", "Overall Rank", "Class"])
            st.dataframe(
                highlight_current_rows(
                    display, display["Class"].astype(str) == current_class
                ),
                hide_index=True, width="stretch",
            )

    with xp_team_tab:
        selected_class = st.selectbox(
            "Class",
            ["ALL", *class_options],
            key="student_leaderboard_xp_team_class",
        )
        selected_month = st.selectbox(
            "XP month",
            months,
            index=months.index(default_month),
            key="student_leaderboard_xp_team_month",
        )
        xp_individuals, _, _, _ = leaderboard_data(selected_month)
        if selected_class != "ALL" and not xp_individuals.empty:
            xp_individuals = xp_individuals[
                xp_individuals["Class"].astype(str) == selected_class
            ]
        teams = (
            xp_individuals.groupby("XPTEAM", dropna=False)
            .agg(
                Students=("Student", "count"),
                **{
                    "Monthly XP Average": ("Monthly XP", "mean"),
                    "Monthly XP Total": ("Monthly XP", "sum"),
                    "Overall XP Average": ("Overall XP", "mean"),
                    "Overall XP Total": ("Overall XP", "sum"),
                    "Streak Average": ("Current Streak", "mean"),
                },
            )
            .reset_index()
            if not xp_individuals.empty
            and "XPTEAM" in xp_individuals.columns
            else pd.DataFrame()
        )
        if teams.empty:
            st.info("XPTEAM leaderboard is not available.")
        else:
            teams = add_group_rank(
                teams, "Monthly XP Average", "Monthly Rank"
            )
            teams = add_group_rank(
                teams, "Overall XP Average", "Overall Rank"
            )
            display = teams[[
                "Monthly Rank", "Overall Rank", "XPTEAM", "Students",
                "Streak Average",
                "Monthly XP Average", "Monthly XP Total",
                "Overall XP Average", "Overall XP Total",
            ]].sort_values(["Monthly Rank", "Overall Rank", "XPTEAM"])
            st.dataframe(
                highlight_current_rows(
                    display, display["XPTEAM"].astype(str) == current_team
                ),
                hide_index=True, width="stretch",
            )


def student_leaderboard_context() -> dict[str, Any]:
    user = current_user()
    current_matric = str(user.get("no_matrik") or "")
    individuals, _, months, default_month = leaderboard_data()
    merged, _ = merged_students()
    excluded = {
        "UPS 1", "UPS 2", "UPS 3",
        "INDIVIDUAL ASSIGNMENT", "GROUP ASSIGNMENT",
    }
    assessments = [
        column for column in ASSESSMENT_COLUMNS
        if column in merged.columns and column not in excluded
    ]
    own = individuals[
        individuals["NO MATRIK"].astype(str) == current_matric
    ] if not individuals.empty else pd.DataFrame()
    current_class = str(own.iloc[0]["Class"]) if not own.empty else ""
    current_team = str(own.iloc[0]["XPTEAM"]) if not own.empty else ""
    class_options = (
        sorted(individuals["Class"].dropna().astype(str).unique().tolist())
        if not individuals.empty and "Class" in individuals.columns else []
    )
    earned, live = fetch_table("student_badges", pd.DataFrame())
    badge_columns = [
        f"{family} {badge.upper()}"
        for family in ("XP", "STREAK")
        for _, badge in (
            BADGE_LEVELS if family == "XP" else STREAK_BADGE_LEVELS
        )
    ]
    matrix = pd.DataFrame({"Class": class_options})
    history = pd.DataFrame()
    if (
        live and not earned.empty
        and {"NO MATRIK", "badge_name"}.issubset(earned.columns)
        and not individuals.empty
    ):
        identities = individuals[[
            "NO MATRIK", "Student", "Class"
        ]].drop_duplicates().copy()
        identities["NO MATRIK"] = identities["NO MATRIK"].astype(str)
        history = earned.copy()
        history["NO MATRIK"] = history["NO MATRIK"].astype(str)
        history = history.merge(identities, on="NO MATRIK", how="left")
        family = (
            history["badge_family"].fillna("xp").astype(str).str.upper()
            if "badge_family" in history.columns
            else pd.Series("XP", index=history.index)
        )
        history["Badge"] = (
            family + " " + history["badge_name"].astype(str).str.upper()
        )
        counts = history.pivot_table(
            index="Class", columns="Badge", values="NO MATRIK",
            aggfunc="nunique", fill_value=0,
        ).reset_index()
        matrix = matrix.merge(counts, on="Class", how="left")
    for column in badge_columns:
        if column not in matrix.columns:
            matrix[column] = 0
    if not matrix.empty:
        matrix[badge_columns] = matrix[badge_columns].fillna(0).astype(int)
    return {
        "individuals": individuals,
        "months": months,
        "default_month": default_month,
        "assessments": assessments,
        "current_matric": current_matric,
        "current_class": current_class,
        "current_team": current_team,
        "class_options": class_options,
        "badge_history": history,
        "badge_matrix": matrix[["Class", *badge_columns]],
    }


def battle_leaderboard_data(
    matches: pd.DataFrame | None = None,
    labels: dict[str, str] | None = None,
    details: dict[str, dict[str, str]] | None = None,
) -> pd.DataFrame:
    """Build the shared Admin/Student Battle standings."""
    if matches is None:
        matches, _ = fetch_table("battle_matches", pd.DataFrame())
    if labels is None or details is None:
        labels, details = battle_student_directory()
    if matches.empty:
        return pd.DataFrame()
    status = matches.get(
        "status", pd.Series("", index=matches.index)
    ).fillna("").astype(str).str.lower()
    completed = matches[status.eq("completed")]
    if completed.empty:
        return pd.DataFrame()
    rows: list[dict[str, Any]] = []
    for _, match in completed.iterrows():
        winner = str(match.get("winner_id") or "")
        for side in ("a", "b"):
            player_id = str(match.get(f"player_{side}_id") or "")
            identity = details.get(player_id, {})
            rows.append({
                "Player ID": player_id,
                "Player": identity.get("name", labels.get(player_id, "—")),
                "Class": identity.get("class", "—"),
                "Battles": 1,
                "Wins": int(bool(winner) and winner == player_id),
                "Draws": int(not winner),
                "Question wins": int(match.get(f"player_{side}_wins") or 0),
                "Battle XP": int(match.get(f"player_{side}_xp") or 0),
            })
    standings = pd.DataFrame(rows).groupby(
        ["Player ID", "Player", "Class"], dropna=False
    ).agg(
        Battles=("Battles", "sum"),
        Wins=("Wins", "sum"),
        Draws=("Draws", "sum"),
        **{
            "Question wins": ("Question wins", "sum"),
            "Battle XP": ("Battle XP", "sum"),
        },
    ).reset_index()
    standings = standings.sort_values(
        ["Wins", "Draws", "Battle XP", "Battles", "Player"],
        ascending=[False, False, False, False, True],
    ).reset_index(drop=True)
    standings.insert(0, "Rank", range(1, len(standings) + 1))
    return standings


def daily_battle_champions_data() -> pd.DataFrame:
    """Return one Battle champion for every local calendar day."""
    today = datetime.now(ZoneInfo("Asia/Kuala_Lumpur")).date()
    pending_today = {
        "Date": today.strftime("%Y-%m-%d"),
        "Day": today.strftime("%A"),
        "Champion": "PENDING",
        "Note": "",
        "Player ID": "",
    }
    matches, _ = fetch_table("battle_matches", pd.DataFrame())
    if matches.empty:
        return pd.DataFrame([pending_today])
    status = matches.get(
        "status", pd.Series("", index=matches.index)
    ).fillna("").astype(str).str.lower()
    completed = matches[status.eq("completed")].copy()
    if completed.empty:
        return pd.DataFrame([pending_today])
    completed_time = pd.to_datetime(
        completed.get(
            "completed_at", pd.Series(pd.NaT, index=completed.index)
        ),
        errors="coerce",
        utc=True,
    )
    if "started_at" in completed.columns:
        started_time = pd.to_datetime(
            completed["started_at"], errors="coerce", utc=True
        )
        completed_time = completed_time.fillna(started_time)
    completed["_battle_date"] = completed_time.dt.tz_convert(
        "Asia/Kuala_Lumpur"
    ).dt.date
    completed = completed[completed["_battle_date"].notna()]
    if completed.empty:
        return pd.DataFrame([pending_today])
    labels, details = battle_student_directory()
    champions: list[dict[str, Any]] = []
    for battle_date, daily_matches in completed.groupby("_battle_date"):
        # Today's standings remain provisional until the local day ends.
        if battle_date >= today:
            continue
        standings = battle_leaderboard_data(daily_matches, labels, details)
        if standings.empty:
            continue
        champion = standings.iloc[0]
        day_name = battle_date.strftime("%A")
        champions.append({
            "Date": battle_date.strftime("%Y-%m-%d"),
            "Day": day_name,
            "Champion": champion["Player"],
            "Note": (
                "CLAIM REWARD - ADMIN CAFE"
                if day_name in {"Sunday", "Tuesday"} else ""
            ),
            "Player ID": str(champion["Player ID"]),
        })
    champions.append(pending_today)
    return pd.DataFrame(champions).sort_values(
        "Date", ascending=False
    ).reset_index(drop=True)


def today_battle_leaderboard_data() -> pd.DataFrame:
    """Return provisional Battle standings for the current Malaysia day."""
    matches, _ = fetch_table("battle_matches", pd.DataFrame())
    if matches.empty:
        return pd.DataFrame()
    status = matches.get(
        "status", pd.Series("", index=matches.index)
    ).fillna("").astype(str).str.lower()
    completed = matches[status.eq("completed")].copy()
    if completed.empty:
        return pd.DataFrame()
    completed_time = pd.to_datetime(
        completed.get(
            "completed_at", pd.Series(pd.NaT, index=completed.index)
        ),
        errors="coerce",
        utc=True,
    )
    if "started_at" in completed.columns:
        completed_time = completed_time.fillna(pd.to_datetime(
            completed["started_at"], errors="coerce", utc=True
        ))
    local_dates = completed_time.dt.tz_convert("Asia/Kuala_Lumpur").dt.date
    today = datetime.now(ZoneInfo("Asia/Kuala_Lumpur")).date()
    today_matches = completed[local_dates.eq(today)].copy()
    return battle_leaderboard_data(today_matches)


def battle_champions_page() -> None:
    heading("", "Battle Champions")
    today_tab, list_tab, badges_tab = st.tabs([
        "TODAY", "CHAMPIONS LIST", "MY CHAMPION BADGES",
    ])
    champions = daily_battle_champions_data()
    with today_tab:
        local_today = datetime.now(ZoneInfo("Asia/Kuala_Lumpur"))
        st.markdown(
            f"**DATE:** {local_today.strftime('%Y-%m-%d')}  "
            f"&nbsp;&nbsp; **DAY:** {local_today.strftime('%A').upper()}",
            unsafe_allow_html=True,
        )
        standings = today_battle_leaderboard_data()
        if standings.empty:
            st.info("No completed Battle is recorded for today yet.")
        else:
            current_player_id = str(current_user().get("id") or "")
            mask = standings["Player ID"].astype(str) == current_player_id
            display = standings.drop(columns=["Player ID"])
            st.dataframe(
                highlight_current_rows(display, mask),
                hide_index=True,
                width="stretch",
            )
    with list_tab:
        if champions.empty:
            st.info("No daily Battle champion is available yet.")
        else:
            st.dataframe(
                champions[["Date", "Day", "Champion", "Note"]],
                hide_index=True,
                width="stretch",
            )
    with badges_tab:
        current_player_id = str(current_user().get("id") or "")
        mine = (
            champions[
                champions["Player ID"].astype(str) == current_player_id
            ].copy()
            if not champions.empty else pd.DataFrame()
        )
        if mine.empty:
            st.info("You have not earned a Battle Champion badge yet.")
        else:
            badge_cards = "".join(
                '<article class="champion-badge-card">'
                '<div class="champion-badge-art" role="img" '
                'aria-label="Battle Champion badge"></div>'
                f'<div class="champion-badge-date">{html.escape(str(row["Date"]))}</div>'
                f'<div class="champion-badge-day">{html.escape(str(row["Day"]).upper())}</div>'
                '</article>'
                for _, row in mine.iterrows()
            )
            st.markdown(
                '<style>'
                '.champion-badge-grid{display:grid;'
                'grid-template-columns:repeat(auto-fit,minmax(150px,1fr));'
                'gap:14px;margin:.5rem 0 1rem}'
                '.champion-badge-card{background:#fff;border:1px solid #cbd9e9;'
                'border-top:4px solid #6d3bb1;border-radius:16px;padding:12px;'
                'text-align:center;box-shadow:0 6px 18px rgba(25,64,115,.09)}'
                '.champion-badge-art{width:min(100%,180px);aspect-ratio:1;'
                'margin:0 auto 9px;background-size:contain;background-position:center;'
                'background-repeat:no-repeat;filter:drop-shadow(0 5px 8px rgba(18,44,84,.18));'
                f'background-image:url("data:image/png;base64,{CHAMPION_BADGE_DATA}")}}'
                '.champion-badge-date{font-weight:800;color:#17233a;font-size:.92rem}'
                '.champion-badge-day{color:#64748b;font-size:.76rem;letter-spacing:.08em;'
                'font-weight:700;margin-top:2px}'
                '</style>'
                f'<div class="champion-badge-grid">{badge_cards}</div>',
                unsafe_allow_html=True,
            )


REWARD_SEMESTER_END = date(2026, 10, 15)


def reward_achievers_data() -> pd.DataFrame:
    """Calculate finalized and pending XPLMS reward achievers."""
    today = datetime.now(ZoneInfo("Asia/Kuala_Lumpur")).date()
    background, _ = fetch_table("stud_background", DEMO_STUDENTS)
    events, _ = fetch_table("xp_events", pd.DataFrame())
    badges, _ = fetch_table("student_badges", pd.DataFrame())
    streaks, _ = streak_summary()
    matches, _ = fetch_table("battle_matches", pd.DataFrame())
    rows: list[dict[str, str]] = []

    matric_col = "NO MATRIK"
    if background.empty or matric_col not in background.columns:
        members = pd.DataFrame(columns=[matric_col, "Student", "Class", "XPTEAM"])
    else:
        members = background.drop_duplicates(matric_col).copy()
        name_col = next((column for column in (
            "NICKNAME PELAJAR", "NAMA PELAJAR", "name"
        ) if column in members.columns), None)
        class_col = next((column for column in (
            "KELAS", "CLASS", "class"
        ) if column in members.columns), None)
        team_col = next((column for column in (
            "XPTEAM", "xpteam"
        ) if column in members.columns), None)
        members[matric_col] = members[matric_col].astype(str)
        members["Student"] = (
            members[name_col].fillna("UNKNOWN").astype(str).str.upper()
            if name_col else "UNKNOWN"
        )
        members["Class"] = (
            members[class_col].fillna("UNASSIGNED").astype(str).str.upper()
            if class_col else "UNASSIGNED"
        )
        members["XPTEAM"] = (
            members[team_col].fillna("UNASSIGNED").astype(str).str.upper()
            if team_col else "UNASSIGNED"
        )
        members = members[[matric_col, "Student", "Class", "XPTEAM"]]
    name_map = (
        members.set_index(matric_col)["Student"].to_dict()
        if not members.empty else {}
    )
    streak_map: dict[str, float] = {}
    if not streaks.empty and {matric_col, "current_streak"}.issubset(streaks.columns):
        streak_map = pd.to_numeric(
            streaks.set_index(matric_col)["current_streak"], errors="coerce"
        ).fillna(0).to_dict()
    members["Streak"] = members[matric_col].map(streak_map).fillna(0)

    event_work = events.copy()
    if not event_work.empty and matric_col in event_work.columns:
        event_work[matric_col] = event_work[matric_col].astype(str)
        event_work["Points"] = pd.to_numeric(
            event_work.get("points", 0), errors="coerce"
        ).fillna(0)
        event_work["When"] = pd.to_datetime(
            event_work.get("created_at"), errors="coerce", utc=True
        ).dt.tz_convert("Asia/Kuala_Lumpur")
    else:
        event_work = pd.DataFrame(columns=[matric_col, "Points", "When"])

    def add(section: str, key: str, reward: str, achiever: str = "PENDING") -> None:
        rows.append({
            "Section": section,
            "Reward key": key,
            "Reward": reward,
            "Achiever": achiever or "PENDING",
        })

    # Special rewards finalize immediately when the first qualifying badge exists.
    special_badges = (
        ("xp", "rookie", "First XP Rookie Badge"),
        ("streak", "rookie", "First Streak Rookie Badge"),
        ("xp", "legend", "First XP Legend Badge"),
        ("streak", "legend", "First Streak Legend Badge"),
    )
    for family, badge_level, label in special_badges:
        achiever = "PENDING"
        if not badges.empty and {matric_col, "badge_name"}.issubset(badges.columns):
            eligible = badges[
                badges["badge_name"].astype(str).str.lower().eq(badge_level)
            ].copy()
            if "badge_family" in eligible.columns:
                eligible = eligible[
                    eligible["badge_family"].astype(str).str.lower().eq(family)
                ]
            if not eligible.empty:
                eligible["_earned"] = pd.to_datetime(
                    eligible.get("earned_at"), errors="coerce", utc=True
                )
                winner = eligible.sort_values(
                    ["_earned", matric_col], na_position="last"
                ).iloc[0]
                achiever = name_map.get(str(winner[matric_col]), str(winner[matric_col]))
        add("SPECIAL", f"special:{family}:{badge_level}:first", label, achiever)

    # Every Tuesday and Sunday since the first Battle week is represented.
    daily = daily_battle_champions_data()
    daily_map = {
        str(row["Date"]): str(row["Champion"])
        for _, row in daily.iterrows()
    } if not daily.empty else {}
    first_battle_date = today
    if not matches.empty:
        battle_times = pd.to_datetime(
            matches.get("completed_at"), errors="coerce", utc=True
        ).dropna()
        if not battle_times.empty:
            first_battle_date = battle_times.dt.tz_convert(
                "Asia/Kuala_Lumpur"
            ).dt.date.min()
    cursor = first_battle_date - timedelta(days=first_battle_date.weekday())
    reward_start = date(2026, 8, 9)
    reward_horizon = REWARD_SEMESTER_END
    while cursor <= reward_horizon:
        for offset, day_label in ((1, "Tuesday"), (6, "Sunday")):
            reward_date = cursor + timedelta(days=offset)
            if reward_date < reward_start or reward_date > reward_horizon:
                continue
            date_key = reward_date.strftime("%Y-%m-%d")
            achiever = (
                daily_map.get(date_key, "PENDING")
                if reward_date < today else "PENDING"
            )
            add(
                "WEEKLY", f"weekly:battle:{date_key}",
                f"{day_label} Battle Champion · {date_key}", achiever,
            )
        cursor += timedelta(days=7)

    def period_winners(period_events: pd.DataFrame) -> tuple[str, str]:
        if members.empty:
            return "PENDING", "PENDING"
        totals = (
            period_events.groupby(matric_col)["Points"].sum()
            if not period_events.empty else pd.Series(dtype=float)
        )
        scored = members.copy()
        scored["XP"] = scored[matric_col].map(totals).fillna(0)
        individual = scored.sort_values(
            ["XP", "Student"], ascending=[False, True]
        ).iloc[0]
        individual_name = (
            str(individual["Student"]) if float(individual["XP"]) != 0
            else "PENDING"
        )
        teams = scored.groupby("XPTEAM", dropna=False).agg(
            **{"Streak Average": ("Streak", "mean"),
               "XP Average": ("XP", "mean")}
        ).reset_index().sort_values(
            ["Streak Average", "XP Average", "XPTEAM"],
            ascending=[False, False, True],
        )
        team_name = str(teams.iloc[0]["XPTEAM"]) if not teams.empty else "PENDING"
        return individual_name, team_name

    # Every month through the semester cutoff, including future pending months.
    first_month = date(today.year, today.month, 1)
    valid_event_dates = event_work["When"].dropna() if "When" in event_work else pd.Series(dtype="datetime64[ns]")
    if not valid_event_dates.empty:
        first_month = valid_event_dates.min().date().replace(day=1)
    month_starts = []
    month_cursor = first_month
    reward_horizon_month = date(
        REWARD_SEMESTER_END.year, REWARD_SEMESTER_END.month, 1
    )
    while month_cursor <= reward_horizon_month:
        month_starts.append(month_cursor)
        month_cursor = (
            date(month_cursor.year + 1, 1, 1)
            if month_cursor.month == 12
            else date(month_cursor.year, month_cursor.month + 1, 1)
        )
    for month_start in month_starts:
        next_month = (
            date(month_start.year + 1, 1, 1)
            if month_start.month == 12
            else date(month_start.year, month_start.month + 1, 1)
        )
        period_end = min(
            next_month, REWARD_SEMESTER_END + timedelta(days=1)
        )
        month_key = month_start.strftime("%Y-%m")
        finalized = today >= period_end
        if finalized:
            period_events = event_work[
                (event_work["When"].dt.date >= month_start)
                & (event_work["When"].dt.date < period_end)
            ]
            individual_name, team_name = period_winners(period_events)
        else:
            individual_name, team_name = "PENDING", "PENDING"
        add("MONTHLY", f"monthly:{month_key}:individual",
            f"Top Achiever (Individual) · {month_key}", individual_name)
        add("MONTHLY", f"monthly:{month_key}:team",
            f"Top Achiever (Team) · {month_key}", team_name)

    semester_finalized = today > REWARD_SEMESTER_END
    semester_events = event_work[
        event_work["When"].dt.date <= REWARD_SEMESTER_END
    ] if semester_finalized and not event_work.empty else pd.DataFrame()
    sem_individual, sem_team = (
        period_winners(semester_events)
        if semester_finalized else ("PENDING", "PENDING")
    )
    add("END OF SEM", "semester:2026:individual", "Top Achiever (Individual)", sem_individual)
    add("END OF SEM", "semester:2026:team", "Top Achiever (Team)", sem_team)

    class_name = "PENDING"
    champion_name = "PENDING"
    if semester_finalized and not members.empty:
        totals = semester_events.groupby(matric_col)["Points"].sum() if not semester_events.empty else pd.Series(dtype=float)
        sem_members = members.copy()
        sem_members["XP"] = sem_members[matric_col].map(totals).fillna(0)
        classes = sem_members.groupby("Class", dropna=False).agg(
            **{"Streak Average": ("Streak", "mean"),
               "XP Average": ("XP", "mean")}
        ).reset_index().sort_values(
            ["Streak Average", "XP Average", "Class"],
            ascending=[False, False, True],
        )
        if not classes.empty:
            class_name = str(classes.iloc[0]["Class"])
        battle_cutoff = matches.copy()
        if not battle_cutoff.empty:
            completed_time = pd.to_datetime(
                battle_cutoff.get("completed_at"), errors="coerce", utc=True
            ).dt.tz_convert("Asia/Kuala_Lumpur")
            battle_cutoff = battle_cutoff[completed_time.dt.date <= REWARD_SEMESTER_END]
            standings = battle_leaderboard_data(battle_cutoff)
            if not standings.empty:
                standings = standings.sort_values(
                    ["Wins", "Draws", "Player"],
                    ascending=[False, False, True],
                )
                champion_name = str(standings.iloc[0]["Player"])
    add("END OF SEM", "semester:2026:class", "Top Achiever (Class)", class_name)
    add("END OF SEM", "semester:2026:champion", "Top Achiever (Champion)", champion_name)
    return pd.DataFrame(rows)


def reward_page() -> None:
    heading("", "Reward")
    rewards = reward_achievers_data()
    redemptions, redemption_live = fetch_table(
        "reward_redemptions", pd.DataFrame()
    )
    redeemed_keys = (
        set(redemptions["reward_key"].astype(str))
        if not redemptions.empty and "reward_key" in redemptions.columns else set()
    )
    tabs = st.tabs(["SPECIAL", "WEEKLY", "MONTHLY", "END OF SEM"])
    role = str(current_user().get("role") or "Student").title()
    for tab, section in zip(tabs, ("SPECIAL", "WEEKLY", "MONTHLY", "END OF SEM")):
        with tab:
            section_rows = rewards[rewards["Section"] == section]
            if section_rows.empty:
                st.info("No reward is configured for this section.")
                continue
            if section == "END OF SEM":
                st.caption("END OF SEMESTER · 15 OCTOBER 2026")
            if role != "Admin":
                display = section_rows[["Reward", "Achiever", "Reward key"]].copy()
                display["Redemption"] = display["Reward key"].map(
                    lambda key: "REDEEMED" if str(key) in redeemed_keys else ""
                )
                st.dataframe(
                    display.drop(columns=["Reward key"]),
                    hide_index=True,
                    width="stretch",
                )
                continue
            header_reward, header_achiever, header_redeem = st.columns([3, 2, 1])
            header_reward.markdown("**REWARD**")
            header_achiever.markdown("**ACHIEVER**")
            header_redeem.markdown("**REDEMPTION**")
            for _, reward in section_rows.iterrows():
                reward_key = str(reward["Reward key"])
                is_redeemed = reward_key in redeemed_keys
                is_pending = str(reward["Achiever"]).upper() == "PENDING"
                with st.container(border=True):
                    reward_col, achiever_col, redeem_col = st.columns([3, 2, 1])
                    reward_col.write(str(reward["Reward"]))
                    achiever_col.write(str(reward["Achiever"]))
                    if is_redeemed:
                        redeem_col.success("REDEEMED")
                    elif redeem_col.button(
                        "REDEEMED",
                        key=f"redeem_reward_{hashlib.sha1(reward_key.encode()).hexdigest()[:12]}",
                        disabled=is_pending or not redemption_live,
                        use_container_width=True,
                    ):
                        try:
                            db().table("reward_redemptions").insert({
                                "reward_key": reward_key,
                                "reward_section": section,
                                "reward_name": str(reward["Reward"]),
                                "achiever": str(reward["Achiever"]),
                                "redeemed_by": current_user().get("id"),
                            }).execute()
                            invalidate_table_cache("reward_redemptions")
                            st.rerun()
                        except Exception as exc:
                            st.error(f"Reward could not be marked redeemed: {exc}")
            if not redemption_live:
                st.warning(
                    "Run migration 033 to enable persistent reward redemption."
                )


def student_leaderboard_one_page() -> None:
    heading("", "Leaderboard 1")
    ctx = student_leaderboard_context()
    test_tab, xp_tab, streak_tab, badge_tab, battle_tab, team_tab, rules_tab = st.tabs([
        "TEST", "XP", "STREAK", "BADGE", "BATTLE", "XP (TEAM)",
        "RANK RULES",
    ])
    with test_tab:
        selected_class = st.selectbox(
            "Class", ["ALL", *ctx["class_options"]],
            key="student_leaderboard_test_individual_class",
        )
        assessment = st.selectbox(
            "Test", ctx["assessments"],
            key="student_leaderboard_test_individual",
        ) if ctx["assessments"] else None
        rows, _ = progress_standings(assessment) if assessment else (
            pd.DataFrame(), pd.DataFrame()
        )
        if selected_class != "ALL" and not rows.empty:
            rows = rows[rows["Class"].astype(str) == selected_class]
        if rows.empty:
            st.info("Individual test leaderboard is not available.")
        else:
            display = rows[["NO MATRIK", "Rank", "Student", "Class", "Mark"]]
            mask = display["NO MATRIK"].astype(str) == ctx["current_matric"]
            st.dataframe(
                highlight_current_rows(display.drop(columns=["NO MATRIK"]), mask),
                hide_index=True, width="stretch",
            )
    with xp_tab:
        selected_class = st.selectbox(
            "Class", ["ALL", *ctx["class_options"]],
            key="student_leaderboard_xp_individual_class",
        )
        month_col, week_col = st.columns(2)
        month = month_col.selectbox(
            "XP month", ctx["months"],
            index=ctx["months"].index(ctx["default_month"]),
            key="student_leaderboard_xp_individual_month",
        )
        week_options = xp_week_options(month)
        if st.session_state.get("student_leaderboard_xp_individual_week") not in week_options:
            st.session_state.student_leaderboard_xp_individual_week = "ALL WEEKS"
        week = week_col.selectbox(
            "XP week", week_options,
            key="student_leaderboard_xp_individual_week",
        )
        rows, _, _, _ = leaderboard_data(month, week)
        if selected_class != "ALL" and not rows.empty:
            rows = rows[rows["Class"].astype(str) == selected_class]
        if rows.empty:
            st.info("Individual XP leaderboard is not available.")
        else:
            display = rows[[
                "NO MATRIK", "Monthly Rank", "Overall Rank", "Student", "Class",
                "Monthly XP", "Overall XP", "Current Streak", "Badge",
            ]].sort_values(["Monthly Rank", "Overall Rank", "Student"])
            mask = display["NO MATRIK"].astype(str) == ctx["current_matric"]
            st.dataframe(
                highlight_current_rows(display.drop(columns=["NO MATRIK"]), mask),
                hide_index=True, width="stretch",
            )
    with streak_tab:
        selected_class = st.selectbox(
            "Class", ["ALL", *ctx["class_options"]],
            key="student_leaderboard_streak_class",
        )
        rows = ctx["individuals"]
        if selected_class != "ALL" and not rows.empty:
            rows = rows[rows["Class"].astype(str) == selected_class]
        if rows.empty:
            st.info("Individual streak leaderboard is not available.")
        else:
            display = rows[[
                "NO MATRIK", "Student", "Class", "Current Streak", "Streak Badge",
            ]].copy()
            display["Rank"] = display["Current Streak"].rank(
                method="min", ascending=False
            ).astype(int)
            display = display[[
                "NO MATRIK", "Rank", "Student", "Class",
                "Current Streak", "Streak Badge",
            ]].sort_values(["Rank", "Student"])
            mask = display["NO MATRIK"].astype(str) == ctx["current_matric"]
            st.dataframe(
                highlight_current_rows(display.drop(columns=["NO MATRIK"]), mask),
                hide_index=True, width="stretch",
            )
    with badge_tab:
        filter_left, filter_right = st.columns(2)
        selected_class = filter_left.selectbox(
            "Class", ["ALL", *ctx["class_options"]],
            key="student_leaderboard_badge_class",
        )
        selected_badge_type = filter_right.selectbox(
            "Badge type", ["ALL", "XP", "STREAK"],
            key="student_leaderboard_badge_type",
        )
        rows = ctx["badge_history"]
        if selected_class != "ALL" and not rows.empty:
            rows = rows[rows["Class"].astype(str) == selected_class]
        if selected_badge_type != "ALL" and not rows.empty:
            rows = rows[
                rows["Badge"].astype(str).str.upper().str.startswith(
                    f"{selected_badge_type} "
                )
            ]
        if rows.empty:
            st.info("No student badge achievements are recorded.")
        else:
            columns = ["NO MATRIK", "Student", "Class", "Badge"]
            if "earned_at" in rows.columns:
                columns.append("earned_at")
            display = rows[columns].copy()
            if "earned_at" in display.columns:
                achieved = pd.to_datetime(display["earned_at"], errors="coerce", utc=True)
                display["Achieved at"] = achieved.dt.tz_convert(
                    "Asia/Kuala_Lumpur"
                ).dt.strftime("%Y-%m-%d %H:%M:%S").fillna("—")
                display["_sort"] = achieved
                display = display.drop(columns=["earned_at"]).sort_values(
                    ["_sort", "Student"],
                    ascending=[True, True],
                    na_position="last",
                ).drop(columns=["_sort"])
            else:
                display = display.sort_values(
                    ["Badge", "Student"], ascending=[True, True]
                )
            display = display.reset_index(drop=True)
            display.insert(1, "Rank", range(1, len(display) + 1))
            mask = display["NO MATRIK"].astype(str) == ctx["current_matric"]
            st.dataframe(
                highlight_current_rows(display.drop(columns=["NO MATRIK"]), mask),
                hide_index=True, width="stretch",
            )
    with battle_tab:
        standings = battle_leaderboard_data()
        if standings.empty:
            st.info("Battle leaderboard is not available.")
        else:
            current_player_id = str(current_user().get("id") or "")
            mask = standings["Player ID"].astype(str) == current_player_id
            display = standings.drop(columns=["Player ID"])
            st.dataframe(
                highlight_current_rows(display, mask),
                hide_index=True,
                width="stretch",
            )
    with team_tab:
        selected_class = st.selectbox(
            "Class", ["ALL", *ctx["class_options"]],
            key="student_leaderboard_xp_team_class",
        )
        month_col, week_col = st.columns(2)
        month = month_col.selectbox(
            "XP month", ctx["months"],
            index=ctx["months"].index(ctx["default_month"]),
            key="student_leaderboard_xp_team_month",
        )
        week_options = xp_week_options(month)
        if st.session_state.get("student_leaderboard_xp_team_week") not in week_options:
            st.session_state.student_leaderboard_xp_team_week = "ALL WEEKS"
        week = week_col.selectbox(
            "XP week", week_options,
            key="student_leaderboard_xp_team_week",
        )
        rows, _, _, _ = leaderboard_data(month, week)
        if selected_class != "ALL" and not rows.empty:
            rows = rows[rows["Class"].astype(str) == selected_class]
        teams = rows.groupby("XPTEAM", dropna=False).agg(
            Students=("Student", "count"),
            **{
                "Monthly XP Average": ("Monthly XP", "mean"),
                "Monthly XP Total": ("Monthly XP", "sum"),
                "Overall XP Average": ("Overall XP", "mean"),
                "Overall XP Total": ("Overall XP", "sum"),
                "Streak Average": ("Current Streak", "mean"),
            },
        ).reset_index() if not rows.empty else pd.DataFrame()
        if teams.empty:
            st.info("XPTEAM leaderboard is not available.")
        else:
            teams = add_group_rank(
                teams, "Monthly XP Average", "Monthly Rank"
            )
            teams = add_group_rank(
                teams, "Overall XP Average", "Overall Rank"
            )
            display = teams[[
                "XPTEAM", "Monthly Rank", "Overall Rank",
                "Streak Average", "Monthly XP Average", "Overall XP Average",
            ]].sort_values(["Monthly Rank", "Overall Rank", "XPTEAM"])
            display["Streak Average"] = display["Streak Average"].round(2)
            display["Monthly XP Average"] = display[
                "Monthly XP Average"
            ].round(2)
            display["Overall XP Average"] = display[
                "Overall XP Average"
            ].round(2)
            st.dataframe(
                highlight_current_rows(
                    display,
                    display["XPTEAM"].astype(str) == ctx["current_team"],
                ),
                hide_index=True,
                width="stretch",
            )

    with rules_tab:
        render_leaderboard_rank_rules()


def student_leaderboard_two_page() -> None:
    heading("", "Leaderboard 2")
    ctx = student_leaderboard_context()
    test_tab, xp_tab, badge_tab, rules_tab = st.tabs([
        "TEST (CLASS)", "XP (CLASS)", "BADGE (CLASS)", "RANK RULES",
    ])
    with test_tab:
        assessment = st.selectbox(
            "Test", ctx["assessments"],
            key="student_leaderboard_test_class",
        ) if ctx["assessments"] else None
        _, classes = progress_standings(assessment) if assessment else (
            pd.DataFrame(), pd.DataFrame()
        )
        if classes.empty:
            st.info("Class test leaderboard is not available.")
        else:
            display = classes[["Rank", "Class", "Students", "Average mark"]]
            mask = display["Class"].astype(str) == ctx["current_class"]
            st.dataframe(
                highlight_current_rows(display, mask),
                hide_index=True, width="stretch",
            )
    with xp_tab:
        month_col, week_col = st.columns(2)
        month = month_col.selectbox(
            "XP month", ctx["months"],
            index=ctx["months"].index(ctx["default_month"]),
            key="student_leaderboard_xp_class_month",
        )
        week_options = xp_week_options(month)
        if st.session_state.get("student_leaderboard_xp_class_week") not in week_options:
            st.session_state.student_leaderboard_xp_class_week = "ALL WEEKS"
        week = week_col.selectbox(
            "XP week", week_options,
            key="student_leaderboard_xp_class_week",
        )
        _, classes, _, _ = leaderboard_data(month, week)
        if classes.empty:
            st.info("Class XP leaderboard is not available.")
        else:
            formatted = classes.copy()
            for column in ["Monthly Rank", "Overall Rank", "Students"]:
                formatted[column] = pd.to_numeric(
                    formatted[column], errors="coerce"
                ).fillna(0).astype(int).astype(str)
            for column in [
                "Monthly XP Average", "Monthly XP Total",
                "Overall XP Average", "Overall XP Total", "Streak Average",
            ]:
                formatted[column] = pd.to_numeric(
                    formatted[column], errors="coerce"
                ).fillna(0).map(lambda value: f"{value:.2f}")
            display = formatted.set_index("Class")[[
                "Monthly Rank", "Overall Rank", "Students",
                "Streak Average",
                "Monthly XP Average", "Monthly XP Total",
                "Overall XP Average", "Overall XP Total",
            ]].transpose().rename_axis("Metric").reset_index()
            st.dataframe(
                highlight_current_class_column(display, ctx["current_class"]),
                hide_index=True, width="stretch",
            )
    with badge_tab:
        matrix = ctx["badge_matrix"]
        if matrix.empty:
            st.info("Class badge matrix is not available.")
        else:
            display = matrix.set_index("Class").transpose().rename_axis(
                "Badge"
            ).reset_index()
            st.dataframe(
                highlight_current_class_column(display, ctx["current_class"]),
                hide_index=True, width="stretch",
            )

    with rules_tab:
        render_leaderboard_rank_rules()


def render_admin_material_view(
    materials: pd.DataFrame,
    live: bool,
    chapters: list[int],
    material_types: list[str],
) -> None:
    filter_a, filter_b = st.columns(2)
    with filter_a:
        chapter_filter = st.segmented_control(
            "Chapter", ["All", *chapters], default="All",
            format_func=lambda value: "ALL" if value == "All" else f"C{value}",
            key="admin_view_material_chapter",
        )
    with filter_b:
        type_filter = st.selectbox(
            "Material type", ["All types", *material_types],
            key="admin_view_material_type",
        )
    query = st.text_input(
        "Search materials", placeholder="Search by title, subject or type…",
        key="admin_view_material_search",
    )
    shown = materials.copy()
    if query:
        shown = shown[
            shown.astype(str).apply(
                lambda row: row.str.contains(query, case=False).any(), axis=1
            )
        ]
    if chapter_filter != "All" and "chapter" in shown.columns:
        shown = shown[
            pd.to_numeric(shown["chapter"], errors="coerce") == int(chapter_filter)
        ]
    if type_filter != "All types" and "material_type" in shown.columns:
        shown = shown[shown["material_type"] == type_filter]
    if shown.empty:
        st.info("No materials match the selected filters.")
        return
    for index, item in shown.iterrows():
        with st.container(border=True):
            c1, c2, c3 = st.columns([5, 2.4, 1.4])
            c1.markdown(f"**{item['title']}**  \n{item['course']}")
            c2.caption(
                f"C{item.get('chapter', '—')} · "
                f"{item.get('material_type', 'Other')} · {item.get('type', 'FILE')}\n"
                f"Student: {'YES' if bool(item.get('student_visible', True)) else 'NO'} "
                f"· AI source: {'YES' if bool(item.get('quiz_source', False)) else 'NO'}"
            )
            if live and item.get("file_path"):
                try:
                    url = _cached_material_url(str(item["file_path"]))
                    c3.link_button("View", url, width="stretch")
                except Exception:
                    c3.button(
                        "Unavailable", key=f"admin_view_material_{index}",
                        disabled=True, width="stretch",
                    )


def materials_page(lecturer: bool = False, quiz_tools: bool = False) -> None:
    heading(
        "Knowledge library",
        "Study materials",
        "Browse learning resources by chapter and material type.",
    )
    materials, live = fetch_table("materials", EMPTY_MATERIALS)
    chapters = [1, 2, 5, 8, 9, 10]
    material_types = ["Infographic", "Notes", "Exercise", "Extra", "Reference", "Other"]

    if lecturer:
        view_tab, upload_tab, manage_tab = st.tabs(["VIEW", "UPLOAD", "EDIT & DELETE"])
        with view_tab:
            render_admin_material_view(
                materials, live, chapters, material_types
            )
        with upload_tab:
            with st.form("material_upload"):
                title = st.text_input("Resource title")
                course = st.text_input("Course or subject", value="Mathematics")
                chapter = st.segmented_control(
                    "Chapter",
                    chapters,
                    default=chapters[0],
                    format_func=lambda value: f"C{value}",
                )
                material_type = st.segmented_control(
                    "Material type",
                    material_types,
                    default=material_types[0],
                )
                st.markdown("**Material use**")
                student_visible = st.checkbox(
                    "Students can view and download",
                    value=True,
                )
                quiz_source = st.checkbox(
                    "Available as a source for AI quiz generation",
                    value=False,
                )
                if not student_visible and not quiz_source:
                    st.caption("This material will be available to admins only.")
                files = st.file_uploader(
                    "Files",
                    type=[
                        "pdf", "docx", "pptx", "xlsx", "txt", "md", "csv", "zip",
                        "jpg", "jpeg", "png", "webp", "gif", "bmp", "tif", "tiff",
                    ],
                    accept_multiple_files=True,
                )
                if st.form_submit_button("Upload material", type="primary"):
                    if not title.strip():
                        st.error("Enter a resource title.")
                    elif not files:
                        st.error("Choose at least one file.")
                    else:
                        client = db()
                        try:
                            client.table("materials").select(
                                "chapter,material_type,student_visible,quiz_source"
                            ).limit(1).execute()
                        except Exception:
                            st.error(
                                "Run supabase_migration_014_material_quiz_banks.sql "
                                "before uploading materials."
                            )
                        else:
                            uploaded_paths: list[str] = []
                            rows: list[dict[str, Any]] = []
                            error_message = ""
                            for index, file in enumerate(files):
                                safe_name = re.sub(
                                    r"[^A-Za-z0-9._-]+", "-", file.name
                                ).strip("-") or f"file-{index + 1}"
                                storage_path = (
                                    f"chapter-{chapter}/{material_type.lower()}/"
                                    f"{datetime.now().timestamp()}-{index}-{safe_name}"
                                )
                                ok, path = upload_file(
                                    "materials", storage_path, file.getvalue(),
                                    file.type or "application/octet-stream",
                                )
                                if not ok:
                                    error_message = path
                                    break
                                uploaded_paths.append(path)
                                rows.append({
                                        "title": title.strip(),
                                        "course": course.strip() or "Mathematics",
                                        "chapter": int(chapter),
                                        "material_type": material_type,
                                        "file_path": path,
                                        "type": file.name.rsplit(".", 1)[-1].upper(),
                                        "student_visible": bool(student_visible),
                                        "quiz_source": bool(quiz_source),
                                        "lecturer_id": st.session_state.user["id"],
                                })
                            if error_message:
                                if uploaded_paths:
                                    try:
                                        client.storage.from_("materials").remove(uploaded_paths)
                                    except Exception:
                                        pass
                                st.error(error_message)
                            else:
                                saved, message = upsert_rows(
                                    "materials", pd.DataFrame(rows)
                                )
                                if saved:
                                    st.success(
                                        f"{len(rows)} material file(s) uploaded."
                                    )
                                    st.rerun()
                                else:
                                    try:
                                        client.storage.from_("materials").remove(uploaded_paths)
                                    except Exception:
                                        pass
                                    st.error(message)
        with manage_tab:
            if materials.empty or "id" not in materials.columns:
                st.info("No uploaded materials are available to manage.")
            else:
                material_labels = {
                    row["id"]: (
                        f"{row.get('title', 'Untitled')} · "
                        f"{Path(str(row.get('file_path', 'file'))).name}"
                    )
                    for _, row in materials.iterrows()
                }
                selected_id = st.selectbox(
                    "Material entry",
                    list(material_labels),
                    format_func=lambda value: material_labels[value],
                    key="manage_material_id",
                )
                selected = materials[materials["id"] == selected_id].iloc[0]
                st.markdown(
                    f"**{selected.get('title', 'Untitled')}**  \n"
                    f"C{selected.get('chapter', '—')} · "
                    f"{selected.get('material_type', 'Other')} · "
                    f"{selected.get('type', 'FILE')}  \n"
                    f"Student: "
                    f"{'YES' if bool(selected.get('student_visible', True)) else 'NO'} "
                    f"· AI source: "
                    f"{'YES' if bool(selected.get('quiz_source', False)) else 'NO'}"
                )
                if live and selected.get("file_path"):
                    try:
                        signed = db().storage.from_("materials").create_signed_url(
                            str(selected["file_path"]), 600
                        )
                        selected_url = (
                            signed.get("signedURL") or signed.get("signedUrl")
                        )
                        if selected_url:
                            st.link_button("View selected file", selected_url)
                    except Exception:
                        st.warning("The selected file is currently unavailable.")
                with st.form("edit_material"):
                    edited_title = st.text_input(
                        "Resource title", value=str(selected.get("title", ""))
                    )
                    edited_course = st.text_input(
                        "Course or subject", value=str(selected.get("course", "Mathematics"))
                    )
                    current_chapter = pd.to_numeric(
                        pd.Series([selected.get("chapter")]), errors="coerce"
                    ).iloc[0]
                    edited_chapter = st.selectbox(
                        "Chapter", chapters,
                        index=chapters.index(int(current_chapter))
                        if pd.notna(current_chapter) and int(current_chapter) in chapters
                        else 0,
                        format_func=lambda value: f"C{value}",
                    )
                    current_type = str(selected.get("material_type", material_types[0]))
                    edited_type = st.selectbox(
                        "Material type", material_types,
                        index=material_types.index(current_type)
                        if current_type in material_types else 0,
                    )
                    edited_student_visible = st.checkbox(
                        "Students can view and download",
                        value=bool(selected.get("student_visible", True)),
                    )
                    edited_quiz_source = st.checkbox(
                        "Available as a source for AI quiz generation",
                        value=bool(selected.get("quiz_source", False)),
                    )
                    if st.form_submit_button("Save changes", type="primary"):
                        if not edited_title.strip():
                            st.error("Enter a resource title.")
                        elif not live:
                            st.info("Demo mode is read-only.")
                        else:
                            try:
                                db().table("materials").update({
                                    "title": edited_title.strip(),
                                    "course": edited_course.strip() or "Mathematics",
                                    "chapter": int(edited_chapter),
                                    "material_type": edited_type,
                                    "student_visible": bool(
                                        edited_student_visible
                                    ),
                                    "quiz_source": bool(edited_quiz_source),
                                }).eq("id", selected_id).execute()
                                refresh_after_mutation("materials")
                            except Exception as exc:
                                st.error(f"Material could not be updated: {exc}")
                confirm_delete = st.checkbox(
                    "I understand this permanently deletes the uploaded file.",
                    key=f"confirm_material_delete_{selected_id}",
                )
                if st.button(
                    "Delete material", type="primary",
                    disabled=not confirm_delete,
                    key=f"delete_material_{selected_id}",
                ):
                    if not live:
                        st.info("Demo mode is read-only.")
                    else:
                        try:
                            file_path = str(selected.get("file_path", "")).strip()
                            db().table("materials").delete().eq(
                                "id", selected_id
                            ).execute()
                            if file_path:
                                db().storage.from_("materials").remove([file_path])
                            refresh_after_mutation("materials")
                        except Exception as exc:
                            st.error(f"Material could not be deleted: {exc}")
        return

    if "student_visible" in materials.columns:
        materials = materials[
            materials["student_visible"].fillna(True).astype(bool)
        ]

    filter_a, filter_b = st.columns(2)
    with filter_a:
        chapter_filter = st.segmented_control(
            "Chapter",
            ["All", *chapters],
            default="All",
            format_func=lambda value: (
                "ALL" if value == "All" else f"C{value}"
            ),
            key=f"{'admin' if lecturer else 'student'}_material_chapter",
        )
    with filter_b:
        type_filter = st.selectbox(
            "Material type",
            ["All types", *material_types],
            key=f"{'admin' if lecturer else 'student'}_material_type",
        )

    query = st.text_input("Search materials", placeholder="Search by title, subject or type…")
    if query:
        materials = materials[materials.astype(str).apply(lambda row: row.str.contains(query, case=False).any(), axis=1)]
    if chapter_filter != "All" and "chapter" in materials.columns:
        chapter_values = pd.to_numeric(materials["chapter"], errors="coerce")
        materials = materials[chapter_values == int(chapter_filter)]
    if type_filter != "All types" and "material_type" in materials.columns:
        materials = materials[materials["material_type"] == type_filter]

    materials = materials.copy()
    if not materials.empty:
        numbering_columns = [
            column for column in ["chapter", "material_type"]
            if column in materials.columns
        ]
        materials["_file_number"] = (
            materials.groupby(numbering_columns, dropna=False).cumcount() + 1
            if numbering_columns else range(1, len(materials) + 1)
        )

    if materials.empty:
        st.info(
            "No materials have been uploaded yet."
            if not query and chapter_filter == "All" and type_filter == "All types"
            else "No materials match the selected filters."
        )

    for i, item in materials.iterrows():
        with st.container(border=True):
            c1, c2, c3, c4, c5 = st.columns([4.4, 2.2, 1, 1.2, 1.4])
            file_number = int(item.get("_file_number", 1))
            c1.markdown(
                f"**{str(item['title']).upper()} ({file_number})**  \n"
                f"{item['course']}"
            )
            c2.caption(
                f"C{item.get('chapter', '—')} · "
                f"{item.get('material_type', 'Other')} · {item.get('type', 'FILE')}"
            )
            if live and item.get("file_path"):
                try:
                    url = _cached_material_url(str(item["file_path"]))
                    if c3.button(
                        "View", key=f"view_material_{i}", width="stretch"
                    ):
                        st.session_state.student_material_preview = str(
                            item["file_path"]
                        )
                    c4.link_button(
                        "Download",
                        url,
                        width="stretch",
                    )
                except Exception:
                    c3.button(
                        "Unavailable",
                        key=f"material_{i}",
                        disabled=True,
                        width="stretch",
                    )
            if quiz_tools and live and item.get("file_path") and c5.button("Generate quiz", key=f"quiz_material_{i}"):
                with st.spinner("Generating a 200-question draft bank…"):
                    ok, message = generate_chapter_quiz_bank(
                        pd.DataFrame([item]), int(item.get("chapter"))
                    )
                (st.success if ok else st.error)(message)

            if (
                live
                and item.get("file_path")
                and st.session_state.get("student_material_preview")
                == str(item.get("file_path"))
            ):
                file_type = str(item.get("type", "")).lower()
                st.markdown("**Preview**")
                if file_type in {
                    "jpg", "jpeg", "png", "webp", "gif", "bmp", "tif", "tiff"
                }:
                    st.image(url, width="stretch")
                elif file_type == "pdf":
                    safe_url = html.escape(url, quote=True)
                    st.markdown(
                        f'<iframe src="{safe_url}" width="100%" height="650" '
                        'style="border:1px solid #cbd8e6;border-radius:10px"></iframe>',
                        unsafe_allow_html=True,
                    )
                else:
                    st.info("This file type uses your browser's document viewer.")
                    st.link_button("View file", url)
                if st.button(
                    "Close preview", key=f"close_material_preview_{i}"
                ):
                    st.session_state.pop("student_material_preview", None)
                    st.rerun()

    if quiz_tools:
        st.subheader("Quiz management")
        quizzes, quiz_live = fetch_table("quizzes", pd.DataFrame())
        if quizzes.empty:
            st.info("No quizzes created yet.")
        else:
            for _, quiz in quizzes.iterrows():
                with st.container(border=True):
                    q1, q2, q3 = st.columns([5, 2, 1.5])
                    q1.markdown(f"**{quiz['title']}**")
                    q2.caption(f"{quiz['status'].title()} · {quiz['xp_reward']} XP")
                    if quiz["status"] == "draft" and q3.button("Publish", key=f"publish_quiz_{quiz['id']}"):
                        db().table("quizzes").update({"status": "published"}).eq("id", quiz["id"]).execute()
                        st.success("Quiz published to students.")
                        st.rerun()


def render_published_question_review(
    quizzes: pd.DataFrame,
    quiz_live: bool,
) -> None:
    """Search and edit questions that are already published."""
    published = (
        quizzes[quizzes["status"] == "published"].copy()
        if not quizzes.empty and "status" in quizzes.columns
        else pd.DataFrame()
    )
    if published.empty:
        st.info("No published question bank is available.")
        return
    if not quiz_live:
        st.info("Published question review is read-only in demo mode.")
        return
    bank_labels = {
        int(row["id"]): (
            f"C{row.get('chapter', '—')} · {row.get('title', 'Question bank')}"
        )
        for _, row in published.iterrows()
    }
    quiz_id = st.selectbox(
        "Published question bank",
        list(bank_labels),
        format_func=lambda value: bank_labels[value],
        key="published_review_bank",
    )
    try:
        rows = db().table("quiz_questions").select("*").eq(
            "quiz_id", quiz_id
        ).order("position").execute().data
        questions = pd.DataFrame(rows)
    except Exception as exc:
        st.error(f"Published questions could not be loaded: {exc}")
        return
    if questions.empty:
        st.info("This published bank contains no questions.")
        return

    keyword = st.text_input(
        "Search published questions",
        placeholder="Search question, option, explanation or difficulty…",
        key=f"published_question_search_{quiz_id}",
    ).strip().lower()
    matches = questions
    if keyword:
        searchable = questions.apply(
            lambda row: " ".join(
                str(row.get(column, ""))
                for column in (
                    "position", "difficulty", "question", "options", "explanation"
                )
            ).lower(),
            axis=1,
        )
        matches = questions[searchable.str.contains(keyword, regex=False)]
    if matches.empty:
        st.info("No published question matches that keyword.")
        return

    display_columns = [
        column for column in (
            "position", "difficulty", "question", "options",
            "correct_index", "explanation", "review_status",
        ) if column in matches.columns
    ]
    st.dataframe(
        matches[display_columns], hide_index=True, width="stretch", height=360
    )
    labels = {
        int(row["id"]): (
            f"Q{int(row.get('position', 0))} · "
            f"{str(row.get('difficulty', '')).upper()} · "
            f"{str(row.get('question', ''))[:90]}"
        )
        for _, row in matches.iterrows()
    }
    question_id = st.selectbox(
        "Published question to inspect or edit",
        list(labels),
        format_func=lambda value: labels[value],
        key=f"published_question_{quiz_id}",
    )
    selected = questions[
        questions["id"].astype(int) == int(question_id)
    ].iloc[0]
    options = selected.get("options", [])
    if isinstance(options, str):
        options = json.loads(options)
    options = list(options)
    while len(options) < 4:
        options.append("")

    st.markdown("**Rendered mathematical preview**")
    st.markdown(str(selected["question"]))
    for index, option in enumerate(options):
        st.markdown(f"**{('A', 'B', 'C', 'D')[index]}.** {option}")
    with st.form(f"published_question_form_{question_id}"):
        edited_question = st.text_area("Question", value=str(selected["question"]))
        edited_options = [
            st.text_input(f"Option {letter}", value=str(options[index]))
            for index, letter in enumerate(("A", "B", "C", "D"))
        ]
        edited_correct = st.selectbox(
            "Correct answer",
            range(4),
            index=int(selected["correct_index"]),
            format_func=lambda value: ("A", "B", "C", "D")[value],
        )
        edited_explanation = st.text_area(
            "Explanation", value=str(selected["explanation"])
        )
        confirmed = st.checkbox(
            "I confirm this published question edit is correct.", value=False
        )
        save = st.form_submit_button("Save published question", type="primary")
        if save:
            if not confirmed:
                st.error("Confirm the published question edit before saving.")
            elif (
                not edited_question.strip()
                or not edited_explanation.strip()
                or any(not option.strip() for option in edited_options)
            ):
                st.error("Complete the question, all options and explanation.")
            elif len({option.strip() for option in edited_options}) != 4:
                st.error("All four answer options must be different.")
            else:
                try:
                    db().table("quiz_questions").update({
                        "question": edited_question.strip(),
                        "options": [option.strip() for option in edited_options],
                        "correct_index": int(edited_correct),
                        "explanation": edited_explanation.strip(),
                        "review_status": "approved",
                        "reviewed_at": datetime.now().isoformat(),
                        "reviewed_by": st.session_state.user["id"],
                    }).eq("id", question_id).execute()
                    invalidate_table_cache("quiz_questions", "quizzes")
                    st.success("Published question updated successfully.")
                    st.rerun()
                except Exception as exc:
                    st.error(f"Published question could not be saved: {exc}")


def render_quiz_question_reports() -> None:
    """Admin queue for reported questions, bank edits and score correction."""
    client = db()
    if not client:
        st.info("Question reports are unavailable in demo mode.")
        return
    try:
        reports = pd.DataFrame(
            client.table("quiz_question_reports")
            .select("*")
            .order("created_at", desc=True)
            .execute()
            .data
            or []
        )
    except Exception:
        st.warning(
            "Run supabase_migration_021_quiz_question_reports.sql to enable "
            "student question reports and audited mark corrections."
        )
        return
    if reports.empty:
        st.info("No quiz question report has been submitted.")
        return

    shown = reports[reports["status"] == "pending"].copy()
    keyword = st.text_input(
        "Search reports",
        placeholder="Search student, NO MATRIK, chapter, reason or question…",
        key="quiz_report_keyword",
    ).strip().lower()
    if keyword and not shown.empty:
        searchable = shown.apply(
            lambda row: " ".join(
                str(row.get(column, "")) for column in (
                    "NO MATRIK", "chapter", "report_reason",
                    "student_notes", "question_snapshot", "status",
                )
            ).lower(),
            axis=1,
        )
        shown = shown[searchable.str.contains(keyword, regex=False)]
    if shown.empty:
        st.info("No question report matches the selected filters.")
        return

    attempt_ids = shown["attempt_id"].dropna().astype(int).unique().tolist()
    question_ids = shown["question_id"].dropna().astype(int).unique().tolist()
    attempts = pd.DataFrame(
        client.table("quiz_attempts").select("*").in_(
            "id", attempt_ids
        ).execute().data or []
    )
    current_questions = pd.DataFrame(
        client.table("quiz_questions").select("*").in_(
            "id", question_ids
        ).execute().data or []
    )
    attempt_map = {
        int(row["id"]): row.to_dict() for _, row in attempts.iterrows()
    } if not attempts.empty else {}
    question_map = {
        int(row["id"]): row.to_dict()
        for _, row in current_questions.iterrows()
    } if not current_questions.empty else {}
    students, _ = merged_students()
    student_map = {}
    if not students.empty and "NO MATRIK" in students.columns:
        for _, row in students.drop_duplicates("NO MATRIK").iterrows():
            matric = str(row["NO MATRIK"])
            name_value = next(
                (
                    str(row.get(column)).strip()
                    for column in (
                        "Student", "NICKNAME PELAJAR", "nickname",
                        "NAMA PELAJAR", "name",
                    )
                    if pd.notna(row.get(column))
                    and str(row.get(column)).strip()
                ),
                "Student",
            )
            class_value = next(
                (
                    str(row.get(column)).strip()
                    for column in ("Class", "KELAS", "class")
                    if pd.notna(row.get(column))
                    and str(row.get(column)).strip()
                ),
                "—",
            )
            student_map[matric] = (
                name_value,
                class_value,
            )

    for _, report in shown.iterrows():
        report_id = int(report["id"])
        matric = str(report.get("NO MATRIK", "—"))
        student_name, student_class = student_map.get(
            matric, ("Student", "—")
        )
        snapshot = report.get("question_snapshot") or {}
        if isinstance(snapshot, str):
            try:
                snapshot = json.loads(snapshot)
            except json.JSONDecodeError:
                snapshot = {}
        current = question_map.get(int(report["question_id"]), {})
        current_options = current.get("options") or []
        if isinstance(current_options, str):
            try:
                current_options = json.loads(current_options)
            except json.JSONDecodeError:
                current_options = []
        attempt = attempt_map.get(int(report["attempt_id"]), {})
        created = pd.to_datetime(
            report.get("created_at"), errors="coerce", utc=True
        )
        created_text = (
            created.tz_convert("Asia/Kuala_Lumpur").strftime(
                "%Y-%m-%d %H:%M:%S"
            ) if pd.notna(created) else "—"
        )
        with st.expander(
            f"{str(report.get('status', '')).upper()} · C{report.get('chapter')} "
            f"· {student_name} · {student_class} · {matric} · {created_text}"
        ):
            st.markdown(f"**Student reason:** {report.get('report_reason', '—')}")
            st.write(report.get("student_notes") or "No additional notes.")
            supporting_path = report.get("supporting_file_path")
            if pd.notna(supporting_path) and str(supporting_path).strip():
                try:
                    signed = client.storage.from_(
                        "quiz-report-proofs"
                    ).create_signed_url(str(supporting_path), 600)
                    signed_url = (
                        signed.get("signedURL")
                        or signed.get("signedUrl")
                        or signed.get("signed_url")
                    )
                    if signed_url:
                        st.link_button(
                            "Open supporting document",
                            signed_url,
                            help=(
                                str(report.get("supporting_file_name"))
                                if pd.notna(report.get("supporting_file_name"))
                                else "Student supporting document"
                            ),
                        )
                except Exception as exc:
                    st.warning(
                        f"Supporting document could not be opened: {exc}"
                    )
            answer_index = report.get("student_answer")
            original_correct = snapshot.get("correct_index")
            st.caption(
                f"Attempt result: {attempt.get('correct_count', '—')}/"
                f"{attempt.get('total_questions', '—')} · "
                f"{attempt.get('xp_awarded', '—')} XP · "
                f"Student answer: {('A', 'B', 'C', 'D')[int(answer_index)] if answer_index is not None else '—'} · "
                f"Original answer: {('A', 'B', 'C', 'D')[int(original_correct)] if original_correct is not None else '—'}"
            )
            left, right = st.columns(2)
            with left:
                st.markdown("**Question shown during the attempt**")
                st.markdown(str(snapshot.get("question", "Unavailable")))
                for index, option in enumerate(snapshot.get("options") or []):
                    st.markdown(f"**{('A', 'B', 'C', 'D')[index]}.** {option}")
                st.markdown(
                    f"**Explanation:** {snapshot.get('explanation') or '—'}"
                )
            with right:
                st.markdown("**Current question-bank version**")
                st.markdown(str(current.get("question", "Unavailable")))
                for index, option in enumerate(current_options):
                    st.markdown(f"**{('A', 'B', 'C', 'D')[index]}.** {option}")

            if current:
                while len(current_options) < 4:
                    current_options.append("")
                with st.form(f"reported_question_edit_{report_id}"):
                    edited_question = st.text_area(
                        "Question", value=str(current.get("question", ""))
                    )
                    edited_options = [
                        st.text_input(
                            f"Option {letter}",
                            value=str(current_options[index]),
                        )
                        for index, letter in enumerate(("A", "B", "C", "D"))
                    ]
                    edited_correct = st.selectbox(
                        "Correct answer", range(4),
                        index=int(current.get("correct_index", 0)),
                        format_func=lambda value: ("A", "B", "C", "D")[value],
                    )
                    edited_explanation = st.text_area(
                        "Explanation", value=str(current.get("explanation", ""))
                    )
                    if st.form_submit_button("Save question-bank correction"):
                        if (
                            not edited_question.strip()
                            or not edited_explanation.strip()
                            or any(not option.strip() for option in edited_options)
                            or len({option.strip() for option in edited_options}) != 4
                        ):
                            st.error(
                                "Complete the question, four different options "
                                "and explanation."
                            )
                        else:
                            try:
                                client.table("quiz_questions").update({
                                    "question": edited_question.strip(),
                                    "options": [
                                        option.strip() for option in edited_options
                                    ],
                                    "correct_index": int(edited_correct),
                                    "explanation": edited_explanation.strip(),
                                    "review_status": "approved",
                                    "reviewed_at": datetime.now().isoformat(),
                                    "reviewed_by": st.session_state.user["id"],
                                }).eq("id", int(report["question_id"])).execute()
                                invalidate_table_cache("quiz_questions")
                                st.success("Question bank corrected successfully.")
                                st.rerun()
                            except Exception as exc:
                                st.error(f"Question bank could not be updated: {exc}")

            if str(report.get("status")) == "pending" and attempt:
                with st.form(f"resolve_question_report_{report_id}"):
                    resolution = st.radio(
                        "Resolution", ["ACCEPT", "REJECT"], horizontal=True
                    )
                    corrected_count = st.number_input(
                        "Corrected number of correct answers",
                        min_value=0,
                        max_value=int(attempt.get("total_questions", 10)),
                        value=int(attempt.get("correct_count", 0)),
                        step=1,
                        help=(
                            "Accepted reports recalculate the score and quiz XP "
                            "as 5 completion XP plus 1 XP per correct answer."
                        ),
                    )
                    admin_notes = st.text_area("Admin review notes")
                    if st.form_submit_button("Resolve report", type="primary"):
                        try:
                            client.rpc(
                                "resolve_quiz_question_report",
                                {
                                    "p_report_id": report_id,
                                    "p_status": resolution.lower() + "ed",
                                    "p_admin_notes": admin_notes.strip(),
                                    "p_corrected_correct_count": int(
                                        corrected_count
                                    ),
                                    "p_reviewed_by": st.session_state.user["id"],
                                },
                            ).execute()
                            invalidate_table_cache(
                                "quiz_question_reports", "quiz_attempts",
                                "xp_events", "stud_xp", "student_badges",
                            )
                            st.success("Question report resolved successfully.")
                            st.rerun()
                        except Exception as exc:
                            st.error(f"Question report could not be resolved: {exc}")


def render_resolved_quiz_reports() -> None:
    """Read-only audit list of reports already resolved by an Admin."""
    client = db()
    if not client:
        st.info("Resolved reports are unavailable in demo mode.")
        return
    try:
        rows = (
            client.table("quiz_question_reports")
            .select("*")
            .in_("status", ["accepted", "rejected"])
            .order("reviewed_at", desc=True)
            .execute()
            .data
            or []
        )
    except Exception:
        st.warning(
            "Run supabase_migration_021_quiz_question_reports.sql to enable "
            "resolved report history."
        )
        return
    reports = pd.DataFrame(rows)
    if reports.empty:
        st.info("No resolved quiz question report is available.")
        return

    question_ids = reports["question_id"].dropna().astype(int).unique().tolist()
    try:
        current_questions = pd.DataFrame(
            client.table("quiz_questions").select("*").in_(
                "id", question_ids
            ).execute().data or []
        ) if question_ids else pd.DataFrame()
    except Exception:
        current_questions = pd.DataFrame()
    current_question_map = {
        int(row["id"]): row.to_dict()
        for _, row in current_questions.iterrows()
    } if not current_questions.empty else {}

    keyword = st.text_input(
        "Search resolved reports",
        placeholder="Search student, NO MATRIK, chapter, outcome or question…",
        key="resolved_quiz_report_keyword",
    ).strip().lower()
    background, _ = fetch_table("stud_background", DEMO_STUDENTS)
    identity_map: dict[str, dict[str, str]] = {}
    if not background.empty and "NO MATRIK" in background.columns:
        for _, student in background.drop_duplicates("NO MATRIK").iterrows():
            matric = str(student.get("NO MATRIK") or "")
            identity_map[matric] = {
                "name": str(
                    student.get("NICKNAME PELAJAR")
                    or student.get("NAMA PELAJAR")
                    or "UNKNOWN"
                ).upper(),
                "class": str(student.get("KELAS") or "UNASSIGNED").upper(),
            }

    def question_text(snapshot: Any) -> str:
        value = snapshot
        if isinstance(value, str):
            try:
                value = json.loads(value)
            except (json.JSONDecodeError, TypeError):
                return value
        if isinstance(value, dict):
            return str(value.get("question_text") or value.get("question") or "")
        return ""

    def snapshot_dict(snapshot: Any) -> dict[str, Any]:
        if isinstance(snapshot, dict):
            return snapshot
        if isinstance(snapshot, str):
            try:
                parsed = json.loads(snapshot)
                return parsed if isinstance(parsed, dict) else {}
            except (json.JSONDecodeError, TypeError):
                return {}
        return {}

    display_rows: list[dict[str, Any]] = []
    for _, report in reports.iterrows():
        matric = str(report.get("NO MATRIK") or "")
        identity = identity_map.get(matric, {})
        reviewed = pd.to_datetime(report.get("reviewed_at"), errors="coerce", utc=True)
        reviewed_text = (
            reviewed.tz_convert("Asia/Kuala_Lumpur").strftime("%Y-%m-%d %H:%M:%S")
            if pd.notna(reviewed) else "—"
        )
        display_rows.append({
            "Report ID": int(report["id"]),
            "Resolved at": reviewed_text,
            "Outcome": str(report.get("status") or "").upper(),
            "Student": identity.get("name", "UNKNOWN"),
            "Class": identity.get("class", "UNASSIGNED"),
            "NO MATRIK": matric,
            "Chapter": f"C{report.get('chapter')}",
            "Reason": str(report.get("report_reason") or "").replace("_", " ").title(),
            "Question": question_text(report.get("question_snapshot")),
            "Original correct": report.get("original_correct_count"),
            "Corrected correct": report.get("corrected_correct_count"),
            "Original XP": report.get("original_xp"),
            "Corrected XP": report.get("corrected_xp"),
            "Admin notes": str(report.get("admin_notes") or ""),
        })
    display = pd.DataFrame(display_rows)
    if keyword:
        searchable = display.astype(str).agg(" ".join, axis=1).str.lower()
        display = display[searchable.str.contains(keyword, regex=False)]
    if display.empty:
        st.info("No resolved report matches the search.")
    else:
        st.dataframe(
            display.drop(columns=["Report ID"]),
            hide_index=True,
            width="stretch",
        )
        st.subheader("RESOLVED REPORT DETAILS")
        visible_ids = set(display["Report ID"].astype(int).tolist())
        for _, report in reports.iterrows():
            report_id = int(report["id"])
            if report_id not in visible_ids:
                continue
            snapshot = snapshot_dict(report.get("question_snapshot"))
            current = current_question_map.get(int(report.get("question_id") or 0), {})
            snapshot_options = snapshot.get("options") or []
            current_options = current.get("options") or []
            if isinstance(snapshot_options, str):
                try:
                    snapshot_options = json.loads(snapshot_options)
                except json.JSONDecodeError:
                    snapshot_options = []
            if isinstance(current_options, str):
                try:
                    current_options = json.loads(current_options)
                except json.JSONDecodeError:
                    current_options = []
            matric = str(report.get("NO MATRIK") or "")
            identity = identity_map.get(matric, {})
            label = (
                f"{str(report.get('status') or '').upper()} · "
                f"{identity.get('name', 'UNKNOWN')} · C{report.get('chapter')} · "
                f"REPORT {report_id}"
            )
            with st.expander(label):
                student_answer = report.get("student_answer")
                original_correct = snapshot.get("correct_index")
                answer_letters = ("A", "B", "C", "D")
                student_letter = (
                    answer_letters[int(student_answer)]
                    if pd.notna(student_answer) and 0 <= int(student_answer) < 4
                    else "—"
                )
                original_letter = (
                    answer_letters[int(original_correct)]
                    if pd.notna(original_correct) and 0 <= int(original_correct) < 4
                    else "—"
                )
                st.caption(
                    f"Student answer: {student_letter} · "
                    f"Answer recorded during attempt: {original_letter}"
                )
                original_col, current_col = st.columns(2)
                with original_col:
                    st.markdown("**QUESTION WHEN REPORTED**")
                    st.markdown(str(
                        snapshot.get("question")
                        or snapshot.get("question_text")
                        or "Unavailable"
                    ))
                    for index, option in enumerate(snapshot_options[:4]):
                        st.markdown(
                            f"**{answer_letters[index]}.** {option}"
                        )
                    st.markdown(
                        f"**Correct answer:** {original_letter}"
                    )
                    st.markdown(
                        f"**Explanation:** {snapshot.get('explanation') or '—'}"
                    )
                with current_col:
                    st.markdown("**CURRENT SAVED QUESTION**")
                    st.markdown(str(
                        current.get("question")
                        or current.get("question_text")
                        or "Unavailable"
                    ))
                    for index, option in enumerate(current_options[:4]):
                        st.markdown(
                            f"**{answer_letters[index]}.** {option}"
                        )
                    current_correct = current.get("correct_index")
                    current_letter = (
                        answer_letters[int(current_correct)]
                        if pd.notna(current_correct)
                        and 0 <= int(current_correct) < 4 else "—"
                    )
                    st.markdown(f"**Correct answer:** {current_letter}")
                    st.markdown(
                        f"**Explanation:** {current.get('explanation') or '—'}"
                    )
                st.markdown(
                    f"**Admin resolution notes:** {report.get('admin_notes') or '—'}"
                )


def admin_quiz_page() -> None:
    heading(
        "Assessment builder",
        "AI quiz generation",
        "Create, review and publish chapter question banks.",
    )
    (
        generation_tab, draft_review_tab, published_review_tab,
        reports_tab, resolved_reports_tab, library_tab,
    ) = st.tabs([
        "QUIZ GENERATION",
        "QUESTION DRAFT REVIEW",
        "QUESTION BANK REVIEW",
        "QUESTION REPORTS",
        "RESOLVED REPORTS",
        "QUIZ LIBRARY",
    ])
    generation_tab.__enter__()
    materials, live = fetch_table("materials", EMPTY_MATERIALS)
    required_columns = {"id", "chapter", "file_path", "quiz_source"}
    if live and not required_columns.issubset(materials.columns):
        st.error(
            "Run supabase_migration_014_material_quiz_banks.sql before "
            "generating question banks."
        )
        generation_tab.__exit__(None, None, None)
        return
    quiz_sources = materials[
        materials.get("quiz_source", pd.Series(False, index=materials.index))
        .fillna(False)
        .astype(bool)
    ].copy()
    if "type" in quiz_sources.columns:
        quiz_sources = quiz_sources[
            quiz_sources["type"].astype(str).str.upper().isin(
                {"PDF", "DOCX", "PPTX", "TXT", "MD", "CSV"}
            )
        ]

    if not openai_api_key():
        st.error(
            "OPENAI_API_KEY is not available to the app. Configure it in "
            "Streamlit Secrets, then reboot the app."
        )
    else:
        st.success("OpenAI quiz generation is configured.")

    if quiz_sources.empty:
        st.info(
            "In MATERIAL, mark at least one readable file as available for "
            "AI quiz generation."
        )
    else:
        chapters = sorted(
            pd.to_numeric(quiz_sources["chapter"], errors="coerce")
            .dropna().astype(int).unique().tolist()
        )
        chapter = st.selectbox(
            "Chapter",
            chapters,
            format_func=lambda value: f"C{value}",
            key="admin_quiz_generation_chapter",
        )
        chapter_materials = quiz_sources[
            pd.to_numeric(
                quiz_sources["chapter"], errors="coerce"
            ) == int(chapter)
        ]
        labels = {
            int(row["id"]): (
                f"{row['title']} · {row.get('material_type', 'Other')} "
                f"· {row.get('type', 'FILE')}"
            )
            for _, row in chapter_materials.iterrows()
        }
        with st.form(f"admin_generate_quiz_c{chapter}"):
            material_ids = st.multiselect(
                "Materials to feed to OpenAI",
                list(labels),
                default=list(labels),
                format_func=lambda value: labels[value],
                key=f"admin_quiz_materials_c{chapter}",
            )
            generation_mode = st.radio(
                "Generation mode",
                ["Resume saved draft", "Discard draft and start new LaTeX bank"],
                help=(
                    "Resume keeps every saved question. Discard permanently "
                    "deletes unreviewed draft questions for this chapter."
                ),
            )
            discard_existing = generation_mode.startswith("Discard")
            discard_confirmed = (
                st.checkbox(
                    f"I understand that the existing C{chapter} draft "
                    "questions will be permanently deleted.",
                    value=False,
                )
                if discard_existing else True
            )
            st.markdown("**Questions to generate and add**")
            easy_column, medium_column, hard_column = st.columns(3)
            easy_count = easy_column.number_input(
                "Easy", min_value=0, max_value=500, value=0, step=1
            )
            medium_count = medium_column.number_input(
                "Medium", min_value=0, max_value=500, value=0, step=1
            )
            hard_count = hard_column.number_input(
                "Hard", min_value=0, max_value=500, value=0, step=1
            )
            requested_counts = {
                "easy": int(easy_count),
                "medium": int(medium_count),
                "hard": int(hard_count),
            }
            requested_total = sum(requested_counts.values())
            st.caption(
                "The selected quantities will be generated and added "
                "incrementally. Existing saved questions are retained unless "
                "Discard mode is selected."
            )
            generate = st.form_submit_button(
                "Generate and add",
                type="primary",
                disabled=not bool(openai_api_key()),
            )
            if generate:
                if requested_total == 0:
                    st.error(
                        "Enter at least one Easy, Medium or Hard question."
                    )
                elif discard_existing and not discard_confirmed:
                    st.error(
                        "Confirm that you understand the existing draft "
                        "questions will be permanently deleted."
                    )
                elif not material_ids:
                    st.error("Select at least one source material.")
                else:
                    selected = chapter_materials[
                        chapter_materials["id"].astype(int).isin(material_ids)
                    ]
                    with st.spinner(
                        f"Generating the balanced C{chapter} question bank…"
                    ):
                        ok, message = generate_chapter_quiz_bank(
                            selected,
                            int(chapter),
                            discard_existing=discard_existing,
                            question_counts=requested_counts,
                        )
                    (st.success if ok else st.error)(message)

    generation_tab.__exit__(None, None, None)
    draft_review_tab.__enter__()
    quizzes, quiz_live = fetch_table("quizzes", pd.DataFrame())
    if (
        quiz_live
        and not quizzes.empty
        and "reviewed_at" not in quizzes.columns
    ):
        st.error(
            "Run supabase_migration_015_quiz_review_consultation_xp.sql "
            "before reviewing or publishing question banks."
        )
        draft_review_tab.__exit__(None, None, None)
        return
    review_flash = st.session_state.pop("quiz_review_flash", None)
    if review_flash:
        st.success(review_flash)
    editable_banks = (
        quizzes[quizzes["status"] == "draft"].copy()
        if not quizzes.empty and "status" in quizzes.columns
        else pd.DataFrame()
    )
    if editable_banks.empty:
        st.info("No draft question bank is available to review.")
    elif not quiz_live:
        st.info("Question review is read-only in demo mode.")
    else:
        bank_labels = {
            int(row["id"]): (
                f"C{row.get('chapter', '—')} · "
                f"{row.get('title', 'Question bank')} · "
                f"{str(row.get('status', 'draft')).upper()}"
            )
            for _, row in editable_banks.iterrows()
        }
        review_quiz_id = st.selectbox(
            "Question bank to review or edit",
            list(bank_labels),
            format_func=lambda value: bank_labels[value],
        )
        selected_bank = editable_banks[
            editable_banks["id"].astype(int) == int(review_quiz_id)
        ].iloc[0]
        bank_is_published = False
        try:
            review_rows = db().table("quiz_questions").select("*").eq(
                "quiz_id", review_quiz_id
            ).order("position").execute().data
            review_frame = pd.DataFrame(review_rows)
        except Exception as exc:
            st.error(
                "Question review is unavailable. Run migration 015 first. "
                f"Details: {exc}"
            )
            review_frame = pd.DataFrame()

        if review_frame.empty:
            st.info(
                "This draft currently has 0 saved questions. Use Generate or "
                "resume to continue building it."
            )
        else:
            approved_count = int(
                (
                    review_frame.get(
                        "review_status",
                        pd.Series(index=review_frame.index, dtype=str),
                    ) == "approved"
                ).sum()
            )
            st.progress(
                approved_count / max(len(review_frame), 1),
                text=(
                    f"{approved_count}/{len(review_frame)} questions "
                    "individually approved"
                ),
            )
            difficulty_filter = st.segmented_control(
                "Review difficulty",
                ["all", "easy", "medium", "hard"],
                default="all",
                format_func=str.upper,
            )
            review_keyword = st.text_input(
                "Search draft questions",
                placeholder=(
                    "Search question, option, explanation or difficulty…"
                ),
                key=f"draft_question_search_{review_quiz_id}",
            ).strip().lower()
            shown_review = review_frame
            if difficulty_filter != "all":
                shown_review = review_frame[
                    review_frame["difficulty"] == difficulty_filter
                ]
            if review_keyword:
                searchable = shown_review.apply(
                    lambda row: " ".join(
                        str(row.get(column, ""))
                        for column in (
                            "position", "difficulty", "question",
                            "options", "explanation",
                        )
                    ).lower(),
                    axis=1,
                )
                shown_review = shown_review[
                    searchable.str.contains(review_keyword, regex=False)
                ]
                if shown_review.empty:
                    st.info("No draft question matches that keyword.")
            review_columns = [
                column for column in [
                    "position", "difficulty", "question", "options",
                    "correct_index", "explanation", "review_status",
                ] if column in shown_review.columns
            ]
            st.dataframe(
                shown_review[review_columns],
                hide_index=True,
                width="stretch",
                height=360,
            )

            question_labels = {
                int(row["id"]): (
                    f"Q{int(row.get('position', 0))} · "
                    f"{str(row.get('difficulty', '')).upper()} · "
                    f"{str(row.get('question', ''))[:80]}"
                )
                for _, row in review_frame.iterrows()
            }
            first_match_id = (
                int(shown_review.iloc[0]["id"])
                if not shown_review.empty else next(iter(question_labels))
            )
            edit_question_index = list(question_labels).index(first_match_id)
            discard_question_ids = st.multiselect(
                "Questions to discard and replace",
                list(question_labels),
                format_func=lambda value: question_labels[value],
                disabled=bank_is_published,
                help=(
                    "Available for draft banks only. Selected questions are "
                    "deleted and regenerated from the original materials."
                ),
            )
            discard_questions_confirmed = st.checkbox(
                "I understand the selected questions will be permanently deleted.",
                value=False,
                disabled=bank_is_published,
                key=f"discard_questions_confirm_{review_quiz_id}",
            )
            if st.button(
                (
                    f"Discard and regenerate {len(discard_question_ids)} "
                    "selected question(s)"
                ),
                type="primary",
                disabled=(
                    bank_is_published
                    or
                    not discard_question_ids
                    or not discard_questions_confirmed
                ),
                key=f"discard_questions_{review_quiz_id}",
            ):
                draft_row = selected_bank
                source_ids = {
                    int(value)
                    for value in (
                        draft_row.get("source_material_ids") or []
                    )
                }
                if not source_ids and pd.notna(
                    draft_row.get("material_id")
                ):
                    source_ids.add(int(draft_row["material_id"]))
                source_materials = materials[
                    materials["id"].astype(int).isin(source_ids)
                ]
                if source_materials.empty:
                    st.error(
                        "The original source materials are unavailable, so "
                        "replacement questions cannot be generated."
                    )
                else:
                    try:
                        selected_for_discard = review_frame[
                            review_frame["id"].astype(int).isin(
                                discard_question_ids
                            )
                        ]
                        discarded_mix = (
                            selected_for_discard["difficulty"]
                            .value_counts()
                            .to_dict()
                        )
                        db().table("quiz_questions").delete().in_(
                            "id", discard_question_ids
                        ).execute()
                        db().table("quizzes").update({
                            "reviewed_at": None,
                            "reviewed_by": None,
                        }).eq("id", review_quiz_id).execute()
                        mix_text = ", ".join(
                            f"{count} {difficulty}"
                            for difficulty, count in discarded_mix.items()
                        )
                        with st.spinner(
                            f"Regenerating replacements for {mix_text}…"
                        ):
                            ok, message = generate_chapter_quiz_bank(
                                source_materials,
                                int(draft_row["chapter"]),
                                question_counts={
                                    difficulty: int(count)
                                    for difficulty, count in discarded_mix.items()
                                },
                            )
                        if ok:
                            st.success(message)
                            st.rerun()
                        else:
                            st.warning(
                                f"{message} The discarded slots remain missing; "
                                "use Generate or resume to continue later."
                            )
                    except Exception as exc:
                        st.error(
                            "Selected questions could not be discarded and "
                            f"regenerated: {exc}"
                        )

            edit_question_id = st.selectbox(
                "Question to inspect or edit",
                list(question_labels),
                index=edit_question_index,
                format_func=lambda value: question_labels[value],
                key=(
                    f"draft_edit_question_{review_quiz_id}_"
                    f"{review_keyword or 'all'}"
                ),
            )
            selected_question = review_frame[
                review_frame["id"].astype(int) == int(edit_question_id)
            ].iloc[0]
            saved_options = selected_question.get("options", [])
            if isinstance(saved_options, str):
                saved_options = json.loads(saved_options)
            saved_options = list(saved_options)
            while len(saved_options) < 4:
                saved_options.append("")
            st.markdown("**Rendered mathematical preview**")
            st.markdown(str(selected_question["question"]))
            for option_index, option in enumerate(saved_options):
                st.markdown(
                    f"**{('A', 'B', 'C', 'D')[option_index]}.** {option}"
                )
            st.caption(
                "Expressions enclosed in $...$ render as mathematical notation."
            )
            with st.form("review_question_form"):
                edited_question = st.text_area(
                    "Question", value=str(selected_question["question"])
                )
                edited_options = [
                    st.text_input(
                        f"Option {letter}",
                        value=str(saved_options[index]),
                    )
                    for index, letter in enumerate(("A", "B", "C", "D"))
                ]
                edited_correct = st.selectbox(
                    "Correct answer",
                    range(4),
                    index=int(selected_question["correct_index"]),
                    format_func=lambda value: ("A", "B", "C", "D")[value],
                )
                edited_explanation = st.text_area(
                    "Explanation",
                    value=str(selected_question["explanation"]),
                )
                published_edit_confirmed = True
                if bank_is_published:
                    published_edit_confirmed = st.checkbox(
                        "I confirm this published question edit is correct.",
                        value=False,
                    )
                if st.form_submit_button(
                    (
                        "Save published question"
                        if bank_is_published
                        else "Save and approve this question"
                    ),
                    type="primary",
                ):
                    if not published_edit_confirmed:
                        st.error("Confirm the published question edit before saving.")
                    elif (
                        not edited_question.strip()
                        or not edited_explanation.strip()
                        or any(not option.strip() for option in edited_options)
                    ):
                        st.error("Complete the question, all options and explanation.")
                    elif len({option.strip() for option in edited_options}) != 4:
                        st.error("All four answer options must be different.")
                    else:
                        try:
                            db().table("quiz_questions").update({
                                "question": edited_question.strip(),
                                "options": [
                                    option.strip() for option in edited_options
                                ],
                                "correct_index": int(edited_correct),
                                "explanation": edited_explanation.strip(),
                                "review_status": "approved",
                                "reviewed_at": datetime.now().isoformat(),
                                "reviewed_by": st.session_state.user["id"],
                            }).eq("id", edit_question_id).execute()
                            invalidate_table_cache("quiz_questions", "quizzes")
                            approved_response = (
                                db().table("quiz_questions")
                                .select("id", count="exact")
                                .eq("quiz_id", review_quiz_id)
                                .eq("review_status", "approved")
                                .execute()
                            )
                            approved_total = int(
                                approved_response.count
                                if approved_response.count is not None
                                else len(approved_response.data or [])
                            )
                            if approved_total == len(review_frame):
                                completed_at = datetime.now().isoformat()
                                db().table("quizzes").update({
                                    "reviewed_at": completed_at,
                                    "reviewed_by": st.session_state.user["id"],
                                }).eq("id", review_quiz_id).execute()
                                message = (
                                    "Question saved and approved. All saved "
                                    "questions are now approved; the bank is "
                                    "ready to publish."
                                )
                            else:
                                db().table("quizzes").update({
                                    "reviewed_at": None,
                                    "reviewed_by": None,
                                }).eq("id", review_quiz_id).execute()
                                message = (
                                    "Question saved and approved successfully "
                                    f"({approved_total}/{len(review_frame)} approved)."
                                )
                            st.session_state.quiz_review_flash = message
                            st.rerun()
                        except Exception as exc:
                            st.error(f"Question could not be saved: {exc}")

            counts = review_frame["difficulty"].value_counts().to_dict()
            distribution_valid = all(
                int(counts.get(difficulty, 0)) >= minimum
                for difficulty, minimum in DAILY_QUIZ_DISTRIBUTION.items()
            )
            reviewed_confirm = st.checkbox(
                "I have reviewed all questions, answers and explanations.",
                disabled=bank_is_published,
                key=f"approve_bank_confirm_{review_quiz_id}",
            )
            if st.button(
                "Approve complete question bank",
                type="primary",
                disabled=(
                    bank_is_published
                    or not reviewed_confirm
                    or not distribution_valid
                ),
                key=f"approve_bank_{review_quiz_id}",
            ):
                try:
                    reviewed_at = datetime.now().isoformat()
                    reviewer = st.session_state.user["id"]
                    db().table("quiz_questions").update({
                        "review_status": "approved",
                        "reviewed_at": reviewed_at,
                        "reviewed_by": reviewer,
                    }).eq("quiz_id", review_quiz_id).execute()
                    db().table("quizzes").update({
                        "reviewed_at": reviewed_at,
                        "reviewed_by": reviewer,
                    }).eq("id", review_quiz_id).execute()
                    st.success(
                        f"All {len(review_frame)} questions were approved and "
                        "saved in Supabase."
                    )
                    st.rerun()
                except Exception as exc:
                    st.error(f"Question bank could not be approved: {exc}")

    draft_review_tab.__exit__(None, None, None)
    published_review_tab.__enter__()
    render_published_question_review(quizzes, quiz_live)
    published_review_tab.__exit__(None, None, None)
    reports_tab.__enter__()
    render_quiz_question_reports()
    reports_tab.__exit__(None, None, None)
    resolved_reports_tab.__enter__()
    render_resolved_quiz_reports()
    resolved_reports_tab.__exit__(None, None, None)
    library_tab.__enter__()
    if quiz_live:
        try:
            question_inventory = pd.DataFrame(
                db().table("quiz_questions").select("quiz_id").execute().data
            )
        except Exception:
            question_inventory = pd.DataFrame(columns=["quiz_id"])
    else:
        question_inventory = pd.DataFrame(columns=["quiz_id"])
    saved_counts = (
        question_inventory.groupby("quiz_id").size().to_dict()
        if not question_inventory.empty
        and "quiz_id" in question_inventory.columns
        else {}
    )
    if quizzes.empty:
        st.info("No quizzes created yet.")
        library_tab.__exit__(None, None, None)
        return
    for _, quiz in quizzes.iterrows():
        with st.container(border=True):
            left, middle, right = st.columns([5, 2, 1.5])
            left.markdown(f"**{quiz['title']}**")
            middle.caption(
                f"C{quiz.get('chapter', '—')} · "
                f"{str(quiz['status']).title()} · "
                f"{int(saved_counts.get(quiz['id'], 0))}/"
                f"{int(quiz.get('target_question_count', 200))} saved"
            )
            if quiz["status"] == "draft" and right.button(
                "Publish",
                key=f"admin_publish_quiz_{quiz['id']}",
                disabled=pd.isna(quiz.get("reviewed_at")),
            ):
                try:
                    chapter = int(quiz["chapter"])
                    question_rows = db().table("quiz_questions").select(
                        "difficulty,review_status"
                    ).eq("quiz_id", quiz["id"]).execute().data
                    approved_rows = pd.DataFrame(question_rows)
                    approved_rows = approved_rows[
                        approved_rows["review_status"] == "approved"
                    ] if not approved_rows.empty else approved_rows
                    counts = (
                        approved_rows["difficulty"]
                        .value_counts()
                        .to_dict()
                        if not approved_rows.empty else {}
                    )
                    distribution_valid = all(
                        int(counts.get(difficulty, 0)) >= minimum
                        for difficulty, minimum in DAILY_QUIZ_DISTRIBUTION.items()
                    )
                    all_questions_approved = (
                        len(approved_rows) == len(question_rows)
                    )
                    if not all_questions_approved:
                        st.error(
                            "Review and approve every saved question before publishing."
                        )
                    elif not distribution_valid:
                        st.error(
                            "This bank cannot supply a daily set. It requires "
                            "at least 2 easy, 4 medium and 4 hard approved questions."
                        )
                    else:
                        db().table("quizzes").update(
                            {"status": "archived"}
                        ).eq("chapter", chapter).eq(
                            "status", "published"
                        ).execute()
                        db().table("quizzes").update(
                            {"status": "published"}
                        ).eq("id", quiz["id"]).execute()
                        st.success(
                            f"C{chapter} question bank published to students."
                        )
                        st.rerun()
                except Exception as exc:
                    st.error(f"Question bank could not be published: {exc}")
    library_tab.__exit__(None, None, None)


def render_incorrect_quiz_answers(
    questions: list[dict[str, Any]], answers: dict[str, Any]
) -> None:
    """Show the correct answer and explanation for every incorrect response."""
    incorrect = []
    for question in questions:
        question_id = str(question.get("id"))
        if question_id not in answers:
            continue
        selected_index = int(answers[question_id])
        correct_index = int(question.get("correct_index", 0))
        if selected_index != correct_index:
            incorrect.append((question, selected_index, correct_index))
    if not incorrect:
        st.success("Excellent — every answer is correct.")
        return
    st.subheader("Review incorrect answers")
    option_letters = ("A", "B", "C", "D")
    for number, (question, selected_index, correct_index) in enumerate(
        incorrect, start=1
    ):
        options = question.get("options") or []
        if isinstance(options, str):
            try:
                options = json.loads(options)
            except json.JSONDecodeError:
                options = []
        with st.container(border=True):
            st.markdown(f"**{number}.** {question.get('question', '')}")
            selected_text = (
                str(options[selected_index])
                if 0 <= selected_index < len(options)
                else "Unavailable"
            )
            correct_text = (
                str(options[correct_index])
                if 0 <= correct_index < len(options)
                else "Unavailable"
            )
            selected_letter = (
                option_letters[selected_index]
                if 0 <= selected_index < len(option_letters)
                else "—"
            )
            correct_letter = (
                option_letters[correct_index]
                if 0 <= correct_index < len(option_letters)
                else "—"
            )
            st.error(f"Your answer: {selected_letter}. {selected_text}")
            st.success(f"Correct answer: {correct_letter}. {correct_text}")
            st.markdown(
                f"**Explanation:** {question.get('explanation') or 'No explanation provided.'}"
            )


def render_quiz_question_reporting(
    attempt_id: int,
    questions: list[dict[str, Any]],
    answers: dict[str, Any],
    chapter: int,
) -> None:
    """Let a student report a saved quiz question for Admin review."""
    preview_only = is_admin_student_preview()
    client = db()
    if not client and not preview_only:
        return
    if preview_only:
        existing_rows = []
    else:
        try:
            existing_rows = (
                client.table("quiz_question_reports")
                .select("question_id,status")
                .eq("attempt_id", int(attempt_id))
                .execute()
                .data
                or []
            )
        except Exception:
            st.warning(
                "Question reporting requires migration 021. Ask the administrator "
                "to run supabase_migration_021_quiz_question_reports.sql."
            )
            return
    existing = {
        int(row["question_id"]): str(row.get("status", "pending"))
        for row in existing_rows
    }
    st.subheader("Report a question")
    st.caption(
        "Report a question only when its wording, options, answer or explanation "
        "may be incorrect. Your original result remains unchanged until Admin review."
    )
    reason_options = {
        "Incorrect answer": "incorrect_answer",
        "Unclear question": "unclear_question",
        "Duplicate or invalid options": "duplicate_options",
        "Mathematical formatting error": "formatting_error",
        "Other": "other",
    }
    for number, question in enumerate(questions, start=1):
        question_id = int(question["id"])
        status = existing.get(question_id)
        label = f"Q{number} · {str(question.get('question', ''))[:90]}"
        with st.expander(label):
            if status:
                st.info(f"Already reported · Status: {status.upper()}")
                continue
            st.markdown(str(question.get("question", "")))
            options = question.get("options") or []
            if isinstance(options, str):
                try:
                    options = json.loads(options)
                except json.JSONDecodeError:
                    options = []
            with st.form(f"report_question_{attempt_id}_{question_id}"):
                reason_label = st.selectbox(
                    "Reason", list(reason_options),
                    key=f"report_reason_{attempt_id}_{question_id}",
                )
                notes = st.text_area(
                    "What appears to be wrong?",
                    key=f"report_notes_{attempt_id}_{question_id}",
                )
                supporting_file = st.file_uploader(
                    "Supporting document (optional)",
                    type=[
                        "jpg", "jpeg", "png", "webp", "pdf",
                        "doc", "docx", "txt",
                    ],
                    key=f"report_file_{attempt_id}_{question_id}",
                    help=(
                        "Optional image or document supporting the report. "
                        "Maximum file size: 10 MB."
                    ),
                )
                if st.form_submit_button("Submit question report"):
                    if (
                        supporting_file is not None
                        and supporting_file.size > 10 * 1024 * 1024
                    ):
                        st.error("Supporting documents must not exceed 10 MB.")
                        continue
                    if preview_only:
                        st.info(
                            "Preview report simulated successfully. It was "
                            "discarded and Supabase was not changed."
                        )
                        continue
                    try:
                        supporting_path = None
                        if supporting_file is not None:
                            safe_name = re.sub(
                                r"[^A-Za-z0-9._-]+", "_",
                                Path(supporting_file.name).name,
                            )
                            supporting_path = (
                                f"{current_user()['no_matrik']}/"
                                f"attempt-{attempt_id}/question-{question_id}/"
                                f"{secrets.token_hex(8)}_{safe_name}"
                            )
                            uploaded, upload_result = upload_file(
                                "quiz-report-proofs",
                                supporting_path,
                                supporting_file.getvalue(),
                                supporting_file.type
                                or "application/octet-stream",
                            )
                            if not uploaded:
                                upload_error = str(upload_result)
                                if "bucket not found" in upload_error.lower():
                                    raise RuntimeError(
                                        "Supporting-document storage is not configured. "
                                        "Ask the administrator to run "
                                        "supabase_migration_030_quiz_report_storage.sql."
                                    )
                                raise RuntimeError(
                                    "Supporting document upload failed: "
                                    f"{upload_error}"
                                )
                        snapshot = {
                            "id": question_id,
                            "quiz_id": question.get("quiz_id"),
                            "position": question.get("position"),
                            "difficulty": question.get("difficulty"),
                            "question": question.get("question"),
                            "options": list(options),
                            "correct_index": int(
                                question.get("correct_index", 0)
                            ),
                            "explanation": question.get("explanation"),
                        }
                        report_payload = {
                            "attempt_id": int(attempt_id),
                            "question_id": question_id,
                            "student_user_id": current_user()["id"],
                            "NO MATRIK": current_user()["no_matrik"],
                            "chapter": int(chapter),
                            "student_answer": int(answers[str(question_id)]),
                            "question_snapshot": snapshot,
                            "report_reason": reason_options[reason_label],
                            "student_notes": notes.strip() or None,
                        }
                        if supporting_file is not None:
                            report_payload.update({
                                "supporting_file_path": supporting_path,
                                "supporting_file_name": supporting_file.name,
                                "supporting_file_type": supporting_file.type,
                            })
                        client.table("quiz_question_reports").insert(
                            report_payload
                        ).execute()
                        invalidate_table_cache("quiz_question_reports")
                        st.success("Question report submitted for Admin review.")
                        st.rerun()
                    except Exception as exc:
                        if supporting_path:
                            try:
                                client.storage.from_(
                                    "quiz-report-proofs"
                                ).remove([supporting_path])
                            except Exception:
                                pass
                        error_text = str(exc)
                        if (
                            "supporting_file_" in error_text
                            and "schema cache" in error_text.lower()
                        ):
                            st.error(
                                "Question-report attachment fields are not configured. "
                                "Ask the administrator to run "
                                "supabase_migration_031_quiz_report_attachment_columns.sql."
                            )
                        else:
                            st.error(
                                f"Question report could not be submitted: {exc}"
                            )


def battle_student_directory() -> tuple[dict[str, str], dict[str, dict[str, str]]]:
    """Return battle labels and identity details keyed by app-user UUID."""
    users, _ = fetch_table("app_users", pd.DataFrame())
    background, _ = fetch_table("stud_background", DEMO_STUDENTS)
    labels: dict[str, str] = {}
    details: dict[str, dict[str, str]] = {}
    if users.empty:
        return labels, details
    student_users = users[
        users.get("role", pd.Series(index=users.index, dtype=str))
        .astype(str).str.lower().eq("student")
    ].copy()
    if "active" in student_users.columns:
        student_users = student_users[student_users["active"].fillna(False)]
    backgrounds: dict[str, dict[str, Any]] = {}
    if not background.empty and "NO MATRIK" in background.columns:
        backgrounds = {
            str(row["NO MATRIK"]): row.to_dict()
            for _, row in background.iterrows()
        }
    for _, row in student_users.iterrows():
        user_id = str(row.get("id"))
        matric = str(row.get("NO MATRIK") or "—")
        profile = backgrounds.get(matric, {})
        nickname = str(
            profile.get("NICKNAME PELAJAR")
            or profile.get("NAMA PELAJAR")
            or row.get("full_name")
            or row.get("username")
            or "Student"
        ).upper()
        student_class = str(profile.get("KELAS") or "—").upper()
        labels[user_id] = f"{nickname} · {student_class}"
        details[user_id] = {
            "name": nickname, "class": student_class, "matric": matric,
        }
    return labels, details


def battle_result_panel(
    battle: dict[str, Any],
    question: dict[str, Any],
    answers: list[dict[str, Any]],
    labels: dict[str, str],
) -> None:
    """Show the authoritative result of one completed battle question."""
    options = question.get("options") or []
    if isinstance(options, str):
        try:
            options = json.loads(options)
        except json.JSONDecodeError:
            options = []
    correct_index = int(question.get("correct_index", 0))
    correct_text = options[correct_index] if correct_index < len(options) else "—"
    st.markdown(f"**Correct answer:** {chr(65 + correct_index)}. {correct_text}")
    st.markdown(f"**Explanation:** {question.get('explanation') or '—'}")
    answer_map = {str(row.get("student_user_id")): row for row in answers}
    result_rows = []
    for player_key in ("player_a_id", "player_b_id"):
        player_id = str(battle.get(player_key))
        answer = answer_map.get(player_id, {})
        selected = answer.get("selected_index")
        selected_label = (
            "TIMEOUT" if selected is None
            else chr(65 + int(selected))
        )
        result_rows.append({
            "Student": labels.get(player_id, player_id),
            "Answer": selected_label,
            "Correct": "YES" if answer.get("is_correct") else "NO",
            "Time": f"{int(answer.get('time_taken_ms') or 60000) / 1000:.3f}s",
        })
    st.dataframe(pd.DataFrame(result_rows), hide_index=True, width="stretch")
    outcome = str(question.get("outcome") or "draw")
    if outcome == "draw":
        st.info("QUESTION RESULT · DRAW")
    else:
        winner_id = str(question.get("winner_id"))
        st.success(f"QUESTION WINNER · {labels.get(winner_id, winner_id)}")


def render_battle_realtime_listener(
    client: Any,
    user_id: str,
    deadline: str | None = None,
) -> bool:
    """Mount the private-key-free browser listener; return False on fallback."""
    # The browser listener used Supabase Realtime. After the move to Neon it is
    # disabled until Neon Realtime is enabled for the project; the battle panel
    # then uses its built-in fallback refresh (BATTLE_FALLBACK_REFRESH).
    if not st.secrets.get("BATTLE_REALTIME_ENABLED", False):
        return False
    try:
        channel_key = st.session_state.get("battle_realtime_channel_key")
        if not channel_key:
            response = client.rpc("ensure_battle_realtime_channel", {
                "p_student_user_id": user_id,
            }).execute()
            channel_key = str(response.data or "")
            if not channel_key:
                return False
            st.session_state.battle_realtime_channel_key = channel_key
        publishable_key = st.secrets.get("SUPABASE_KEY", "")
        supabase_url = st.secrets.get("SUPABASE_URL", "")
        if not publishable_key or not supabase_url:
            return False
        BATTLE_REALTIME_COMPONENT(
            supabase_url=str(supabase_url),
            api_key=str(publishable_key),
            channel_key=str(channel_key),
            deadline=deadline or "",
            key="battle_realtime_listener",
            default=None,
        )
        return True
    except Exception:
        return False


BATTLE_FALLBACK_REFRESH = "10s"


@st.fragment(run_every=BATTLE_FALLBACK_REFRESH)
def battle_live_panel(user: dict[str, Any], mode_status: dict[str, Any]) -> None:
    """Live Supabase-backed presence, challenge and battle interface."""
    if is_demo():
        st.info("Battle requires the live Supabase database.")
        return
    client = db()
    user_id = str(user.get("id"))
    preview = is_admin_student_preview()
    if not preview:
        last_heartbeat = st.session_state.get("battle_last_heartbeat")
        now_utc = datetime.now(ZoneInfo("UTC"))
        if (
            not isinstance(last_heartbeat, datetime)
            or (now_utc - last_heartbeat).total_seconds() >= 20
        ):
            try:
                client.rpc("battle_heartbeat", {
                    "p_student_user_id": user_id,
                }).execute()
                st.session_state.battle_last_heartbeat = now_utc
            except Exception as exc:
                st.error(
                    "Battle is not configured. Run "
                    f"supabase_migration_024_student_battles.sql. Details: {exc}"
                )
                return
    try:
        matches = client.table("battle_matches").select("*").or_(
            f"player_a_id.eq.{user_id},player_b_id.eq.{user_id}"
        ).order("started_at", desc=True).limit(50).execute().data or []
    except Exception as exc:
        st.error(f"Battle data could not be loaded: {exc}")
        return

    labels, details = battle_student_directory()
    active_matches = [row for row in matches if row.get("status") == "active"]
    active_match = active_matches[0] if active_matches else None
    realtime_deadline: str | None = None
    if active_match:
        try:
            active_question_rows = client.table("battle_questions").select(
                "opened_at,outcome"
            ).eq("battle_id", str(active_match["id"])).eq(
                "position", int(active_match.get("current_question") or 1)
            ).limit(1).execute().data or []
            if (
                active_question_rows
                and active_question_rows[0].get("opened_at")
                and not active_question_rows[0].get("outcome")
            ):
                opened = pd.to_datetime(
                    active_question_rows[0]["opened_at"], utc=True
                )
                realtime_deadline = (
                    opened + pd.Timedelta(seconds=60)
                ).isoformat()
        except Exception:
            pass
    realtime_active = (
        False if preview
        else render_battle_realtime_listener(client, user_id, realtime_deadline)
    )
    presence: list[dict[str, Any]] = []
    challenges: list[dict[str, Any]] = []
    if active_match is None:
        try:
            presence = client.table("battle_presence").select(
                "student_user_id,last_seen_at"
            ).gte(
                "last_seen_at",
                (datetime.now(ZoneInfo("UTC")) - timedelta(seconds=90)).isoformat(),
            ).execute().data or []
            challenges = client.table("battle_challenges").select("*").or_(
                f"challenger_id.eq.{user_id},opponent_id.eq.{user_id}"
            ).order("created_at", desc=True).limit(50).execute().data or []
        except Exception as exc:
            st.error(f"Battle lobby could not be loaded: {exc}")
            return
    active_id = str(active_match.get("id")) if active_match else ""
    if active_id and st.session_state.get("battle_active_id") != active_id:
        st.session_state.battle_section = "BATTLE SPACE"
        st.session_state.battle_active_id = active_id
    elif not active_id:
        st.session_state.pop("battle_active_id", None)
        if st.session_state.get("battle_section") == "BATTLE SPACE":
            st.session_state.battle_section = "BATTLE LOBBY"
    if "battle_section" not in st.session_state:
        st.session_state.battle_section = (
            "BATTLE SPACE" if active_match else "BATTLE LOBBY"
        )
    section = st.segmented_control(
        "Battle section",
        ["BATTLE LOBBY", "BATTLE SPACE", "BATTLE HISTORY", "GAME INSTRUCTIONS"],
        key="battle_section",
        label_visibility="collapsed",
    )

    if section in {"BATTLE LOBBY", "BATTLE SPACE"}:
        st.caption(
            "LIVE CONNECTION · REALTIME"
            if realtime_active else
            "LIVE CONNECTION · FALLBACK REFRESH"
        )
        if st.button("REFRESH BATTLE STATUS", key="refresh_battle_status"):
            st.rerun()
        if not mode_status["allowed"]:
            st.warning(
                "Your class is blocked from XP activities today. Battle is locked "
                "and your streak remains paused."
            )
            return
        if section == "BATTLE SPACE" and not active_match:
            st.info(
                "No battle is active. Open BATTLE LOBBY to challenge a student "
                "or accept a challenge."
            )
            return
        if section == "BATTLE SPACE" and active_match:
            battle_id = str(active_match["id"])
            opponent_id = (
                str(active_match["player_b_id"])
                if str(active_match["player_a_id"]) == user_id
                else str(active_match["player_a_id"])
            )
            st.subheader(f"BATTLE VS {labels.get(opponent_id, opponent_id)}")
            with st.container(key="battle_matchup"):
                st.markdown(
                    '<div class="battle-matchup-grid">'
                    '<div><div class="battle-player-name">'
                    f'{html.escape(labels.get(str(active_match["player_a_id"]), "PLAYER A"))}'
                    '</div><div class="battle-player-score">'
                    f'{int(active_match.get("player_a_wins") or 0)}</div></div>'
                    '<div class="battle-versus">VS</div>'
                    '<div><div class="battle-player-name">'
                    f'{html.escape(labels.get(str(active_match["player_b_id"]), "PLAYER B"))}'
                    '</div><div class="battle-player-score">'
                    f'{int(active_match.get("player_b_wins") or 0)}</div></div>'
                    '</div>',
                    unsafe_allow_html=True,
                )
            with st.expander("LEAVE BATTLE"):
                st.warning(
                    "Leaving normally cancels the battle and both players receive "
                    "0 XP. If your opponent already has 6 question wins, your "
                    "opponent wins the battle."
                )
                confirm_leave = st.checkbox(
                    "I understand and want to leave this battle.",
                    key=f"confirm_leave_battle_{battle_id}",
                    disabled=preview,
                )
                if st.button(
                    "LEAVE BATTLE NOW",
                    key=f"leave_battle_{battle_id}",
                    disabled=not confirm_leave or preview,
                ):
                    try:
                        client.rpc("leave_battle", {
                            "p_battle_id": battle_id,
                            "p_student_user_id": user_id,
                        }).execute()
                        st.rerun()
                    except Exception as exc:
                        st.error(f"Battle could not be left: {exc}")
            try:
                questions = client.table("battle_questions").select("*").eq(
                    "battle_id", battle_id
                ).order("position").execute().data or []
                all_answers = client.table("battle_answers").select("*").eq(
                    "battle_id", battle_id
                ).execute().data or []
                ready_rows = client.table("battle_round_ready").select("*").eq(
                    "battle_id", battle_id
                ).execute().data or []
            except Exception as exc:
                st.error(
                    "Battle round could not be loaded. Run "
                    f"supabase_migration_025_battle_ready_gate.sql. Details: {exc}"
                )
                return
            current_position = int(active_match.get("current_question") or 1)
            current = next(
                (q for q in questions if int(q["position"]) == current_position), None
            )
            if current and current.get("outcome"):
                st.subheader(f"QUESTION {current_position} RESULT")
                battle_result_panel(
                    active_match, current,
                    [a for a in all_answers if int(a["position"]) == current_position],
                    labels,
                )
                ready_ids = {
                    str(row.get("student_user_id"))
                    for row in ready_rows
                    if int(row.get("position") or 0) == current_position
                }
                if user_id in ready_ids:
                    st.info(
                        "YOU ARE READY · Waiting for your opponent. The next "
                        "countdown has not started."
                    )
                elif st.button(
                    "READY FOR NEXT QUESTION", type="primary", disabled=preview
                ):
                    try:
                        client.rpc("ready_for_next_battle_question", {
                            "p_battle_id": battle_id,
                            "p_student_user_id": user_id,
                            "p_position": current_position,
                        }).execute()
                        st.rerun()
                    except Exception as exc:
                        st.error(f"Ready status could not be saved: {exc}")
                if ready_ids:
                    st.caption(f"{len(ready_ids)} OF 2 PLAYERS READY")
                return
            if not current:
                st.info("Preparing the next question…")
                return
            opened_at = pd.to_datetime(current.get("opened_at"), utc=True)
            elapsed = max(0.0, (pd.Timestamp.now(tz="UTC") - opened_at).total_seconds())
            remaining = max(0, 60 - int(elapsed))
            st.progress(min(1.0, elapsed / 60), text=f"{remaining} seconds remaining")
            with st.container(key="battle_question_stage"):
                st.markdown(
                    f"### {current_position}. {current.get('question', '')}"
                )
            options = current.get("options") or []
            if isinstance(options, str):
                try:
                    options = json.loads(options)
                except json.JSONDecodeError:
                    options = []
            own_answer = next((
                row for row in all_answers
                if int(row["position"]) == current_position
                and str(row["student_user_id"]) == user_id
            ), None)
            if own_answer:
                st.info("Answer submitted. Waiting for your opponent…")
                if remaining == 0 and not preview:
                    try:
                        client.rpc("submit_battle_answer", {
                            "p_battle_id": battle_id,
                            "p_student_user_id": user_id,
                            "p_position": current_position,
                            "p_selected_index": own_answer.get("selected_index"),
                        }).execute()
                    except Exception:
                        pass
                return
            with st.container(key="battle_answer_arena"):
                answer_columns = st.columns(4)
                for index, option in enumerate(options[:4]):
                    with answer_columns[index]:
                        if st.button(
                            f"{chr(65 + index)}\n\n{option}",
                            key=f"battle_choice_{battle_id}_{current_position}_{index}",
                            disabled=remaining == 0 or preview,
                            use_container_width=True,
                        ):
                            try:
                                client.rpc("submit_battle_answer", {
                                    "p_battle_id": battle_id,
                                    "p_student_user_id": user_id,
                                    "p_position": current_position,
                                    "p_selected_index": index,
                                }).execute()
                                st.rerun()
                            except Exception as exc:
                                st.error(f"Answer could not be submitted: {exc}")
            if remaining == 0 and not preview:
                try:
                    client.rpc("submit_battle_answer", {
                        "p_battle_id": battle_id,
                        "p_student_user_id": user_id,
                        "p_position": current_position,
                        "p_selected_index": None,
                    }).execute()
                    st.rerun()
                except Exception as exc:
                    st.error(f"Timeout could not be recorded: {exc}")
            return

        if active_match:
            st.info(
                "A battle is active. Open BATTLE SPACE to continue the match."
            )
            return

        latest_completed = next(
            (row for row in matches if row.get("status") == "completed"), None
        )
        if latest_completed:
            is_a = str(latest_completed["player_a_id"]) == user_id
            opponent_id = str(
                latest_completed["player_b_id"] if is_a
                else latest_completed["player_a_id"]
            )
            winner_id = str(latest_completed.get("winner_id") or "")
            result = (
                "DRAW" if not winner_id else
                ("WIN" if winner_id == user_id else "LOSS")
            )
            earned_xp = int(
                latest_completed.get("player_a_xp" if is_a else "player_b_xp") or 0
            )
            with st.container(border=True):
                st.subheader("LATEST MATCH RESULT")
                st.markdown(
                    f"**{result}** vs {labels.get(opponent_id, opponent_id)} · "
                    f"{int(latest_completed.get('player_a_wins') or 0)}–"
                    f"{int(latest_completed.get('player_b_wins') or 0)} · "
                    f"**{earned_xp} XP**"
                )
                if earned_xp == 0:
                    st.caption(
                        "No XP was awarded because all 10 questions were not answered."
                    )
                with st.expander("VIEW FINAL QUESTION RESULT"):
                    try:
                        final_question_rows = client.table(
                            "battle_questions"
                        ).select("*").eq(
                            "battle_id", str(latest_completed["id"])
                        ).eq("position", 10).execute().data or []
                        final_answers = client.table("battle_answers").select(
                            "*"
                        ).eq("battle_id", str(latest_completed["id"])).eq(
                            "position", 10
                        ).execute().data or []
                        if final_question_rows:
                            battle_result_panel(
                                latest_completed, final_question_rows[0],
                                final_answers, labels,
                            )
                    except Exception as exc:
                        st.warning(f"Final question result is unavailable: {exc}")

        received = [
            row for row in challenges
            if str(row.get("opponent_id")) == user_id and row.get("status") == "pending"
        ]
        outgoing = [
            row for row in challenges
            if str(row.get("challenger_id")) == user_id
            and row.get("status") == "pending"
        ]
        if received:
            st.subheader("CHALLENGES RECEIVED")
            for challenge in received:
                challenger_id = str(challenge["challenger_id"])
                with st.container(border=True, horizontal=True):
                    st.markdown(f"**{labels.get(challenger_id, challenger_id)}**")
                    if st.button("ACCEPT", key=f"accept_{challenge['id']}", disabled=preview):
                        try:
                            client.rpc("respond_battle_challenge", {
                                "p_challenge_id": str(challenge["id"]),
                                "p_opponent_id": user_id,
                                "p_accept": True,
                            }).execute()
                            st.rerun()
                        except Exception as exc:
                            st.error(f"Challenge could not be accepted: {exc}")
                    if st.button("REJECT", key=f"reject_{challenge['id']}", disabled=preview):
                        client.rpc("respond_battle_challenge", {
                            "p_challenge_id": str(challenge["id"]),
                            "p_opponent_id": user_id,
                            "p_accept": False,
                        }).execute()
                        st.rerun()

        if outgoing:
            for challenge in outgoing:
                opponent_id = str(challenge["opponent_id"])
                with st.container(border=True, horizontal=True):
                    st.markdown(
                        "**WAITING FOR · "
                        f"{labels.get(opponent_id, opponent_id)}**"
                    )
                    if st.button(
                        "CANCEL CHALLENGE",
                        key=f"cancel_challenge_{challenge['id']}",
                        type="primary",
                        disabled=preview,
                    ):
                        try:
                            client.rpc("cancel_battle_challenge", {
                                "p_challenge_id": str(challenge["id"]),
                                "p_challenger_id": user_id,
                            }).execute()
                            st.success("Challenge cancelled.")
                            st.rerun()
                        except Exception as exc:
                            st.error(f"Challenge could not be cancelled: {exc}")
        if received or outgoing:
            st.info(
                "Only one opponent can be challenged at a time. A sent challenge "
                "can be cancelled before the opponent responds."
            )
        else:
            online_cutoff = datetime.now(ZoneInfo("UTC")) - timedelta(seconds=90)
            online_ids = {
                str(row.get("student_user_id"))
                for row in presence
                if pd.to_datetime(row.get("last_seen_at"), utc=True).to_pydatetime()
                >= online_cutoff
                and str(row.get("student_user_id")) != user_id
            }
            st.subheader("ONLINE STUDENTS")
            if not online_ids:
                st.info("No other students are online in Battle right now.")
            else:
                opponent = st.selectbox(
                    "Choose one opponent",
                    sorted(online_ids, key=lambda value: labels.get(value, value)),
                    format_func=lambda value: f"ONLINE · {labels.get(value, value)}",
                )
                if st.button("SEND CHALLENGE", type="primary", disabled=preview):
                    try:
                        client.rpc("send_battle_challenge", {
                            "p_challenger_id": user_id,
                            "p_opponent_id": opponent,
                        }).execute()
                        st.success("Challenge sent.")
                        st.rerun()
                    except Exception as exc:
                        st.error(f"Challenge could not be sent: {exc}")

    if section == "BATTLE HISTORY":
        completed = [
            row for row in matches
            if row.get("status") in {"completed", "cancelled"}
        ]
        if not completed:
            st.info("No finished battles yet.")
        else:
            rows = []
            for match in completed:
                is_a = str(match["player_a_id"]) == user_id
                opponent_id = str(match["player_b_id"] if is_a else match["player_a_id"])
                winner_id = str(match.get("winner_id") or "")
                result = (
                    "CANCELLED" if match.get("status") == "cancelled"
                    else (
                        "DRAW" if not winner_id
                        else ("WIN" if winner_id == user_id else "LOSS")
                    )
                )
                rows.append({
                    "Opponent": labels.get(opponent_id, opponent_id),
                    "Result": result,
                    "Score": (
                        f"{int(match.get('player_a_wins') or 0)}–"
                        f"{int(match.get('player_b_wins') or 0)}"
                    ),
                    "XP": int(
                        match.get("player_a_xp" if is_a else "player_b_xp") or 0
                    ),
                    "Completed": match.get("completed_at"),
                })
            st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")

    if section == "GAME INSTRUCTIONS":
        st.markdown(
            "- Challenge one online student. A player can have only one pending "
            "challenge or active battle at a time. The same pair may battle only "
            "once per day.\n"
            "- Each battle has **10 random published questions: 7 easy and 3 medium**.\n"
            "- Both players have **1 minute per question** and must complete all 10.\n"
            "- After each result, both players must press **Ready for next question**. "
            "The next shared one-minute countdown starts only when both are ready.\n"
            "- One correct answer wins. If both are correct, the fastest wins. If "
            "both are wrong or correct at exactly the same time, the question is a draw.\n"
            "- The most question wins takes the battle. A completed loss earns **5 XP**, "
            "a draw **8 XP**, and a win **10 XP**. Extra Special mode doubles these awards.\n"
            "- Leaving before the opponent has 6 question wins cancels the battle and "
            "both receive **0 XP**. If the opponent already has 6 wins, the opponent "
            "wins the battle and receives the applicable winner XP."
        )


def battle_page() -> None:
    heading("", "Battle")
    user = current_user()
    battle_live_panel(user, xp_mode_status(user))


def render_daily_quiz_tab() -> None:
    user = current_user()
    mode_status = xp_mode_status(user)
    today = datetime.now(ZoneInfo("Asia/Kuala_Lumpur")).date().isoformat()
    quizzes, quizzes_live = fetch_table("quizzes", pd.DataFrame())
    live = quizzes_live
    if not live and not is_demo():
        st.error(
            "The quiz service cannot read published question banks from "
            "Supabase right now. Please try again later."
        )
        return

    if live:
        required_quiz_columns = {"id", "chapter", "status"}
        if (
            quizzes.empty
            or not required_quiz_columns.issubset(quizzes.columns)
        ):
            st.info(
                "No published chapter question banks are available. "
                "An admin must run migration 014 and publish a bank."
            )
            return
        quizzes = quizzes[quizzes["status"] == "published"].copy()
        if quizzes.empty:
            st.info("No published chapter question banks are available.")
            return
        quiz_materials = quizzes.rename(columns={"id": "id_quiz"})
        quiz_materials = quiz_materials.dropna(subset=["chapter"])
        chapters = sorted(quiz_materials["chapter"].astype(int).unique().tolist())
    else:
        chapters = [1]
        quiz_materials = pd.DataFrame(
            [{"id_quiz": 1, "chapter": 1, "title": "Daily Chapter 1 quiz"}]
        )

    if not chapters:
        st.info("Published quizzes must be linked to materials with a chapter.")
        return
    chapter = st.selectbox(
        "Daily chapter quiz",
        chapters,
        format_func=lambda value: f"C{value} · 10 questions today",
    )

    preview_result = st.session_state.get("preview_quiz_result")
    if (
        is_admin_student_preview()
        and isinstance(preview_result, dict)
        and int(preview_result.get("chapter", -1)) == int(chapter)
        and str(preview_result.get("attempt_date")) == today
    ):
        preview_answers = preview_result.get("answers") or {}
        preview_questions = preview_result.get("questions") or []
        preview_correct = int(preview_result.get("correct", 0))
        preview_xp = int(preview_result.get("xp_awarded", 0))
        st.success(
            f"Student preview result: {preview_correct}/10 correct · "
            f"{preview_xp} XP simulated. Supabase was not changed."
        )
        st.info("Open QUIZ HISTORY to review incorrect answers and test reporting.")
        if st.button("Reset preview attempt", key="reset_preview_quiz"):
            st.session_state.pop("preview_quiz_result", None)
            st.rerun()
        return

    if live:
        client = db()
        if is_admin_student_preview():
            attempt_history = []
        else:
            try:
                attempt_history = (
                    client.table("quiz_attempts")
                    .select(
                        "id,score,correct_count,total_questions,xp_awarded,"
                        "completed_at,attempt_date,answers,question_snapshot"
                    )
                    .eq("student_user_id", user["id"])
                    .eq("chapter", int(chapter))
                    .execute()
                    .data
                )
            except Exception:
                st.error(
                    "Run supabase_migration_014_material_quiz_banks.sql "
                    "before using daily quizzes."
                )
                return
        previous = [
            attempt for attempt in attempt_history
            if str(attempt.get("attempt_date")) == today
        ]
        if previous:
            result = previous[0]
            st.success(
                f"Today's C{chapter} quiz is complete · "
                f"{int(result['correct_count'])}/{int(result['total_questions'])} correct · "
                f"{int(result['xp_awarded'])} XP awarded."
            )
            st.info("Open QUIZ HISTORY to review incorrect answers and report a question.")
            return
        if not mode_status["allowed"]:
            st.error(
                f"Quiz XP activity is locked today for class "
                f"{mode_status['student_class']} under {mode_status['label']} mode."
            )
            return
        seen_question_ids: set[str] = set()
        for attempt in attempt_history:
            saved_answers = attempt.get("answers") or {}
            if isinstance(saved_answers, str):
                try:
                    saved_answers = json.loads(saved_answers)
                except json.JSONDecodeError:
                    saved_answers = {}
            if isinstance(saved_answers, dict):
                seen_question_ids.update(str(key) for key in saved_answers)
        assigned_question_ids: list[int] = []
        if not is_admin_student_preview():
            try:
                saved_sets = (
                    client.table("daily_quiz_sets")
                    .select("question_ids,set_date")
                    .eq("student_user_id", user["id"])
                    .eq("chapter", int(chapter))
                    .execute()
                    .data
                )
                for saved_set in saved_sets or []:
                    saved_ids = [
                        int(question_id)
                        for question_id in (
                            saved_set.get("question_ids") or []
                        )
                    ]
                    if str(saved_set.get("set_date")) == today:
                        assigned_question_ids = saved_ids
                    else:
                        seen_question_ids.update(
                            str(question_id) for question_id in saved_ids
                        )
            except Exception:
                st.error(
                    "Run supabase_migration_018_unique_daily_quiz_sets.sql "
                    "before opening daily quizzes."
                )
                return
        chapter_quizzes = quiz_materials[
            quiz_materials["chapter"].astype(int) == int(chapter)
        ]
        quiz_ids = chapter_quizzes["id_quiz"].astype(int).tolist()
        questions = []
        for quiz_id in quiz_ids:
            rows = (
                client.table("quiz_questions")
                .select("*")
                .eq("quiz_id", quiz_id)
                .eq("review_status", "approved")
                .execute()
                .data
            )
            questions.extend(rows)
    else:
        quiz_ids = [1]
        seen_question_ids = set()
        demo_difficulties = [
            difficulty
            for difficulty, count in DAILY_QUIZ_DISTRIBUTION.items()
            for _ in range(count)
        ]
        questions = [
            {
                "id": index,
                "quiz_id": 1,
                "difficulty": demo_difficulties[index - 1],
                "question": f"Demo question {index}: what is {index} + 1?",
                "options": [str(index), str(index + 1), str(index + 2), str(index + 3)],
                "correct_index": 1,
                "explanation": f"{index} + 1 equals {index + 1}.",
            }
            for index in range(1, 11)
        ]

    seed_text = f"{user['id']}:{chapter}:{today}"
    seed = int(hashlib.sha256(seed_text.encode("utf-8")).hexdigest()[:8], 16)
    question_frame = pd.DataFrame(questions)
    if question_frame.empty or "difficulty" not in question_frame.columns:
        st.info(
            f"C{chapter} does not have a migration-014 question bank yet."
        )
        return
    question_frame["difficulty"] = (
        question_frame["difficulty"].astype(str).str.lower()
    )
    if live and assigned_question_ids:
        assigned = question_frame[
            question_frame["id"].astype(int).isin(assigned_question_ids)
        ]
        if len(assigned) != 10:
            st.error(
                "Today's saved quiz set is incomplete. Ask an administrator "
                "to check the published question bank."
            )
            return
        order = {
            question_id: position
            for position, question_id in enumerate(assigned_question_ids)
        }
        assigned = assigned.assign(
            _daily_order=assigned["id"].astype(int).map(order)
        ).sort_values("_daily_order")
        daily_questions = assigned.drop(
            columns=["_daily_order"]
        ).to_dict("records")
    else:
        unseen_questions = question_frame[
            ~question_frame["id"].astype(str).isin(seen_question_ids)
        ]
        daily_questions: list[dict[str, Any]] = []
        allocation_error = ""
        for allocation_attempt in range(50):
            candidate: list[dict[str, Any]] = []
            for offset, (difficulty, required) in enumerate(
                DAILY_QUIZ_DISTRIBUTION.items()
            ):
                available = unseen_questions[
                    unseen_questions["difficulty"] == difficulty
                ]
                if len(available) < required:
                    st.info(
                        f"C{chapter} has no new daily set available. "
                        f"Only {len(available)} unseen {difficulty} questions "
                        f"remain; {required} are required. Ask an admin to "
                        "generate a new bank."
                    )
                    return
                candidate.extend(
                    available.sample(
                        n=required,
                        random_state=(
                            seed + offset + allocation_attempt * 101
                        ) % (2**32 - 1),
                    ).to_dict("records")
                )
            candidate = (
                pd.DataFrame(candidate)
                .sample(
                    frac=1,
                    random_state=(seed + 10 + allocation_attempt) % (2**32 - 1),
                )
                .to_dict("records")
            )
            if live and not is_admin_student_preview():
                question_ids = [
                    int(question["id"]) for question in candidate
                ]
                fingerprint = hashlib.sha256(
                    ",".join(
                        str(question_id)
                        for question_id in sorted(question_ids)
                    ).encode("utf-8")
                ).hexdigest()
                try:
                    client.table("daily_quiz_sets").insert({
                        "student_user_id": user["id"],
                        "NO MATRIK": user["no_matrik"],
                        "chapter": int(chapter),
                        "set_date": today,
                        "question_ids": question_ids,
                        "set_fingerprint": fingerprint,
                    }).execute()
                except Exception as exc:
                    allocation_error = str(exc)
                    if "23505" in allocation_error:
                        existing_set = (
                            client.table("daily_quiz_sets")
                            .select("question_ids")
                            .eq("student_user_id", user["id"])
                            .eq("chapter", int(chapter))
                            .eq("set_date", today)
                            .limit(1)
                            .execute()
                            .data
                        )
                        if existing_set:
                            existing_ids = [
                                int(question_id)
                                for question_id in (
                                    existing_set[0].get("question_ids") or []
                                )
                            ]
                            existing_order = {
                                question_id: position
                                for position, question_id in enumerate(
                                    existing_ids
                                )
                            }
                            existing_questions = question_frame[
                                question_frame["id"].astype(int).isin(
                                    existing_ids
                                )
                            ].assign(
                                _daily_order=lambda frame: (
                                    frame["id"].astype(int).map(existing_order)
                                )
                            ).sort_values("_daily_order")
                            if len(existing_questions) == 10:
                                candidate = existing_questions.drop(
                                    columns=["_daily_order"]
                                ).to_dict("records")
                                daily_questions = candidate
                                break
                        continue
                    st.error(
                        f"Today's unique quiz set could not be allocated: {exc}"
                    )
                    return
            daily_questions = candidate
            break
        if not daily_questions:
            st.error(
                "A unique daily quiz set could not be allocated after several "
                "attempts. Please try again."
            )
            return
    st.caption(
        "Full complete attempt : 5XP , Each correct : 1XP"
    )
    with st.form(f"daily_quiz_{chapter}_{today}"):
        answers = {}
        for number, question in enumerate(daily_questions, start=1):
            options = question["options"]
            if isinstance(options, str):
                options = json.loads(options)
            with st.container(border=True):
                st.markdown(f"**{number}.** {question['question']}")
                for option_index, option in enumerate(options):
                    st.markdown(
                        f"**{('A', 'B', 'C', 'D')[option_index]}.** {option}"
                    )
                answers[str(question["id"])] = st.radio(
                    f"Answer for question {number}",
                    range(len(options)),
                    format_func=lambda index: ("A", "B", "C", "D")[index],
                    index=None,
                    key=f"daily_answer_{chapter}_{today}_{question['id']}",
                    label_visibility="collapsed",
                    horizontal=True,
                )
        if st.form_submit_button("Submit today's quiz", type="primary"):
            if any(answer is None for answer in answers.values()):
                st.error("Answer all 10 questions before submitting.")
            else:
                correct = sum(
                    int(answers[str(question["id"])])
                    == int(question["correct_index"])
                    for question in daily_questions
                )
                total_questions = len(daily_questions)
                score = correct / total_questions * 100
                base_xp = 5 + correct
                xp_awarded = (
                    base_xp * int(mode_status["multiplier"])
                    if is_admin_student_preview() else base_xp
                )
                if is_admin_student_preview():
                    st.session_state.preview_quiz_result = {
                        "chapter": int(chapter),
                        "attempt_date": today,
                        "answers": dict(answers),
                        "questions": daily_questions,
                        "correct": int(correct),
                        "xp_awarded": int(xp_awarded),
                    }
                    st.rerun()
                elif not live:
                    st.success(
                        f"Demo result: {correct}/10 correct · {xp_awarded} XP."
                    )
                    render_incorrect_quiz_answers(daily_questions, answers)
                else:
                    try:
                        attempt = client.table("quiz_attempts").insert({
                            "quiz_id": int(quiz_ids[0]),
                            "student_user_id": user["id"],
                            "NO MATRIK": user["no_matrik"],
                            "answers": answers,
                            "question_snapshot": [
                                {
                                    "id": int(question["id"]),
                                    "quiz_id": question.get("quiz_id"),
                                    "position": question.get("position"),
                                    "difficulty": question.get("difficulty"),
                                    "question": question.get("question"),
                                    "options": question.get("options"),
                                    "correct_index": int(
                                        question.get("correct_index", 0)
                                    ),
                                    "explanation": question.get("explanation"),
                                }
                                for question in daily_questions
                            ],
                            "score": score,
                            "correct_count": correct,
                            "total_questions": total_questions,
                            "passed": score >= 60,
                            "chapter": int(chapter),
                            "attempt_date": today,
                            "xp_awarded": base_xp,
                        }).execute().data[0]
                        event = client.table("xp_events").insert({
                            "NO MATRIK": user["no_matrik"],
                            "rule_code": "quiz_completion",
                            "points": base_xp,
                            "source_id": f"daily-quiz-{chapter}-{today}",
                            "reason": (
                                f"Daily C{chapter} quiz: "
                                f"5 XP full completion + {correct} XP for "
                                f"{correct}/{total_questions} correct"
                            ),
                            "award_mode": "automatic",
                            "awarded_by": None,
                        }).execute().data[0]
                        client.table("quiz_attempts").update({
                            "xp_event_id": event["id"],
                            "xp_awarded": int(event["points"]),
                        }).eq("id", attempt["id"]).execute()
                        st.cache_data.clear()
                        st.rerun()
                    except Exception as exc:
                        st.error(f"Quiz result could not be saved: {exc}")


def incorrect_quiz_questions(
    questions: list[dict[str, Any]], answers: dict[str, Any]
) -> list[dict[str, Any]]:
    """Return only questions answered incorrectly in a saved attempt."""
    incorrect: list[dict[str, Any]] = []
    for question in questions:
        question_id = str(question.get("id"))
        if question_id not in answers or answers[question_id] is None:
            continue
        try:
            selected = int(answers[question_id])
            correct = int(question.get("correct_index", 0))
        except (TypeError, ValueError):
            continue
        if selected != correct:
            incorrect.append(question)
    return incorrect


def render_quiz_history_tab() -> None:
    """Show reportable incorrect answers from today's attempts only."""
    user = current_user()
    today = datetime.now(ZoneInfo("Asia/Kuala_Lumpur")).date().isoformat()
    if is_admin_student_preview():
        preview = st.session_state.get("preview_quiz_result")
        attempts = []
        if (
            isinstance(preview, dict)
            and str(preview.get("attempt_date")) == today
        ):
            attempts = [{
                "id": 0,
                "chapter": int(preview.get("chapter", 0)),
                "correct_count": int(preview.get("correct", 0)),
                "total_questions": len(preview.get("questions") or []),
                "xp_awarded": int(preview.get("xp_awarded", 0)),
                "answers": preview.get("answers") or {},
                "question_snapshot": preview.get("questions") or [],
            }]
    else:
        client = db()
        if not client:
            st.info("Quiz history requires the live Supabase database.")
            return
        try:
            attempts = (
                client.table("quiz_attempts")
                .select(
                    "id,chapter,correct_count,total_questions,xp_awarded,"
                    "attempt_date,completed_at,answers,question_snapshot"
                )
                .eq("student_user_id", user["id"])
                .eq("attempt_date", today)
                .order("completed_at", desc=True)
                .execute().data
                or []
            )
        except Exception as exc:
            st.error(f"Today's quiz history could not be loaded: {exc}")
            return
    if not attempts:
        st.info("No completed quiz attempt is available for today.")
        return
    for attempt in attempts:
        chapter = int(attempt.get("chapter") or 0)
        answers = attempt.get("answers") or {}
        if isinstance(answers, str):
            try:
                answers = json.loads(answers)
            except json.JSONDecodeError:
                answers = {}
        answers = {
            str(key): value for key, value in answers.items()
        } if isinstance(answers, dict) else {}
        questions = attempt.get("question_snapshot") or []
        if isinstance(questions, str):
            try:
                questions = json.loads(questions)
            except json.JSONDecodeError:
                questions = []
        questions = questions if isinstance(questions, list) else []
        if not questions and answers and not is_admin_student_preview():
            question_ids = [
                int(question_id) for question_id in answers
                if str(question_id).isdigit()
            ]
            if question_ids:
                questions = (
                    db().table("quiz_questions")
                    .select(
                        "id,quiz_id,position,difficulty,question,options,"
                        "correct_index,explanation"
                    )
                    .in_("id", question_ids)
                    .execute().data
                    or []
                )
        incorrect = incorrect_quiz_questions(questions, answers)
        with st.container(border=True):
            st.subheader(f"C{chapter} · TODAY")
            st.caption(
                f"{int(attempt.get('correct_count') or 0)}/"
                f"{int(attempt.get('total_questions') or len(questions))} correct · "
                f"{int(attempt.get('xp_awarded') or 0)} XP"
            )
            if not incorrect:
                st.success("No incorrect answers are available to review.")
                continue
            render_incorrect_quiz_answers(incorrect, answers)
            render_quiz_question_reporting(
                int(attempt.get("id") or 0),
                incorrect,
                answers,
                chapter,
            )


def render_student_question_reports() -> None:
    """Show the current student's question-report history and resolution."""
    user = current_user()
    matric = str(user.get("no_matrik") or "")
    if not matric or not db():
        st.info("Question report history is unavailable.")
        return
    try:
        rows = _cached_filtered_rows(
            "quiz_question_reports", "NO MATRIK", matric
        )
    except Exception:
        st.warning(
            "Question report history is unavailable. Ensure migration 021 has "
            "been applied."
        )
        return
    reports = pd.DataFrame(rows)
    if reports.empty:
        st.info("You have not submitted a quiz question report yet.")
        return

    def local_time(value: Any) -> str:
        parsed = pd.to_datetime(value, errors="coerce", utc=True)
        return (
            parsed.tz_convert("Asia/Kuala_Lumpur").strftime(
                "%Y-%m-%d %H:%M:%S"
            )
            if pd.notna(parsed) else "—"
        )

    def snapshot_dict(value: Any) -> dict[str, Any]:
        if isinstance(value, dict):
            return value
        if isinstance(value, str):
            try:
                parsed = json.loads(value)
                return parsed if isinstance(parsed, dict) else {}
            except (json.JSONDecodeError, TypeError):
                return {}
        return {}

    reports["_created"] = pd.to_datetime(
        reports.get("created_at"), errors="coerce", utc=True
    )
    reports = reports.sort_values("_created", ascending=False)
    summary_rows: list[dict[str, Any]] = []
    for _, report in reports.iterrows():
        snapshot = snapshot_dict(report.get("question_snapshot"))
        summary_rows.append({
            "Report ID": int(report["id"]),
            "Submitted": local_time(report.get("created_at")),
            "Status": str(report.get("status") or "pending").upper(),
            "Chapter": f"C{report.get('chapter')}",
            "Reason": str(report.get("report_reason") or "").replace(
                "_", " "
            ).title(),
            "Question": str(
                snapshot.get("question")
                or snapshot.get("question_text")
                or "Unavailable"
            ),
            "Resolved": local_time(report.get("reviewed_at")),
            "Original correct": report.get("original_correct_count"),
            "Corrected correct": report.get("corrected_correct_count"),
            "Original XP": report.get("original_xp"),
            "Corrected XP": report.get("corrected_xp"),
        })
    summary = pd.DataFrame(summary_rows)
    st.dataframe(
        summary.drop(columns=["Report ID"]),
        hide_index=True,
        width="stretch",
    )

    st.subheader("REPORT DETAILS")
    answer_letters = ("A", "B", "C", "D")
    for _, report in reports.iterrows():
        snapshot = snapshot_dict(report.get("question_snapshot"))
        status = str(report.get("status") or "pending").upper()
        report_id = int(report["id"])
        with st.expander(
            f"{status} · C{report.get('chapter')} · REPORT {report_id}"
        ):
            st.markdown(str(
                snapshot.get("question")
                or snapshot.get("question_text")
                or "Unavailable"
            ))
            options = snapshot.get("options") or []
            if isinstance(options, str):
                try:
                    options = json.loads(options)
                except json.JSONDecodeError:
                    options = []
            for index, option in enumerate(options[:4]):
                st.markdown(f"**{answer_letters[index]}.** {option}")
            student_answer = report.get("student_answer")
            student_letter = (
                answer_letters[int(student_answer)]
                if pd.notna(student_answer) and 0 <= int(student_answer) < 4
                else "—"
            )
            st.markdown(f"**Your answer:** {student_letter}")
            st.markdown(
                f"**Report reason:** {str(report.get('report_reason') or '').replace('_', ' ').title()}"
            )
            if report.get("student_notes"):
                st.markdown(f"**Your notes:** {report.get('student_notes')}")
            if status == "PENDING":
                st.info("Your report is waiting for Admin review.")
            else:
                st.markdown(f"**Admin decision:** {status}")
                st.markdown(
                    f"**Resolved at:** {local_time(report.get('reviewed_at'))}"
                )
                st.markdown(
                    f"**Admin notes:** {report.get('admin_notes') or '—'}"
                )
                result_table = pd.DataFrame([
                    {
                        "Result": "Correct answers",
                        "Before": report.get("original_correct_count"),
                        "After": report.get("corrected_correct_count"),
                    },
                    {
                        "Result": "Quiz XP",
                        "Before": report.get("original_xp"),
                        "After": report.get("corrected_xp"),
                    },
                ])
                st.dataframe(result_table, hide_index=True, width="stretch")


def quiz_page() -> None:
    heading("", "Chapter Quiz")
    daily_tab, history_tab, reports_tab = st.tabs([
        "DAILY QUIZ", "QUIZ HISTORY", "MY QUESTION REPORTS",
    ])
    with daily_tab:
        render_daily_quiz_tab()
    with history_tab:
        st.caption(
            "Only incorrect answers from quiz sets completed today are shown."
        )
        render_quiz_history_tab()
    with reports_tab:
        render_student_question_reports()


def _legacy_award_xp_page() -> None:
    heading(
        "Recognition",
        "Award experience points",
        "Award consultation, class participation and commitment, or review student requests.",
    )
    students, students_live = merged_students()
    rules_fallback = pd.DataFrame(
        [
            {"code": "consultation", "name": "Consultation", "default_points": 15, "award_mode": "manual"},
            {"code": "class_participation", "name": "Class participation", "default_points": 10, "award_mode": "manual"},
            {"code": "commitment", "name": "Commitment", "default_points": 10, "award_mode": "manual"},
        ]
    )
    rules, rules_live = fetch_table("xp_rules", rules_fallback)
    if "award_mode" in rules.columns:
        rules = rules[rules["award_mode"] == "manual"]
    if "code" in rules.columns:
        rules = rules[
            rules["code"].isin(
                ["consultation", "class_participation", "commitment"]
            )
        ]
    if "active" in rules.columns:
        rules = rules[rules["active"] == True]  # noqa: E712

    matric_col = next((c for c in ["NO MATRIK", "student_id"] if c in students.columns), None)
    name_col = next((c for c in ["NAMA PELAJAR", "name", "student_name"] if c in students.columns), None)
    if not matric_col or students.empty or rules.empty:
        st.info("Student profiles and active manual XP rules are required before XP can be awarded.")
        return

    choices = students[[matric_col] + ([name_col] if name_col else [])].drop_duplicates()
    labels = {
        str(row[matric_col]): (
            f"{row[name_col]} · {row[matric_col]}" if name_col else str(row[matric_col])
        )
        for _, row in choices.iterrows()
    }
    rule_lookup = {str(row["code"]): row for _, row in rules.iterrows()}

    with st.form("manual_xp_award", clear_on_submit=True):
        matric = st.selectbox("Student", list(labels), format_func=lambda value: labels[value])
        rule_code = st.selectbox(
            "Award category",
            list(rule_lookup),
            format_func=lambda value: str(rule_lookup[value].get("name", value)),
        )
        default_points = int(rule_lookup[rule_code].get("default_points", 10))
        points = st.number_input("XP points", min_value=1, max_value=1000, value=default_points)
        reason = st.text_area(
            "Reason",
            placeholder="Give a concise, specific reason for this recognition.",
        )
        confirmed = st.checkbox("I confirm this award is accurate and appropriate.")
        submitted = st.form_submit_button(
            "Award XP", type="primary"
        )
        if submitted:
            if not confirmed:
                st.error("Confirm that this XP award is accurate.")
            elif not reason.strip():
                st.error("Add a reason before awarding XP.")
            elif is_demo():
                st.success(f"Demo award recorded: +{points} XP for {labels[matric]}.")
            else:
                client = db()
                try:
                    if st.session_state.user.get("role") != "Admin":
                        raise PermissionError("Only administrators can award XP.")
                    client.table("xp_events").insert({
                        "NO MATRIK": matric,
                        "rule_code": rule_code,
                        "points": int(points),
                        "source_id": f"manual-{datetime.now().timestamp()}",
                        "reason": reason.strip(),
                        "award_mode": "manual",
                        "awarded_by": st.session_state.user["id"],
                    }).execute()
                    st.success(f"{points} XP awarded to {labels[matric]}.")
                except Exception as exc:
                    st.error(f"XP could not be awarded: {exc}")

    st.subheader("Student XP requests")
    claims_fallback = pd.DataFrame(
        [{
            "id": 1, "NO MATRIK": "S24001", "claim_type": "study_group",
            "title": "Algebra study group",
            "description": "Discussed simultaneous equations with classmates.",
            "proof_path": "", "status": "pending", "created_at": "2026-07-29",
        }]
    )
    claims, claims_live = fetch_table("xp_claims", claims_fallback)
    if "status" in claims.columns:
        claims = claims[claims["status"] == "pending"]
    if claims.empty:
        st.info("No pending XP claims.")
    else:
        client = db()
        for _, claim in claims.iterrows():
            claim_label = str(claim.get("claim_type", "study_group")).replace("_", " ").title()
            with st.expander(
                f"{claim_label} · {claim.get('title', 'XP request')} · "
                f"{claim.get('NO MATRIK', '')}"
            ):
                st.write(claim.get("description", ""))
                st.caption(f"Submitted {claim.get('created_at', 'recently')}")
                proof_path = claim.get("proof_path")
                if claims_live and proof_path:
                    try:
                        signed = client.storage.from_("xp-proofs").create_signed_url(str(proof_path), 600)
                        url = signed.get("signedURL") or signed.get("signedUrl")
                        if url:
                            st.image(url, caption="Submitted proof", width=420)
                    except Exception:
                        st.warning("The proof image could not be displayed.")
                admin_note = st.text_input("Admin note", key=f"claim_note_{claim['id']}")
                approve_col, reject_col = st.columns(2)
                if approve_col.button("Approve and award XP", type="primary", key=f"approve_claim_{claim['id']}"):
                    if not claims_live:
                        st.success("Demo claim approved.")
                    else:
                        try:
                            rule_code = str(claim.get("claim_type", "study_group"))
                            rule = client.table("xp_rules").select("default_points").eq("code", rule_code).limit(1).execute().data
                            points = (
                                int(rule[0]["default_points"])
                                if rule else {
                                    "study_group": 5,
                                    "extra_practice": 15,
                                }.get(rule_code, 20)
                            )
                            event = client.table("xp_events").insert({
                                "NO MATRIK": claim["NO MATRIK"],
                                "rule_code": rule_code,
                                "points": points,
                                "source_id": f"claim-{claim['id']}",
                                "reason": claim["title"],
                                "award_mode": "manual",
                                "created_at": claim.get("created_at"),
                                "awarded_by": st.session_state.user["id"],
                            }).execute().data[0]
                            client.table("xp_claims").update({
                                "status": "approved",
                                "admin_note": admin_note,
                                "reviewed_by": st.session_state.user["id"],
                                "reviewed_at": datetime.now().isoformat(),
                                "xp_event_id": event["id"],
                            }).eq("id", claim["id"]).execute()
                            st.success(f"Claim approved and {points} XP awarded.")
                            st.rerun()
                        except Exception as exc:
                            st.error(f"Claim approval failed: {exc}")
                if reject_col.button("Reject claim", key=f"reject_claim_{claim['id']}"):
                    if not claims_live:
                        st.info("Demo claim rejected.")
                    else:
                        client.table("xp_claims").update({
                            "status": "rejected",
                            "admin_note": admin_note,
                            "reviewed_by": st.session_state.user["id"],
                            "reviewed_at": datetime.now().isoformat(),
                        }).eq("id", claim["id"]).execute()
                        st.info("Claim rejected.")
                        st.rerun()

    st.subheader("How XP is awarded")
    st.markdown(
        "- **Admin awards:** consultation, class participation, commitment and quiz correction.\n"
        "- **Admin-approved requests:** consultation, class participation, commitment, study group, extra practice or quiz correction.\n"
        "- **Automatic awards:** daily in-app chapter quizzes."
    )
    if not (students_live and rules_live):
        st.caption("Showing the XP award workflow with demo data.")


def award_xp_page() -> None:
    heading("", "Award XP")
    if st.button("REFRESH AWARD XP", key="refresh_award_xp"):
        st.session_state.pop("award_xp_snapshot", None)
        st.session_state.pop("xp_review_processed", None)
        invalidate_table_cache(
            "stud_background", "xp_rules", "xp_events", "xp_claims",
        )
    rules_fallback = pd.DataFrame([
        {"code": "consultation", "name": "Consultation", "default_points": 15},
        {"code": "class_participation", "name": "Class participation", "default_points": 10},
        {"code": "commitment", "name": "Commitment", "default_points": 10},
        {"code": "quiz_correction", "name": "Quiz correction", "default_points": None},
    ])
    events_fallback = pd.DataFrame([{
        "id": 1, "NO MATRIK": "S24001", "rule_code": "consultation",
        "points": 20, "reason": "Academic consultation",
        "award_mode": "manual", "created_at": "2026-07-29T10:00:00+08:00",
    }])
    claims_fallback = pd.DataFrame([{
        "id": 1, "NO MATRIK": "S24001", "claim_type": "study_group",
        "title": "Algebra study group", "description": "Discussed equations.",
        "proof_path": None, "status": "pending", "created_at": "2026-07-29",
    }])
    snapshot = st.session_state.get("award_xp_snapshot")
    if snapshot is None:
        # This page only needs student identity fields. Avoid merging the full
        # progress and XP tables every time the Admin requests fresh data.
        students, students_live = fetch_table("stud_background", DEMO_STUDENTS)
        rules, rules_live = fetch_table("xp_rules", rules_fallback)
        if is_demo() or not db():
            events, events_live = events_fallback.copy(), False
            claims, claims_live = claims_fallback.copy(), False
        else:
            try:
                event_rows = _cached_filtered_rows(
                    "xp_events", "award_mode", "manual"
                )
                events = pd.DataFrame(event_rows)
                events_live = True
            except Exception:
                events, events_live = fetch_table("xp_events", events_fallback)
            try:
                claim_rows = _cached_filtered_rows(
                    "xp_claims", "status", "pending"
                )
                claims = pd.DataFrame(claim_rows)
                claims_live = True
            except Exception:
                claims, claims_live = fetch_table("xp_claims", claims_fallback)
        snapshot = {
            "students": students.copy(), "students_live": students_live,
            "rules": rules.copy(), "rules_live": rules_live,
            "events": events.copy(), "events_live": events_live,
            "claims": claims.copy(), "claims_live": claims_live,
        }
        st.session_state.award_xp_snapshot = snapshot
    students = snapshot["students"].copy()
    students_live = bool(snapshot["students_live"])
    rules = snapshot["rules"].copy()
    rules_live = bool(snapshot["rules_live"])
    events = snapshot["events"].copy()
    events_live = bool(snapshot["events_live"])
    claims_snapshot = snapshot["claims"].copy()
    claims_live_snapshot = bool(snapshot["claims_live"])
    if "award_mode" in rules.columns:
        rules = rules[rules["award_mode"] == "manual"]
    if "code" in rules.columns:
        rules = rules[rules["code"].isin([
            "consultation", "class_participation", "commitment",
            "quiz_correction",
        ])]
    if "active" in rules.columns:
        rules = rules[rules["active"] == True]  # noqa: E712

    # Admin-managed ledger entries include direct manual awards and awards
    # created when an Admin approves a student XP request. Automatic quiz and
    # Battle events remain outside destructive edit/delete controls.
    managed_events = events.copy()
    if not managed_events.empty:
        source_ids = managed_events.get(
            "source_id", pd.Series("", index=managed_events.index)
        ).fillna("").astype(str)
        award_modes = managed_events.get(
            "award_mode", pd.Series("", index=managed_events.index)
        ).fillna("").astype(str).str.lower()
        approved_request = source_ids.str.startswith("claim-")
        direct_manual = award_modes.eq("manual") & ~approved_request
        managed_events = managed_events[
            approved_request | direct_manual
        ].copy()
        managed_events["Admin source"] = "Manual award"
        managed_approved_request = managed_events.get(
            "source_id", pd.Series("", index=managed_events.index)
        ).fillna("").astype(str).str.startswith("claim-")
        managed_events.loc[managed_approved_request, "Admin source"] = (
            "Approved request"
        )

    view_tab, manual_tab, approval_tab, records_tab = st.tabs(
        [
            "VIEW", "MANUAL AWARD", "APPROVE REQUEST", "EDIT & DELETE",
        ]
    )

    matric_col = next((c for c in ["NO MATRIK", "student_id"] if c in students.columns), None)
    name_col = next(
        (c for c in ["NICKNAME PELAJAR", "NAMA PELAJAR", "name", "student_name"] if c in students.columns),
        None,
    )
    class_col = next(
        (c for c in ["KELAS", "CLASS", "class", "cohort"] if c in students.columns),
        None,
    )
    team_col = next(
        (c for c in ["XPTEAM", "xpteam", "XP TEAM"] if c in students.columns),
        None,
    )
    identity_columns = [
        column for column in [matric_col, name_col, class_col, team_col] if column
    ]
    choices = (
        students[identity_columns].drop_duplicates(subset=[matric_col])
        if matric_col and not students.empty else pd.DataFrame()
    )

    def identity_label(matric: Any) -> str:
        matric_text = str(matric)
        matched = (
            choices[choices[matric_col].astype(str) == matric_text]
            if matric_col and not choices.empty else pd.DataFrame()
        )
        if matched.empty:
            return f"UNKNOWN · UNASSIGNED · {matric_text}"
        row = matched.iloc[0]
        student_name = (
            str(row.get(name_col)).strip()
            if name_col and pd.notna(row.get(name_col)) else "UNKNOWN"
        )
        student_class = (
            str(row.get(class_col)).strip()
            if class_col and pd.notna(row.get(class_col)) else "UNASSIGNED"
        )
        return f"{student_name} · {student_class} · {matric_text}"

    labels = {
        str(row[matric_col]): identity_label(row[matric_col])
        for _, row in choices.iterrows()
    }
    rule_lookup = {
        str(row["code"]): row for _, row in rules.iterrows()
    } if not rules.empty else {}

    def student_class(matric: Any) -> str:
        matric_text = str(matric)
        matched = (
            choices[choices[matric_col].astype(str) == matric_text]
            if matric_col and not choices.empty else pd.DataFrame()
        )
        if matched.empty or not class_col:
            return "UNASSIGNED"
        value = matched.iloc[0].get(class_col)
        return str(value).strip() if pd.notna(value) else "UNASSIGNED"

    def award_category(value: Any) -> str:
        return str(value or "unknown").replace("_", " ").strip().title()

    all_classes = sorted({student_class(value) for value in labels})

    def filter_award_rows(
        frame: pd.DataFrame, category_column: str, key_prefix: str,
    ) -> pd.DataFrame:
        """Apply the shared category/class filters to an XP Admin table."""
        if frame.empty:
            return frame
        filtered = frame.copy()
        categories = sorted({
            award_category(value)
            for value in filtered.get(
                category_column, pd.Series(index=filtered.index, dtype=str)
            ).dropna()
        })
        filter_category_col, filter_class_col = st.columns(2)
        selected_category = filter_category_col.selectbox(
            "Award category", ["ALL", *categories], key=f"{key_prefix}_category",
        )
        selected_class = filter_class_col.selectbox(
            "Class", ["ALL", *all_classes], key=f"{key_prefix}_class",
        )
        category_values = filtered.get(
            category_column, pd.Series(index=filtered.index, dtype=str)
        ).map(award_category)
        class_values = filtered.get(
            "NO MATRIK", pd.Series(index=filtered.index, dtype=str)
        ).map(student_class)
        if selected_category != "ALL":
            filtered = filtered[category_values.eq(selected_category)]
            class_values = class_values.loc[filtered.index]
        if selected_class != "ALL":
            filtered = filtered[class_values.eq(selected_class)]
        return filtered

    with view_tab:
        if managed_events.empty:
            st.info("No Admin-managed XP awards are available.")
        else:
            shown_events = filter_award_rows(
                managed_events, "rule_code", "award_xp_view"
            )
            if shown_events.empty:
                st.info("No XP awards match the selected filters.")
                shown_events = pd.DataFrame()
        if not managed_events.empty and not shown_events.empty:
            shown_events["Student"] = shown_events["NO MATRIK"].map(
                identity_label
            )
            shown_events["Type"] = shown_events.get(
                "rule_code", pd.Series(index=shown_events.index, dtype=str)
            ).fillna("Unknown").astype(str).str.replace(
                "_", " ", regex=False
            ).str.title()
            shown_events["Time"] = pd.to_datetime(
                shown_events.get(
                    "created_at",
                    pd.Series(index=shown_events.index, dtype="datetime64[ns]"),
                ),
                errors="coerce", utc=True,
            ).dt.tz_convert("Asia/Kuala_Lumpur").dt.strftime(
                "%Y-%m-%d %H:%M"
            )
            shown_events["Method"] = shown_events.get(
                "award_mode", pd.Series(index=shown_events.index, dtype=str)
            ).fillna("Unknown").astype(str).str.title()
            if "xp_mode" in shown_events.columns:
                shown_events["XP Mode"] = shown_events["xp_mode"].astype(
                    str
                ).str.replace("_", " ", regex=False).str.title()
            if "mode_multiplier" in shown_events.columns:
                shown_events["Multiplier"] = (
                    shown_events["mode_multiplier"].fillna(1).astype(int)
                    .astype(str) + "×"
                )
            visible_columns = [
                column for column in [
                    "Time", "Student", "Type", "points", "XP Mode",
                    "Multiplier", "Admin source", "Method", "reason",
                ] if column in shown_events.columns
            ]
            st.dataframe(
                shown_events[visible_columns].rename(columns={
                    "points": "XP",
                    "reason": "Related / reason",
                }).sort_values("Time", ascending=False),
                hide_index=True,
                width="stretch",
            )

    with manual_tab:
        if not labels or not rule_lookup:
            st.info("Student profiles and active manual XP rules are required.")
        else:
            rule_code = st.selectbox(
                "Award category",
                list(rule_lookup),
                format_func=lambda value: str(
                    rule_lookup[value].get("name", value)
                ),
                key="manual_xp_rule_code",
            )
            recipient_type = st.radio(
                "Award recipient",
                ["Student", "Class", "XP Team"],
                horizontal=True,
                key="manual_xp_recipient_type",
            )
            class_options = sorted({
                str(value).strip()
                for value in choices.get(class_col, pd.Series(dtype=str)).dropna()
                if str(value).strip()
                and str(value).strip().lower() not in {"nan", "unassigned"}
            }) if class_col else []
            team_options = sorted({
                str(value).strip()
                for value in choices.get(team_col, pd.Series(dtype=str)).dropna()
                if str(value).strip()
                and str(value).strip().lower() not in {"nan", "unassigned"}
            }) if team_col else []
            with st.form("manual_xp_award_tabs", clear_on_submit=True):
                selected_recipient: Any = None
                if recipient_type == "Student":
                    selected_recipient = st.selectbox(
                        "Student", list(labels),
                        format_func=lambda value: labels[value],
                    )
                elif recipient_type == "Class":
                    selected_recipient = st.selectbox(
                        "Class", class_options, disabled=not class_options,
                        placeholder="No class is available",
                    )
                else:
                    selected_recipient = st.selectbox(
                        "XP Team", team_options, disabled=not team_options,
                        placeholder="No XP Team is available",
                    )
                configured_default = rule_lookup[rule_code].get("default_points")
                if rule_code == "quiz_correction" or pd.isna(configured_default):
                    points_text = st.text_input(
                        "XP points",
                        help="Quiz correction has no default. Enter the XP value.",
                    )
                    points = pd.to_numeric(points_text, errors="coerce")
                else:
                    points = st.number_input(
                        "XP points", min_value=-1000, max_value=1000,
                        value=int(configured_default), step=1,
                    )
                reason = st.text_area("Reason")
                confirmed = st.checkbox("I confirm this XP entry is accurate.")
                if st.form_submit_button("Record XP", type="primary"):
                    numeric_points = pd.to_numeric(points, errors="coerce")
                    if recipient_type == "Student":
                        recipient_rows = choices[
                            choices[matric_col].astype(str).eq(
                                str(selected_recipient)
                            )
                        ]
                    elif recipient_type == "Class" and class_col:
                        recipient_rows = choices[
                            choices[class_col].fillna("").astype(str).eq(
                                str(selected_recipient)
                            )
                        ]
                    elif recipient_type == "XP Team" and team_col:
                        recipient_rows = choices[
                            choices[team_col].fillna("").astype(str).eq(
                                str(selected_recipient)
                            )
                        ]
                    else:
                        recipient_rows = pd.DataFrame()
                    recipient_matrics = (
                        recipient_rows[matric_col].dropna().astype(str)
                        .drop_duplicates().tolist()
                        if matric_col and not recipient_rows.empty else []
                    )
                    if not recipient_matrics:
                        st.error("Select a recipient with at least one student.")
                    elif not confirmed:
                        st.error("Confirm that this XP entry is accurate.")
                    elif pd.isna(numeric_points) or int(numeric_points) == 0:
                        st.error("Enter a non-zero XP value.")
                    elif not reason.strip():
                        st.error("Add a reason for this XP entry.")
                    elif is_demo():
                        st.success(
                            f"Demo XP entry recorded for {len(recipient_matrics)} "
                            f"student(s): {int(numeric_points):+d} XP each."
                        )
                    else:
                        try:
                            award_reference = f"manual-{datetime.now().timestamp()}"
                            payload = [
                                {
                                    "NO MATRIK": recipient_matric,
                                    "rule_code": rule_code,
                                    "points": int(numeric_points),
                                    "source_id": f"{award_reference}-{position}",
                                    "reason": reason.strip(),
                                    "award_mode": "manual",
                                    "awarded_by": st.session_state.user["id"],
                                }
                                for position, recipient_matric in enumerate(
                                    recipient_matrics, start=1
                                )
                            ]
                            recorded_events = (
                                db().table("xp_events").insert(payload)
                                .execute().data or []
                            )
                            invalidate_table_cache(
                                "xp_events", "stud_xp", "student_badges"
                            )
                            actual_points = sum(
                                int(event.get("points", numeric_points))
                                for event in recorded_events
                            )
                            multiplier = max(
                                (
                                    int(event.get("mode_multiplier", 1))
                                    for event in recorded_events
                                ),
                                default=1,
                            )
                            recipient_label = (
                                labels[recipient_matrics[0]]
                                if recipient_type == "Student"
                                else (
                                    f"{recipient_type} {selected_recipient} "
                                    f"({len(recipient_matrics)} students)"
                                )
                            )
                            st.success(
                                f"{actual_points:+d} total XP recorded for "
                                f"{recipient_label}."
                                + (
                                    " Extra Special 2× multiplier applied."
                                    if multiplier == 2 else ""
                                )
                            )
                        except Exception as exc:
                            st.error(f"XP could not be recorded: {exc}")

    with approval_tab:
        if st.session_state.pop("reset_xp_selection_after_rerun", False):
            st.session_state.pop("select_all_xp_claims", None)
            for state_key in list(st.session_state):
                if str(state_key).startswith("select_claim_"):
                    st.session_state.pop(state_key, None)
        claims = claims_snapshot.copy()
        claims_live = claims_live_snapshot
        if "status" in claims.columns:
            claims = claims[claims["status"] == "pending"]
        if not claims.empty:
            claims = filter_award_rows(
                claims, "claim_type", "award_xp_approve"
            )
        all_filtered_claims = claims.copy()
        if len(claims) > 15:
            total_request_pages = (len(claims) + 14) // 15
            request_page = st.number_input(
                "Request page", min_value=1, max_value=total_request_pages,
                value=1, step=1, key="award_xp_request_page",
            )
            request_start = (int(request_page) - 1) * 15
            st.caption(
                f"Showing requests {request_start + 1}–"
                f"{min(request_start + 15, len(claims))} of {len(claims)}."
            )
            claims = claims.iloc[request_start:request_start + 15].copy()
        if claims.empty:
            st.info("No pending XP requests match the selected filters.")
        else:
            client = db()

            def approve_pending_claim(
                claim_row: pd.Series,
                points: int,
                admin_note: str = "",
                refresh_page: bool = True,
                use_fast_rpc: bool = True,
            ) -> bool:
                """Approve one request using its displayed or quick XP value."""
                if not claims_live:
                    if refresh_page:
                        st.success("Demo request approved.")
                    return True
                if int(points) == 0:
                    if refresh_page:
                        st.error("XP award cannot be zero.")
                    return False
                if use_fast_rpc:
                    try:
                        result = client.rpc("approve_xp_claims_bulk", {
                            "p_items": [{
                                "claim_id": int(claim_row["id"]),
                                "points": int(points),
                                "admin_note": admin_note,
                            }],
                            "p_admin_id": st.session_state.user["id"],
                        }).execute()
                        result_row = (result.data or [{}])[0]
                        if int(result_row.get("approved_count", 0)) == 1:
                            st.session_state.setdefault(
                                "xp_review_processed", set()
                            ).add(int(claim_row["id"]))
                            if refresh_page:
                                st.success(
                                    f"Request approved and {int(points)} XP recorded. "
                                    "Refresh when you want to reload the list."
                                )
                            return True
                        if refresh_page:
                            st.error("Request approval failed validation.")
                        return False
                    except Exception:
                        # Fall through while migration 034 is being deployed.
                        pass
                try:
                    claim_rule = str(
                        claim_row.get("claim_type", "study_group")
                    )
                    event = client.table("xp_events").insert({
                        "NO MATRIK": claim_row["NO MATRIK"],
                        "rule_code": claim_rule,
                        "points": int(points),
                        "source_id": f"claim-{claim_row['id']}",
                        "reason": claim_row["title"],
                        "award_mode": "manual",
                        "created_at": claim_row.get("created_at"),
                        "awarded_by": st.session_state.user["id"],
                    }).execute().data[0]
                    client.table("xp_claims").update({
                        "status": "approved",
                        "admin_note": admin_note,
                        "reviewed_by": st.session_state.user["id"],
                        "reviewed_at": datetime.now().isoformat(),
                        "xp_event_id": event["id"],
                    }).eq("id", claim_row["id"]).execute()
                    if refresh_page:
                        st.success(
                            f"Request approved and {int(event.get('points', points))} "
                            "XP recorded. Refresh when you want to reload the list."
                        )
                    st.session_state.setdefault(
                        "xp_review_processed", set()
                    ).add(int(claim_row["id"]))
                    return True
                except Exception as exc:
                    if refresh_page:
                        st.error(f"Request approval failed: {exc}")
                    return False

            def initial_claim_points(claim_row: pd.Series) -> int:
                rule_code = str(claim_row.get("claim_type", "study_group"))
                configured_points = rule_lookup.get(rule_code, {}).get(
                    "default_points"
                )
                proposed_points = pd.to_numeric(
                    claim_row.get("requested_points"), errors="coerce"
                )
                fallback_points = {
                    "consultation": 15,
                    "class_participation": 10,
                    "commitment": 10,
                    "study_group": 5,
                    "extra_practice": 15,
                }.get(rule_code, 1)
                if pd.notna(proposed_points):
                    return int(proposed_points)
                if pd.notna(configured_points):
                    return int(configured_points)
                return fallback_points

            def approve_claim_batch(
                batch_claims: list[tuple[pd.Series, int]],
            ) -> tuple[int, int]:
                approved = 0
                failed = 0
                used_bulk_rpc = False
                if claims_live and batch_claims:
                    try:
                        payload = [
                            {
                                "claim_id": int(claim_row["id"]),
                                "points": int(points),
                                "admin_note": "Batch approved by Admin",
                            }
                            for claim_row, points in batch_claims
                        ]
                        result = client.rpc("approve_xp_claims_bulk", {
                            "p_items": payload,
                            "p_admin_id": st.session_state.user["id"],
                        }).execute()
                        result_row = (result.data or [{}])[0]
                        approved = int(
                            result_row.get("approved_count", len(batch_claims))
                        )
                        failed = int(result_row.get("failed_count", 0))
                        used_bulk_rpc = True
                    except Exception:
                        used_bulk_rpc = False
                if not claims_live:
                    return len(batch_claims), 0
                if not used_bulk_rpc:
                    for claim_row, points in batch_claims:
                        if approve_pending_claim(
                            claim_row, points, "Batch approved by Admin",
                            refresh_page=False, use_fast_rpc=False,
                        ):
                            approved += 1
                        else:
                            failed += 1
                return approved, failed

            def refresh_after_batch_approval(
                approved: int, failed: int,
            ) -> None:
                message = f"{approved} request(s) approved"
                message += f"; {failed} failed." if failed else "."
                st.session_state["xp_batch_notice"] = (
                    "success" if failed == 0 else "warning", message,
                )
                st.session_state.pop("award_xp_snapshot", None)
                st.session_state.pop("xp_review_processed", None)
                st.session_state["reset_xp_selection_after_rerun"] = True
                invalidate_table_cache(
                    "xp_claims", "xp_events", "stud_xp", "student_badges",
                    "streak_activity_days",
                )
                st.rerun()

            batch_notice = st.session_state.pop("xp_batch_notice", None)
            if batch_notice:
                notice_type, notice_text = batch_notice
                (st.success if notice_type == "success" else st.warning)(
                    notice_text
                )

            visible_claim_ids = [int(value) for value in claims["id"].tolist()]

            def sync_select_all_claims() -> None:
                checked = bool(st.session_state.get("select_all_xp_claims"))
                for claim_id in visible_claim_ids:
                    st.session_state[f"select_claim_{claim_id}"] = checked

            st.checkbox(
                "Select all requests on this page",
                key="select_all_xp_claims",
                on_change=sync_select_all_claims,
            )
            if st.session_state.get("select_all_xp_claims"):
                for claim_id in visible_claim_ids:
                    st.session_state[f"select_claim_{claim_id}"] = True
            claim_review_form = st.form(
                "xp_claim_review_form",
                clear_on_submit=False,
                border=False,
            )
            claim_review_form.__enter__()
            selected_claims: list[tuple[pd.Series, int]] = []
            for _, claim in claims.iterrows():
                if int(claim["id"]) in st.session_state.get(
                    "xp_review_processed", set()
                ):
                    continue
                label = str(claim.get("claim_type", "study_group")).replace("_", " ").title()
                select_column, request_column = st.columns(
                    [0.45, 9.8], vertical_alignment="center"
                )
                with request_column.expander(
                    f"{label} · {claim.get('title', 'XP request')} · "
                    f"{identity_label(claim.get('NO MATRIK', ''))}"
                ):
                    st.write(claim.get("description", ""))
                    proof_path = claim.get("proof_path")
                    if claims_live and proof_path:
                        try:
                            signed = client.storage.from_("xp-proofs").create_signed_url(str(proof_path), 600)
                            url = signed.get("signedURL") or signed.get("signedUrl")
                            if url:
                                st.image(url, caption="Submitted proof", width=420)
                        except Exception:
                            st.warning("The optional proof image could not be displayed.")
                    rule_code = str(claim.get("claim_type", "study_group"))
                    proposed_points = pd.to_numeric(
                        claim.get("requested_points"), errors="coerce"
                    )
                    initial_points = initial_claim_points(claim)
                    if pd.notna(proposed_points):
                        st.caption(
                            f"Student proposed: {int(proposed_points)} XP"
                        )
                    approval_points = st.number_input(
                        "XP to award",
                        min_value=-1000,
                        max_value=1000,
                        value=initial_points,
                        step=1,
                        key=f"tab_claim_points_{claim['id']}",
                        help=(
                            "Keep this value to use the default/proposed XP, "
                            "or change it before approval."
                        ),
                    )
                    note = st.text_input("Admin note", key=f"tab_claim_note_{claim['id']}")
                    approve, reject = st.columns(2)
                    if approve.form_submit_button(
                        "Approve", type="primary",
                        key=f"tab_approve_{claim['id']}",
                    ):
                        approve_pending_claim(claim, int(approval_points), note)
                    if reject.form_submit_button(
                        "Reject", key=f"tab_reject_{claim['id']}"
                    ):
                        if not claims_live:
                            st.info("Demo request rejected.")
                        else:
                            client.table("xp_claims").update({
                                "status": "rejected", "admin_note": note,
                                "reviewed_by": st.session_state.user["id"],
                                "reviewed_at": datetime.now().isoformat(),
                            }).eq("id", claim["id"]).execute()
                            st.session_state.setdefault(
                                "xp_review_processed", set()
                            ).add(int(claim["id"]))
                            st.success(
                                "Request rejected. Refresh when you want to "
                                "reload the list."
                            )
                with select_column:
                    selected = st.checkbox(
                        "Select",
                        key=f"select_claim_{claim['id']}",
                        label_visibility="collapsed",
                        help=(
                            f"Select this request for a batch action "
                            f"({int(approval_points)} XP if approved)."
                        ),
                    )
                    if selected:
                        selected_claims.append((claim, int(approval_points)))

            selected_count = len(selected_claims)
            st.caption(
                "Select the requests you want, then apply one batch action. "
                "Selections do not refresh the page."
            )
            batch_approve, approve_all, batch_reject = st.columns(3)
            if batch_approve.form_submit_button(
                "Approve selected",
                type="primary",
                width="stretch",
            ) and selected_count > 0:
                approved, failed = approve_claim_batch(selected_claims)
                refresh_after_batch_approval(approved, failed)
            if approve_all.form_submit_button(
                "Approve all",
                type="primary",
                width="stretch",
            ):
                every_claim = [
                    (claim_row, initial_claim_points(claim_row))
                    for _, claim_row in all_filtered_claims.iterrows()
                    if int(claim_row["id"]) not in st.session_state.get(
                        "xp_review_processed", set()
                    )
                ]
                approved, failed = approve_claim_batch(every_claim)
                refresh_after_batch_approval(approved, failed)
            if batch_reject.form_submit_button(
                "Reject selected",
                width="stretch",
            ) and selected_count > 0:
                selected_ids = [
                    int(selected_claim["id"])
                    for selected_claim, _ in selected_claims
                ]
                try:
                    client.table("xp_claims").update({
                        "status": "rejected",
                        "admin_note": "Batch rejected by Admin",
                        "reviewed_by": st.session_state.user["id"],
                        "reviewed_at": datetime.now().isoformat(),
                    }).in_("id", selected_ids).execute()
                    st.session_state.setdefault(
                        "xp_review_processed", set()
                    ).update(selected_ids)
                    st.success(
                        f"{selected_count} request(s) rejected. Refresh when "
                        "you want to reload the list."
                    )
                except Exception as exc:
                    st.error(f"Selected requests could not be rejected: {exc}")
            claim_review_form.__exit__(None, None, None)
    with records_tab:
        if managed_events.empty or "id" not in managed_events.columns:
            st.info("No Admin-managed XP awards are available.")
        else:
            editable_events = filter_award_rows(
                managed_events, "rule_code", "award_xp_edit"
            )
            if editable_events.empty:
                st.info("No XP awards match the selected filters.")
                return
            def event_points(value: Any) -> int:
                numeric = pd.to_numeric(value, errors="coerce")
                return int(numeric) if pd.notna(numeric) else 0

            event_labels = {
                row["id"]: (
                    f"{identity_label(row.get('NO MATRIK', ''))} · "
                    f"{row.get('Admin source', 'Manual award')} · "
                    f"{str(row.get('rule_code', '')).replace('_', ' ').title()} · "
                    f"{event_points(row.get('points')):+d} XP"
                )
                for _, row in editable_events.sort_values(
                    "created_at", ascending=False, na_position="last"
                ).iterrows()
            }
            event_id = st.selectbox(
                "XP record", list(event_labels),
                format_func=lambda value: event_labels[value],
                key="manage_xp_event_id",
            )
            event = editable_events[editable_events["id"] == event_id].iloc[0]
            with st.form("edit_xp_event"):
                edited_points = st.number_input(
                    "XP points", min_value=-1000, max_value=1000,
                    value=event_points(event.get("points")),
                    step=1,
                )
                edited_reason = st.text_area(
                    "Reason", value=str(event.get("reason", ""))
                )
                if st.form_submit_button("Save changes", type="primary"):
                    if int(edited_points) == 0:
                        st.error("XP points cannot be zero.")
                    elif not edited_reason.strip():
                        st.error("Add a reason for this XP entry.")
                    elif not events_live:
                        st.info("Demo mode is read-only.")
                    else:
                        try:
                            db().table("xp_events").update({
                                "points": int(edited_points),
                                "reason": edited_reason.strip(),
                            }).eq("id", event_id).execute()
                            st.success(
                                "XP record updated. Refresh when you want to "
                                "reload the page data."
                            )
                        except Exception as exc:
                            st.error(
                                "XP record could not be updated. Run "
                                "supabase_migration_011_editable_xp_xpteam.sql first. "
                                f"Details: {exc}"
                            )
            confirm_delete = st.checkbox(
                "I understand this reverses the XP from the student's balance.",
                key=f"confirm_xp_delete_{event_id}",
            )
            if st.button(
                "Delete XP record", type="primary",
                disabled=not confirm_delete,
                key=f"delete_xp_event_{event_id}",
            ):
                if not events_live:
                    st.info("Demo mode is read-only.")
                else:
                    try:
                        db().table("xp_events").delete().eq("id", event_id).execute()
                        st.success(
                            "XP record deleted. Refresh when you want to "
                            "reload the page data."
                        )
                    except Exception as exc:
                        st.error(
                            "XP record could not be deleted. Run "
                            "supabase_migration_011_editable_xp_xpteam.sql first. "
                            f"Details: {exc}"
                        )
    if not (students_live and rules_live):
        st.caption("Showing the XP workflow with demo data.")


def students_page(admin: bool = False) -> None:
    merged, live = merged_students()
    heading("Records", "Student records" if admin else "Students", "Search, review and maintain trusted learner information.")
    query = st.text_input("Search records", placeholder="Name, ID, email or programme…")
    shown = merged
    if query:
        shown = merged[merged.astype(str).apply(lambda row: row.str.contains(query, case=False).any(), axis=1)]
    st.dataframe(shown, use_container_width=True, hide_index=True)
    if admin:
        st.subheader("Edit records")
        edited = st.data_editor(merged, use_container_width=True, num_rows="dynamic", hide_index=True, key="student_editor")
        if st.button("Save changes", type="primary"):
            ok, message = upsert_rows("stud_background", edited[[c for c in edited.columns if c in DEMO_STUDENTS.columns]])
            (st.success if ok else st.warning)(message)
    if not live: st.caption("Sample data is shown because the live tables are unavailable.")


def admin_student_records_page() -> None:
    heading(
        "Student information",
        "Student record",
        "Combined background, progress and XP records with field-level filters.",
    )
    merged, live = merged_students()
    technical_columns = [
        column
        for column in merged.columns
        if (
            str(column).lower() in {"id", "created_at", "updated_at"}
            or str(column).lower().startswith(("id_", "created_at_", "updated_at_"))
        )
    ]
    merged = merged.drop(columns=technical_columns, errors="ignore")
    if merged.empty:
        st.info("No student records are available.")
        return
    search = st.text_input("Search records", placeholder="Name, No Matrik or any value…")
    categorical = [
        column
        for column in merged.columns
        if merged[column].nunique(dropna=True) <= 30
        and column not in {"id", "created_at", "updated_at"}
    ]
    slicer_fields = st.multiselect(
        "Dropdown slicers",
        categorical,
        max_selections=4,
        placeholder="Select fields such as class, programme, system or zone",
    )
    filtered = merged.copy()
    slicer_columns = st.columns(max(1, min(4, len(slicer_fields))))
    for index, field in enumerate(slicer_fields):
        values = sorted(filtered[field].dropna().astype(str).unique().tolist())
        selected = slicer_columns[index % len(slicer_columns)].selectbox(
            field, ["All", *values], key=f"record_slicer_{field}"
        )
        if selected != "All":
            filtered = filtered[filtered[field].astype(str) == selected]
    if search:
        filtered = filtered[
            filtered.astype(str).apply(
                lambda row: row.str.contains(search, case=False, na=False).any(),
                axis=1,
            )
        ]
    a, b = st.columns(2)
    with a:
        metric("Students shown", f"{len(filtered):,}", f"of {len(merged):,} records")
    with b:
        metric("Available fields", f"{len(merged.columns):,}", "Background, progress and XP")
    st.dataframe(filtered, hide_index=True, width="stretch")
    if not live:
        st.caption("Sample data is shown because live tables are unavailable.")


def analysis_background_page() -> None:
    heading(
        "Student intelligence",
        "Analysis background",
        "Understand the composition of the student cohort.",
    )
    background, _ = fetch_table("stud_background", DEMO_STUDENTS)
    if background.empty:
        st.info("No student background data is available.")
        return
    fields = [
        column
        for column in background.columns
        if background[column].nunique(dropna=True) <= 40
        and column not in {"id", "NO MATRIK", "created_at", "updated_at"}
    ]
    if not fields:
        st.dataframe(background, hide_index=True, width="stretch")
        return
    field = st.selectbox("Analyse field", fields)
    summary = (
        background[field]
        .fillna("Not specified")
        .astype(str)
        .value_counts()
        .rename_axis(field)
        .reset_index(name="Students")
    )
    a, b = st.columns(2)
    with a: metric("Total students", f"{len(background):,}", "Background records")
    with b: metric("Groups", f"{len(summary):,}", f"Distinct {field} values")
    st.dataframe(summary, hide_index=True, width="stretch")


def analysis_progress_page() -> None:
    heading(
        "Academic intelligence",
        "Analysis results",
        "Review assessment marks and performance zones.",
    )
    progress, _ = fetch_table("stud_progress", DEMO_PROGRESS)
    assessments = [
        column
        for column in [
            "C1C2", "C5", "C8", "C9C10", "INDIVIDUAL ASSIGNMENT",
            "GROUP ASSIGNMENT", "UPS 1", "UPS 2", "UPS 3",
        ]
        if column in progress.columns
    ]
    if not assessments:
        assessments = [
            column for column in ["assignment", "pb", "task"]
            if column in progress.columns
        ]
    if progress.empty or not assessments:
        st.info("No assessment results are available.")
        return
    assessment = st.selectbox("Assessment", assessments)
    marks = pd.to_numeric(progress[assessment], errors="coerce")
    available = marks.dropna()
    a, b, c = st.columns(3)
    with a: metric("Results available", str(len(available)), f"of {len(progress)} students")
    with b: metric("Average mark", f"{available.mean():.1f}" if not available.empty else "—", assessment)
    with c: metric("Highest mark", f"{available.max():.1f}" if not available.empty else "—", assessment)
    zone_column = f"{assessment}_ZONE"
    columns = [c for c in ["NO MATRIK", assessment, zone_column] if c in progress.columns]
    st.dataframe(
        progress[columns].sort_values(assessment, ascending=False, na_position="last"),
        hide_index=True,
        width="stretch",
    )
    if zone_column in progress.columns:
        st.subheader("Zone distribution")
        zones = (
            progress[zone_column].fillna("Not assigned").astype(str)
            .value_counts().rename_axis("Zone").reset_index(name="Students")
        )
        st.dataframe(zones, hide_index=True, width="stretch")
    individual_progress, class_progress = progress_standings(assessment)
    st.subheader(f"Individual leaderboard · {assessment}")
    st.dataframe(individual_progress, hide_index=True, width="stretch")
    st.subheader(f"Class leaderboard · {assessment}")
    st.caption("Classes are ranked by the average mark for this assessment.")
    st.dataframe(class_progress, hide_index=True, width="stretch")


def admin_learning_analytics_data() -> tuple[
    pd.DataFrame, list[str], list[str], list[str], bool
]:
    """Return a normalized student analytics frame and available measures."""
    merged, live = merged_students()
    if merged.empty:
        return merged, [], [], [], live
    matric_col = next((
        column for column in ["NO MATRIK", "student_id", "stud_id"]
        if column in merged.columns
    ), None)
    if not matric_col:
        return pd.DataFrame(), [], [], [], live
    name_col = next((
        column for column in [
            "NICKNAME PELAJAR", "NAMA PELAJAR", "name", "student_name"
        ] if column in merged.columns
    ), None)
    class_col = next((
        column for column in ["KELAS", "CLASS", "class", "cohort"]
        if column in merged.columns
    ), None)
    data = merged.copy()
    data["_matric"] = data[matric_col].astype(str)
    data["Student"] = (
        data[name_col].fillna(data[matric_col]).astype(str)
        if name_col else data[matric_col].astype(str)
    )
    data["Class"] = (
        data[class_col].fillna("Unassigned").astype(str)
        if class_col else "Unassigned"
    )
    individuals, _, _, _ = leaderboard_data()
    if not individuals.empty and "NO MATRIK" in individuals.columns:
        lookup = individuals.copy()
        lookup["NO MATRIK"] = lookup["NO MATRIK"].astype(str)
        lookup = lookup.drop_duplicates("NO MATRIK").set_index("NO MATRIK")
        for source, target in [
            ("Overall XP", "Overall XP"),
            ("Current Streak", "Current Streak"),
            ("Badge", "XP Badge"),
            ("Streak Badge", "Streak Badge"),
            ("XPTEAM", "XPTEAM"),
        ]:
            if source in lookup.columns:
                data[target] = data["_matric"].map(lookup[source])
    if "Overall XP" not in data.columns:
        xp_source = next((
            column for column in ["xp", "XP", "xp_y", "xp_x"]
            if column in data.columns
        ), None)
        data["Overall XP"] = (
            pd.to_numeric(data[xp_source], errors="coerce").fillna(0)
            if xp_source else 0
        )
    data["Overall XP"] = pd.to_numeric(
        data["Overall XP"], errors="coerce"
    ).fillna(0)
    data["Current Streak"] = pd.to_numeric(
        data.get("Current Streak", pd.Series(0, index=data.index)),
        errors="coerce",
    ).fillna(0)
    data["XP Badge"] = data.get(
        "XP Badge", pd.Series("None", index=data.index)
    ).fillna("None")
    data["Streak Badge"] = data.get(
        "Streak Badge", pd.Series("None", index=data.index)
    ).fillna("None")
    assessments = [
        column for column in ASSESSMENT_COLUMNS
        if column in data.columns
        and pd.to_numeric(data[column], errors="coerce").notna().any()
    ]
    background_results = [
        column for column in data.columns
        if (
            str(column).upper().startswith("SPM")
            or str(column).upper() in {"DM015", "DM025"}
        )
        and data[column].notna().any()
    ]
    zones = [
        column for column in data.columns
        if str(column).upper().endswith("_ZONE")
    ]
    return data, assessments, background_results, zones, live


def analysis_student_page() -> None:
    heading("", "Analysis Student")
    data, assessments, background_results, zones, live = (
        admin_learning_analytics_data()
    )
    if data.empty:
        st.info("No student analytics data is available.")
        return
    classes = sorted(data["Class"].dropna().astype(str).unique().tolist())
    filter_col, student_col = st.columns([1, 2])
    selected_class = filter_col.selectbox(
        "Class", ["ALL", *classes], key="analysis_student_class"
    )
    candidates = data if selected_class == "ALL" else data[
        data["Class"].astype(str) == selected_class
    ]
    student_ids = candidates["_matric"].astype(str).tolist()
    selected_matric = student_col.selectbox(
        "Student",
        student_ids,
        format_func=lambda value: (
            f"{candidates.loc[candidates['_matric'] == value, 'Student'].iloc[0]}"
            f" · {candidates.loc[candidates['_matric'] == value, 'Class'].iloc[0]}"
            f" · {value}"
        ),
        key="analysis_student_matric",
    )
    row = data[data["_matric"] == selected_matric].iloc[0]
    badges, _ = fetch_table("student_badges", pd.DataFrame())
    student_badges = badges[
        badges.get("NO MATRIK", pd.Series(index=badges.index, dtype=str))
        .astype(str).eq(selected_matric)
    ].copy() if not badges.empty else pd.DataFrame()
    badge_count = len(student_badges)
    a, b, c, d = st.columns(4)
    with a:
        metric("Overall XP", f"{int(row['Overall XP']):,}")
    with b:
        metric("Current streak", f"{int(row['Current Streak'])} days")
    with c:
        metric("XP badge", str(row.get("XP Badge", "None")))
    with d:
        metric("Badges captured", str(badge_count))

    assessment_tab, background_tab, xp_tab, record_tab = st.tabs([
        "ASSESSMENTS", "BACKGROUND & ZONES", "XP, STREAK & BADGES", "SUMMARY TABLE"
    ])
    with assessment_tab:
        if not assessments:
            st.info("No assessment marks are available for this student.")
        else:
            chart_rows = []
            class_rows = data[data["Class"] == row["Class"]]
            for assessment in assessments:
                student_mark = pd.to_numeric(row.get(assessment), errors="coerce")
                class_average = pd.to_numeric(
                    class_rows[assessment], errors="coerce"
                ).mean()
                if pd.notna(student_mark):
                    chart_rows.append({
                        "Assessment": assessment, "Series": "Student",
                        "Mark": float(student_mark),
                    })
                    chart_rows.append({
                        "Assessment": assessment, "Series": "Class average",
                        "Mark": float(class_average) if pd.notna(class_average) else 0,
                    })
            chart = pd.DataFrame(chart_rows)
            if chart.empty:
                st.info("No assessment marks are available for this student.")
            else:
                fig = px.bar(
                    chart, x="Assessment", y="Mark", color="Series",
                    barmode="group", text_auto=".1f",
                    color_discrete_map={
                        "Student": "#1f63b5", "Class average": "#20a39e"
                    },
                )
                fig.update_layout(height=410, yaxis_title="Mark", xaxis_title="")
                polish_chart(fig)
                st.plotly_chart(fig, use_container_width=True)
                st.dataframe(
                    chart.pivot(index="Assessment", columns="Series", values="Mark")
                    .reset_index().round(2),
                    hide_index=True, width="stretch",
                )
    with background_tab:
        left, right = st.columns([1.2, 1])
        with left:
            if background_results:
                background_chart = pd.DataFrame({
                    "Result": background_results,
                    "Value": [
                        pd.to_numeric(row.get(column), errors="coerce")
                        for column in background_results
                    ],
                }).dropna()
                if not background_chart.empty:
                    fig = px.bar(
                        background_chart, x="Result", y="Value", text_auto=".2f",
                        color="Result", color_discrete_sequence=px.colors.qualitative.Safe,
                    )
                    fig.update_layout(height=350, showlegend=False)
                    polish_chart(fig)
                    st.plotly_chart(fig, use_container_width=True)
                else:
                    st.info("The recorded background results use grade categories.")
                st.dataframe(
                    pd.DataFrame({
                        "Background result": background_results,
                        "Value": [row.get(column, "—") for column in background_results],
                    }),
                    hide_index=True, width="stretch",
                )
            else:
                st.info("No SPM, DM015 or DM025 fields are available.")
        with right:
            zone_rows = [
                {"Zone field": column, "Zone": row.get(column, "—")}
                for column in zones if pd.notna(row.get(column))
            ]
            if zone_rows:
                st.dataframe(
                    pd.DataFrame(zone_rows), hide_index=True, width="stretch"
                )
            else:
                st.info("No performance zone is recorded for this student.")
    with xp_tab:
        events, _ = fetch_table("xp_events", pd.DataFrame())
        student_events = events[
            events.get("NO MATRIK", pd.Series(index=events.index, dtype=str))
            .astype(str).eq(selected_matric)
        ].copy() if not events.empty else pd.DataFrame()
        if not student_events.empty and {"created_at", "points"}.issubset(student_events.columns):
            student_events["Date"] = pd.to_datetime(
                student_events["created_at"], errors="coerce", utc=True
            ).dt.tz_convert("Asia/Kuala_Lumpur")
            student_events["XP"] = pd.to_numeric(
                student_events["points"], errors="coerce"
            ).fillna(0)
            student_events = student_events.sort_values("Date")
            student_events["Cumulative XP"] = student_events["XP"].cumsum()
            fig = px.line(
                student_events, x="Date", y="Cumulative XP", markers=True,
                color_discrete_sequence=["#1f63b5"],
            )
            fig.update_layout(height=340)
            polish_chart(fig)
            st.plotly_chart(fig, use_container_width=True)
        else:
            st.info("No XP event history is recorded for this student.")
        if student_badges.empty:
            st.info("No permanent badge is recorded for this student.")
        else:
            visible = [
                column for column in [
                    "badge_family", "badge_name", "xp_threshold",
                    "streak_threshold", "earned_at",
                ] if column in student_badges.columns
            ]
            if visible:
                st.dataframe(
                    student_badges[visible].sort_values(
                        "earned_at" if "earned_at" in visible else visible[0]
                    ),
                    hide_index=True, width="stretch",
                )
    with record_tab:
        summary_columns = [
            "Student", "_matric", "Class", "XPTEAM", "Overall XP",
            "Current Streak", "XP Badge", "Streak Badge",
            *background_results, *assessments, *zones,
        ]
        summary_columns = list(dict.fromkeys(
            column for column in summary_columns if column in data.columns
        ))
        st.dataframe(
            row[summary_columns].rename({"_matric": "NO MATRIK"})
            .rename_axis("Field").reset_index(name="Value"),
            hide_index=True, width="stretch",
        )
    if not live:
        st.caption("Some sample data is shown because live tables are unavailable.")


def analysis_class_page() -> None:
    heading("", "Analysis Class")
    data, assessments, background_results, zones, live = (
        admin_learning_analytics_data()
    )
    if data.empty:
        st.info("No class analytics data is available.")
        return
    classes = sorted(data["Class"].dropna().astype(str).unique().tolist())
    selected_class = st.selectbox(
        "Focus class", ["ALL", *classes], key="analysis_class_focus"
    )
    focused = data if selected_class == "ALL" else data[
        data["Class"].astype(str) == selected_class
    ]
    a, b, c, d = st.columns(4)
    with a:
        metric("Students", f"{focused['_matric'].nunique():,}")
    with b:
        metric("Average XP", f"{focused['Overall XP'].mean():.2f}")
    with c:
        metric("Average streak", f"{focused['Current Streak'].mean():.2f} days")
    with d:
        active = int((focused["Current Streak"] > 0).sum())
        metric("Active streaks", f"{active:,}")

    assessment_tab, xp_tab, background_tab, zone_tab, badge_tab = st.tabs([
        "ASSESSMENTS", "XP & STREAK", "BACKGROUND RESULTS", "ZONES", "BADGES"
    ])
    with assessment_tab:
        if not assessments:
            st.info("No assessment marks are available.")
        else:
            rows = []
            source = data if selected_class == "ALL" else focused
            for class_name, group in source.groupby("Class", dropna=False):
                for assessment in assessments:
                    values = pd.to_numeric(group[assessment], errors="coerce").dropna()
                    if not values.empty:
                        rows.append({
                            "Class": class_name, "Assessment": assessment,
                            "Average mark": values.mean(), "Students": len(values),
                        })
            assessment_summary = pd.DataFrame(rows)
            if assessment_summary.empty:
                st.info("No assessment marks are available.")
            else:
                fig = px.bar(
                    assessment_summary, x="Assessment", y="Average mark",
                    color="Class", barmode="group", text_auto=".1f",
                )
                fig.update_layout(height=440, xaxis_title="", yaxis_title="Average mark")
                polish_chart(fig)
                st.plotly_chart(fig, use_container_width=True)
                st.dataframe(
                    assessment_summary.round({"Average mark": 2}),
                    hide_index=True, width="stretch",
                )
    with xp_tab:
        xp_summary = data.groupby("Class", dropna=False).agg(
            Students=("_matric", "nunique"),
            **{
                "XP average": ("Overall XP", "mean"),
                "XP total": ("Overall XP", "sum"),
                "Streak average": ("Current Streak", "mean"),
                "Active streaks": ("Current Streak", lambda values: int((values > 0).sum())),
            },
        ).reset_index()
        if selected_class != "ALL":
            xp_summary = xp_summary[xp_summary["Class"] == selected_class]
        left, right = st.columns(2)
        xp_fig = px.bar(
            xp_summary, x="Class", y="XP average", text_auto=".2f",
            color_discrete_sequence=["#1f63b5"],
        )
        xp_fig.update_layout(height=360, showlegend=False)
        polish_chart(xp_fig)
        left.plotly_chart(xp_fig, use_container_width=True)
        streak_fig = px.bar(
            xp_summary, x="Class", y="Streak average", text_auto=".2f",
            color_discrete_sequence=["#20a39e"],
        )
        streak_fig.update_layout(height=360, showlegend=False)
        polish_chart(streak_fig)
        right.plotly_chart(streak_fig, use_container_width=True)
        st.dataframe(xp_summary.round(2), hide_index=True, width="stretch")
    with background_tab:
        if not background_results:
            st.info("No SPM, DM015 or DM025 fields are available.")
        else:
            rows = []
            category_rows = []
            source = data if selected_class == "ALL" else focused
            for class_name, group in source.groupby("Class", dropna=False):
                for result in background_results:
                    values = pd.to_numeric(group[result], errors="coerce").dropna()
                    if not values.empty:
                        rows.append({
                            "Class": class_name, "Result": result,
                            "Average": values.mean(), "Students": len(values),
                        })
                    else:
                        counts = group[result].fillna("Not recorded").astype(
                            str
                        ).value_counts()
                        category_rows.extend({
                            "Class": class_name, "Result": result,
                            "Grade / value": value, "Students": int(count),
                        } for value, count in counts.items())
            summary = pd.DataFrame(rows)
            if summary.empty:
                st.info("No numeric background-result averages are available.")
            else:
                fig = px.bar(
                    summary, x="Result", y="Average", color="Class",
                    barmode="group", text_auto=".2f",
                )
                fig.update_layout(height=400)
                polish_chart(fig)
                st.plotly_chart(fig, use_container_width=True)
                st.dataframe(summary.round(2), hide_index=True, width="stretch")
            category_summary = pd.DataFrame(category_rows)
            if not category_summary.empty:
                st.subheader("Grade distribution")
                fig = px.bar(
                    category_summary, x="Grade / value", y="Students",
                    color="Class", facet_col="Result", barmode="group",
                    text_auto=True,
                )
                fig.update_layout(height=400)
                polish_chart(fig)
                st.plotly_chart(fig, use_container_width=True)
                st.dataframe(
                    category_summary, hide_index=True, width="stretch"
                )
    with zone_tab:
        if not zones:
            st.info("No zone fields are available.")
        else:
            selected_zone = st.selectbox(
                "Zone assessment", zones, key="analysis_class_zone"
            )
            source = data if selected_class == "ALL" else focused
            zone_summary = source.groupby(
                ["Class", selected_zone], dropna=False
            )["_matric"].nunique().reset_index(name="Students")
            zone_summary[selected_zone] = zone_summary[selected_zone].fillna(
                "Not assigned"
            ).astype(str)
            fig = px.bar(
                zone_summary, x="Class", y="Students", color=selected_zone,
                barmode="stack", text_auto=True,
            )
            fig.update_layout(height=400)
            polish_chart(fig)
            st.plotly_chart(fig, use_container_width=True)
            st.dataframe(zone_summary, hide_index=True, width="stretch")
    with badge_tab:
        badges, _ = fetch_table("student_badges", pd.DataFrame())
        if badges.empty or "NO MATRIK" not in badges.columns:
            st.info("No permanent badge records are available.")
        else:
            identities = data[["_matric", "Class"]].drop_duplicates()
            badge_rows = badges.copy()
            badge_rows["NO MATRIK"] = badge_rows["NO MATRIK"].astype(str)
            badge_rows = badge_rows.merge(
                identities, left_on="NO MATRIK", right_on="_matric", how="left"
            )
            if selected_class != "ALL":
                badge_rows = badge_rows[badge_rows["Class"] == selected_class]
            badge_rows["Badge"] = (
                badge_rows.get(
                    "badge_family", pd.Series("XP", index=badge_rows.index)
                ).fillna("XP").astype(str).str.upper()
                + " " + badge_rows["badge_name"].astype(str).str.upper()
            )
            badge_summary = badge_rows.groupby(
                ["Class", "Badge"], dropna=False
            )["NO MATRIK"].nunique().reset_index(name="Students achieved")
            if badge_summary.empty:
                st.info("No badge records match the selected class.")
            else:
                fig = px.bar(
                    badge_summary, x="Badge", y="Students achieved", color="Class",
                    barmode="group", text_auto=True,
                )
                fig.update_layout(height=420)
                polish_chart(fig)
                st.plotly_chart(fig, use_container_width=True)
                st.dataframe(badge_summary, hide_index=True, width="stretch")
    if not live:
        st.caption("Some sample data is shown because live tables are unavailable.")


def battle_analysis_period_filter(
    completed: pd.DataFrame, key_prefix: str,
) -> pd.DataFrame:
    """Filter completed battles by Malaysia-local month, week and date."""
    if completed.empty:
        return completed
    filtered = completed.copy()
    timestamp_column = (
        "completed_at" if "completed_at" in filtered.columns else "started_at"
    )
    local_time = pd.to_datetime(
        filtered.get(timestamp_column), errors="coerce", utc=True
    ).dt.tz_convert("Asia/Kuala_Lumpur")
    valid_time = local_time.dropna()
    if valid_time.empty:
        return filtered.iloc[0:0]
    months = sorted(valid_time.dt.strftime("%Y-%m").unique(), reverse=True)
    date_col, week_col, month_col = st.columns(3)
    selected_month = month_col.selectbox(
        "Month", ["ALL", *months], key=f"{key_prefix}_month",
    )
    month_mask = pd.Series(True, index=filtered.index)
    if selected_month != "ALL":
        month_mask = local_time.dt.strftime("%Y-%m").eq(selected_month)
    row_week = local_time.dt.normalize() - pd.to_timedelta(
        local_time.dt.weekday, unit="D"
    )
    weeks = sorted(
        row_week[month_mask & local_time.notna()].dropna()
        .dt.strftime("%Y-%m-%d").unique(),
        reverse=True,
    )
    selected_week = week_col.selectbox(
        "Week starting", ["ALL", *weeks], key=f"{key_prefix}_week",
    )
    week_mask = pd.Series(True, index=filtered.index)
    if selected_week != "ALL":
        week_mask = row_week.dt.strftime("%Y-%m-%d").eq(selected_week)
    dates = sorted(
        local_time[month_mask & week_mask & local_time.notna()].dt.date.unique(),
        reverse=True,
    )
    selected_date = date_col.selectbox(
        "Date", ["ALL", *[value.isoformat() for value in dates]],
        key=f"{key_prefix}_date",
    )
    date_mask = pd.Series(True, index=filtered.index)
    if selected_date != "ALL":
        date_mask = local_time.dt.date.astype(str).eq(selected_date)
    return filtered[month_mask & week_mask & date_mask].copy()


def analysis_battle_page() -> None:
    """Summarise Battle adoption, outcomes, speed, accuracy and XP."""
    heading("", "Analysis Battle")
    matches, matches_live = fetch_table("battle_matches", pd.DataFrame())
    answers, _ = fetch_table("battle_answers", pd.DataFrame())
    questions, _ = fetch_table("battle_questions", pd.DataFrame())
    challenges, _ = fetch_table("battle_challenges", pd.DataFrame())
    if not matches_live:
        st.warning(
            "Battle analysis requires the live Battle tables. Run migrations "
            "024–027 first."
        )
        return
    labels, details = battle_student_directory()
    completed = matches[
        matches.get("status", pd.Series(index=matches.index, dtype=str)).eq("completed")
    ].copy()
    cancelled = matches[
        matches.get("status", pd.Series(index=matches.index, dtype=str)).eq("cancelled")
    ].copy()
    active = matches[
        matches.get("status", pd.Series(index=matches.index, dtype=str)).eq("active")
    ].copy()
    participants = set()
    for column in ("player_a_id", "player_b_id"):
        if column in matches.columns:
            participants.update(matches[column].dropna().astype(str))
    total_finished = len(completed) + len(cancelled)
    completion_rate = (
        len(completed) / total_finished * 100 if total_finished else 0
    )
    total_xp = 0
    if not completed.empty:
        for column in ("player_a_xp", "player_b_xp"):
            total_xp += int(pd.to_numeric(
                completed.get(column, pd.Series(dtype=float)), errors="coerce"
            ).fillna(0).sum())
    a, b, c, d = st.columns(4)
    with a:
        metric("Completed battles", f"{len(completed):,}")
    with b:
        metric("Completion rate", f"{completion_rate:.1f}%")
    with c:
        metric("Unique players", f"{len(participants):,}")
    with d:
        metric("Battle XP awarded", f"{total_xp:,}")

    overview_tab, performance_tab, players_tab = st.tabs([
        "OVERVIEW", "QUESTION PERFORMANCE", "BATTLE LEADERBOARD"
    ])
    with overview_tab:
        status_rows = pd.DataFrame([
            {"Status": "Active", "Battles": len(active)},
            {"Status": "Completed", "Battles": len(completed)},
            {"Status": "Cancelled", "Battles": len(cancelled)},
        ])
        challenge_rows = pd.DataFrame()
        if not challenges.empty and "status" in challenges.columns:
            challenge_rows = (
                challenges["status"].fillna("unknown").astype(str).str.title()
                .value_counts().rename_axis("Challenge status")
                .reset_index(name="Challenges")
            )
        left, right = st.columns(2)
        left.dataframe(status_rows, hide_index=True, width="stretch")
        if challenge_rows.empty:
            right.info("No challenge activity is recorded.")
        else:
            right.dataframe(challenge_rows, hide_index=True, width="stretch")
        st.subheader("Recent battles")
        if matches.empty:
            st.info("No battles are recorded yet.")
        else:
            recent = matches.sort_values("started_at", ascending=False).head(50).copy()
            recent["Player A"] = recent["player_a_id"].astype(str).map(labels).fillna("—")
            recent["Player B"] = recent["player_b_id"].astype(str).map(labels).fillna("—")
            recent["Score"] = (
                pd.to_numeric(recent.get("player_a_wins", 0), errors="coerce").fillna(0).astype(int).astype(str)
                + "–" +
                pd.to_numeric(recent.get("player_b_wins", 0), errors="coerce").fillna(0).astype(int).astype(str)
            )
            st.dataframe(
                recent[["Player A", "Player B", "status", "Score", "started_at", "completed_at"]]
                .rename(columns={"status": "Status", "started_at": "Started", "completed_at": "Completed"}),
                hide_index=True, width="stretch",
            )
    with performance_tab:
        performance_matches = battle_analysis_period_filter(
            completed, "battle_question_performance"
        )
        performance_answers = answers.copy()
        if not performance_answers.empty and "battle_id" in performance_answers.columns:
            allowed_ids = set(performance_matches.get("id", pd.Series(dtype=object)))
            performance_answers = performance_answers[
                performance_answers["battle_id"].isin(allowed_ids)
            ]
        if performance_answers.empty:
            st.info("No Battle answers are recorded yet.")
        else:
            work = performance_answers.copy()
            work["is_correct"] = work.get("is_correct", False).fillna(False).astype(bool)
            work["time_taken_ms"] = pd.to_numeric(
                work.get("time_taken_ms", 0), errors="coerce"
            ).fillna(0)
            if not questions.empty and {"battle_id", "position", "difficulty"}.issubset(questions.columns):
                work = work.merge(
                    questions[["battle_id", "position", "difficulty"]],
                    on=["battle_id", "position"], how="left",
                )
            work["Difficulty"] = work.get(
                "difficulty", pd.Series("Unknown", index=work.index)
            ).fillna("Unknown").astype(str).str.title()
            summary = work.groupby("Difficulty", dropna=False).agg(
                Answers=("student_user_id", "count"),
                **{
                    "Correct answers": ("is_correct", "sum"),
                    "Accuracy (%)": ("is_correct", "mean"),
                    "Average response (s)": ("time_taken_ms", "mean"),
                },
            ).reset_index()
            summary["Accuracy (%)"] = (summary["Accuracy (%)"] * 100).round(1)
            summary["Average response (s)"] = (
                summary["Average response (s)"] / 1000
            ).round(2)
            st.dataframe(summary, hide_index=True, width="stretch")
    with players_tab:
        leaderboard_matches = battle_analysis_period_filter(
            completed, "battle_leaderboard"
        )
        if leaderboard_matches.empty:
            st.info("No completed Battle leaderboard is available.")
        else:
            rows: list[dict[str, Any]] = []
            for _, match in leaderboard_matches.iterrows():
                winner = str(match.get("winner_id") or "")
                for side in ("a", "b"):
                    player_id = str(match.get(f"player_{side}_id"))
                    other = "b" if side == "a" else "a"
                    rows.append({
                        "Player": details.get(player_id, {}).get("name", labels.get(player_id, "—")),
                        "Class": details.get(player_id, {}).get("class", "—"),
                        "Battles": 1,
                        "Wins": int(bool(winner) and winner == player_id),
                        "Draws": int(not winner),
                        "Question wins": int(match.get(f"player_{side}_wins") or 0),
                        "XP": int(match.get(f"player_{side}_xp") or 0),
                        "Opponent": labels.get(str(match.get(f"player_{other}_id")), "—"),
                    })
            player_rows = pd.DataFrame(rows)
            standings = player_rows.groupby(["Player", "Class"], dropna=False).agg(
                Battles=("Battles", "sum"), Wins=("Wins", "sum"),
                Draws=("Draws", "sum"),
                **{"Question wins": ("Question wins", "sum"), "Battle XP": ("XP", "sum")},
            ).reset_index().sort_values(
                ["Wins", "Draws", "Battle XP", "Battles", "Player"],
                ascending=[False, False, False, False, True],
            )
            standings.insert(0, "Rank", range(1, len(standings) + 1))
            st.dataframe(standings, hide_index=True, width="stretch")


PREVIEW_BATTLE_QUESTIONS = [
    ("What is 7 + 5?", ["10", "11", "12", "13"], 2),
    ("Solve: 3x = 18.", ["x = 5", "x = 6", "x = 7", "x = 8"], 1),
    ("Which number is prime?", ["21", "27", "29", "33"], 2),
    ("What is 25% of 80?", ["15", "20", "25", "30"], 1),
    ("Simplify 2(a + 3).", ["2a + 3", "2a + 5", "2a + 6", "a + 6"], 2),
    ("What is √81?", ["7", "8", "9", "10"], 2),
    ("Find the next term: 2, 4, 8, 16, …", ["18", "24", "30", "32"], 3),
    ("A triangle has angles 50° and 60°. Find the third angle.", ["60°", "70°", "80°", "90°"], 1),
    ("Evaluate 4² − 3².", ["5", "7", "9", "13"], 1),
    ("Which fraction equals 0.75?", ["1/2", "2/3", "3/4", "4/5"], 2),
]


def reset_admin_battle_preview() -> None:
    st.session_state.admin_battle_preview = {
        "status": "lobby", "position": 0, "admin_wins": 0,
        "opponent_wins": 0, "draws": 0, "results": [],
    }


def admin_battle_preview_page() -> None:
    """Interactive, session-only Battle UI preview with no database writes."""
    heading("", "Battle Preview")
    st.info(
        "SANDBOX PREVIEW · Actions on this page are stored only in this browser "
        "session. No Battle, answer, XP or streak record is written to Supabase."
    )
    if "admin_battle_preview" not in st.session_state:
        reset_admin_battle_preview()
    state = st.session_state.admin_battle_preview
    pending_section = st.session_state.pop(
        "admin_battle_preview_next_section", None
    )
    if pending_section:
        st.session_state.admin_battle_preview_section = pending_section
    if "admin_battle_preview_section" not in st.session_state:
        st.session_state.admin_battle_preview_section = "BATTLE LOBBY"
    section = st.segmented_control(
        "Preview section",
        ["BATTLE LOBBY", "BATTLE SPACE", "BATTLE HISTORY"],
        key="admin_battle_preview_section",
        label_visibility="collapsed",
    )
    if section == "BATTLE LOBBY":
        st.subheader("START A SIMULATED MATCH")
        opponent = st.selectbox(
            "Preview opponent", ["SOFIA · H7T5", "BRIAN · F3T1", "DANISH · J1T2"]
        )
        if st.button("START PREVIEW BATTLE", type="primary"):
            reset_admin_battle_preview()
            state = st.session_state.admin_battle_preview
            state.update({"status": "active", "opponent": opponent})
            st.session_state.admin_battle_preview_next_section = "BATTLE SPACE"
            st.rerun()
    elif section == "BATTLE SPACE":
        if state.get("status") != "active":
            st.info("Start a simulated match from BATTLE LOBBY.")
        else:
            position = int(state["position"])
            opponent = str(state.get("opponent", "PREVIEW STUDENT"))
            with st.container(key="battle_matchup"):
                st.markdown(
                    '<div class="battle-matchup-grid">'
                    f'<div><div class="battle-player-name">AIMAN · ADMIN</div><div class="battle-player-score">{state["admin_wins"]}</div></div>'
                    '<div class="battle-versus">VS</div>'
                    f'<div><div class="battle-player-name">{html.escape(opponent)}</div><div class="battle-player-score">{state["opponent_wins"]}</div></div>'
                    '</div>', unsafe_allow_html=True,
                )
            if st.button("LEAVE PREVIEW BATTLE", key="leave_battle_preview"):
                reset_admin_battle_preview()
                st.session_state.admin_battle_preview_next_section = "BATTLE LOBBY"
                st.rerun()
            if position >= len(PREVIEW_BATTLE_QUESTIONS):
                admin_score = int(state["admin_wins"])
                opponent_score = int(state["opponent_wins"])
                result = "WIN" if admin_score > opponent_score else (
                    "LOSS" if admin_score < opponent_score else "DRAW"
                )
                st.success(f"PREVIEW COMPLETE · {result} · {admin_score}–{opponent_score}")
                if st.button("RETURN TO LOBBY", type="primary"):
                    reset_admin_battle_preview()
                    st.session_state.admin_battle_preview_next_section = "BATTLE LOBBY"
                    st.rerun()
            else:
                question, options, correct = PREVIEW_BATTLE_QUESTIONS[position]
                st.progress(position / 10, text=f"QUESTION {position + 1} OF 10 · 60 seconds")
                with st.container(key="battle_question_stage"):
                    st.markdown(f"### {position + 1}. {question}")
                with st.container(key="battle_answer_arena"):
                    columns = st.columns(4)
                    for index, option in enumerate(options):
                        with columns[index]:
                            if st.button(
                                f"{chr(65 + index)}\n\n{option}",
                                key=f"preview_battle_{position}_{index}",
                                use_container_width=True,
                            ):
                                opponent_answer = (position * 3 + 1) % 4
                                admin_correct = index == correct
                                opponent_correct = opponent_answer == correct
                                if admin_correct and not opponent_correct:
                                    outcome = "ADMIN"
                                    state["admin_wins"] += 1
                                elif opponent_correct and not admin_correct:
                                    outcome = "OPPONENT"
                                    state["opponent_wins"] += 1
                                else:
                                    outcome = "DRAW"
                                    state["draws"] += 1
                                state["results"].append({
                                    "Question": position + 1,
                                    "Your answer": chr(65 + index),
                                    "Correct": chr(65 + correct),
                                    "Outcome": outcome,
                                })
                                state["position"] += 1
                                st.rerun()
                if state["results"]:
                    latest = state["results"][-1]
                    st.caption(
                        f"Previous: Q{latest['Question']} · Correct {latest['Correct']} "
                        f"· {latest['Outcome']}"
                    )
    else:
        history = state.get("results", [])
        if history:
            st.dataframe(pd.DataFrame(history), hide_index=True, width="stretch")
        else:
            st.info("No preview answers in this session yet.")


def analysis_xp_page() -> None:
    heading("", "Analysis XP")
    _, _, months, default_month = leaderboard_data()
    month_col, week_col = st.columns(2)
    selected_month = month_col.selectbox(
        "Reward month",
        months,
        index=months.index(default_month),
    )
    week_options = xp_week_options(selected_month)
    if st.session_state.get("analysis_xp_week") not in week_options:
        st.session_state.analysis_xp_week = "ALL WEEKS"
    selected_week = week_col.selectbox(
        "Reward week",
        week_options,
        key="analysis_xp_week",
    )
    individuals, classes, _, _ = leaderboard_data(
        selected_month, selected_week
    )
    period_label = (
        selected_month
        if selected_week == "ALL WEEKS" else selected_week
    )
    period_word = "Monthly" if selected_week == "ALL WEEKS" else "Weekly"
    if individuals.empty:
        st.info("No XP records are available.")
        return
    a, b, c, d = st.columns(4)
    with a: metric(f"{period_word} XP", f"{int(individuals['Monthly XP'].sum()):,}", period_label)
    with b: metric("Overall XP", f"{int(individuals['Overall XP'].sum()):,}", "Cumulative balance")
    with c: metric("Ranked students", str(len(individuals)), "Eligible individuals")
    with d:
        metric(
            "Active streaks",
            str(int((individuals["Current Streak"] > 0).sum())),
            "Students currently active",
        )

    individual_tab, class_tab, team_tab, badge_tab, rules_tab = st.tabs(
        [
            "INDIVIDUAL LEADERBOARD", "CLASS LEADERBOARD",
            "XPTEAM LEADERBOARD", "BADGE LEADERBOARD", "RANK RULES",
        ]
    )
    with individual_tab:
        overall = individuals.sort_values(["Overall Rank", "Student"])[
            [
                "Overall Rank", "Student", "NO MATRIK", "Class",
                "Overall XP", "Monthly XP", "Badge",
                "Current Streak", "Streak Badge",
            ]
        ]
        st.dataframe(overall, hide_index=True, width="stretch")
    with class_tab:
        st.subheader(f"{period_word} class ranking · {period_label}")
        monthly_classes = classes.sort_values(["Monthly Rank", "Class"])[
            [
                "Monthly Rank", "Class", "Students", "Monthly XP Average",
                "Monthly XP Total", "Streak Average", "Overall XP Average",
            ]
        ]
        st.dataframe(monthly_classes, hide_index=True, width="stretch")
        st.subheader("Overall class ranking")
        overall_classes = classes.sort_values(["Overall Rank", "Class"])[
            [
                "Overall Rank", "Class", "Students", "Overall XP Average",
                "Overall XP Total", "Streak Average", "Monthly XP Average",
            ]
        ]
        st.dataframe(overall_classes, hide_index=True, width="stretch")
    with team_tab:
        teams = individuals.groupby("XPTEAM", dropna=False).agg(
            Students=("NO MATRIK", "nunique"),
            **{
                "Monthly XP Total": ("Monthly XP", "sum"),
                "Monthly XP Average": ("Monthly XP", "mean"),
                "Overall XP Total": ("Overall XP", "sum"),
                "Overall XP Average": ("Overall XP", "mean"),
                "Streak Average": ("Current Streak", "mean"),
            },
        ).reset_index()
        teams = add_group_rank(teams, "Monthly XP Average", "Monthly Rank")
        teams = add_group_rank(teams, "Overall XP Average", "Overall Rank")
        st.subheader(f"{period_word} XPTEAM ranking · {period_label}")
        st.dataframe(
            teams.sort_values(["Monthly Rank", "XPTEAM"])[[
                "Monthly Rank", "XPTEAM", "Students", "Monthly XP Average",
                "Monthly XP Total", "Streak Average", "Overall XP Average",
            ]],
            hide_index=True, width="stretch",
        )
        st.subheader("Overall XPTEAM ranking")
        st.dataframe(
            teams.sort_values(["Overall Rank", "XPTEAM"])[[
                "Overall Rank", "XPTEAM", "Students", "Overall XP Average",
                "Overall XP Total", "Streak Average", "Monthly XP Average",
            ]],
            hide_index=True, width="stretch",
        )
    with badge_tab:
        matrix = student_leaderboard_context()["badge_matrix"]
        if matrix.empty:
            st.info("Class badge matrix is not available.")
        else:
            st.dataframe(
                matrix.set_index("Class").transpose().rename_axis(
                    "Badge"
                ).reset_index(),
                hide_index=True,
                width="stretch",
            )

    with rules_tab:
        render_leaderboard_rank_rules()


def admin_crud_page() -> None:
    heading(
        "Data management",
        "CRUD",
        "Add, update, delete or overwrite student datasets.",
    )
    target = st.selectbox(
        "Dataset",
        ["stud_background", "stud_progress", "stud_xp"],
    )
    data, live = fetch_table(target, pd.DataFrame())
    add_tab, update_tab, delete_tab, bulk_tab = st.tabs(
        ["Add", "Update", "Delete", "Bulk overwrite"]
    )
    with add_tab:
        st.caption("Add one record using the dataset columns below.")
        template_columns = [
            column for column in data.columns
            if column not in {"id", "created_at", "updated_at"}
        ]
        if not template_columns:
            st.info("Run the related Supabase schema before adding records.")
        else:
            with st.form(f"crud_add_{target}"):
                values = {
                    column: st.text_input(column)
                    for column in template_columns
                }
                if st.form_submit_button("Add record", type="primary"):
                    record = {key: value for key, value in values.items() if value != ""}
                    try:
                        db().table(target).insert(record).execute()
                        refresh_after_mutation(target)
                    except Exception as exc:
                        st.error(f"Record could not be added: {exc}")
    with update_tab:
        if data.empty:
            st.info("No records are available to update.")
        else:
            base_columns = data.columns.tolist()
            update_view = data.copy()
            identification_columns: list[str] = []
            if target in {"stud_progress", "stud_xp"} and "NO MATRIK" in data.columns:
                background, _ = fetch_table("stud_background", DEMO_STUDENTS)
                background_key = next(
                    (
                        column for column in ["NO MATRIK", "student_id"]
                        if column in background.columns
                    ),
                    None,
                )
                background_name = next(
                    (
                        column for column in ["NAMA PELAJAR", "name"]
                        if column in background.columns
                    ),
                    None,
                )
                background_class = next(
                    (
                        column for column in ["KELAS", "class", "cohort"]
                        if column in background.columns
                    ),
                    None,
                )
                if background_key:
                    identity = background[[
                        column for column in [
                            background_key, background_name, background_class
                        ] if column
                    ]].drop_duplicates(subset=[background_key])
                    identity = identity.rename(columns={
                        background_key: "NO MATRIK",
                        **(
                            {background_name: "NAMA PELAJAR"}
                            if background_name else {}
                        ),
                        **(
                            {background_class: "KELAS"}
                            if background_class else {}
                        ),
                    })
                    update_view = update_view.merge(
                        identity, on="NO MATRIK", how="left"
                    )
                    identification_columns = [
                        column for column in ["NAMA PELAJAR", "KELAS"]
                        if column in update_view.columns
                        and column not in base_columns
                    ]
                    ordered_columns = [
                        "NO MATRIK", *identification_columns,
                        *[
                            column for column in update_view.columns
                            if column not in {"NO MATRIK", *identification_columns}
                        ],
                    ]
                    update_view = update_view[ordered_columns]
            edited = st.data_editor(
                update_view,
                hide_index=True,
                width="stretch",
                disabled=identification_columns,
                column_config={
                    "NAMA PELAJAR": st.column_config.TextColumn(
                        "NAMA PELAJAR", help="Read-only identification"
                    ),
                    "KELAS": st.column_config.TextColumn(
                        "KELAS", help="Read-only identification"
                    ),
                },
            )
            if st.button("Save updates", type="primary"):
                ok, message = upsert_rows(target, edited[base_columns])
                (st.success if ok else st.error)(message)
    with delete_tab:
        if data.empty:
            st.info("No records are available to delete.")
        else:
            key = "NO MATRIK" if "NO MATRIK" in data.columns else "id"
            choices = data[key].dropna().astype(str).tolist()
            selected = st.selectbox("Record to delete", choices)
            confirmed = st.checkbox("I understand this permanently deletes the selected record.")
            if st.button("Delete record", disabled=not confirmed):
                try:
                    db().table(target).delete().eq(key, selected).execute()
                    refresh_after_mutation(target)
                except Exception as exc:
                    st.error(f"Record could not be deleted: {exc}")
    with bulk_tab:
        bulk_mode = st.radio(
            "Bulk operation",
            ["Overwrite selected columns", "Replace entire dataset"],
            horizontal=True,
        )
        if bulk_mode == "Overwrite selected columns":
            st.info(
                "Rows are matched by NO MATRIK. Only the columns you select "
                "will be changed; all other database values remain unchanged."
            )
        else:
            st.warning("Replace entire dataset deletes and recreates every record.")
        fallback_columns = {
            "stud_background": [
                "NO MATRIK", "NAMA PELAJAR", "NICKNAME PELAJAR",
                "SISTEM", "SPM_MATH", "SPM_ADDMATH", "DM015", "DM025",
                "PKA", "JANTINA", "KELAS", "XPTEAM",
            ],
            "stud_progress": [
                "NO MATRIK", "C1C2", "C1C2_ZONE", "C5", "C5_ZONE",
                "C8", "C8_ZONE", "C9C10", "C9C10_ZONE",
                "INDIVIDUAL ASSIGNMENT", "GROUP ASSIGNMENT",
                "UPS 1", "UPS 2", "UPS 3",
            ],
            "stud_xp": ["NO MATRIK", "XP", "XPTEAM"],
        }
        technical_columns = {"id", "created_at", "updated_at"}
        template_columns = [
            column for column in data.columns
            if column not in technical_columns
        ] or fallback_columns[target]
        template_csv = pd.DataFrame(columns=template_columns).to_csv(
            index=False
        ).encode("utf-8-sig")
        st.download_button(
            f"Download {target} CSV template",
            data=template_csv,
            file_name=f"{target}_bulk_template.csv",
            mime="text/csv",
            key=f"crud_template_{target}",
        )
        uploaded = st.file_uploader(
            "CSV or Excel file", type=["csv", "xlsx", "xls"], key="crud_bulk_file"
        )
        if uploaded:
            frame = (
                pd.read_csv(uploaded)
                if uploaded.name.lower().endswith(".csv")
                else pd.read_excel(uploaded)
            )
            st.dataframe(frame.head(50), hide_index=True, width="stretch")
            selected_columns: list[str] = []
            if bulk_mode == "Overwrite selected columns":
                if "NO MATRIK" not in frame.columns:
                    st.error("The uploaded file must contain NO MATRIK.")
                else:
                    technical = {"id", "created_at", "updated_at", "NO MATRIK"}
                    available_columns = [
                        column for column in frame.columns
                        if column not in technical
                        and (data.empty or column in data.columns)
                    ]
                    ignored = [
                        column for column in frame.columns
                        if column not in technical and column not in available_columns
                    ]
                    if ignored:
                        st.warning(
                            "Columns not found in the selected dataset will be ignored: "
                            + ", ".join(ignored)
                        )
                    selected_columns = st.multiselect(
                        "Columns to overwrite",
                        available_columns,
                        default=available_columns,
                    )
            confirmation = st.text_input("Type OVERWRITE to continue")
            disabled = (
                confirmation != "OVERWRITE"
                or (
                    bulk_mode == "Overwrite selected columns"
                    and ("NO MATRIK" not in frame.columns or not selected_columns)
                )
            )
            if st.button("Run bulk overwrite", disabled=disabled):
                try:
                    client = db()
                    if bulk_mode == "Replace entire dataset":
                        client.table(target).delete().neq(
                            "NO MATRIK", "__never__"
                        ).execute()
                        ok, message = upsert_rows(target, frame)
                        (st.success if ok else st.error)(message)
                    else:
                        existing_matrics = (
                            set(data["NO MATRIK"].dropna().astype(str))
                            if "NO MATRIK" in data.columns else set()
                        )
                        updated = 0
                        skipped = 0
                        for _, row in frame.iterrows():
                            matric = row.get("NO MATRIK")
                            if pd.isna(matric) or not str(matric).strip():
                                skipped += 1
                                continue
                            matric_value = str(matric).strip()
                            if existing_matrics and matric_value not in existing_matrics:
                                skipped += 1
                                continue
                            changes = {
                                column: (
                                    None
                                    if pd.isna(row[column])
                                    else (
                                        row[column].item()
                                        if hasattr(row[column], "item")
                                        else row[column]
                                    )
                                )
                                for column in selected_columns
                            }
                            result = client.table(target).update(changes).eq(
                                "NO MATRIK", matric_value
                            ).execute()
                            if result.data:
                                updated += 1
                            else:
                                skipped += 1
                        st.success(
                            f"{updated} records updated across "
                            f"{len(selected_columns)} selected columns."
                        )
                        if skipped:
                            st.warning(
                                f"{skipped} rows were skipped because NO MATRIK "
                                "was blank or not found in the selected dataset."
                            )
                except Exception as exc:
                    st.error(f"Overwrite stopped: {exc}")
    if not live:
        st.caption("The live dataset is unavailable or empty.")


def analytics_page() -> None:
    heading("Learning intelligence", "Performance analytics", "Turn class activity into clear, practical teaching decisions.")
    merged, _ = merged_students()
    numeric = [c for c in ["assignment", "pb", "task", "xp"] if c in merged]
    left, right = st.columns([1.4, 1])
    with left:
        if numeric:
            long = merged.melt(value_vars=numeric[:3], var_name="Assessment", value_name="Score")
            fig = px.box(long, x="Assessment", y="Score", color="Assessment", color_discrete_sequence=["#1F5DAA", "#17365D", "#8A96A3"])
            fig.update_layout(height=360, showlegend=False, margin=dict(l=5,r=5,t=20,b=5), plot_bgcolor="white", paper_bgcolor="white")
            polish_chart(fig)
            st.plotly_chart(fig, use_container_width=True)
    with right:
        st.subheader("Teaching signals")
        st.info("Published result performance is strongest in the leading assessment component.")
        st.warning("4 learners may need support in project-based assessment.")
        st.success("Task completion improved by 7% over the last four weeks.")
    if "xp" in merged:
        board = merged.sort_values("xp", ascending=False).reset_index(drop=True)
        board.insert(0, "rank", board.index + 1)
        st.subheader("Leaderboard")
        keep = [c for c in ["rank", "name", "student_name", "student_id", "xp", "badge"] if c in board]
        st.dataframe(board[keep], use_container_width=True, hide_index=True)


def admin_dashboard() -> None:
    heading("Administration", "XPLMS control centre", "Manage people, data quality and platform health with confidence.")
    merged, live = merged_students()
    a, b, c, d = st.columns(4)
    with a: metric("Student records", f"{len(merged):,}", "Active learners")
    with b: metric("Admin users", "16", "Across 6 programmes")
    with c: metric("Data health", "98.4%", "Last sync 12 min ago")
    with d: metric("Platform status", "Healthy", "All services normal")
    st.subheader("Quick actions")
    cols = st.columns(3)
    cols[0].button("＋ Add student", use_container_width=True)
    cols[1].button("⇧ Import dataset", use_container_width=True)
    cols[2].button("◉ Manage access", use_container_width=True)
    if not live: st.warning("Supabase tables are not currently available to the app. Apply the included database schema and verify your project URL/key.")


def user_access_page() -> None:
    heading(
        "Administration",
        "User access",
        "Create and maintain XPLMS admin and student accounts.",
    )
    client = db()
    if not client:
        st.error("The server connection is unavailable.")
        return
    users = pd.DataFrame(
        client.table("app_users")
        .select('id,username,email,full_name,role,"NO MATRIK",active,must_change_password,password_changed_at,last_login_at,created_at')
        .order("full_name")
        .execute()
        .data
    )
    create_tab, manage_tab, bulk_tab = st.tabs(
        ["Add user", "Manage users", "Bulk import"]
    )
    with create_tab:
        role = st.segmented_control("Access level", ["Admin", "Student"], default="Student")
        students, _ = fetch_table("stud_background", DEMO_STUDENTS)
        matric = None
        suggested_name = ""
        can_create = True
        if role == "Student":
            matric_col = "NO MATRIK" if "NO MATRIK" in students.columns else "student_id"
            name_col = "NAMA PELAJAR" if "NAMA PELAJAR" in students.columns else "name"
            assigned = set(users.get("NO MATRIK", pd.Series(dtype=str)).dropna().astype(str))
            available = students[~students[matric_col].astype(str).isin(assigned)].copy()
            options = available[matric_col].astype(str).tolist()
            if not options:
                st.info("Every student record is already linked to an account.")
                can_create = False
            else:
                name_map = dict(zip(available[matric_col].astype(str), available[name_col].astype(str)))
                matric = st.selectbox("Student record", options, format_func=lambda value: f"{name_map[value]} · {value}")
                suggested_name = name_map[matric]
        with st.form("create_app_user", clear_on_submit=True):
            full_name = st.text_input("Full name", value=suggested_name)
            email = st.text_input(
                "Admin email address" if role == "Admin" else "Student email address (optional)"
            )
            if role == "Student":
                st.info("The student's default username and password are both their NO MATRIK.")
                temp_password = matric or ""
            else:
                temp_password = st.text_input("Temporary password", type="password")
            if st.form_submit_button(
                "Create user", type="primary", disabled=not can_create
            ):
                if not full_name.strip() or (role == "Admin" and "@" not in email):
                    st.error("Enter a valid name and Admin email.")
                elif role == "Admin" and not valid_password(temp_password):
                    st.error("Use at least 10 characters with uppercase, lowercase and a number.")
                else:
                    try:
                        login_email = (
                            email.strip().lower()
                            if email.strip()
                            else f"{matric.lower()}@student.xplms.local"
                        )
                        client.table("app_users").insert({
                            "email": login_email,
                            "username": login_email if role == "Admin" else matric,
                            "full_name": full_name.strip(),
                            "role": role.lower(),
                            "NO MATRIK": matric if role == "Student" else None,
                            "password_hash": hash_password(temp_password),
                            "active": True,
                            "must_change_password": role == "Admin",
                        }).execute()
                        st.success(f"{role} account created. Share the temporary password securely.")
                    except Exception as exc:
                        st.error(f"User could not be created: {exc}")
    with manage_tab:
        if users.empty:
            st.info("No users found.")
            return
        visible_users = users.drop(columns=["id"], errors="ignore").copy()
        visible_users["password"] = visible_users.apply(
            lambda row: (
                str(row.get("NO MATRIK"))
                if (
                    str(row.get("role", "")).lower() == "student"
                    and pd.notna(row.get("NO MATRIK"))
                    and pd.isna(row.get("password_changed_at"))
                )
                else "PROTECTED (HASHED)"
            ),
            axis=1,
        )
        st.dataframe(
            visible_users,
            hide_index=True,
            width="stretch",
        )
        st.caption(
            "Only an unchanged default student password can be shown because it "
            "equals NO MATRIK. Changed passwords are securely hashed and cannot "
            "be recovered; use Reset password to replace one."
        )
        user_ids = users["id"].astype(str).tolist()
        label_map = {
            str(row["id"]): f"{row['full_name']} · {row['username']} · {row['role']}"
            for _, row in users.iterrows()
        }
        selected = st.selectbox("Select account", user_ids, format_func=lambda value: label_map[value])
        selected_row = users[users["id"].astype(str) == selected].iloc[0]
        c1, c2 = st.columns(2)
        active = c1.toggle("Account active", value=bool(selected_row["active"]))
        if c1.button("Save account status"):
            if selected == str(st.session_state.user["id"]) and not active:
                st.error("You cannot deactivate your own active session.")
            else:
                client.table("app_users").update({"active": active}).eq("id", selected).execute()
                st.success("Account status updated.")
        new_password = c2.text_input("New temporary password", type="password")
        if c2.button("Reset password"):
            selected_role = str(selected_row.get("role", "")).lower()
            password_is_valid = (
                len(new_password) >= 8
                if selected_role == "student"
                else valid_password(new_password)
            )
            if not password_is_valid:
                st.error(
                    "Use at least 8 characters for a student password. Admin "
                    "passwords require at least 10 characters with uppercase, "
                    "lowercase and a number."
                )
            else:
                client.table("app_users").update({
                    "password_hash": hash_password(new_password),
                    "must_change_password": True,
                    "password_changed_at": datetime.now().isoformat(),
                }).eq("id", selected).execute()
                st.success("Temporary password set. The user must change it at next login.")
        st.divider()
        remove_confirmed = st.checkbox(
            "Permanently remove this account",
            key="remove_user_confirmed",
        )
        if st.button("Remove user", disabled=not remove_confirmed):
            if selected == str(st.session_state.user["id"]):
                st.error("You cannot remove your own active account.")
            else:
                client.table("app_users").delete().eq("id", selected).execute()
                st.success("User account removed.")
                st.rerun()
    with bulk_tab:
        st.write(
            "Upload CSV or Excel with: full_name, role, NO MATRIK, email and "
            "temporary_password. Student email/password may be blank; NO MATRIK "
            "becomes both the default username and password."
        )
        template = pd.DataFrame([
            {
                "full_name": "Admin Name",
                "role": "admin",
                "NO MATRIK": "",
                "email": "admin@institution.edu",
                "temporary_password": "ChangeMe123",
            },
            {
                "full_name": "Student Name",
                "role": "student",
                "NO MATRIK": "MS00000000",
                "email": "",
                "temporary_password": "",
            },
        ])
        st.download_button(
            "Download CSV template",
            data=template.to_csv(index=False).encode("utf-8-sig"),
            file_name="xplms_user_access_template.csv",
            mime="text/csv",
            key="user_access_csv_template",
        )
        upload = st.file_uploader(
            "User access file",
            type=["csv", "xlsx", "xls"],
            key="user_access_bulk_file",
        )
        if upload:
            frame = (
                pd.read_csv(upload)
                if upload.name.lower().endswith(".csv")
                else pd.read_excel(upload)
            )
            st.dataframe(frame.head(50), hide_index=True, width="stretch")
            required = {"full_name", "role", "NO MATRIK"}
            missing = required - set(frame.columns)
            if missing:
                st.error(f"Missing columns: {', '.join(sorted(missing))}")
            elif st.button("Import user access", type="primary"):
                try:
                    records = []
                    for _, row in frame.iterrows():
                        role_value = str(row["role"]).strip().lower()
                        if role_value not in {"admin", "student"}:
                            raise ValueError(f"Invalid role: {row['role']}")
                        matric = row.get("NO MATRIK")
                        matric_value = str(matric).strip() if pd.notna(matric) else ""
                        raw_email = row.get("email", "")
                        email_value = (
                            ""
                            if pd.isna(raw_email)
                            or str(raw_email).strip().lower() in {"", "none", "nan", "null"}
                            else str(raw_email).strip().lower()
                        )
                        password = (
                            matric_value
                            if role_value == "student"
                            else str(row.get("temporary_password", ""))
                        )
                        if role_value == "student" and not matric_value:
                            raise ValueError("Every student account requires NO MATRIK.")
                        if role_value == "admin" and ("@" not in email_value or not valid_password(password)):
                            raise ValueError(
                                f"Admin {row['full_name']} requires a valid email and strong temporary password."
                            )
                        login_email = (
                            email_value
                            if email_value
                            else f"{matric_value.lower()}@student.xplms.local"
                        )
                        records.append({
                            "email": login_email,
                            "username": login_email if role_value == "admin" else matric_value,
                            "full_name": str(row["full_name"]).strip(),
                            "role": role_value,
                            "NO MATRIK": (
                                matric_value
                                if role_value == "student"
                                else None
                            ),
                            "password_hash": hash_password(password),
                            "active": True,
                            "must_change_password": role_value == "admin",
                        })
                    inserted = 0
                    updated = 0
                    for record in records:
                        if record["role"] == "student":
                            existing = (
                                client.table("app_users")
                                .select("id")
                                .eq("NO MATRIK", record["NO MATRIK"])
                                .limit(1)
                                .execute()
                                .data
                            )
                        else:
                            existing = (
                                client.table("app_users")
                                .select("id")
                                .ilike("email", record["email"])
                                .limit(1)
                                .execute()
                                .data
                            )
                        if existing:
                            client.table("app_users").update(record).eq(
                                "id", existing[0]["id"]
                            ).execute()
                            updated += 1
                        else:
                            client.table("app_users").insert(record).execute()
                            inserted += 1
                    st.success(
                        f"{len(records)} user accounts processed: "
                        f"{inserted} added, {updated} updated."
                    )
                except Exception as exc:
                    st.error(f"User import failed: {exc}")


def change_password_page() -> None:
    heading("", "Set a new password")
    st.write("Your administrator issued a temporary password. Replace it before continuing.")
    with st.form("change_password"):
        password = st.text_input("New password", type="password")
        confirm = st.text_input("Confirm new password", type="password")
        if st.form_submit_button("Update password", type="primary"):
            if password != confirm:
                st.error("The passwords do not match.")
            elif not valid_password(password):
                st.error("Use at least 10 characters with uppercase, lowercase and a number.")
            else:
                client = db()
                client.table("app_users").update({
                    "password_hash": hash_password(password),
                    "must_change_password": False,
                    "password_changed_at": datetime.now().isoformat(),
                }).eq("id", st.session_state.user["id"]).execute()
                st.session_state.user["must_change_password"] = False
                st.success("Password updated.")
                st.rerun()


def import_page() -> None:
    heading("Data operations", "Bulk import", "Review changes before replacing or updating a dataset.")
    target = st.selectbox("Target dataset", ["stud_background", "stud_progress"])
    uploaded = st.file_uploader("Upload CSV or Excel", type=["csv", "xlsx", "xls"])
    if uploaded:
        try:
            frame = pd.read_csv(uploaded) if uploaded.name.lower().endswith(".csv") else pd.read_excel(uploaded)
            st.success(f"{len(frame)} records ready · {len(frame.columns)} columns")
            st.dataframe(frame.head(50), use_container_width=True, hide_index=True)
            mode = st.radio("Import method", ["Update matching records", "Replace entire dataset"], horizontal=True)
            confirm = st.checkbox("I have reviewed this preview and want to continue")
            if st.button("Import records", type="primary", disabled=not confirm):
                client = db()
                if mode.startswith("Replace") and client:
                    try:
                        client.table(target).delete().neq("id", "__never__").execute()
                    except Exception as exc:
                        st.error(f"Replace was stopped safely: {exc}")
                        return
                ok, message = upsert_rows(target, frame)
                (st.success if ok else st.error)(message)
        except Exception as exc:
            st.error(f"Could not read this file: {exc}")
    st.download_button("Download student CSV template", DEMO_STUDENTS.head(0).to_csv(index=False), "student_import_template.csv", "text/csv")


def simple_page(title: str, copy: str) -> None:
    heading("XPLMS", title, copy)
    st.info("This workspace is ready for your institution-specific configuration.")


def configure_manage_app_visibility(active_role: str) -> None:
    """Expose Streamlit's owner control only inside an Admin session."""
    visible = active_role == "Admin"
    display = "flex" if visible else "none"
    visibility = "visible" if visible else "hidden"
    height = "auto" if visible else "0"
    pointer_events = "auto" if visible else "none"
    st.markdown(
        f"""
        <style>
        [data-testid="stStatusWidget"],
        [data-testid="stDeployButton"],
        [data-testid="stAppDeployButton"],
        [data-testid="stManageAppButton"],
        [data-testid="manage-app-button"],
        [class*="viewerBadge_container"],
        [class*="viewerBadge_link"],
        .stDeployButton,
        .stAppDeployButton {{
            display: {display} !important;
            visibility: {visibility} !important;
            height: {height} !important;
            pointer-events: {pointer_events} !important;
        }}
        </style>
        """,
        unsafe_allow_html=True,
    )


def main() -> None:
    demo_role = os.getenv("XPLMS_DEMO_ROLE", "").title()
    if "user" not in st.session_state and demo_role in {"Student", "Admin"}:
        st.session_state.user = {
            "name": f"Demo {demo_role}",
            "email": "demo@xplms.edu",
            "role": demo_role,
            "id": "demo",
        }
    if "user" not in st.session_state:
        restore_persistent_session()
    if "user" not in st.session_state:
        login()
        return
    user = st.session_state.user
    if (
        st.session_state.get("session_migration_required")
        and user.get("role") == "Admin"
    ):
        st.warning(
            "Run supabase_migration_019_persistent_sessions_badge_times.sql "
            "to enable refresh-safe login and accurate badge timestamps."
        )
    if user.get("must_change_password"):
        st.session_state.header_identity = (
            f"{user.get('name', 'USER')} | {user.get('role', 'USER')}"
        ).upper()
        if user.get("role") == "Student":
            password_mode = xp_mode_status(user)
            st.session_state.header_mode = (
                f"{password_mode['label']} MODE"
                + (" · 2×" if password_mode["allowed"] and password_mode["multiplier"] == 2 else "")
                + (" · PAUSED" if not password_mode["allowed"] else "")
            )
            st.session_state.header_mode_class = (
                "paused" if not password_mode["allowed"]
                else str(password_mode["mode"]).replace("_", "-")
            )
        else:
            st.session_state.header_mode = ""
            st.session_state.header_mode_class = ""
        change_password_page()
        return
    actual_role = user.get("role", "Student")
    role = (
        st.session_state.get("admin_preview_role", "Admin")
        if actual_role == "Admin" and not is_demo()
        else actual_role
    )
    if role not in {"Student", "Admin"}:
        role = "Student"
    configure_manage_app_visibility(role)
    if role == "Student":
        if actual_role == "Admin" and not is_demo():
            preview_student = ensure_preview_student()
            if preview_student is None:
                st.session_state.admin_preview_role = "Admin"
                clear_student_preview_state()
                st.error(
                    "Student preview requires at least one active student "
                    "account with a NO MATRIK."
                )
                return
            effective_user = preview_student
        else:
            effective_user = user
        display_name, student_class = student_identity(effective_user)
        xp_team = student_xpteam(effective_user)
        st.session_state.header_identity = (
            f"{display_name} | {student_class} | {xp_team}"
        ).upper()
        student_mode_status = xp_mode_status(effective_user)
        if student_mode_status["allowed"]:
            st.session_state.header_mode = f"{student_mode_status['label']} MODE"
            if student_mode_status["multiplier"] == 2:
                st.session_state.header_mode += " · 2×"
        else:
            st.session_state.header_mode = (
                f"{student_mode_status['label']} MODE · PAUSED"
            )
        st.session_state.header_mode_class = (
            "paused"
            if not student_mode_status["allowed"]
            else str(student_mode_status["mode"]).replace("_", "-")
        )
    else:
        display_name = user["name"]
        st.session_state.header_identity = f"{display_name} | ADMIN".upper()
        st.session_state.header_mode = ""
        st.session_state.header_mode_class = ""
    page = sidebar(role, display_name)
    page = mobile_navigation(role, page)
    route_token = f"{role}:{page}"
    previous_route = st.session_state.get("previous_route_token")
    if (
        role == "Admin"
        and page == "Award XP"
        and previous_route != route_token
    ):
        st.session_state.pop("award_xp_snapshot", None)
        st.session_state.pop("xp_review_processed", None)
        invalidate_table_cache(
            "stud_background", "xp_rules", "xp_events", "xp_claims",
        )
    st.session_state.previous_route_token = route_token
    if role == "Student":
        if is_admin_student_preview():
            preview_user = current_user()
            st.info(
                "ADMIN STUDENT PREVIEW · "
                f"{preview_user.get('name', 'Student')} · "
                f"{preview_user.get('no_matrik', '—')} · "
                "Read-only: all submissions and changes are discarded."
            )
        render_student_xp_mode_banner(student_mode_status)
        {
            "Results": progress_page,
            "Materials": materials_page,
            "Quiz": quiz_page,
            "Battle": battle_page,
            "Battle Champions": battle_champions_page,
            "Reward": reward_page,
            "XP: Journey": my_xp_page,
            "XP: SOP": lambda: sop_page("XP: SOP"),
            "Leaderboard 1": student_leaderboard_one_page,
            "Leaderboard 2": student_leaderboard_two_page,
            "Profile": profile_page,
            "XP: Request": request_xp_page,
        }[page]()
    else:
        {
            "Student record": admin_student_records_page,
            "Analysis background": analysis_background_page,
            "Analysis student": analysis_student_page,
            "Analysis class": analysis_class_page,
            "Analysis results": analysis_progress_page,
            "Analysis XP": analysis_xp_page,
            "Analysis battle": analysis_battle_page,
            "Reward": reward_page,
            "CRUD": admin_crud_page,
            "Award XP": award_xp_page,
            "XP Mode": admin_xp_mode_page,
            "SOP": sop_page,
            "User access": user_access_page,
            "Material": lambda: materials_page(True),
            "Quiz": admin_quiz_page,
            "Battle preview": admin_battle_preview_page,
        }[page]()


if __name__ == "__main__":
    main()
