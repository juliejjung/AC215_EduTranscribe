"""Upload one student's scan, check it, and save it for review."""

import html
import re

import streamlit as st

# local imports
from core.api_client import APIClientError
from core.display import INSTRUMENT_LABELS
from core.navigation import DASHBOARD_PAGE, REVIEW_PAGE

# must match the backend's MAX_UPLOAD_BYTES
MAX_UPLOAD_MB = 20
STUDENT_ID_PATTERN = re.compile(r"^\d{6}$")
FILE_TYPES = ["pdf", "png", "jpg", "jpeg", "webp"]

client = st.session_state.client

if st.button("← Back to Writing Workspace", key="upload_back"):
    st.switch_page(DASHBOARD_PAGE)

st.title("Upload Scan")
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
- **Student ID and writing task:** both are required. The printed ID
  label on the scan is checked against the student ID.
"""
    )

student_id = st.text_input(
    "Student ID",
    key="upload_student_id",
    max_chars=6,
    placeholder="e.g. 101018",
    help="The printed ID label on the scan must match it.",
).strip()

instrument = st.selectbox(
    "Writing task",
    options=list(INSTRUMENT_LABELS),
    format_func=lambda value: INSTRUMENT_LABELS[value],
    index=None,
    placeholder="Choose the writing task",
    key="upload_instrument",
)

uploaded = st.file_uploader(
    "Scan of the student's writing",
    type=FILE_TYPES,
    key="upload_file",
)

id_is_valid = bool(STUDENT_ID_PATTERN.match(student_id))
too_large = uploaded is not None and uploaded.size > MAX_UPLOAD_MB * 1024 * 1024

if student_id and not id_is_valid:
    st.error("A student ID has exactly 6 digits.")

if too_large:
    st.error(f"This file is larger than {MAX_UPLOAD_MB} MB. Upload a smaller scan.")

# an earlier outcome belongs to a different file, student or task: drop it
current = (
    uploaded.file_id if uploaded is not None else None,
    student_id,
    instrument,
)

if st.session_state.get("upload_outcome_for") != current:
    st.session_state.pop("upload_outcome", None)


CHECK_ICONS = {"passed": "Ready", "failed": "Needs attention", "warning": "Please check", "skipped": "Not checked"}

# pill colour for each check status, using the theme's badge tones
CHECK_TONES = {"passed": "done", "failed": "retry", "warning": "attention", "skipped": "neutral"}


def show_checklist(checks: list[dict]) -> None:
    """Show every content check with its result, passed ones included."""
    if not checks:
        return

    lines = []

    for check in checks:
        status = check.get("status")
        label = html.escape(str(check.get("label", check.get("name", ""))))
        pill = (
            f'<span class="workspace-badge workspace-badge--{CHECK_TONES.get(status, "neutral")}">'
            f'{CHECK_ICONS.get(status, "Not checked")}</span>'
        )
        line = f"{pill} **{label}**"

        if check.get("detail"):
            line += f" — {html.escape(str(check['detail']))}"

        lines.append(line)

    with st.container(border=True):
        st.markdown("**Checks**\n\n" + "\n\n".join(lines), unsafe_allow_html=True)


def send(force: bool) -> bool:
    """Send the file to the backend and keep the outcome for this file.

    Returns False when the request failed (the error is already shown).
    """
    with st.spinner("Checking and saving the scan…"):
        try:
            outcome = client.upload_scan(
                filename=uploaded.name,
                content=uploaded.getvalue(),
                content_type=uploaded.type or "application/octet-stream",
                student_id=student_id,
                instrument=instrument.value,
                force=force,
            )
        except APIClientError as exc:
            st.session_state.pop("upload_outcome", None)
            st.error(str(exc))
            return False

    st.session_state["upload_outcome"] = outcome
    st.session_state["upload_outcome_for"] = current
    return True


outcome = st.session_state.get("upload_outcome")

# once this file is saved, sending it again would save a second copy
already_saved = outcome is not None and outcome["accepted"]

can_send = (
    uploaded is not None
    and id_is_valid
    and instrument is not None
    and not too_large
    and not already_saved
)

# rerun after sending so the button shows as disabled once the scan is saved
if st.button("Check and save", type="primary", disabled=not can_send):
    if send(force=False):
        st.rerun()

if uploaded is None:
    st.info("Choose a PDF or image to begin.")
    st.stop()

if not id_is_valid or instrument is None:
    st.info("Enter the student ID and choose the writing task to continue.")
    st.stop()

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
        "right, you can save it anyway."
    )

    if st.button("Save anyway") and send(force=True):
        st.rerun()

    st.stop()

result = outcome["result"]

st.subheader("Scan saved")
show_checklist(checks.get("checks") or [])

for error in checks.get("errors", []):
    # only present when the teacher chose to save anyway
    st.error(f"Saved anyway: {error}")

for warning in checks.get("warnings", []):
    st.warning(warning)

if not checks.get("errors") and not checks.get("warnings"):
    st.success("The scan passed every check.")

page_count = result.get("page_count") or 0
st.write(
    f"Saved {page_count} page{'s' if page_count != 1 else ''} for student "
    f"{student_id} ({INSTRUMENT_LABELS[instrument]}). Open it in Writing "
    "Review to transcribe and review it."
)

if st.button("Open in Writing Review", type="primary"):
    st.session_state["selected_record_id"] = result["record_id"]
    st.switch_page(REVIEW_PAGE)
