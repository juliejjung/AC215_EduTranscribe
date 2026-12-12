"""A quiet classroom palette and small, reusable UI elements."""
import base64
import html
import io
from pathlib import Path

import streamlit as st
from PIL import Image, ImageDraw


# logo files (src/frontend/assets), found from this package so any entry script works
BRAND_ASSETS = Path(__file__).resolve().parent.parent / "assets"

STYLE = """
<style>
/* Keep rerunning content readable; do not affect modal backdrops or input locks. */
[data-testid="stElementContainer"][data-stale="true"],
[data-testid="stVerticalBlock"][data-stale="true"],
[data-testid="stHorizontalBlock"][data-stale="true"] {opacity:1 !important;filter:none !important;transition:none !important;}
[class*="st-key-run_ocr_"] button:disabled {opacity:1 !important;background:var(--navy) !important;color:white !important;}
[class*="st-key-run_ocr_"] button:disabled p {color:white !important;}
:root {--ink:#171717;--muted:#666;--line:#e5e5e5;
       /* EduTranscribe logo colors */
       --navy:#01173C;--navy-2:#13306A;--teal:#0CD3B2;--teal-ink:#08715F;--yellow:#FEC431;}
.stApp {background:#fff;color:var(--ink);}
/* Navy top bar carrying the logo */
header[data-testid="stHeader"] {background:var(--navy);color:#fff;}
header[data-testid="stHeader"] [data-testid="stToolbar"] button {color:#fff !important;}
[data-testid="stHeaderLogo"],[data-testid="stLogo"] {height:2.4rem !important;max-width:min(60vw,15rem);margin-top:.15rem;}
/* Keep the scrolling viewport physically below Streamlit's fixed toolbar. */
header[data-testid="stHeader"] {height:3.75rem;}
[data-testid="stMain"] {margin-top:3.75rem;height:calc(100dvh - 3.75rem);max-height:calc(100dvh - 3.75rem);min-height:0;overflow-y:auto;scroll-padding-top:1rem;}
[data-testid="stSidebar"],[data-testid="stSidebarCollapsedControl"],[data-testid="stSidebarCollapseButton"] {display:none !important;}
[data-testid="stMainBlockContainer"] {max-width:1500px;padding:1.25rem 2.5rem 4rem;}
h1,h2,h3,p,label {color:var(--ink);}
h1 {font-size:2.15rem !important;font-weight:700 !important;letter-spacing:-.03em;}
h2,h3 {letter-spacing:-.02em;}
[data-testid="stCaptionContainer"] {color:var(--muted);}
[data-testid="stButton"] button {border-radius:6px;min-height:2.6rem;font-weight:600;border-color:#d4d4d4;}
[data-testid="stButton"] button[kind="primary"] {background:var(--navy);border-color:var(--navy);color:#fff;}
[data-testid="stBaseButton-primary"] p {color:#fff !important;}
[data-testid="stButton"] button[kind="primary"]:hover {background:var(--navy-2);border-color:var(--navy-2);}
[data-testid="stButton"] button:disabled {opacity:.55;cursor:not-allowed;}
[data-testid="stButton"] button:focus-visible {outline:3px solid var(--teal);outline-offset:3px;}
a {color:var(--teal-ink);}
.st-key-add_scan button {min-height:3rem;font-size:1.05rem;}
[data-baseweb="input"],[data-baseweb="textarea"],[data-baseweb="select"] > div {background:#fff !important;border-radius:6px !important;border-color:#d4d4d4 !important;}
textarea {font-size:1rem !important;line-height:1.65 !important;color:#171717 !important;}
[data-testid="stExpander"] {background:#fff;border-radius:6px;border-color:var(--line);}
[data-testid="stTabs"] button {font-weight:600;}
.st-key-review_pagination [data-testid="stCaptionContainer"] {text-align:center;}
.st-key-workspace_title h1 {font-size:clamp(2rem,3vw,2.6rem) !important;line-height:1.15 !important;}
.results-title {font-size:1.85rem !important;line-height:1.25;margin:0 !important;padding:0 !important;}
.page-marker {display:inline-block;background:#f5f5f5;border:1px solid #ddd;border-radius:5px;padding:.5rem .75rem;font-size:.95rem;font-weight:600;}
.workspace-badge {display:inline-block;border:1px solid #ddd;border-radius:999px;padding:.2rem .65rem;margin-right:.4rem;font-size:.9rem;font-weight:600;background:#fafafa;color:#333;}
/* Badge tones: yellow = look at this first, red = something failed, teal = done */
.workspace-badge--attention {background:#FFF4D1;border-color:#F2C33D;color:#5C4300;}
.workspace-badge--retry {background:#FDECEC;border-color:#F0A8A8;color:#8F1D1D;}
.workspace-badge--done {background:#E2F8F3;border-color:#8FDCCB;color:#08594B;}
.workspace-badge--pending {background:#fff;border-color:#9AA7C0;color:var(--navy);}
.compare-box {background:#fff;border:1px solid #ddd;border-radius:6px;padding:1rem;line-height:1.8;font-size:1rem;white-space:pre-wrap;overflow-wrap:anywhere;min-height:160px;}
/* Compare mode: red strikethrough = removed, teal underline = added (shape and colour both carry meaning) */
.compare-delete {background:#FDECEC;color:#8F1D1D;text-decoration:line-through;text-decoration-color:#B42318;border-radius:3px;padding:0 .12em;}
.change-snippet {border:1px solid #ddd;border-radius:6px;padding:.8rem 1rem;margin:.6rem 0;line-height:1.8;white-space:pre-wrap;overflow-wrap:anywhere;}
.change-snippet del,.change-snippet ins {margin-right:.2em;}
.compare-add {background:#E2F8F3;color:#08594B;font-weight:650;text-decoration:underline;text-decoration-color:#0CD3B2;text-decoration-thickness:2px;border-radius:3px;padding:0 .12em;}
@media(max-width:900px) {[data-testid="stMainBlockContainer"] {padding:1rem 1rem 3rem;}h1 {font-size:1.8rem !important;}}
@media(max-width:600px) {.st-key-workspace_title h1 {font-size:1.75rem !important;}.results-title {font-size:1.5rem !important;}}
</style>
"""


