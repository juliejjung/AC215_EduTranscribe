"""Upload one student's scan, check it, and show the transcription."""

import re

import streamlit as st

# local imports
from core.api_client import APIClientError

# must match the backend's MAX_UPLOAD_BYTES
MAX_UPLOAD_MB = 20
STUDENT_ID_PATTERN = re.compile(r"^\d{6}$")
FILE_TYPES = ["pdf", "png", "jpg", "jpeg", "webp"]

client = st.session_state.client

st.title("⬆️ Upload Scan")
st.caption(
    "Upload one student's writing as a PDF or image. The scan is checked "
    "for damaged, blank, duplicate, or low-resolution pages, and for a "
    "student ID label that does not match, before it is transcribed."
)
st.warning(
    "Only upload work approved for processing by the external AI provider."
)

with st.expander("How to upload"):
    st.markdown(
        """
- **One student per upload.** Upload a single student's writing, not a
  whole class's scan.
- **All pages in one PDF.** For writing with more than one page (such as
  a front and back), scan them into one PDF. An image (PNG or JPEG) counts
  as one page.
- **iPhone photos:** HEIC photos are not accepted. Use a scanner app (for
  example, Notes or Files → Scan Documents, which saves a PDF), or set
  Settings → Camera → Formats → Most Compatible to take JPEG photos.
- **A clear scan:** lay the page flat in good light, keep the whole page
  in the frame, and make sure the printed student ID label is visible.
- **Student ID:** enter it to check that the scan is labeled for the
  right student.
"""
    )

student_id = st.text_input(
    "Student ID (optional)",
    key="upload_student_id",
    max_chars=6,
    placeholder="e.g. 101018",
    help="When given, the printed ID label on the scan must match it.",
).strip()

uploaded = st.file_uploader(
    "Scan of the student's writing",
    type=FILE_TYPES,
    key="upload_file",
)

id_is_valid = not student_id or bool(STUDENT_ID_PATTERN.match(student_id))
too_large = uploaded is not None and uploaded.size > MAX_UPLOAD_MB * 1024 * 1024

if not id_is_valid:
    st.error("A student ID has exactly 6 digits.")

if too_large:
    st.error(f"This file is larger than {MAX_UPLOAD_MB} MB. Upload a smaller scan.")

# an earlier outcome belongs to a different file or student: drop it
current = (uploaded.file_id if uploaded is not None else None, student_id)

if st.session_state.get("upload_outcome_for") != current:
    st.session_state.pop("upload_outcome", None)


CHECK_ICONS = {"passed": "✅", "failed": "❌", "warning": "⚠️", "skipped": "➖"}


def show_checklist(checks: list[dict]) -> None:
    """Show every content check with its result, passed ones included."""
    if not checks:
        return

    lines = []

    for check in checks:
        icon = CHECK_ICONS.get(check.get("status"), "•")
        line = f"{icon} **{check.get('label', check.get('name', ''))}**"

        if check.get("detail"):
            line += f" — {check['detail']}"

        lines.append(f"- {line}")

    with st.container(border=True):
        st.markdown("**Checks**\n\n" + "\n".join(lines))


def send(force: bool) -> None:
    """Send the file to the backend and keep the outcome for this file."""
    with st.spinner("Checking the scan and transcribing…"):
        try:
            outcome = client.upload_scan(
                filename=uploaded.name,
                content=uploaded.getvalue(),
                content_type=uploaded.type or "application/octet-stream",
                expected_student_id=student_id or None,
                force=force,
            )
        except APIClientError as exc:
            st.session_state.pop("upload_outcome", None)
            st.error(str(exc))
            return

    st.session_state["upload_outcome"] = outcome
    st.session_state["upload_outcome_for"] = current


can_send = uploaded is not None and id_is_valid and not too_large

if st.button("Check and transcribe", type="primary", disabled=not can_send):
    send(force=False)

if uploaded is None:
    st.info("Choose a PDF or image to begin.")
    st.stop()

outcome = st.session_state.get("upload_outcome")

if outcome is None:
    st.stop()

checks = outcome.get("upload_checks") or {}

st.divider()

if not outcome["accepted"]:
    st.subheader("The scan did not pass the checks")
    show_checklist(checks.get("checks") or [])

    for error in checks.get("errors", []):
        st.error(error)

    for warning in checks.get("warnings", []):
        st.warning(warning)

    st.write(
        "Fix the scan and upload it again. If you are sure this file is "
        "right, you can transcribe it anyway."
    )

    if st.button("Transcribe anyway"):
        send(force=True)
        st.rerun()

    st.stop()

result = outcome["result"]

st.subheader("Transcription")
show_checklist(checks.get("checks") or [])

for error in checks.get("errors", []):
    # only present when the teacher chose to transcribe anyway
    st.error(f"Transcribed anyway: {error}")

for warning in checks.get("warnings", []):
    st.warning(warning)

if not checks.get("errors") and not checks.get("warnings"):
    st.success("The scan passed every check.")

if result.get("is_mock"):
    st.info(
        "Mock OCR: no handwriting was recognized. Configure the OCR "
        "service for real transcriptions."
    )

pages = result.get("pages") or []

if not pages:
    st.info("No pages were transcribed.")

for page in pages:
    st.markdown(f"**Page {page['page_number']}**")
    text = page.get("transcription")

    if text:
        st.text_area(
            f"Page {page['page_number']} transcription",
            value=text,
            height=150,
            disabled=True,
            label_visibility="collapsed",
        )
    else:
        st.caption("No transcription returned for this page.")
