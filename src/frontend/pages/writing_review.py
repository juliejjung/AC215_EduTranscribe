import os
import html
from io import BytesIO

import streamlit as st
from PIL import Image
from core.image_viewer import image_viewer
from core.document_files import scan_bundle, document_file_links
from core.handwriting_marks import display_annotation, mark_note, STICKERS
from core.review_save_state import review_save_state
from core.api_client import APIClientError, HttpClient, get_client
from core.display import (
    AI_STATUS_LABELS,
    INSTRUMENT_LABELS,
    REVIEW_STATUS_LABELS,
)
from core.navigation import DASHBOARD_PAGE
from core.schemas import AIStatus, ReviewStatus, Submission, TeacherReview
from core.text_comparison import change_hunks
from core.theme import badges, note_crop
from core.review_priority import assess, LABELS
from core.ocr_workflow import collect_ocr, job_key, show_ocr_progress, start_ocr


# Editable review fields
FIELDS = ("transcription", "interpretation", "notes", "flagged")


if "client" not in st.session_state:
    st.session_state.client = get_client()

# ------------------------------------------------------------
# Text comparison
# ------------------------------------------------------------

def render_changes(original: str, revised: str) -> None:
    hunks = change_hunks(original, revised)
    if not hunks:
        st.caption("No text changes.")
        return
    for hunk in hunks:
        parts = ["… " if hunk["leading"] else ""]
        for segment in hunk["segments"]:
            old, new = html.escape(segment["original"]), html.escape(segment["revised"])
            if segment["type"] == "equal":
                parts.append(old)
            else:
                if old:
                    parts.append(f'<del class="compare-delete">{old}</del>')
                if new:
                    parts.append(f'<ins class="compare-add">{new}</ins>')
        parts.append(" …" if hunk["trailing"] else "")
        st.markdown('<div class="change-snippet">' + ''.join(parts) + '</div>', unsafe_allow_html=True)


@st.dialog("View changes", width="large")
def view_changes(original_transcription, revised_transcription, original_readable, revised_readable):
    st.caption("Crossed out: AI original · Underlined: your changes")
    changed_tab = "Transcription" if original_transcription != revised_transcription else "Readable version"
    transcription, readable = st.tabs(["Transcription", "Readable version"], default=changed_tab)
    with transcription:
        render_changes(original_transcription, revised_transcription)
    with readable:
        render_changes(original_readable, revised_readable)
    if st.button("Close", key="close_changes"):
        st.rerun()


@st.dialog("All pages", width="large")
def all_pages_dialog(record_id, task, num_pages, current_page):
    st.caption(f"{task} · {num_pages} page{'s' if num_pages != 1 else ''}")
    cache_key = (record_id, num_pages)
    cached = st.session_state.get("scan_export")
    try:
        if not cached or cached["key"] != cache_key:
            st.session_state.pop("scan_export", None)
            with st.spinner("Preparing pages…"):
                cached = {"key": cache_key, **scan_bundle(client, record_id, num_pages)}
            st.session_state.scan_export = cached
    except (APIClientError, OSError, ValueError) as exc:
        st.error(f"Unable to open all pages. {exc}")
        st.button("Retry loading pages", key="retry_all_pages")
        return
    document_file_links(cached["pdf"], f"{record_id}_scan.pdf", key=f"pdf_links_{record_id}")
    columns = min(3, num_pages)
    for start in range(0, num_pages, columns):
        for offset, col in enumerate(st.columns(columns)):
            index = start + offset
            if index >= num_pages:
                break
            page = index + 1
            with col.container(border=True, horizontal_alignment="center"):
                st.image(cached["thumbnails"][index], caption=f"Page {page} of {num_pages}", width=240)
                if st.button("Review this page" if page != current_page else "Current page",
                             key=f"choose_page_{record_id}_{page}", width="stretch"):
                    st.session_state.handwriting_page_request = (record_id, page)
                    st.rerun()
    if st.button("Close all pages", key="close_all_pages"):
        st.rerun()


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


