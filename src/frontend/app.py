import streamlit as st
from pathlib import Path

# Local imports
from core.api_client import get_client
from core.theme import BRAND_ASSETS, apply_theme
from core.navigation import (
    DASHBOARD_PAGE,
    REVIEW_PAGE,
    UPLOAD_PAGE,
)

# Page configuration
st.set_page_config(
    page_title="EduTranscribe",
    page_icon=str(BRAND_ASSETS / "logo_mark.png"),
    layout="wide",
    initial_sidebar_state="collapsed",
)

# Brand lockup in the top bar
LOGO_PATH = Path(__file__).resolve().parent / "assets" / "logo_header.png"

if LOGO_PATH.exists():
    st.logo(str(LOGO_PATH), size="large")
else:
    st.warning(f"Logo not found: {LOGO_PATH}")

# Apply existing application theme
apply_theme()

# Create one client per browser session
# This allows mock reviews to persist across pages.
if "client" not in st.session_state:
    st.session_state.client = get_client()


# --------------------------------------------------
# Landing Page
# --------------------------------------------------

landing_page = st.Page(
    "landing_page.py",
    title="Overview",
    default=True,
)


# --------------------------------------------------
# Existing Application Pages
# --------------------------------------------------

dashboard_page = st.Page(
    DASHBOARD_PAGE,
    title="Writing Workspace",
)

review_page = st.Page(
    REVIEW_PAGE,
    title="Writing Review",
)

upload_page = st.Page(
    UPLOAD_PAGE,
    title="Upload Scan",
)

processed_page = st.Page(
    "pages/processed_documents.py",
    title="Processed Documents",
)


# --------------------------------------------------
# Navigation
# --------------------------------------------------

# Landing Page is the default entry point.
# Existing application pages remain available.
# Dashboard actions continue to navigate between pages.
page = st.navigation(
    [
        landing_page,
        dashboard_page,
        review_page,
        upload_page,
        processed_page,
    ],
    position="hidden",
)

page.run()
