import streamlit as st

# local imports
from core.api_client import get_client
from core.theme import apply_theme
from core.navigation import DASHBOARD_PAGE, REVIEW_PAGE, UPLOAD_PAGE

st.set_page_config(
    page_title="Student Writing Review",
    page_icon="▤",
    layout="wide",
    initial_sidebar_state="collapsed",
)

apply_theme()
# create one client per browser session so mock reviews persist across pages
if "client" not in st.session_state:
    st.session_state.client = get_client()

dashboard_page = st.Page(
    DASHBOARD_PAGE,
    title="Writing Workspace",
    default=True,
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

# Register routes without a sidebar; dashboard actions open the other pages.
page = st.navigation(
    [dashboard_page, review_page, upload_page, processed_page],
    position="hidden",
)

page.run()
