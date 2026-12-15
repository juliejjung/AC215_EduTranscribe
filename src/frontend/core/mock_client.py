
from __future__ import annotations

import io
import json
import textwrap
import uuid
from datetime import datetime
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

# local imports
from .schemas import (
    AIStatus,
    ReviewStatus,
    Submission,
    TeacherReview,
)

MOCK_DATA_PATH = (
    Path(__file__).resolve().parent.parent
    / "mock_data"
    / "submissions.json"
)


# In-memory client that serves SYNTHETIC data (no real student data).
# Reviews and annotations are kept in memory only and are lost
# when the app restarts.
class MockClient:
    def __init__(self, data_path: Path = MOCK_DATA_PATH) -> None:
        with data_path.open() as file:
            raw = json.load(file)

        self._submissions = {
            item["record_id"]: Submission.model_validate(item)
            for item in raw
        }

        self._image_annotations: dict[str, dict] = {}
        self._page_texts = {s.record_id: s.ai_transcription or "(synthetic page)" for s in self._submissions.values()}

    def list_submissions(self) -> list[Submission]:
        return [
            submission.model_copy()
            for submission in self._submissions.values()
        ]

    def get_submission(self, record_id: str) -> Submission:
        return self._submissions[record_id].model_copy()

    def invalidate_submissions(self):
        """Synthetic state is always read directly."""

    def transcribe_document(self, record_id):
        """Preview-only result, explicitly unscored; never call an external model."""
        original = self._submissions[record_id]
        literal = original.ai_transcription or "This is a synthetic practice transcription."
        readable = original.ai_interpretation or literal
        self._submissions[record_id] = original.model_copy(update={
            "ai_status": AIStatus.COMPLETED, "ai_transcription": literal,
            "ai_interpretation": readable, "priority_assessment": {
                "status": "not_scored", "score": None, "reason": "mock_result"},
        })
        return {"saved": True, "run_id": str(uuid.uuid4()), "ocr_result": {"is_mock": True},
                "priority_assessment": {"status": "not_scored", "score": None}}

    # Draw a placeholder "handwriting" page from synthetic text.
    # Page numbers are 1-indexed.
    def get_page_image(self, record_id: str, page: int) -> bytes:
        submission = self._submissions[record_id]

        if not 1 <= page <= submission.num_pages:
            raise ValueError("Invalid page number")

        text = self._page_texts.get(record_id, "(synthetic page)")

        words = text.split()
        per_page = max(1, -(-len(words) // submission.num_pages))
        page_words = words[(page - 1) * per_page : page * per_page]

        return _render_page(
            title=f"{record_id} - page {page} (SYNTHETIC)",
            text=" ".join(page_words),
        )

    # --------------------------------------------------------
    # Handwriting image annotations
    # --------------------------------------------------------

    def list_image_annotations(
        self,
        record_id: str,
        page_number: int,
    ) -> list[dict]:
        """Retrieve annotations for one handwriting page."""

        if record_id not in self._submissions:
            raise KeyError(record_id)

        if not 1 <= page_number <= self._submissions[record_id].num_pages:
            raise ValueError("Invalid page number")

        annotations = [
            annotation.copy()
            for annotation in self._image_annotations.values()
            if annotation["record_id"] == record_id
            and annotation["page_number"] == page_number
        ]

        return sorted(
            annotations,
            key=lambda item: item["created_at"],
        )

    def create_image_annotation(
        self,
        record_id: str,
        page_number: int,
        x: int,
        y: int,
        note: str,
    ) -> dict:
        """Create an annotation at a handwriting image location."""

        if record_id not in self._submissions:
            raise KeyError(record_id)

        if not 1 <= page_number <= self._submissions[record_id].num_pages:
            raise ValueError("Invalid page number")

        if x < 0 or y < 0:
            raise ValueError("Coordinates must be non-negative")

        if not note.strip():
            raise ValueError("Note cannot be empty")

        now = datetime.now().isoformat()

        annotation = {
            "annotation_id": str(uuid.uuid4()),
            "record_id": record_id,
            "page_number": page_number,
            "x": x,
            "y": y,
            "note": note.strip(),
            "created_at": now,
            "updated_at": now,
        }

        self._image_annotations[annotation["annotation_id"]] = annotation

        return annotation.copy()

    def update_image_annotation(
        self,
        annotation_id: str,
        note: str,
    ) -> dict:
        """Update an existing annotation."""

        if annotation_id not in self._image_annotations:
            raise KeyError(annotation_id)

        if not note.strip():
            raise ValueError("Note cannot be empty")

        annotation = self._image_annotations[annotation_id]

        annotation["note"] = note.strip()
        annotation["updated_at"] = datetime.now().isoformat()

        return annotation.copy()

    def delete_image_annotation(
        self,
        annotation_id: str,
    ) -> bool:
        """Delete an existing annotation."""

        if annotation_id not in self._image_annotations:
            return False

        del self._image_annotations[annotation_id]
        return True

    # --------------------------------------------------------
    # Teacher review
    # --------------------------------------------------------

    def submit_review(
        self,
        record_id: str,
        review: TeacherReview,
    ) -> Submission:
        submission = self._submissions[record_id]

        if review.flagged:
            status = ReviewStatus.FLAGGED
        elif (
            review.transcription != (submission.ai_transcription or "")
            or review.interpretation != (submission.ai_interpretation or "")
        ):
            status = ReviewStatus.EDITED
        else:
            status = ReviewStatus.APPROVED

        updated = submission.model_copy(
            update={
                "review_status": status,
                "teacher_transcription": review.transcription,
                "teacher_interpretation": review.interpretation,
                "teacher_notes": review.notes,
                "reviewed_at": datetime.now(),
            }
        )

        self._submissions[record_id] = updated

        return updated.model_copy()

    # --------------------------------------------------------
    # Upload
    # --------------------------------------------------------

    def upload_scan(
        self,
        filename: str,
        content: bytes,
        content_type: str,
        student_id: str,
        instrument: str,
        force: bool = False,
    ) -> dict:
        # No backend in mock mode: content checks cannot run.
        # Add a placeholder page so the upload flow can be tested.
        record_id = f"upload-mock-{len(self._submissions) + 1}"

        self._submissions[record_id] = Submission(
            record_id=record_id,
            student_id=student_id,
            instrument=instrument,
            num_pages=1,
            ai_status=AIStatus.PENDING,
        )

        return {
            "accepted": True,
            "upload_checks": {
                "passed": True,
                "errors": [],
                "warnings": [
                    "Mock mode: the scan was not checked or saved. "
                    "Set API_BASE_URL to use the backend."
                ],
                "pages": [],
                "checks": [
                    {
                        "name": name,
                        "label": label,
                        "status": "skipped",
                        "detail": "not checked in mock mode",
                    }
                    for name, label in (
                        ("damaged_pages", "No damaged pages"),
                        ("blank_pages", "No blank pages"),
                        ("duplicate_pages", "No duplicate pages"),
                        ("resolution", "Readable resolution"),
                        ("student_id", "Student ID matches"),
                    )
                ],
            },
            "result": {
                "record_id": record_id,
                "filename": filename,
                "page_count": 1,
                "student_id": student_id,
                "instrument": instrument,
                "forced": False,
                "is_mock": True,
            },
            "message": None,
        }


# ------------------------------------------------------------
# Synthetic handwriting image renderer
# ------------------------------------------------------------

def _render_page(title: str, text: str) -> bytes:
    """Render synthetic text onto a lined paper-like PNG image."""

    width, height = 850, 1100
    margin = 70
    line_height = 70

    image = Image.new("RGB", (width, height), "white")
    draw = ImageDraw.Draw(image)

    for y in range(160, height - 40, line_height):
        draw.line(
            [(margin, y), (width - margin, y)],
            fill=(170, 190, 220),
            width=2,
        )

    title_font = ImageFont.load_default(size=20)
    text_font = ImageFont.load_default(size=42)

    draw.text(
        (margin, 50),
        title,
        fill=(150, 150, 150),
        font=title_font,
    )

    for index, line in enumerate(textwrap.wrap(text, width=28)):
        draw.text(
            (margin + 10, 160 + index * line_height - 50),
            line,
            fill=(40, 40, 60),
            font=text_font,
        )

    buffer = io.BytesIO()
    image.save(buffer, format="PNG")

    return buffer.getvalue()
