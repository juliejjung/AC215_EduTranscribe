import os
import html
from io import BytesIO

import streamlit as st
import json
from PIL import Image, ImageDraw
from streamlit_image_coordinates import streamlit_image_coordinates
from core.api_client import APIClientError, HttpClient, get_client
from core.display import (
    AI_STATUS_LABELS,
    INSTRUMENT_LABELS,
    REVIEW_STATUS_LABELS,
    latest_review_priority,
)
from core.navigation import DASHBOARD_PAGE
from core.schemas import AIStatus, ReviewStatus, Submission, TeacherReview
from core.text_comparison import compare_texts


# Editable review fields
FIELDS = ("transcription", "interpretation", "notes", "flagged")


if "client" not in st.session_state:
    st.session_state.client = get_client()

# ------------------------------------------------------------
# Text comparison
# ------------------------------------------------------------

def render_comparison(original: str, revised: str, title: str) -> None:
    """Render a compact side-by-side word-level comparison."""
    result = compare_texts(original or "", revised or "")
    counts = result["counts"]

    st.markdown(f"**{title}**")

    old_html = []
    new_html = []

    for segment in result["segments"]:
        tag = segment["type"]
        old = html.escape(segment["original"])
        new = html.escape(segment["revised"])

        if tag == "equal":
            old_html.append(old)
            new_html.append(new)

        elif tag in ("replace", "delete"):
            if old:
                old_html.append(
                    f'<span style="background:#fee2e2;color:#991b1b;">{old}</span>'
                )
            if new:
                new_html.append(
                    f'<span style="background:#dcfce7;color:#166534;">{new}</span>'
                )

        elif tag == "insert":
            new_html.append(
                f'<span style="background:#dcfce7;color:#166534;">{new}</span>'
            )

    box_style = (
        "padding:6px;"
        "border:1px solid #ddd;"
        "border-radius:6px;"
        "min-height:52px;"
        "white-space:pre-wrap;"
        "font-size:13px;"
        "line-height:1.35;"
        "overflow-wrap:anywhere;"
    )

    old_col, new_col = st.columns(2)

    with old_col:
        st.caption("AI Original")
        st.markdown(
            f'<div style="{box_style}">{"".join(old_html)}</div>',
            unsafe_allow_html=True,
        )

    with new_col:
        st.caption("Teacher Revised")
        st.markdown(
            f'<div style="{box_style}">{"".join(new_html)}</div>',
            unsafe_allow_html=True,
        )

    st.caption(
        f"Corrected: {counts['corrected']}  ·  "
        f"Added: {counts['added']}  ·  "
        f"Deleted: {counts['deleted']}"
    )


# ------------------------------------------------------------
# Image annotation helpers
# ------------------------------------------------------------

def annotation_session_key(record_id: str, page: int, suffix: str) -> str:
    return f"{suffix}_{record_id}_{page}"


def load_image_annotations(record_id: str, page: int) -> list[dict]:
    """Load persisted annotations from the configured client."""
    annotations = client.list_image_annotations(
        record_id,
        page,
    )

    return annotations


# ------------------------------------------------------------
# Add handwriting note dialog
# ------------------------------------------------------------

@st.dialog("Add handwriting note")
def add_handwriting_note_dialog(
    record_id: str,
    page: int,
    x: int,
    y: int,
) -> None:
    """Save a new note at a clicked image coordinate."""

    st.caption(f"Page {page} · Image location ({x}, {y})")

    note_key = f"dialog_new_note_{record_id}_{page}"

    note = st.text_area(
        "Comment",
        key=note_key,
        placeholder="Write a comment about this part of the student's handwriting...",
    )

    save_col, cancel_col = st.columns(2)

    if save_col.button(
        "Save note",
        type="primary",
        key=f"dialog_save_new_note_{record_id}_{page}",
        width="stretch",
    ):
        if not note.strip():
            st.warning("Please enter a note.")
            return

        try:
            client.create_image_annotation(
                record_id=record_id,
                page_number=page,
                x=x,
                y=y,
                note=note.strip(),
            )

        except APIClientError as exc:
            st.error(f"Unable to save note. {exc}")
            return

        except (ValueError, KeyError) as exc:
            st.error(f"Unable to save note. {exc}")
            return

        st.session_state.pop(note_key, None)
        st.session_state.pop(
            f"pending_image_annotation_{record_id}_{page}",
            None,
        )

        st.success("Note saved.")
        st.rerun()

    if cancel_col.button(
        "Cancel",
        key=f"dialog_cancel_new_note_{record_id}_{page}",
        width="stretch",
    ):
        st.session_state.pop(note_key, None)
        st.session_state.pop(
            f"pending_image_annotation_{record_id}_{page}",
            None,
        )
        st.rerun()


