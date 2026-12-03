import os
import streamlit as st
import json
from core.api_client import APIClientError, HttpClient
# local imports
from core.api_client import APIClientError, HttpClient
from core.display import (
    AI_STATUS_LABELS,
    INSTRUMENT_LABELS,
    REVIEW_STATUS_LABELS,
    latest_review_priority,
)
from core.navigation import DASHBOARD_PAGE
from core.schemas import AIStatus, ReviewStatus, Submission, TeacherReview

# Editable review fields (also the TeacherReview field names)
FIELDS = ("transcription", "interpretation", "notes", "flagged")

from core.api_client import get_client

if "client" not in st.session_state:
    st.session_state.client = get_client()

client = st.session_state.client

# The writing sample is chosen on the Class Dashboard
record_id = st.session_state.get("selected_record_id")

if record_id is None:
    if st.button("← Back to Dashboard", key="back"):
        st.switch_page(DASHBOARD_PAGE)
    st.title("📝 Writing Review")
    st.info("Select a writing sample on the Class Dashboard to review it.")
    st.stop()


# Load submission with API error handling
try:
    submission = client.get_submission(record_id)
except APIClientError as exc:
    st.error(f"Unable to load writing sample. {exc}")
    if st.button("← Back to Dashboard", key="load_error_back"):
        st.switch_page(DASHBOARD_PAGE)
    st.stop()


# Previous / Next follow the dashboard list
queue = st.session_state.get("review_queue") or []

if record_id not in queue:
    try:
        queue = [s.record_id for s in client.list_submissions()]
    except APIClientError as exc:
        st.error(f"Unable to load writing sample list. {exc}")
        st.stop()

if record_id not in queue:
    st.error("This writing sample is no longer available in the list.")
    st.stop()

position = queue.index(record_id)
prev_id = queue[position - 1] if position > 0 else None
next_id = queue[position + 1] if position < len(queue) - 1 else None


# Widget keys include record_id so each sample keeps its own edits
def field_key(field: str) -> str:
    return f"{field}_{record_id}"


# Last saved review values, or AI output if no review is saved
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


# Save edits; return True only when the backend confirms success
def save_review() -> bool:
    try:
        updated = client.submit_review(
            record_id,
            TeacherReview(**current),
        )
    except APIClientError as exc:
        st.error(f"Review was not saved. {exc}")
        return False

    st.session_state.review_saved_message = (
        f"Review saved for Student {updated.student_id} · "
        f"{INSTRUMENT_LABELS[updated.instrument]}. "
        f"Status: {REVIEW_STATUS_LABELS[updated.review_status]}"
    )
    return True


# Open another sample, or return to Dashboard
def go_to(target: str | None) -> None:
    # Clear widget state only when leaving the sample
    for field in FIELDS:
        st.session_state.pop(field_key(field), None)

    if target is None:
        st.switch_page(DASHBOARD_PAGE)

    st.session_state.selected_record_id = target
    st.rerun()


# Ask what to do with unsaved edits before leaving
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
        st.session_state.pop("leave_request", None)
        st.session_state.pending_navigation = ("save", target)
        st.rerun()

    if st.button(
        "Discard changes and continue",
        width="stretch",
        key="dialog_discard",
    ):
        st.session_state.pop("leave_request", None)
        st.session_state.pending_navigation = ("discard", target)
        st.rerun()

    if st.button(
        "Stay on this page",
        width="stretch",
        key="dialog_stay",
    ):
        st.session_state.pop("leave_request", None)
        st.rerun()


# Navigate, asking first if there are unsaved edits
def request_navigation(target: str | None) -> None:
    if has_unsaved_changes:
        st.session_state.leave_request = {
            "record_id": record_id,
            "target": target,
        }
    else:
        go_to(target)


# Finish navigation confirmed in the dialog
pending = st.session_state.pop("pending_navigation", None)

if pending:
    action, target = pending

    if action == "save":
        # Never navigate if saving fails
        if save_review():
            go_to(target)
    elif action == "discard":
        go_to(target)


# Top navigation bar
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

# Show confirmation from a previously saved review
saved_message = st.session_state.pop("review_saved_message", None)

if saved_message:
    st.success(saved_message)


image_col, review_col = st.columns(2)

