from __future__ import annotations
import base64
import io
from PIL import Image

# local imports
from .schemas import AIStatus, Instrument, ReviewStatus, Submission

# Human-readable labels for the UI
INSTRUMENT_LABELS = {
    Instrument.BEAVER: "Beaver",
    Instrument.TEWL: "TEWL",
    Instrument.WIAT: "WIAT",
    Instrument.ONEDAY: "One Day",
    Instrument.PETS: "Pets",
}

AI_STATUS_LABELS = {
    AIStatus.PENDING: "Not transcribed",
    AIStatus.PROCESSING: "Transcribing",
    AIStatus.COMPLETED: "Transcribed",
    AIStatus.FAILED: "Needs retry",
}

REVIEW_STATUS_LABELS = {
    ReviewStatus.NOT_REVIEWED: "Not reviewed",
    ReviewStatus.APPROVED: "Approved",
    ReviewStatus.EDITED: "Edited",
    ReviewStatus.FLAGGED: "Follow-up",
}


# Shorten text for table previews, cutting at a word boundary
# text - text to shorten (None shows a dash)
# limit - maximum number of characters before the ellipsis
# return - shortened text
def truncate(text: str | None, limit: int = 45) -> str:
    if not text:
        return "—"

    if len(text) <= limit:
        return text

    cut = text[:limit].rsplit(" ", 1)[0]

    return cut.rstrip(" .,") + "…"


# Check whether a submission matches a dashboard search
# query - text to find in the student ID or AI transcription (case-insensitive)
# return - True if the query is empty or found
def matches_search(submission: Submission, query: str) -> bool:
    query = query.strip().lower()

    if not query:
        return True

    return (
        query in submission.student_id.lower()
        or query in (submission.ai_transcription or "").lower()
    )


# Make a small PNG preview that can be shown in a table image column
# png_bytes - full-size page image
# max_size - maximum (width, height) of the preview
# return - base64 data URI of the preview
def thumbnail_data_uri(
    png_bytes: bytes,
    max_size: tuple[int, int] = (120, 160),
) -> str:
    image = Image.open(io.BytesIO(png_bytes))
    image.thumbnail(max_size)

    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    encoded = base64.b64encode(buffer.getvalue()).decode("ascii")

    return f"data:image/png;base64,{encoded}"

def latest_review_priority(runs: list[dict]) -> dict | None:
    """Return priority data for the newest completed OCR run."""

    latest = next(
        (run for run in runs if run.get("status") == "completed"),
        None,
    )

    if latest is None:
        return None

    if (
        latest.get("priority_flag") is None
        or latest.get("priority_score") is None
    ):
        return None

    return {
        "priority_score": float(latest["priority_score"]),
        "priority_flag": bool(latest["priority_flag"]),
        "priority_model_version": latest.get(
            "priority_model_version"
        ),
    }
