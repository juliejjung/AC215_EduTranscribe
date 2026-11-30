from __future__ import annotations
import io
import json
import textwrap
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


# In-memory client that serves SYNTHETIC data (no real student data)
# Reviews are kept in memory only and are lost when the app restarts.
class MockClient:
    def __init__(self, data_path: Path = MOCK_DATA_PATH) -> None:
        with data_path.open() as file:
            raw = json.load(file)

        self._submissions = {
            item["record_id"]: Submission.model_validate(item)
            for item in raw
        }

    def list_submissions(self) -> list[Submission]:
        return [
            submission.model_copy()
            for submission in self._submissions.values()
        ]

    def get_submission(self, record_id: str) -> Submission:
        return self._submissions[record_id].model_copy()

    # Draw a placeholder "handwriting" page from the synthetic text
    # page - 1-indexed page number
    # return - PNG image bytes
    def get_page_image(self, record_id: str, page: int) -> bytes:
        submission = self._submissions[record_id]
        text = submission.ai_transcription or "(synthetic page)"

        # split the words evenly across pages
        words = text.split()
        per_page = max(1, -(-len(words) // submission.num_pages))
        page_words = words[(page - 1) * per_page : page * per_page]

        return _render_page(
            title=f"{record_id} - page {page} (SYNTHETIC)",
            text=" ".join(page_words),
        )

    def submit_review(
        self,
        record_id: str,
        review: TeacherReview,
    ) -> Submission:
        submission = self._submissions[record_id]

        # determine review status from the teacher's decision and edits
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

    def upload_scan(
        self,
        filename: str,
        content: bytes,
        content_type: str,
        student_id: str,
        instrument: str,
        force: bool = False,
    ) -> dict:
        # no backend in mock mode: the content checks cannot run, so say so
        # instead of reporting that they passed. The scan is added to the
        # in-memory list (as a placeholder page) so the flow can be tried.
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
                    {"name": name, "label": label, "status": "skipped",
                     "detail": "not checked in mock mode"}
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


# Render text onto a lined, paper-like PNG image
# title - small label at the top of the page
# text - text to write on the page
# return - PNG image bytes
def _render_page(title: str, text: str) -> bytes:
    width, height = 850, 1100
    margin = 70
    line_height = 70

    image = Image.new("RGB", (width, height), "white")
    draw = ImageDraw.Draw(image)

    # draw ruled lines like primary-grade writing paper
    for y in range(160, height - 40, line_height):
        draw.line([(margin, y), (width - margin, y)], fill=(170, 190, 220), width=2)

    title_font = ImageFont.load_default(size=20)
    text_font = ImageFont.load_default(size=42)

    draw.text((margin, 50), title, fill=(150, 150, 150), font=title_font)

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
