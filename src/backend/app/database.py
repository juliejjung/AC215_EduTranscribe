
"""SQLite storage for AI predictions and teacher reviews."""

import os
import sqlite3
from pathlib import Path

DB_PATH = Path(
    os.getenv("DATABASE_PATH", "./data/assessment.db")
)


def get_connection():
    """Create a database connection."""

    DB_PATH.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    connection = sqlite3.connect(
        DB_PATH,
        timeout=30,
    )

    connection.row_factory = sqlite3.Row
    return connection


def initialize_database():
    """Create application tables if they do not exist."""

    with get_connection() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS submissions (
                record_id TEXT PRIMARY KEY,
                ai_status TEXT NOT NULL DEFAULT 'pending',
                ai_transcription TEXT,
                ai_interpretation TEXT,
                ai_needs_review INTEGER NOT NULL DEFAULT 0,
                is_mock INTEGER NOT NULL DEFAULT 0,
                model_version TEXT,
                review_status TEXT NOT NULL DEFAULT 'not_reviewed',
                teacher_transcription TEXT,
                teacher_interpretation TEXT,
                teacher_notes TEXT,
                reviewed_at TEXT,
                updated_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """)


def get_saved_submission(record_id: str):
    """Retrieve stored AI/review state, if present."""

    with get_connection() as conn:
        row = conn.execute(
            "SELECT * FROM submissions WHERE record_id = ?",
            (record_id,),
        ).fetchone()

    return dict(row) if row else None


def save_ocr_result(
    record_id: str,
    verbatim: str,
    adult_readable: str,
    needs_review: bool,
    is_mock: bool = False,
    model_version: str | None = None,
):
    """Save a model prediction, preserving existing teacher reviews."""

    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO submissions (
                record_id,
                ai_status,
                ai_transcription,
                ai_interpretation,
                ai_needs_review,
                is_mock,
                model_version
            )
            VALUES (?, 'completed', ?, ?, ?, ?, ?)

            ON CONFLICT(record_id) DO UPDATE SET
                ai_status = 'completed',
                ai_transcription = excluded.ai_transcription,
                ai_interpretation = excluded.ai_interpretation,
                ai_needs_review = excluded.ai_needs_review,
                is_mock = excluded.is_mock,
                model_version = excluded.model_version,
                updated_at = CURRENT_TIMESTAMP
            """,
            (
                record_id,
                verbatim,
                adult_readable,
                int(needs_review),
                int(is_mock),
                model_version,
            ),
        )



from datetime import datetime, timezone


def save_teacher_review(
    record_id: str,
    transcription: str,
    interpretation: str,
    notes: str,
    flagged: bool,
):
    """Persist a teacher review without modifying the AI prediction."""

    existing = get_saved_submission(record_id)

    if existing is None:
        raise ValueError("No OCR result exists for this submission")

    if existing["ai_status"] != "completed":
        raise ValueError("Submission has not been transcribed")

    if flagged:
        status = "flagged"
    elif (
        transcription != (existing["ai_transcription"] or "")
        or interpretation != (existing["ai_interpretation"] or "")
    ):
        status = "edited"
    else:
        status = "approved"

    reviewed_at = datetime.now(timezone.utc).isoformat()

    with get_connection() as conn:
        conn.execute(
            """
            UPDATE submissions
            SET review_status = ?,
                teacher_transcription = ?,
                teacher_interpretation = ?,
                teacher_notes = ?,
                reviewed_at = ?,
                updated_at = CURRENT_TIMESTAMP
            WHERE record_id = ?
            """,
            (
                status,
                transcription,
                interpretation,
                notes,
                reviewed_at,
                record_id,
            ),
        )

    return get_saved_submission(record_id)