def show_note_location(record_id: str, page: int, x: int, y: int) -> None:
    """Show the referenced handwriting, rather than asking teachers to read pixels."""
    try:
        image = Image.open(BytesIO(client.get_page_image(record_id, page))).convert("RGB")
        st.image(note_crop(image, x, y), caption=f"Page {page} · Your note points here", width="stretch")
    except (APIClientError, OSError):
        st.caption(f"Page {page} · Preview unavailable; your note can still be saved.")


# ------------------------------------------------------------
# Add handwriting note dialog
# ------------------------------------------------------------

def dismiss_handwriting_note():
    for key in list(st.session_state):
        if key.startswith(("pending_image_annotation_", "selected_image_annotation_")):
            st.session_state.pop(key, None)


@st.dialog("Add handwriting note", on_dismiss=dismiss_handwriting_note)
def add_handwriting_note_dialog(
    record_id: str,
    page: int,
    x: int,
    y: int,
) -> None:
    """Save a new note at a clicked image coordinate."""

    show_note_location(record_id, page, x, y)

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

        st.session_state["annotation_message"] = "Note saved."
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

@st.dialog("Handwriting note", on_dismiss=dismiss_handwriting_note)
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

    show_note_location(record_id, page, annotation["x"], annotation["y"])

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

        st.session_state["annotation_message"] = "Note updated."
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

        st.session_state["annotation_message"] = "Note deleted."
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

def apply_mark_action(record_id, page, action, annotations, size, undo_key):
    """Persist tools through the existing annotation API; IDs stay page-scoped."""
    kind = action["action"]
    if kind == "erase":
        target = next((a for a in annotations if a["annotation_id"] == action.get("annotation_id")), None)
        if target is None:
            if action.get("erasing"):
                st.session_state[undo_key] = action["erasing"]
            return  # A retried deletion may already have completed.
        action["erasing"] = dict(target)
        if not client.delete_image_annotation(target["annotation_id"]):
            raise ValueError("Mark could not be erased.")
        st.session_state[undo_key] = dict(target)
        return
    if kind == "undo":
        erased = st.session_state.get(undo_key)
        if erased:
            # A retry after an ambiguous response must not create a second copy.
            if not any(a["annotation_id"] not in action.get("existing_ids", [])
                       and all(a[k] == erased[k] for k in ("x", "y", "note")) for a in annotations):
                client.create_image_annotation(record_id=record_id, page_number=page,
                                               x=erased["x"], y=erased["y"], note=erased["note"])
            st.session_state.pop(undo_key, None)
        return
    if kind in {"pen", "box"}:
        note = mark_note(kind, action["points"], *size)
        x, y = action["points"][0]
    elif kind == "sticker" and action.get("note") in STICKERS:
        x, y, note = action["x"], action["y"], action["note"]
    else:
        raise ValueError("Choose a valid annotation tool.")
    if not (0 <= x < size[0] and 0 <= y < size[1]):
        raise ValueError("Mark must stay on the writing page.")
    if any(a["annotation_id"] not in action.get("existing_ids", [])
           and a["x"] == round(x) and a["y"] == round(y) and a["note"] == note for a in annotations):
        return
    client.create_image_annotation(record_id=record_id, page_number=page,
                                   x=round(x), y=round(y), note=note)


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

        # Always retrieve persisted annotations.
        annotations = load_image_annotations(record_id, page)

        shown = [display_annotation(a, original_image.width, original_image.height) for a in annotations]
        undo_key = annotation_session_key(record_id, page, "erased_annotation")
        action_key = annotation_session_key(record_id, page, "pending_mark")
        result = image_viewer(
            original_image, key=f"handwriting_viewer_{record_id}_{page}",
            annotations=shown, can_undo=bool(st.session_state.get(undo_key)),
            pending=bool(st.session_state.get(action_key)),
            filename=f"{record_id}_page_{page}.png",
            focus=st.session_state.get(annotation_session_key(record_id, page, "focus_note")),
        )
        if result is not None:
            event_id = result.get("event_id")
            handled_key = annotation_session_key(record_id, page, "handled_mark_event")
            if event_id and event_id == st.session_state.get(handled_key):
                result = None
            elif event_id:
                st.session_state[handled_key] = event_id
        if result is not None:
            if result.get("action", "comment") != "comment":
                st.session_state[action_key] = {**result, "existing_ids": [a["annotation_id"] for a in annotations]}
            else:
                click_x, click_y = int(result["x"]), int(result["y"])
                hit = next((a for a in shown if a["annotation_id"] == result.get("annotation_id")), None)
                # Support older click components and existing numbered note pins.
                if hit is None:
                    hit = next((a for a in shown if a["kind"] in {"comment", "sticker"}
                                and (a["x"]-click_x)**2+(a["y"]-click_y)**2 <= 26**2), None)
                if hit is not None:
                    st.session_state[selected_key] = hit["annotation_id"]
                    st.session_state.pop(pending_key, None)
                else:
                    st.session_state[pending_key] = {"x": click_x, "y": click_y}
                    st.session_state.pop(selected_key, None)
                st.rerun()

        action = st.session_state.get(action_key)
        if action:
            retry = not action.get("failed")
            if action.get("failed"):
                st.warning("This mark was not saved. Your review edits are still here.")
                if action.get("error"):
                    st.caption(action["error"])
                retry_col, discard_col = st.columns(2)
                retry = retry_col.button("Retry mark", key=f"retry_{action_key}")
                if discard_col.button("Discard mark", key=f"discard_{action_key}"):
                    st.session_state.pop(action_key, None)
                    st.rerun()
            if retry:
                try:
                    apply_mark_action(record_id, page, action, annotations, original_image.size, undo_key)
                except (APIClientError, ValueError, KeyError, TypeError) as exc:
                    action["failed"] = True
                    action["error"] = str(exc)
                    st.session_state[action_key] = action
                    st.rerun()
                else:
                    st.session_state.pop(action_key, None)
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

        # A content-based index can bring any saved comment back into view.
        if annotations:
            with st.expander(f"Page {page} notes ({len(annotations)})"):
                comment_number = 0
                for annotation in shown:
                    if annotation["kind"] == "comment":
                        comment_number += 1
                        preview = annotation["note"].replace("\n", " ")
                        if len(preview) > 110:
                            preview = preview[:107] + "…"
                        if st.button(f"Comment {comment_number} · {preview}",
                                     key=f"locate_note_{annotation['annotation_id']}", width="stretch",
                                     help="Show this comment and its marked location on the writing page"):
                            st.session_state[annotation_session_key(record_id, page, "focus_note")] = {
                                "annotation_id": annotation["annotation_id"], "token": os.urandom(8).hex(),
                            }
                            st.rerun()
                    else:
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
    if st.button("← Back to Writing Workspace", key="back"):
        st.switch_page(DASHBOARD_PAGE)

    st.title("Writing Review")
    st.info("Select a writing sample on the Writing Workspace to review it.")
    st.stop()


