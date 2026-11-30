import os
from core.review_priority import assess, prioritize, HIGH, STANDARD, UNSCORED

import pandas as pd
import streamlit as st

# local imports
from core.api_client import APIClientError
from core.display import (
    AI_STATUS_LABELS,
    INSTRUMENT_LABELS,
    REVIEW_STATUS_LABELS,
    matches_search,
    thumbnail_data_uri,
    truncate,
)
from core.navigation import REVIEW_PAGE
from core.schemas import AIStatus, ReviewStatus

st.title("📋 Class Dashboard")
st.caption("Overview of student writing samples and their review progress.")

priority_enabled = os.getenv("ENABLE_PRIORITY_REVIEW", "false").lower() == "true"
client = st.session_state.client

# Load submissions with API error handling
try:
    submissions = client.list_submissions()
except APIClientError as exc:
    st.error(f"Unable to load submissions. {exc}")
    st.stop()

# Summary metrics
ready_for_review = [
    s
    for s in submissions
    if s.ai_status == AIStatus.COMPLETED
    and s.review_status == ReviewStatus.NOT_REVIEWED
]

reviewed = [
    s
    for s in submissions
    if s.review_status != ReviewStatus.NOT_REVIEWED
]

col1, col2, col3, col4 = st.columns(4)

col1.metric("Writing samples", len(submissions))

col2.metric(
    "AI completed",
    sum(s.ai_status == AIStatus.COMPLETED for s in submissions),
)

col3.metric("Ready for review", len(ready_for_review))
col4.metric("Reviewed", len(reviewed))

if priority_enabled:
    high_count = sum(assess(s).label == HIGH for s in ready_for_review)
    st.caption(f"{high_count} unreviewed samples marked High priority. Priority suggests what to review first; all writing remains available.")
    submissions = prioritize(submissions)

# Search and filters
search_col, task_col, status_col = st.columns([2, 1, 1])

search = search_col.text_input(
    "Search",
    placeholder="Student ID or transcription text",
    key="search",
)

selected_instruments = task_col.multiselect(
    "Writing task",
    options=list(INSTRUMENT_LABELS),
    format_func=INSTRUMENT_LABELS.get,
)

selected_review_statuses = status_col.multiselect(
    "Review status",
    options=list(REVIEW_STATUS_LABELS),
    format_func=REVIEW_STATUS_LABELS.get,
)

selected_priorities = st.multiselect("Review priority", options=[HIGH, STANDARD, UNSCORED]) if priority_enabled else []

filtered = [
    s
    for s in submissions
    if matches_search(s, search)
    and (not selected_priorities or assess(s).label in selected_priorities)
    and (not selected_instruments or s.instrument in selected_instruments)
    and (
        not selected_review_statuses
        or s.review_status in selected_review_statuses
    )
]

if not filtered:
    st.info("No writing samples match your search or filters.")
    st.stop()
    
# Display only the first 25 matching submissions.

# Paginate submissions to avoid rendering the entire dataset.
PAGE_SIZE = 25

total_pages = max(
    1,
    (len(filtered) + PAGE_SIZE - 1) // PAGE_SIZE,
)

page = st.selectbox(
    "Page",
    options=list(range(1, total_pages + 1)),
    format_func=lambda p: f"Page {p} of {total_pages}",
)

start = (page - 1) * PAGE_SIZE
displayed = filtered[start:start + PAGE_SIZE]

st.caption(
    f"Showing {start + 1}-{start + len(displayed)} "
    f"of {len(filtered)} matching submissions"
)


# Cache thumbnails for the current session.
thumbnails = st.session_state.setdefault("thumbnails", {})

# Only fetch thumbnails for the currently displayed page.
# Dashboard performance: do not download full-resolution images.
# Full images remain available on the Writing Review page.
thumbnails = {}


# Build the dashboard table.
# Missing thumbnails display as empty images without caching failures.
table = pd.DataFrame(
    [
        {
            "Handwriting": thumbnails.get(s.record_id),
            "Student ID": s.student_id,
            "Writing task": INSTRUMENT_LABELS[s.instrument],
            "Transcription preview": truncate(s.ai_transcription),
            "Pages": s.num_pages,
            "AI status": AI_STATUS_LABELS[s.ai_status],
            "Review status": REVIEW_STATUS_LABELS[s.review_status],
            **({"Review priority": assess(s).label} if priority_enabled else {}),
        }
        for s in displayed
    ]
)

st.write("Select a row to open its Writing Review.")

# A new key after each selection gives a fresh, unselected table when the
# teacher returns, so the old selection doesn't reopen the review page.
table_version = st.session_state.get("table_version", 0)

event = st.dataframe(
    table,
    hide_index=True,
    width="stretch",
    row_height=64,
    column_config={
        "Handwriting": st.column_config.ImageColumn(width="small"),
        "Student ID": st.column_config.TextColumn(width="small"),
        "Writing task": st.column_config.TextColumn(width="small"),
        "Transcription preview": st.column_config.TextColumn(width="large"),
        "Pages": st.column_config.NumberColumn(width="small"),
    },
    on_select="rerun",
    selection_mode="single-row",
    key=f"submissions_table_{table_version}",
)

# Row positions refer to the original order, even if the table is sorted.
selected_rows = event.selection.rows

if selected_rows:
    st.session_state.review_queue = [
        s.record_id for s in displayed
    ]
    st.session_state.selected_record_id = (
        displayed[selected_rows[0]].record_id
    )
    st.session_state.table_version = table_version + 1

    st.switch_page(REVIEW_PAGE)
