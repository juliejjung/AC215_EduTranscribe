
"""SQLite storage for AI predictions and teacher reviews."""

import os
import sqlite3
import uuid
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

        # Existing MS2 table: stores current AI prediction
        # and current teacher review.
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

        # New MS3 table: stores every OCR execution separately.
        conn.execute("""
            CREATE TABLE IF NOT EXISTS ocr_runs (
                run_id TEXT PRIMARY KEY,
                record_id TEXT NOT NULL,
                model_version TEXT,
                wandb_run_id TEXT,

                status TEXT NOT NULL DEFAULT 'pending'
                    CHECK (status IN (
                        'pending',
                        'processing',
                        'completed',
                        'failed'
                    )),

                verbatim TEXT,
                adult_readable TEXT,
                needs_review INTEGER NOT NULL DEFAULT 0,
                is_mock INTEGER NOT NULL DEFAULT 0,

                started_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                completed_at TEXT,
                error_message TEXT
            )
        """)

        # Index for retrieving all OCR runs for one submission.
        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_ocr_runs_record_id
            ON ocr_runs(record_id, started_at)
        """)

	
        # MS3: Store teacher reviews for individual OCR runs.
        conn.execute("""
            CREATE TABLE IF NOT EXISTS teacher_reviews (
                review_id TEXT PRIMARY KEY,
                run_id TEXT NOT NULL,
                record_id TEXT NOT NULL,

                teacher_transcription TEXT NOT NULL,
                teacher_interpretation TEXT NOT NULL,
                teacher_notes TEXT,

                review_status TEXT NOT NULL
                    CHECK (review_status IN (
                        'approved',
                        'edited',
                        'flagged'
                    )),

                reviewed_at TEXT NOT NULL
                    DEFAULT CURRENT_TIMESTAMP,

                FOREIGN KEY (run_id)
                    REFERENCES ocr_runs(run_id)
            )
        """)

        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_teacher_reviews_run
            ON teacher_reviews(run_id, reviewed_at)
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


def create_ocr_run(
    record_id: str,
    model_version: str | None = None,
    wandb_run_id: str | None = None,
    is_mock: bool = False,
):
    """Create a new OCR run without overwriting previous runs."""

    run_id = str(uuid.uuid4())

    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO ocr_runs (
                run_id,
                record_id,
                model_version,
                wandb_run_id,
                status,
                is_mock
            )
            VALUES (?, ?, ?, ?, 'pending', ?)
            """,
            (
                run_id,
                record_id,
                model_version,
                wandb_run_id,
                int(is_mock),
            ),
        )

    return run_id




def complete_ocr_run(
    run_id: str,
    verbatim: str,
    adult_readable: str,
    needs_review: bool,
    is_mock: bool = False,
    model_version: str | None = None,
):
    """Store a completed OCR result with its actual model metadata."""

    with get_connection() as conn:
        cursor = conn.execute(
            """
            UPDATE ocr_runs
            SET status = 'completed',
                verbatim = ?,
                adult_readable = ?,
                needs_review = ?,
                is_mock = ?,
                model_version = ?,
                completed_at = CURRENT_TIMESTAMP,
                error_message = NULL
            WHERE run_id = ?
              AND status IN ('pending', 'processing')
            """,
            (
                verbatim,
                adult_readable,
                int(needs_review),
                int(is_mock),
                model_version,
                run_id,
            ),
        )

        if cursor.rowcount != 1:
            raise ValueError(
                "Run not found or already finished"
            )




def fail_ocr_run(run_id: str, error_message: str):
    """Mark an unfinished OCR run as failed."""

    with get_connection() as conn:
        cursor = conn.execute(
            """
            UPDATE ocr_runs
            SET status = 'failed',
                error_message = ?,
                completed_at = CURRENT_TIMESTAMP
            WHERE run_id = ?
              AND status IN ('pending', 'processing')
            """,
            (error_message, run_id),
        )

        if cursor.rowcount != 1:
            raise ValueError(
                "Run not found or already finished"
            )