# ------------------------------------------------------------
# Load submission
# ------------------------------------------------------------

if st.session_state.get(job_key(record_id)):
    collect_ocr(client, record_id)

try:
    with st.spinner("Opening the writing workspace..."):
        submission = client.get_submission(record_id)

except APIClientError as exc:
    st.error(f"Unable to load writing sample. {exc}")
    if st.button("Try again", key="retry_sample"):
        st.rerun()

    if st.button("← Back to Writing Workspace", key="load_error_back"):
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
previous_status = st.session_state.get(f"draft_source_{record_id}")
st.session_state[f"draft_source_{record_id}"] = submission.ai_status
draft_key = f"review_draft_{record_id}"
draft = st.session_state.get(draft_key, saved)
if submission.ai_status == AIStatus.COMPLETED and previous_status is not None and previous_status != AIStatus.COMPLETED:
    draft = dict(draft)
    for field in ("transcription", "interpretation"):
        if not st.session_state.get(field_key(field), draft[field]) and getattr(submission, f"teacher_{field}") is None:
            draft[field] = saved[field]
            st.session_state.pop(field_key(field), None)

# Consume explicit AI suggestions before creating the Teacher notes widget.
selected_answer = st.session_state.pop(f"ai_notes_to_append_{record_id}", None)
if selected_answer:
    previous_notes = st.session_state.get(field_key("notes"), draft["notes"]).rstrip()
    answer = selected_answer.strip()
    notes = previous_notes if previous_notes.endswith(answer) else (previous_notes + "\n\n" + answer).strip()
    draft = {**draft, "notes": notes}
    st.session_state[field_key("notes")] = notes

