import streamlit as st

# local imports
from core.display import (
    AI_STATUS_LABELS,
    INSTRUMENT_LABELS,
    REVIEW_STATUS_LABELS,
)
from core.navigation import DASHBOARD_PAGE
from core.schemas import AIStatus, ReviewStatus, Submission, TeacherReview

# editable review fields (also the TeacherReview field names)
FIELDS = ("transcription", "interpretation", "notes", "flagged")

client = st.session_state.client

# the writing sample is chosen on the Class Dashboard
record_id = st.session_state.get("selected_record_id")

if record_id is None:
    if st.button("← Back to Dashboard", key="back"):
        st.switch_page(DASHBOARD_PAGE)
    st.title("📝 Writing Review")
    st.info("Select a writing sample on the Class Dashboard to review it.")
    st.stop()

submission = client.get_submission(record_id)

# Previous / Next follow the dashboard list this sample was opened from
queue = st.session_state.get("review_queue") or []

if record_id not in queue:
    queue = [s.record_id for s in client.list_submissions()]

position = queue.index(record_id)
prev_id = queue[position - 1] if position > 0 else None
next_id = queue[position + 1] if position < len(queue) - 1 else None


# widget keys include the record_id so each sample keeps its own edits
def field_key(field: str) -> str:
    return f"{field}_{record_id}"


# Last saved review values, or the AI output if no review is saved yet
def saved_values(s: Submission) -> dict:
    return {
        "transcription": (
            s.teacher_transcription
            if s.teacher_transcription is not None
            else s.ai_transcription or ""
        ),
        "interpretation": (
            s.teacher_interpretation
            if s.teacher_interpretation is not None
            else s.ai_interpretation or ""
        ),
        "notes": s.teacher_notes or "",
        "flagged": s.review_status == ReviewStatus.FLAGGED,
    }


saved = saved_values(submission)
current = {
    field: st.session_state.get(field_key(field), saved[field])
    for field in FIELDS
}
has_unsaved_changes = (
    submission.ai_status == AIStatus.COMPLETED and current != saved
)


# Save the current edits and show a confirmation on the next run
def save_review() -> None:
    updated = client.submit_review(record_id, TeacherReview(**current))
    st.session_state.review_saved_message = (
        f"Review saved for Student {updated.student_id} · "
        f"{INSTRUMENT_LABELS[updated.instrument]}. "
        f"Status: {REVIEW_STATUS_LABELS[updated.review_status]}"
    )


# Open another sample, or the dashboard if target is None
def go_to(target: str | None) -> None:
    # clear this sample's widget state so a later visit shows saved values
    for field in FIELDS:
        st.session_state.pop(field_key(field), None)

    if target is None:
        st.switch_page(DASHBOARD_PAGE)

    st.session_state.selected_record_id = target
    st.rerun()


# Ask what to do with unsaved edits before leaving this sample
# The dialog can only be closed with one of its buttons, so the teacher
# always makes an explicit choice.
@st.dialog("Unsaved changes", dismissible=False)
def confirm_leave(target: str | None) -> None:
    st.write(
        "You have unsaved edits for this writing sample. "
        "What would you like to do?"
    )

    if st.button(
        "Save and continue",
        type="primary",
        width="stretch",
        key="dialog_save",
    ):
        del st.session_state.leave_request
        st.session_state.pending_navigation = ("save", target)
        st.rerun()

    if st.button(
        "Discard changes and continue",
        width="stretch",
        key="dialog_discard",
    ):
        del st.session_state.leave_request
        st.session_state.pending_navigation = ("discard", target)
        st.rerun()

    if st.button("Stay on this page", width="stretch", key="dialog_stay"):
        del st.session_state.leave_request
        st.rerun()


# Navigate, asking first if there are unsaved edits
def request_navigation(target: str | None) -> None:
    if has_unsaved_changes:
        # keep the dialog open across reruns until the teacher chooses
        st.session_state.leave_request = {
            "record_id": record_id,
            "target": target,
        }
    else:
        go_to(target)


# finish a navigation the teacher confirmed in the dialog
pending = st.session_state.pop("pending_navigation", None)

if pending:
    action, target = pending

    if action == "save":
        save_review()

    go_to(target)

# top bar: back, position in the list, previous / next
back_col, prev_col, position_col, next_col = st.columns(
    [3, 2, 2, 2],
    vertical_alignment="center",
)

if back_col.button("← Back to Dashboard", key="back"):
    request_navigation(None)

if prev_col.button(
    "← Previous",
    disabled=prev_id is None,
    width="stretch",
    key="previous",
):
    request_navigation(prev_id)

position_col.caption(f"Sample {position + 1} of {len(queue)}")

if next_col.button(
    "Next →",
    disabled=next_id is None,
    width="stretch",
    key="next",
):
    request_navigation(next_id)

leave_request = st.session_state.get("leave_request")

if leave_request and leave_request["record_id"] == record_id:
    confirm_leave(leave_request["target"])

st.title(
    f"📝 Student {submission.student_id} · "
    f"{INSTRUMENT_LABELS[submission.instrument]}"
)
st.caption(
    f"AI status: {AI_STATUS_LABELS[submission.ai_status]} · "
    f"Review status: {REVIEW_STATUS_LABELS[submission.review_status]}"
)

# confirmation from a review saved on the previous run
saved_message = st.session_state.pop("review_saved_message", None)

if saved_message:
    st.success(saved_message)

image_col, review_col = st.columns(2)

# left: handwriting page images
with image_col:
    st.subheader("Handwriting")

    if submission.num_pages == 1:
        st.image(client.get_page_image(record_id, 1), width="stretch")
    else:
        tabs = st.tabs(
            [f"Page {page}" for page in range(1, submission.num_pages + 1)]
        )
        for page, tab in enumerate(tabs, start=1):
            with tab:
                st.image(
                    client.get_page_image(record_id, page),
                    width="stretch",
                )

# right: AI output and teacher review
with review_col:
    st.subheader("AI Output")

    if submission.ai_status != AIStatus.COMPLETED:
        st.info(
            "AI output is not available yet for this writing sample "
            f"({AI_STATUS_LABELS[submission.ai_status]})."
        )
        st.stop()

    st.text_area(
        "Transcription (what the student wrote)",
        value=saved["transcription"],
        height=150,
        key=field_key("transcription"),
    )
    st.text_area(
        "Interpretation (adult-readable meaning)",
        value=saved["interpretation"],
        height=150,
        key=field_key("interpretation"),
    )
    st.text_area(
        "Teacher notes (optional)",
        value=saved["notes"],
        key=field_key("notes"),
    )
    st.checkbox(
        "Flag for follow-up",
        value=saved["flagged"],
        key=field_key("flagged"),
    )

    if has_unsaved_changes:
        st.caption("✏️ You have unsaved changes.")

    save_col, save_next_col = st.columns(2)

    if save_col.button(
        "Save review",
        type="primary",
        width="stretch",
        key="save_review",
    ):
        save_review()
        st.rerun()

    if save_next_col.button(
        "Save and Next →",
        disabled=next_id is None,
        width="stretch",
        key="save_and_next",
    ):
        save_review()
        go_to(next_id)

    if next_id is None:
        st.caption("This is the last writing sample in the list.")

    with st.expander("Original AI Output (Before Teacher Edits)"):
        st.markdown("**Transcription**")
        st.text(submission.ai_transcription)
        st.markdown("**Interpretation**")
        st.text(submission.ai_interpretation)