def get_ocr_history(record_id: str):
    """Retrieve OCR runs for a submission, newest first."""

    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT *
            FROM ocr_runs
            WHERE record_id = ?
            ORDER BY started_at DESC, rowid DESC
            """,
            (record_id,),
        ).fetchall()

    return [dict(row) for row in rows]


def finalize_ocr_run(
    run_id: str,
    record_id: str,
    verbatim: str,
    adult_readable: str,
    needs_review: bool,
    is_mock: bool = False,
    model_version: str | None = None,
):
    """
    Atomically save the historical OCR run and
    update the latest submission prediction.
    """

    with get_connection() as conn:

        # Complete exactly the intended unfinished run.
        cursor = conn.execute(
            """
            UPDATE ocr_runs
            SET status = 'completed',
                verbatim = ?,
                adult_readable = ?,
                needs_review = ?,
                is_mock = ?,
                model_version = ?,
                completed_at = CURRENT_TIMESTAMP,
                error_message = NULL
            WHERE run_id = ?
              AND record_id = ?
              AND status IN ('pending', 'processing')
            """,
            (
                verbatim,
                adult_readable,
                int(needs_review),
                int(is_mock),
                model_version,
                run_id,
                record_id,
            ),
        )

        if cursor.rowcount != 1:
            raise ValueError(
                "Run not found, already finished, "
                "or belongs to another submission"
            )

        # Update the current prediction used by Streamlit.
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

    # Exiting the context commits both changes together.
    # If an exception occurs, SQLite rolls both back.



def save_run_review(
    run_id: str,
    record_id: str,
    transcription: str,
    interpretation: str,
    notes: str = "",
    flagged: bool = False,
):
    """Save a teacher review for a specific completed OCR run."""

    review_id = str(uuid.uuid4())

    with get_connection() as conn:

        # Retrieve the exact OCR run being reviewed.
        run = conn.execute(
            """
            SELECT *
            FROM ocr_runs
            WHERE run_id = ?
              AND record_id = ?
            """,
            (run_id, record_id),
        ).fetchone()

        if run is None:
            raise ValueError(
                "OCR run not found for this submission"
            )

        if run["status"] != "completed":
            raise ValueError(
                "Cannot review an unfinished OCR run"
            )

        # Determine the teacher review status.
        if flagged:
            review_status = "flagged"

        elif (
            transcription != (run["verbatim"] or "")
            or interpretation != (run["adult_readable"] or "")
        ):
            review_status = "edited"

        else:
            review_status = "approved"

        # Save a NEW review rather than overwriting
        # a previous review.
        conn.execute(
            """
            INSERT INTO teacher_reviews (
                review_id,
                run_id,
                record_id,
                teacher_transcription,
                teacher_interpretation,
                teacher_notes,
                review_status
            )
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                review_id,
                run_id,
                record_id,
                transcription,
                interpretation,
                notes,
                review_status,
            ),
        )

    return {
        "review_id": review_id,
        "run_id": run_id,
        "record_id": record_id,
        "review_status": review_status,
        "teacher_transcription": transcription,
        "teacher_interpretation": interpretation,
        "teacher_notes": notes,
    }


def get_ocr_run(run_id: str):
    """Retrieve one OCR run by its unique ID."""

    with get_connection() as conn:
        row = conn.execute(
            """
            SELECT *
            FROM ocr_runs
            WHERE run_id = ?
            """,
            (run_id,),
        ).fetchone()

    return dict(row) if row else None


def get_run_reviews(run_id: str):
    """Retrieve all teacher reviews for one OCR run."""

    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT *
            FROM teacher_reviews
            WHERE run_id = ?
            ORDER BY reviewed_at ASC, rowid ASC
            """,
            (run_id,),
        ).fetchall()

    return [dict(row) for row in rows]