current = {
    field: st.session_state.get(
        field_key(field),
        draft[field],
    )
    for field in FIELDS
}
st.session_state[draft_key] = dict(current)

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

    st.session_state[draft_key] = saved_values(updated)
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
    st.session_state.pop(draft_key, None)
    for field in FIELDS:
        st.session_state.pop(field_key(field), None)

    if target is None:
        st.session_state.dashboard_restore = True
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

if st.button("← Back to Writing Workspace", key="back"):
    request_navigation(None)


# ------------------------------------------------------------
# Page header
# ------------------------------------------------------------

st.title(
    f"Student {submission.student_id} · "
    f"{INSTRUMENT_LABELS[submission.instrument]}"
)

priority = assess(submission)
with st.container(horizontal=True, horizontal_alignment="distribute",
                  vertical_alignment="center", key="review_status_row"):
    with st.container(width="content"):
        badges(AI_STATUS_LABELS[submission.ai_status], REVIEW_STATUS_LABELS[submission.review_status],
               *([f"Priority: {LABELS[priority.label]}"] if submission.ai_status == AIStatus.COMPLETED else []))
    if isinstance(client, HttpClient) and st.button(
        "Refresh sample", key="refresh_sample", disabled=has_unsaved_changes,
        help="Reload the latest saved version. Save or discard your edits first.",
    ):
        client.invalidate_submissions()
        st.session_state.pop("scan_export", None)
        st.rerun()
if submission.ai_status == AIStatus.COMPLETED:
    review_save_state(record_id, has_unsaved_changes, bool(submission.reviewed_at))
annotation_message = st.session_state.pop("annotation_message", None)
if annotation_message:
    st.success(annotation_message)

saved_message = st.session_state.pop("review_saved_message", None)

if saved_message:
    st.success(saved_message)


# ------------------------------------------------------------
# Main two-column layout
# ------------------------------------------------------------

image_col, review_col = st.columns([1, 1.15], gap="large")


# ------------------------------------------------------------
# Left: Handwriting with click detection
# ------------------------------------------------------------

with image_col:
    st.subheader("Handwriting")

    requested_page = st.session_state.pop("handwriting_page_request", None)
    page_key = f"handwriting_page_{record_id}"
    if requested_page and requested_page[0] == record_id:
        st.session_state[page_key] = requested_page[1]
    page_col, all_col = st.columns([3, 1], vertical_alignment="center")
    if submission.num_pages == 1:
        selected_page = 1
        page_col.markdown(f'<div class="page-marker">{html.escape(INSTRUMENT_LABELS[submission.instrument])} · Page 1 of 1</div>', unsafe_allow_html=True)
    else:
        selected_page = page_col.selectbox(
            "Handwriting page", options=range(1, submission.num_pages + 1),
            format_func=lambda n: f"{INSTRUMENT_LABELS[submission.instrument]} · Page {n} of {submission.num_pages}",
            key=page_key, label_visibility="collapsed",
        )
    if all_col.button("All pages", key="all_pages", width="stretch"):
        all_pages_dialog(record_id, INSTRUMENT_LABELS[submission.instrument], submission.num_pages, selected_page)
    render_clickable_page(selected_page)


# ------------------------------------------------------------
# Right: AI output and teacher review
# ------------------------------------------------------------