# ------------------------------------------------------------
# Edit / delete handwriting note dialog
# ------------------------------------------------------------

@st.dialog("Handwriting note")
def edit_handwriting_note_dialog(
    record_id: str,
    page: int,
    annotation_id: str,
) -> None:
    """View, edit, or delete a persisted image annotation."""

    try:
        annotations = load_image_annotations(record_id, page)

    except APIClientError as exc:
        st.error(f"Unable to load note. {exc}")
        return

    annotation = next(
        (
            item for item in annotations
            if item.get("annotation_id") == annotation_id
        ),
        None,
    )

    if annotation is None:
        st.info("This annotation is no longer available.")

        if st.button(
            "Close",
            key=f"dialog_missing_close_{record_id}_{page}",
        ):
            st.rerun()

        return

    st.caption(
        f"Page {page} · "
        f"Image location ({annotation['x']}, {annotation['y']})"
    )

    note_key = f"dialog_edit_note_{record_id}_{page}_{annotation_id}"

    edited_note = st.text_area(
        "Comment",
        value=annotation["note"],
        key=note_key,
    )

    save_col, delete_col, close_col = st.columns(3)

    if save_col.button(
        "Save changes",
        type="primary",
        key=f"dialog_update_note_{record_id}_{page}_{annotation_id}",
        width="stretch",
    ):
        if not edited_note.strip():
            st.warning("A saved note cannot be empty.")
            return

        try:
            client.update_image_annotation(
                annotation_id=annotation_id,
                note=edited_note.strip(),
            )

        except APIClientError as exc:
            st.error(f"Unable to update note. {exc}")
            return

        except (ValueError, KeyError) as exc:
            st.error(f"Unable to update note. {exc}")
            return

        st.session_state.pop(note_key, None)
        st.session_state.pop(
            f"selected_image_annotation_{record_id}_{page}",
            None,
        )

        st.success("Note updated.")
        st.rerun()

    if delete_col.button(
        "Delete pin",
        key=f"dialog_delete_note_{record_id}_{page}_{annotation_id}",
        width="stretch",
    ):
        try:
            deleted = client.delete_image_annotation(annotation_id)

            if not deleted:
                st.warning("The note could not be deleted.")
                return

        except APIClientError as exc:
            st.error(f"Unable to delete note. {exc}")
            return

        except (ValueError, KeyError) as exc:
            st.error(f"Unable to delete note. {exc}")
            return

        st.session_state.pop(note_key, None)
        st.session_state.pop(
            f"selected_image_annotation_{record_id}_{page}",
            None,
        )

        st.success("Note deleted.")
        st.rerun()

    if close_col.button(
        "Close",
        key=f"dialog_close_note_{record_id}_{page}_{annotation_id}",
        width="stretch",
    ):
        st.session_state.pop(note_key, None)
        st.session_state.pop(
            f"selected_image_annotation_{record_id}_{page}",
            None,
        )
        st.rerun()


# ------------------------------------------------------------
# Clickable handwriting page
# ------------------------------------------------------------

