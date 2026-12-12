"""Compact, filterable writing list with explicit single-essay actions."""
from collections import Counter
import uuid

import streamlit as st

from core.api_client import APIClientError
from core.display import INSTRUMENT_LABELS, REVIEW_STATUS_LABELS, matches_search
from core.essay_table import essay_table, table_rows
from core.navigation import REVIEW_PAGE, UPLOAD_PAGE
from core.review_priority import HIGH, STANDARD, UNSCORED, LABELS, assess, prioritize

client = st.session_state.client
priority_enabled = True
heading, add = st.columns([4, 1], vertical_alignment="center")
with heading:
    st.title("Writing Workspace")
with add:
    if st.button("＋ Add scan", key="add_scan", type="primary", width="stretch"):
        st.switch_page(UPLOAD_PAGE)

try:
    with st.spinner("Loading writing samples..."):
        submissions = client.list_submissions()
except APIClientError as exc:
    st.error(f"Unable to load submissions. {exc}")
    if st.button("Try again", key="retry_dashboard"):
        st.rerun()
    st.stop()


def remember_filter(widget, stored):
    st.session_state[stored] = st.session_state[widget]
    st.session_state["dashboard_visible"] = 25
    st.session_state.pop("dashboard_anchor", None)
    st.session_state.pop("dashboard_restore", None)
    st.session_state.pop("dashboard_restore_token", None)


def filter_state(widget, stored, default):
    if widget not in st.session_state:
        st.session_state[widget] = st.session_state.get(stored, default)
    return dict(key=widget, on_change=remember_filter, args=(widget, stored))


def clear_filters():
    for widget, stored, value in [
        ("search", "saved_dashboard_search", ""),
        ("dashboard_tasks", "saved_dashboard_tasks", []),
        ("dashboard_statuses", "saved_dashboard_statuses", []),
        ("dashboard_priorities", "saved_dashboard_priorities", []),
    ]:
        st.session_state[widget] = value
        st.session_state[stored] = value
    st.session_state["dashboard_visible"] = 25
    st.session_state.pop("dashboard_anchor", None)
    st.session_state.pop("dashboard_restore", None)
    st.session_state.pop("dashboard_restore_token", None)


# Counts refer to the full class list, so choosing a filter never hides its options.
task_counts = Counter(s.instrument for s in submissions)
status_counts = Counter(s.review_status for s in submissions)
search_col, task_col, status_col, priority_col = st.columns([2, 1, 1, 1])
search = search_col.text_input("Search", placeholder="Student ID or transcription", **filter_state("search", "saved_dashboard_search", ""))
selected_instruments = task_col.multiselect(
    "Writing task", options=list(INSTRUMENT_LABELS), placeholder=f"All tasks ({len(submissions)})",
    format_func=lambda task: f"{INSTRUMENT_LABELS[task]} ({task_counts[task]})",
    **filter_state("dashboard_tasks", "saved_dashboard_tasks", []),
)
selected_review_statuses = status_col.multiselect(
    "Review status", options=list(REVIEW_STATUS_LABELS), placeholder=f"All statuses ({len(submissions)})",
    format_func=lambda status: f"{REVIEW_STATUS_LABELS[status]} ({status_counts[status]})",
    **filter_state("dashboard_statuses", "saved_dashboard_statuses", []),
)
priority_counts = Counter(assess(s).label for s in submissions)
selected_priorities = priority_col.multiselect(
    "Review priority", [HIGH, STANDARD, UNSCORED], placeholder=f"All priorities ({len(submissions)})",
    format_func=lambda label: f"{LABELS[label]} ({priority_counts[label]})",
    help="Classifier guidance: High means review sooner; Standard means not prioritized. Not assessed means no verified score. All writing remains available.",
    **filter_state("dashboard_priorities", "saved_dashboard_priorities", []),
)
filtered = [s for s in submissions if matches_search(s, search)
            and (not selected_instruments or s.instrument in selected_instruments)
            and (not selected_review_statuses or s.review_status in selected_review_statuses)
            and (not selected_priorities or assess(s).label in selected_priorities)]

summary, clear, refresh, sort = st.columns([4, 1, 1, 2], vertical_alignment="center")
order = sort.selectbox(
    "Sort by", ["Student ID", "Review priority"],
    **filter_state("dashboard_sort", "saved_dashboard_sort", "Student ID"),
    format_func=lambda value: "Priority first" if value == "Review priority" else value,
)
if order == "Review priority":
    filtered = prioritize(filtered)
else:
    filtered = sorted(filtered, key=lambda s: (s.student_id, s.instrument, s.record_id))
summary.markdown(f'<h2 class="results-title">Writing samples ({len(filtered)})</h2>', unsafe_allow_html=True)
if search or selected_instruments or selected_review_statuses or selected_priorities:
    clear.button("Clear filters", key="clear_filters", on_click=clear_filters, width="stretch")
if refresh.button("Refresh", width="stretch"):
    if hasattr(client, "invalidate_submissions"):
        client.invalidate_submissions()
    st.rerun()

if not filtered:
    st.info("No writing samples match your search or filters.")
    st.stop()

restore = None
if st.session_state.get("dashboard_restore") and st.session_state.get("dashboard_anchor"):
    token = st.session_state.setdefault("dashboard_restore_token", uuid.uuid4().hex)
    restore = {**st.session_state.dashboard_anchor, "token": token}
result = essay_table(table_rows(filtered, priority_enabled), st.session_state.get("dashboard_visible", 25), restore)
if restore and result.restored and result.restored.get("token") == restore["token"]:
    st.session_state.dashboard_visible = min(len(filtered), max(25, int(result.restored.get("visible", 25))))
    st.session_state.pop("dashboard_restore", None)
    st.session_state.pop("dashboard_restore_token", None)
if result.open:
    st.session_state.pop("dashboard_restore_token", None)
    # Accept only a record in this session's current filtered queue.
    record_id = result.open.get("record_id")
    if record_id in {s.record_id for s in filtered}:
        st.session_state.dashboard_visible = min(len(filtered), max(25, int(result.open.get("visible", 25))))
        st.session_state.dashboard_anchor = dict(result.open)
        st.session_state.review_queue = [s.record_id for s in filtered]
        st.session_state.selected_record_id = record_id
        st.switch_page(REVIEW_PAGE)