with review_col:
    st.subheader("Review" if submission.ai_status == AIStatus.COMPLETED else "Transcription")

    # A workspace can explicitly disable the transcription action.
    ocr_enabled = (
        hasattr(client, "transcribe_document")
        and os.getenv("ENABLE_OCR_ACTION", "true").lower() == "true"
    )

    if ocr_enabled and submission.ai_status != AIStatus.COMPLETED:
        if not isinstance(client, HttpClient):
            st.caption("Preview uses synthetic text; no model call is made.")
        running = bool(st.session_state.get(job_key(record_id)))
        processing = submission.ai_status == AIStatus.PROCESSING
        error = st.session_state.get(f"ocr_error_{record_id}")
        retry_allowed = st.session_state.get(f"ocr_retry_allowed_{record_id}", False)
        if error:
            st.error(f"Transcription did not finish. {error} Your edits have been kept.")
        st.button(
            "Transcribing…" if running or (processing and not retry_allowed) else "Try again" if error or retry_allowed or submission.ai_status == AIStatus.FAILED else "Transcribe writing",
            type="primary", key=f"run_ocr_{record_id}", disabled=running or (processing and not retry_allowed) or has_unsaved_changes,
            on_click=start_ocr, args=(client, record_id),
        )
        if error or (processing and not running) or st.session_state.get(f"ocr_watching_{record_id}"):
            if st.button("Check progress", key=f"check_ocr_{record_id}", disabled=running):
                client.invalidate_submissions()
                st.rerun()
        if running or processing or st.session_state.get(f"ocr_watching_{record_id}"):
            show_ocr_progress(client, record_id, processing)
        else:
            st.caption("Turn this scan into text you can review and edit. This may take a few minutes.")

    if submission.ai_status != AIStatus.COMPLETED:
        if not ocr_enabled:
            st.caption("Transcription is not enabled in this workspace.")
    else:
        st.text_area(
            "Transcription (what the student wrote)",
            value=current["transcription"], height=150, key=field_key("transcription"),
            help="Correct recognition errors while keeping the student's original spelling and wording.",
        )
        st.text_area(
            "Interpretation (adult-readable meaning)",
            value=current["interpretation"], height=150, key=field_key("interpretation"),
        )
        if current["transcription"] != (submission.ai_transcription or "") or current["interpretation"] != (submission.ai_interpretation or ""):
            if st.button("View changes", key="view_changes"):
                view_changes(submission.ai_transcription or "", current["transcription"],
                             submission.ai_interpretation or "", current["interpretation"])

        # Essay-scoped AI assistant beside Teacher notes (lazy on open).
        chat_enabled = isinstance(client, HttpClient) and os.getenv("ENABLE_CHAT_MEMORY", "false").lower() == "true"
        panel_key = f"review_ai_open_{record_id}"
        assistant_open = chat_enabled and st.session_state.get(panel_key, False)
        if chat_enabled:
            from core.document_chat import set_panel
            notes_title, assistant_toggle = st.columns([2, 1], vertical_alignment="center")
            notes_title.markdown("Teacher notes (optional)")
            assistant_toggle.button("Close chat" if assistant_open else "Chat box", key=f"assistant_toggle_{record_id}",
                                    width="stretch", on_click=set_panel, args=(panel_key, not assistant_open),
                                    help="Chat about saved writing. History is shared for this essay.")
        st.text_area("Teacher notes (optional)", value=current["notes"], key=field_key("notes"),
                     label_visibility="collapsed" if chat_enabled else "visible")
        if assistant_open:
            from core.document_chat import render_document_chat
            with st.container(key=f"essay_chat_{record_id}"):
                selected_answer = render_document_chat(client, record_id, has_unsaved_changes)
            if selected_answer:
                st.session_state[f"ai_notes_to_append_{record_id}"] = selected_answer
                st.rerun()

        st.checkbox(
            "Flag for follow-up",
            value=current["flagged"],
            key=field_key("flagged"),
        )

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

# ------------------------------------------------------------
# Document chat
# ------------------------------------------------------------



# Previous / Next belong after the work, including samples awaiting transcription.
with st.container(key="review_pagination"):
    st.divider()
    prev_col, position_col, next_col = st.columns([1, 2, 1], vertical_alignment="center")
    if prev_col.button("← Previous", disabled=prev_id is None,
                       width="stretch", key="previous"):
        request_navigation(prev_id)
    position_col.caption(f"Sample {position + 1} of {len(queue)}")
    if next_col.button("Next →", disabled=next_id is None,
                       width="stretch", key="next"):
        request_navigation(next_id)

# Process requests from either the top Back button or bottom pagination.
leave_request = st.session_state.get("leave_request")
if leave_request and leave_request["record_id"] == record_id:
    confirm_leave(leave_request["target"])