def render_clickable_page(page: int) -> None:
    """Display a handwriting page with persistent clickable annotations."""

    try:
        image_bytes = client.get_page_image(record_id, page)
        original_image = Image.open(
            BytesIO(image_bytes)
        ).convert("RGB")

        pending_key = annotation_session_key(
            record_id, page, "pending_image_annotation"
        )

        selected_key = annotation_session_key(
            record_id, page, "selected_image_annotation"
        )

        version_key = annotation_session_key(
            record_id, page, "image_click_widget_version"
        )

        if version_key not in st.session_state:
            st.session_state[version_key] = 0

        # Always retrieve persisted annotations.
        annotations = load_image_annotations(record_id, page)

        # Draw numbered pins directly on the handwriting image.
        display_image = original_image.copy()
        draw = ImageDraw.Draw(display_image)

        radius = max(
            13,
            round(min(original_image.size) * 0.014),
        )

        for number, annotation in enumerate(annotations, start=1):
            x = int(annotation["x"])
            y = int(annotation["y"])

            draw.ellipse(
                (
                    x - radius,
                    y - radius,
                    x + radius,
                    y + radius,
                ),
                fill="#E53935",
                outline="white",
                width=max(2, radius // 5),
            )

            draw.text(
                (x, y),
                str(number),
                fill="white",
                anchor="mm",
                stroke_width=1,
                stroke_fill="#8B0000",
            )

        st.caption(
            f"Page {page} · Click the page to add a pin, "
            "or click a numbered pin to open its note."
        )

        result = streamlit_image_coordinates(
            display_image,
            width=min(450, display_image.width),
            key=(
                f"annotation_image_{record_id}_{page}_"
                f"{st.session_state[version_key]}"
            ),
        )

        if (
            result is not None
            and result.get("x") is not None
            and result.get("y") is not None
        ):
            shown_width = result.get("width") or display_image.width
            shown_height = result.get("height") or display_image.height

            click_x = int(round(
                float(result["x"])
                * original_image.width
                / shown_width
            ))

            click_y = int(round(
                float(result["y"])
                * original_image.height
                / shown_height
            ))

            click_x = max(
                0,
                min(click_x, original_image.width - 1),
            )

            click_y = max(
                0,
                min(click_y, original_image.height - 1),
            )

            # Determine whether the click is near an existing pin.
            hit_annotation = None
            hit_radius = max(26, radius * 2)

            for annotation in annotations:
                dx = click_x - int(annotation["x"])
                dy = click_y - int(annotation["y"])

                if dx * dx + dy * dy <= hit_radius * hit_radius:
                    hit_annotation = annotation
                    break

            if hit_annotation is not None:
                st.session_state[selected_key] = (
                    hit_annotation["annotation_id"]
                )

                st.session_state.pop(pending_key, None)

            else:
                st.session_state[pending_key] = {
                    "x": click_x,
                    "y": click_y,
                }

                st.session_state.pop(selected_key, None)

            # Remount the image widget so the same location
            # can be clicked again.
            st.session_state[version_key] += 1
            st.rerun()

        # Add note dialog.
        pending = st.session_state.get(pending_key)

        if pending is not None:
            add_handwriting_note_dialog(
                record_id,
                page,
                int(pending["x"]),
                int(pending["y"]),
            )

        # Edit existing note dialog.
        selected_annotation_id = st.session_state.get(selected_key)

        if selected_annotation_id is not None:
            edit_handwriting_note_dialog(
                record_id,
                page,
                str(selected_annotation_id),
            )

        # List saved notes below the image.
        if annotations:
            with st.expander(
                f"Page {page} notes ({len(annotations)})"
            ):
                for number, annotation in enumerate(
                    annotations,
                    start=1,
                ):
                    st.markdown(
                        f"**Pin {number}** · "
                        f"({annotation['x']}, {annotation['y']})"
                    )

                    st.write(annotation["note"])

    except APIClientError as exc:
        st.warning(f"Unable to load page or annotations. {exc}")

    except Exception as exc:
        st.error(f"Unable to display handwriting image: {exc}")


# ------------------------------------------------------------
# Initialize page
# ------------------------------------------------------------

client = st.session_state.client

record_id = st.session_state.get("selected_record_id")

if record_id is None:
    if st.button("← Back to Dashboard", key="back"):
        st.switch_page(DASHBOARD_PAGE)

    st.title("📝 Writing Review")
    st.info("Select a writing sample on the Class Dashboard to review it.")
    st.stop()


# ------------------------------------------------------------
# Load submission
# ------------------------------------------------------------

try:
    submission = client.get_submission(record_id)

except APIClientError as exc:
    st.error(f"Unable to load writing sample. {exc}")

    if st.button("← Back to Dashboard", key="load_error_back"):
        st.switch_page(DASHBOARD_PAGE)

    st.stop()


# ------------------------------------------------------------
# Previous / Next navigation
# ------------------------------------------------------------

queue = st.session_state.get("review_queue") or []

if record_id not in queue:
    try:
        queue = [
            s.record_id
            for s in client.list_submissions()
        ]

    except APIClientError as exc:
        st.error(f"Unable to load writing sample list. {exc}")
        st.stop()

if record_id not in queue:
    st.error("This writing sample is no longer available in the list.")
    st.stop()


position = queue.index(record_id)

prev_id = queue[position - 1] if position > 0 else None

next_id = (
    queue[position + 1]
    if position < len(queue) - 1
    else None
)


def field_key(field: str) -> str:
    return f"{field}_{record_id}"


# ------------------------------------------------------------
# Saved review values
# ------------------------------------------------------------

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
    field: st.session_state.get(
        field_key(field),
        saved[field],
    )
    for field in FIELDS
}

has_unsaved_changes = (
    submission.ai_status == AIStatus.COMPLETED
    and current != saved
)