# Colour tone for each status label, shared with the dashboard table
BADGE_TONES = {
    "Transcribed": "done", "Approved": "done", "Edited": "done",
    "Not transcribed": "neutral", "Transcribing": "pending",
    "Not reviewed": "pending", "Ready for review": "attention",
    "Follow-up": "attention", "High priority": "attention",
    "Review this one first": "attention", "Needs retry": "retry",
}


def apply_theme():
    st.markdown(STYLE, unsafe_allow_html=True)


def badges(*labels):
    tones = BADGE_TONES
    st.markdown(''.join(f'<span class="workspace-badge workspace-badge--{tones.get(label, "default")}">{html.escape(label)}</span>'
                        for label in labels), unsafe_allow_html=True)


def paper_placeholder():
    """Tiny local image: zero extra requests and no empty 'None' table cells."""
    image = Image.new("RGB", (72, 88), "#f3eee2")
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle((17, 8, 57, 79), radius=5, fill="#fffefa", outline="#b8c9bb", width=2)
    for y in (29, 41, 53, 65):
        draw.line((25, y, 49, y), fill="#bdc8bd", width=2)
    draw.rounded_rectangle((25, 16, 44, 20), radius=2, fill="#d5ad7b")
    out = io.BytesIO(); image.save(out, format="PNG")
    return "data:image/png;base64," + base64.b64encode(out.getvalue()).decode("ascii")


def note_crop(image, x, y):
    """A bounded view around a pin, with a crosshair at the actual location."""
    x = max(0, min(int(x), image.width - 1))
    y = max(0, min(int(y), image.height - 1))
    half_w, half_h = min(240, image.width // 2), min(100, image.height // 2)
    left, top = max(0, x - half_w), max(0, y - half_h)
    right, bottom = min(image.width, x + half_w + 1), min(image.height, y + half_h + 1)
    crop = image.crop((left, top, right, bottom)).convert("RGB")
    draw = ImageDraw.Draw(crop)
    cx, cy = x - left, y - top
    draw.ellipse((cx-7, cy-7, cx+7, cy+7), outline="#a34e38", width=3)
    return crop
