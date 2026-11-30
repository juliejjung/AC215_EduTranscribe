
"""Portable SQLAlchemy schema for AC215."""

from sqlalchemy import (
    MetaData,
    Table,
    Column,
    Text,
    Integer,
    ForeignKey,
    CheckConstraint,
    Index,
    text,
)

metadata = MetaData()

# Latest prediction and current teacher-review state.
submissions = Table(
    "submissions",
    metadata,
    Column("record_id", Text, primary_key=True),
    Column("ai_status", Text, nullable=False,
           server_default=text("'pending'")),
    Column("ai_transcription", Text),
    Column("ai_interpretation", Text),
    Column("ai_needs_review", Integer, nullable=False,
           server_default=text("0")),
    Column("is_mock", Integer, nullable=False,
           server_default=text("0")),
    Column("model_version", Text),
    Column("review_status", Text, nullable=False,
           server_default=text("'not_reviewed'")),
    Column("teacher_transcription", Text),
    Column("teacher_interpretation", Text),
    Column("teacher_notes", Text),
    Column("reviewed_at", Text),
    Column("updated_at", Text,
           server_default=text("CURRENT_TIMESTAMP")),
)

# Each OCR execution receives a separate historical record.
ocr_runs = Table(
    "ocr_runs",
    metadata,
    Column("run_id", Text, primary_key=True),
    Column("record_id", Text, nullable=False),
    Column("model_version", Text),
    Column("wandb_run_id", Text),
    Column("status", Text, nullable=False,
           server_default=text("'pending'")),
    Column("verbatim", Text),
    Column("adult_readable", Text),
    Column("needs_review", Integer, nullable=False,
           server_default=text("0")),
    Column("is_mock", Integer, nullable=False,
           server_default=text("0")),
    Column("started_at", Text,
           server_default=text("CURRENT_TIMESTAMP")),
    Column("completed_at", Text),
    Column("error_message", Text),
    CheckConstraint(
        "status IN ('pending', 'processing', "
        "'completed', 'failed')",
        name="ck_ocr_runs_status",
    ),
)

Index(
    "idx_ocr_runs_record_id",
    ocr_runs.c.record_id,
    ocr_runs.c.started_at,
)

# Individual teacher corrections associated with OCR runs.
teacher_reviews = Table(
    "teacher_reviews",
    metadata,
    Column("review_id", Text, primary_key=True),
    Column(
        "run_id",
        Text,
        ForeignKey("ocr_runs.run_id"),
        nullable=False,
    ),
    Column("record_id", Text, nullable=False),
    Column("teacher_transcription", Text, nullable=False),
    Column("teacher_interpretation", Text, nullable=False),
    Column("teacher_notes", Text),
    Column("review_status", Text, nullable=False),
    Column("reviewed_at", Text,
           nullable=False,
           server_default=text("CURRENT_TIMESTAMP")),
    CheckConstraint(
        "review_status IN ('approved', 'edited', 'flagged')",
        name="ck_teacher_reviews_status",
    ),
)

Index(
    "idx_teacher_reviews_run",
    teacher_reviews.c.run_id,
    teacher_reviews.c.reviewed_at,
)


# Current OCR priority, bound to the exact historical run; no changes to review tables.
submission_priorities = Table(
    "submission_priorities", metadata,
    Column("record_id", Text, primary_key=True),
    Column("run_id", Text, ForeignKey("ocr_runs.run_id"), nullable=False),
    Column("status", Text, nullable=False),
    Column("payload_json", Text, nullable=False),
    Column("updated_at", Text, server_default=text("CURRENT_TIMESTAMP")),
    CheckConstraint("status IN ('scored', 'not_scored')", name="ck_submission_priority_status"),
)
