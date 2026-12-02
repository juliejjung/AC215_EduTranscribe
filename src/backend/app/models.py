
"""Portable SQLAlchemy schema for AC215."""

from sqlalchemy import Float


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
    Column("current_ocr_run_id", Text),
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
    Column("priority_score", Float, nullable=True),
    Column("priority_flag", Integer, nullable=True),
    Column("priority_model_version", Text, nullable=True),
    Column("priority_assessment_json", Text, nullable=True),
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

# Scans teachers uploaded from the app. Page images live in UPLOAD_DIR;
# the backend lists these alongside the data processor's manifest.
uploaded_documents = Table(
    "uploaded_documents",
    metadata,
    Column("record_id", Text, primary_key=True),
    Column("student_id", Text, nullable=False),
    Column("instrument", Text, nullable=False),
    # JSON list of page image paths relative to UPLOAD_DIR
    Column("page_paths", Text, nullable=False),
    Column("filename", Text),
    Column("file_type", Text, nullable=False),
    Column("source_sha256", Text, nullable=False),
    # 1 when the teacher saved the scan despite failed checks
    Column("forced", Integer, nullable=False,
           server_default=text("0")),
    Column("upload_checks_json", Text, nullable=False),
    Column("created_at", Text, nullable=False,
           server_default=text("CURRENT_TIMESTAMP")),
)

Index(
    "idx_uploaded_documents_created",
    uploaded_documents.c.created_at,
)

image_annotations = Table(
    "image_annotations",
    metadata,
    Column("annotation_id", Text, primary_key=True),
    Column("record_id", Text, nullable=False),
    Column("page_number", Integer, nullable=False),
    Column("x", Integer, nullable=False),
    Column("y", Integer, nullable=False),
    Column("note", Text, nullable=False),
    Column(
        "created_at",
        Text,
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP"),
    ),
    Column(
        "updated_at",
        Text,
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP"),
    ),
    CheckConstraint("page_number >= 1"),
    CheckConstraint("x >= 0 AND y >= 0"),
)

Index(
    "idx_image_annotations_record_page",
    image_annotations.c.record_id,
    image_annotations.c.page_number,
)