# ------------------------------------------------------------
# Save review
# ------------------------------------------------------------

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


# ------------------------------------------------------------
# Navigation
# ------------------------------------------------------------

def go_to(target: str | None) -> None:
    for field in FIELDS:
        st.session_state.pop(field_key(field), None)

    if target is None:
        st.switch_page(DASHBOARD_PAGE)

    st.session_state.selected_record_id = target
    st.rerun()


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


def request_navigation(target: str | None) -> None:
    if has_unsaved_changes:
        st.session_state.leave_request = {
            "record_id": record_id,
            "target": target,
        }
    else:
        go_to(target)


pending = st.session_state.pop("pending_navigation", None)

if pending:
    action, target = pending

    if action == "save":
        if save_review():
            go_to(target)

    elif action == "discard":
        go_to(target)


# ------------------------------------------------------------
# Top navigation bar
# ------------------------------------------------------------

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


# ------------------------------------------------------------
# Page header
# ------------------------------------------------------------

st.title(
    f"📝 Student {submission.student_id} · "
    f"{INSTRUMENT_LABELS[submission.instrument]}"
)

st.caption(
    f"AI status: {AI_STATUS_LABELS[submission.ai_status]} · "
    f"Review status: {REVIEW_STATUS_LABELS[submission.review_status]}"
)

saved_message = st.session_state.pop("review_saved_message", None)

if saved_message:
    st.success(saved_message)


# ------------------------------------------------------------
# Main two-column layout
# ------------------------------------------------------------

image_col, review_col = st.columns(2)


# ------------------------------------------------------------
# Left: Handwriting with click detection
# ------------------------------------------------------------

with image_col:
    st.subheader("Handwriting")

    if submission.num_pages == 1:
        render_clickable_page(1)

    else:
        tabs = st.tabs(
            [
                f"Page {page}"
                for page in range(1, submission.num_pages + 1)
            ]
        )

        for page, tab in enumerate(tabs, start=1):
            with tab:
                render_clickable_page(page)


# ------------------------------------------------------------
# Right: AI output and teacher review
# ------------------------------------------------------------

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
            "Run OCR again"
            if submission.ai_status == AIStatus.COMPLETED
            else "Run OCR",
            type="primary",
            key=f"run_ocr_{record_id}",
        ):
            try:
                with st.spinner("Transcribing handwriting..."):
                    receipt = client.transcribe_document(record_id)

                st.session_state[f"ocr_receipt_{record_id}"] = receipt

                for field in FIELDS:
                    st.session_state.pop(field_key(field), None)

                st.rerun()

            except APIClientError as exc:
                st.error(f"OCR transcription failed. {exc}")

        if has_unsaved_changes:
            st.caption("Save your edits before running OCR again.")

    receipt = st.session_state.get(f"ocr_receipt_{record_id}")

    if receipt:
        memory = receipt.get("memory", {})

        if memory.get("enabled"):
            count = memory.get("retrieved_review_count", 0)
            st.caption(
                f"This OCR request used {count} saved teacher feedback example(s)."
            )
        else:
            st.caption("Teacher feedback memory was off for this OCR request.")

        with st.expander("Last OCR request details"):
            result = receipt.get("ocr_result", {})
            st.write(
                "Prompt version:",
                result.get("prompt_version") or "Not reported",
            )
            st.write(
                "Model:",
                result.get("model") or "Not reported",
            )
            st.write("Run:", receipt.get("run_id"))

    if submission.ai_status != AIStatus.COMPLETED:
        st.info(
            "AI output is not available yet for this writing sample "
            f"({AI_STATUS_LABELS[submission.ai_status]})."
        )
        st.stop()

    review_mode = st.segmented_control(
        "Review mode",
        options=["Edit", "Compare"],
        default="Edit",
        key=f"review_mode_{record_id}",
        label_visibility="collapsed",
        width="stretch",
    )

    if review_mode == "Compare":
        render_comparison(
            submission.ai_transcription or "",
            current["transcription"],
            "Verbatim Transcription",
        )

        st.divider()

        render_comparison(
            submission.ai_interpretation or "",
            current["interpretation"],
            "Adult-readable Interpretation",
        )

    else:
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


# ------------------------------------------------------------
# Document chat
# ------------------------------------------------------------

if (
    isinstance(client, HttpClient)
    and os.getenv("ENABLE_CHAT_MEMORY", "false").lower() == "true"
):
    from core.document_chat import render_document_chat

    render_document_chat(
        client,
        record_id,
        has_unsaved_changes,
    )