# Left: handwriting images
with image_col:
    st.subheader("Handwriting")

    if submission.num_pages == 1:
        try:
            image = client.get_page_image(record_id, 1)
            st.image(image, width="stretch")
        except APIClientError as exc:
            st.warning(f"Unable to load handwriting image. {exc}")

    else:
        tabs = st.tabs(
            [f"Page {page}" for page in range(1, submission.num_pages + 1)]
        )

        for page, tab in enumerate(tabs, start=1):
            with tab:
                try:
                    image = client.get_page_image(record_id, page)
                    st.image(image, width="stretch")
                except APIClientError as exc:
                    st.warning(
                        f"Unable to load page {page}. {exc}"
                    )


# Right: AI output and teacher review

with review_col:
    st.subheader("AI Output")

    # Preserve the existing frontend review-priority display.
    if os.getenv("ENABLE_PRIORITY_REVIEW", "false").lower() == "true":
        from core import review_priority as frontend_priority

        assessment = frontend_priority.assess(submission)

        st.caption(
            f"Review priority: {assessment.label}"
        )

    # Show the Milestone 4 V5 review-priority assessment.
    if isinstance(client, HttpClient):
        st.markdown("#### AI Review Priority")

        try:
            ocr_runs = client.get_ocr_runs(record_id)

            # The backend returns OCR history newest first.
            # Do not reuse an older score for a newer run.
            latest_run = ocr_runs[0] if ocr_runs else None

            if latest_run is None:
                st.caption("Priority not assessed: no OCR runs found.")

            elif latest_run.get("status") != "completed":
                st.caption(
                    "Priority not assessed: latest OCR run "
                    "is not completed."
                )

            else:
                raw = latest_run.get("priority_assessment_json")

                if isinstance(raw, str):
                    try:
                        assessment = json.loads(raw)
                    except json.JSONDecodeError:
                        assessment = None
                elif isinstance(raw, dict):
                    assessment = raw
                else:
                    assessment = None

                if not isinstance(assessment, dict):
                    st.caption(
                        "Priority not assessed: no V5 classifier "
                        "result is available for this run."
                    )

                elif assessment.get("status") == "scored":
                    score = assessment.get("score")
                    threshold = assessment.get("threshold", 0.5)

                    if score is None:
                        st.caption("Priority score unavailable.")
                    else:
                        score = float(score)
                        threshold = float(threshold)

                        if score >= threshold:
                            st.warning("Priority review recommended")
                        else:
                            st.info("Not prioritized by classifier")

                        st.metric(
                            "Review-priority score",
                            f"{score:.3f}",
                        )

                        st.caption(
                            f"Model: {assessment.get('model_id', 'Unknown')}"
                        )

                        st.caption(
                            "Advisory recommendation only. "
                            "All writing samples remain eligible "
                            "for teacher review."
                        )

                else:
                    reason = assessment.get(
                        "reason", "No reason provided"
                    )
                    st.caption(f"Priority not assessed: {reason}")

        except APIClientError:
            st.caption("Review priority is currently unavailable.")

    # Allow OCR only when explicitly enabled.
    ocr_enabled = (
        isinstance(client, HttpClient)
        and os.getenv("ENABLE_OCR_ACTION", "false").lower() == "true"
    )

    if ocr_enabled and submission.ai_status != AIStatus.COMPLETED:
        if st.button(
            "Run OCR",
            type="primary",
            key=f"run_ocr_{record_id}",
        ):
            try:
                with st.spinner("Transcribing handwriting..."):
                    client.transcribe_document(record_id)

                # Clear old review fields before refreshing.
                for field in FIELDS:
                    st.session_state.pop(field_key(field), None)

                st.rerun()

            except APIClientError as exc:
                st.error(f"OCR transcription failed. {exc}")

    if submission.ai_status != AIStatus.COMPLETED:
        st.info(
            "AI output is not available yet for this writing sample "
            f"({AI_STATUS_LABELS[submission.ai_status]})."
        )
        st.stop()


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
        if save_review():
            st.rerun()

    if save_next_col.button(
        "Save and Next →",
        disabled=next_id is None,
        width="stretch",
        key="save_and_next",
    ):
        if save_review():
            go_to(next_id)

    if next_id is None:
        st.caption("This is the last writing sample in the list.")

    with st.expander("Original AI Output (Before Teacher Edits)"):
        st.markdown("**Transcription**")
        st.text(submission.ai_transcription)
        st.markdown("**Interpretation**")
        st.text(submission.ai_interpretation)
