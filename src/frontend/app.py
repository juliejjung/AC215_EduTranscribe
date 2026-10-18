import os
import streamlit as st

# local imports
from core.api_client import get_client
from core.navigation import DASHBOARD_PAGE, REVIEW_PAGE

st.set_page_config(
    page_title="Student Writing Review",
    page_icon="✏️",
    layout="wide",
)

# create one client per browser session so mock reviews persist across pages
if "client" not in st.session_state:
    st.session_state.client = get_client()

dashboard_page = st.Page(
    DASHBOARD_PAGE,
    title="Class Dashboard",
    icon="📋",
    default=True,
)
review_page = st.Page(
    REVIEW_PAGE,
    title="Writing Review",
    icon="📝",
)

# hide the default page menu so the sidebar shows only the dashboard;
# Writing Review is opened from a dashboard row with st.switch_page
page = st.navigation([dashboard_page, review_page], position="hidden")

# on Writing Review, leave only through its "Back to Dashboard" button,
# which checks for unsaved edits first
if page is not review_page:
    st.sidebar.page_link(dashboard_page)

if os.environ.get("API_BASE_URL"):
    st.sidebar.caption(f"Backend: {os.environ['API_BASE_URL']}")
else:
    st.sidebar.warning(
        "Mock mode: showing SYNTHETIC data. Reviews are not saved "
        "after the app restarts."
    )

page.run()
