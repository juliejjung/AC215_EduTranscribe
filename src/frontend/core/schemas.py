from __future__ import annotations
from datetime import datetime
from enum import Enum
from pydantic import BaseModel


# Writing task types, matching the instrument keys from the data processor

class Instrument(str, Enum):
    BEAVER = "BEAVER"
    TEWL = "TEWL"
    WIAT = "WIAT"
    ONEDAY = "ONEDAY"
    PETS = "PETS"


# Status of the AI transcription/interpretation step
class AIStatus(str, Enum):
    PENDING = "pending"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"


# Status of the teacher review step
class ReviewStatus(str, Enum):
    NOT_REVIEWED = "not_reviewed"
    APPROVED = "approved"
    EDITED = "edited"
    FLAGGED = "flagged"


# One student composition (one student + one writing task)
# record_id follows the data processor format: {student_id}_{instrument}
class Submission(BaseModel):
    record_id: str
    student_id: str
    instrument: Instrument
    num_pages: int
    ai_status: AIStatus
    review_status: ReviewStatus = ReviewStatus.NOT_REVIEWED

    # AI output (None until the AI step is completed)
    ai_transcription: str | None = None
    ai_interpretation: str | None = None

    # Backend score is tied to the current original OCR run.
    priority_assessment: dict | None = None

    # teacher review (None until a review is saved)
    teacher_transcription: str | None = None
    teacher_interpretation: str | None = None
    teacher_notes: str | None = None
    reviewed_at: datetime | None = None


# Review submitted by a teacher from the Writing Review page
class TeacherReview(BaseModel):
    transcription: str
    interpretation: str
    notes: str = ""
    flagged: bool = False
