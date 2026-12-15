
"""SQLite storage for AI predictions and teacher reviews."""

import os
import json
import sqlite3
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from sqlalchemy import bindparam, text
from sqlalchemy.engine import URL

from app.db_engine import create_database_engine
from app.models import metadata
from functools import lru_cache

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



@lru_cache(maxsize=2)
def get_cached_postgres_engine(database_key: str, schema_key: str = ""):
    """Reuse one PostgreSQL engine within this process."""

    if database_key.startswith("cloudsql:"):
        return create_database_engine()

    return create_database_engine(database_key)



def get_sqlalchemy_engine():
    """Return the configured SQLite or PostgreSQL engine."""

    database_url = os.getenv("DATABASE_URL")
    socket_path = os.getenv("INSTANCE_UNIX_SOCKET")

    if database_url:
        return get_cached_postgres_engine(database_url, os.getenv("DB_SCHEMA", ""))

    if socket_path:
        return get_cached_postgres_engine(
            f"cloudsql:{socket_path}", os.getenv("DB_SCHEMA", "")
    )


    # Keep SQLite engines separate for local test isolation.
    sqlite_url = URL.create(
        "sqlite",
        database=str(DB_PATH.resolve()),
    )

    return create_database_engine(sqlite_url)





def initialize_database():
    """Initialize database tables using SQLAlchemy metadata."""

    engine = get_sqlalchemy_engine()

    try:
        expected_schema = os.getenv("DB_SCHEMA", "")
        if expected_schema and engine.dialect.name == "postgresql":
            with engine.connect() as connection:
                if connection.execute(text("SELECT current_schema()")).scalar() != expected_schema:
                    raise ValueError("Configured isolated database schema does not exist")
        metadata.create_all(engine, checkfirst=True)
    finally:
        if engine.dialect.name == 'sqlite':
            engine.dispose()






def get_saved_submission(record_id: str):
    """Retrieve stored AI/review state, if present."""

    engine = get_sqlalchemy_engine()

    try:
        with engine.connect() as conn:
            row = conn.execute(
                text("""
                    SELECT *
                    FROM submissions
                    WHERE record_id = :record_id
                """),
                {"record_id": record_id},
            ).mappings().first()

            return dict(row) if row else None

    finally:
        if engine.dialect.name == 'sqlite':
            engine.dispose()




def get_submission_states(record_ids: list[str], *, include_priority: bool = False) -> dict:
    """Read current state in bounded batches, rather than one round trip per row.

    The join follows the current completed OCR run, exactly as the detail API
    does. Missing submissions stay pending; historical runs are never substituted.
    """
    ids = list(dict.fromkeys(record_ids))
    if not ids:
        return {}
    priority_column = (
        "r.priority_assessment_json" if include_priority else "NULL"
    )
    priority_join = (
        "LEFT JOIN ocr_runs r ON s.current_ocr_run_id = r.run_id "
        "AND s.record_id = r.record_id AND r.status = 'completed'"
        if include_priority else ""
    )
    query = text(
        f"SELECT s.*, {priority_column} AS current_priority_json "
        f"FROM submissions s {priority_join} WHERE s.record_id IN :record_ids"
    ).bindparams(bindparam("record_ids", expanding=True))
    engine = get_sqlalchemy_engine()
    states = {}
    try:
        with engine.connect() as conn:
            # Stay below SQLite's parameter limit; reuse one connection throughout.
            for start in range(0, len(ids), 500):
                rows = conn.execute(query, {"record_ids": ids[start:start + 500]}).mappings()
                for row in rows:
                    saved = dict(row)
                    raw_priority = saved.pop("current_priority_json")
                    states[saved["record_id"]] = (
                        saved, json.loads(raw_priority) if raw_priority else None
                    )
        return states
    finally:
        if engine.dialect.name == "sqlite":
            engine.dispose()


def save_ocr_result(
    record_id: str,
    verbatim: str,
    adult_readable: str,
    needs_review: bool,
    is_mock: bool = False,
    model_version: str | None = None,
):
    """Save a model prediction, preserving existing teacher reviews."""

    engine = get_sqlalchemy_engine()

    try:
        with engine.begin() as conn:
            conn.execute(
                text("""
                    INSERT INTO submissions (
                        record_id,
                        ai_status,
                        ai_transcription,
                        ai_interpretation,
                        ai_needs_review,
                        is_mock,
                        model_version
                    )
                    VALUES (
                        :record_id,
                        'completed',
                        :verbatim,
                        :adult_readable,
                        :needs_review,
                        :is_mock,
                        :model_version
                    )

                    ON CONFLICT(record_id) DO UPDATE SET
                        ai_status = 'completed',
                        ai_transcription = excluded.ai_transcription,
                        ai_interpretation = excluded.ai_interpretation,
                        ai_needs_review = excluded.ai_needs_review,
                        is_mock = excluded.is_mock,
                        model_version = excluded.model_version,
                        updated_at = CURRENT_TIMESTAMP
                """),
                {
                    "record_id": record_id,
                    "verbatim": verbatim,
                    "adult_readable": adult_readable,
                    "needs_review": int(needs_review),
                    "is_mock": int(is_mock),
                    "model_version": model_version,
                },
            )

            conn.execute(text("UPDATE submissions SET current_ocr_run_id=NULL WHERE record_id=:record_id"),
                         {"record_id": record_id})

    finally:
        if engine.dialect.name == 'sqlite':
            engine.dispose()






def save_teacher_review(
    record_id: str,
    transcription: str,
    interpretation: str,
    notes: str,
    flagged: bool,
):
    """Persist a teacher review without modifying the AI prediction."""

    engine = get_sqlalchemy_engine()

    try:
        with engine.begin() as conn:
            existing = conn.execute(
                text("""
                    SELECT *
                    FROM submissions
                    WHERE record_id = :record_id
                """),
                {"record_id": record_id},
            ).mappings().first()

            if existing is None:
                raise ValueError(
                    "No OCR result exists for this submission"
                )

            if existing["ai_status"] != "completed":
                raise ValueError(
                    "Submission has not been transcribed"
                )

            # Associate the review with the latest completed OCR run.
            run = conn.execute(
                text("""
                    SELECT run_id
                    FROM ocr_runs
                    WHERE record_id = :record_id
                      AND status = 'completed'
                    ORDER BY completed_at DESC, started_at DESC, run_id DESC
                    LIMIT 1
                """),
                {"record_id": record_id},
            ).mappings().first()

            if run is None:
                raise ValueError(
                    "No completed OCR run exists for this submission"
                )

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

            conn.execute(
                text("""
                    UPDATE submissions
                    SET review_status = :status,
                        teacher_transcription = :transcription,
                        teacher_interpretation = :interpretation,
                        teacher_notes = :notes,
                        reviewed_at = :reviewed_at,
                        updated_at = CURRENT_TIMESTAMP
                    WHERE record_id = :record_id
                """),
                {
                    "status": status,
                    "transcription": transcription,
                    "interpretation": interpretation,
                    "notes": notes,
                    "reviewed_at": reviewed_at,
                    "record_id": record_id,
                },
            )

            # Store a run-specific review for future OCR retrieval.
            conn.execute(
                text("""
                    INSERT INTO teacher_reviews (
                        review_id,
                        run_id,
                        record_id,
                        teacher_transcription,
                        teacher_interpretation,
                        teacher_notes,
                        review_status,
                        reviewed_at
                    )
                    VALUES (
                        :review_id,
                        :run_id,
                        :record_id,
                        :transcription,
                        :interpretation,
                        :notes,
                        :review_status,
                        :reviewed_at
                    )
                """),
                {
                    "review_id": str(uuid.uuid4()),
                    "run_id": run["run_id"],
                    "record_id": record_id,
                    "transcription": transcription,
                    "interpretation": interpretation,
                    "notes": notes,
                    "review_status": status,
                    "reviewed_at": reviewed_at,
                },
            )

        return get_saved_submission(record_id)

    finally:
        if engine.dialect.name == 'sqlite':
            engine.dispose()

class OCRAlreadyRunning(Exception):
    """Another request owns the current document OCR execution."""


def create_ocr_run(
    record_id: str,
    model_version: str | None = None,
    wandb_run_id: str | None = None,
    is_mock: bool = False,
    *, exclusive: bool = False, lease_seconds: float = 300,
):
    """Create history; exclusive API requests serialize a short database claim."""

    run_id = str(uuid.uuid4())
    engine = get_sqlalchemy_engine()

    try:
        with engine.begin() as conn:
            now = datetime.now(timezone.utc)
            if exclusive:
                # SQLite serializes the tiny claim transaction; PostgreSQL locks
                # only this submission row. No connection is held during OCR.
                if engine.dialect.name == 'sqlite':
                    conn.exec_driver_sql("BEGIN IMMEDIATE")
                conn.execute(text("INSERT INTO submissions(record_id) VALUES(:id) ON CONFLICT(record_id) DO NOTHING"), {"id": record_id})
                if engine.dialect.name == 'postgresql':
                    conn.execute(text("SELECT record_id FROM submissions WHERE record_id=:id FOR UPDATE"), {"id": record_id})
                active = conn.execute(text("SELECT run_id, started_at FROM ocr_runs WHERE record_id=:id AND status='processing'"), {"id": record_id}).mappings().all()
                for run in active:
                    started = datetime.fromisoformat(run['started_at']).replace(tzinfo=timezone.utc)
                    if started > now - timedelta(seconds=lease_seconds):
                        raise OCRAlreadyRunning()
                    conn.execute(text("UPDATE ocr_runs SET status='failed',error_message='request_lease_expired',completed_at=CURRENT_TIMESTAMP WHERE run_id=:run"), {"run": run['run_id']})
                conn.execute(text("UPDATE submissions SET ai_status=CASE WHEN ai_transcription IS NULL THEN 'processing' ELSE 'completed' END WHERE record_id=:id"), {"id": record_id})
            conn.execute(
                text("""
                    INSERT INTO ocr_runs (
                        run_id,
                        record_id,
                        model_version,
                        wandb_run_id,
                        status,
                        is_mock, started_at
                    )
                    VALUES (
                        :run_id,
                        :record_id,
                        :model_version,
                        :wandb_run_id,
                        :status,
                        :is_mock, :started_at
                    )
                """),
                {
                    "status": "processing" if exclusive else "pending",
                    "started_at": now.strftime("%Y-%m-%d %H:%M:%S.%f"),
                    "run_id": run_id,
                    "record_id": record_id,
                    "model_version": model_version,
                    "wandb_run_id": wandb_run_id,
                    "is_mock": int(is_mock),
                },
            )

        return run_id

    finally:
        if engine.dialect.name == 'sqlite':
            engine.dispose()






def complete_ocr_run(
    run_id: str,
    verbatim: str,
    adult_readable: str,
    needs_review: bool,
    is_mock: bool = False,
    model_version: str | None = None,
):
    """Store a completed OCR result with its actual model metadata."""

    engine = get_sqlalchemy_engine()

    try:
        with engine.begin() as conn:
            result = conn.execute(
                text("""
                    UPDATE ocr_runs
                    SET status = 'completed',
                        verbatim = :verbatim,
                        adult_readable = :adult_readable,
                        needs_review = :needs_review,
                        is_mock = :is_mock,
                        model_version = :model_version,
                        completed_at = CURRENT_TIMESTAMP,
                        error_message = NULL
                    WHERE run_id = :run_id
                      AND status IN ('pending', 'processing')
                """),
                {
                    "verbatim": verbatim,
                    "adult_readable": adult_readable,
                    "needs_review": int(needs_review),
                    "is_mock": int(is_mock),
                    "model_version": model_version,
                    "run_id": run_id,
                },
            )

            if result.rowcount != 1:
                raise ValueError(
                    "Run not found or already finished"
                )

    finally:
        if engine.dialect.name == 'sqlite':
            engine.dispose()




def fail_ocr_run(run_id: str, error_message: str):
    """Mark an unfinished OCR run as failed."""

    engine = get_sqlalchemy_engine()

    try:
        with engine.begin() as conn:
            result = conn.execute(
                text("""
                    UPDATE ocr_runs
                    SET status = 'failed',
                        error_message = :error_message,
                        completed_at = CURRENT_TIMESTAMP
                    WHERE run_id = :run_id
                      AND status IN ('pending', 'processing')
                """),
                {
                    "error_message": error_message,
                    "run_id": run_id,
                },
            )

            conn.execute(text("""
                UPDATE submissions SET ai_status='failed'
                WHERE record_id=(SELECT record_id FROM ocr_runs WHERE run_id=:run)
                  AND ai_transcription IS NULL
                  AND NOT EXISTS(SELECT 1 FROM ocr_runs r WHERE r.record_id=submissions.record_id AND r.status='processing')
            """), {"run": run_id})
            if result.rowcount != 1:
                raise ValueError(
                    "Run not found or already finished"
                )

    finally:
        if engine.dialect.name == 'sqlite':
            engine.dispose()




def get_ocr_history(record_id: str):
    """Retrieve OCR runs for a submission, newest first."""

    engine = get_sqlalchemy_engine()

    try:
        # SQLite supports rowid, but PostgreSQL does not.
        tie_breaker = (
            "rowid DESC"
            if engine.dialect.name == "sqlite"
            else "run_id DESC"
        )

        query = text(f"""
            SELECT *
            FROM ocr_runs
            WHERE record_id = :record_id
            ORDER BY started_at DESC, {tie_breaker}
        """)

        with engine.connect() as conn:
            rows = conn.execute(
                query,
                {"record_id": record_id},
            ).mappings().all()

            return [dict(row) for row in rows]

    finally:
        if engine.dialect.name == 'sqlite':
            engine.dispose()




def finalize_ocr_run(
    run_id: str,
    record_id: str,
    verbatim: str,
    adult_readable: str,
    needs_review: bool,
    is_mock: bool = False,
    model_version: str | None = None,
    priority_assessment: dict | None = None,
):
    """
    Atomically save the historical OCR run and
    update the latest submission prediction.
    """

    engine = get_sqlalchemy_engine()

    try:
        # Both updates happen in a single transaction.
        with engine.begin() as conn:

            # 1. Complete the intended unfinished OCR run.
            result = conn.execute(
                text("""
                    UPDATE ocr_runs
                    SET status = 'completed',
                        verbatim = :verbatim,
                        adult_readable = :adult_readable,
                        needs_review = :needs_review,
                        is_mock = :is_mock,
                        model_version = :model_version,
                        completed_at = CURRENT_TIMESTAMP,
                        error_message = NULL
                    WHERE run_id = :run_id
                      AND record_id = :record_id
                      AND status IN ('pending', 'processing')
                """),
                {
                    "run_id": run_id,
                    "record_id": record_id,
                    "verbatim": verbatim,
                    "adult_readable": adult_readable,
                    "needs_review": int(needs_review),
                    "is_mock": int(is_mock),
                    "model_version": model_version,
                },
            )

            if result.rowcount != 1:
                raise ValueError(
                    "Run not found, already finished, "
                    "or belongs to another submission"
                )

            # 2. Update the current prediction for Streamlit.
            conn.execute(
                text("""
                    INSERT INTO submissions (
                        record_id,
                        ai_status,
                        ai_transcription,
                        ai_interpretation,
                        ai_needs_review,
                        is_mock,
                        model_version
                    )
                    VALUES (
                        :record_id,
                        'completed',
                        :verbatim,
                        :adult_readable,
                        :needs_review,
                        :is_mock,
                        :model_version
                    )

                    ON CONFLICT(record_id) DO UPDATE SET
                        ai_status = 'completed',
                        ai_transcription = excluded.ai_transcription,
                        ai_interpretation = excluded.ai_interpretation,
                        ai_needs_review = excluded.ai_needs_review,
                        is_mock = excluded.is_mock,
                        model_version = excluded.model_version,
                        updated_at = CURRENT_TIMESTAMP
                """),
                {
                    "record_id": record_id,
                    "verbatim": verbatim,
                    "adult_readable": adult_readable,
                    "needs_review": int(needs_review),
                    "is_mock": int(is_mock),
                    "model_version": model_version,
                },
            )

            # Priority belongs to this OCR run and commits with the prediction.
            priority = dict(priority_assessment or {"status": "not_scored", "score": None,
                                                    "reason": "no_feature_metadata"})
            priority["run_id"] = run_id
            scored = priority["status"] == "scored"
            conn.execute(text("""
                UPDATE ocr_runs SET priority_score=:score, priority_flag=:flag,
                    priority_model_version=:version, priority_assessment_json=:payload
                WHERE run_id=:run_id AND record_id=:record_id
            """), {"run_id": run_id, "record_id": record_id,
                    "score": priority.get("score") if scored else None,
                    "flag": int(priority["score"] >= priority["threshold"]) if scored else None,
                    "version": priority.get("model_id") if scored else None,
                    "payload": json.dumps(priority, allow_nan=False)})
            conn.execute(text("UPDATE submissions SET current_ocr_run_id=:run WHERE record_id=:id"),
                         {"run": run_id, "id": record_id})

        # engine.begin() commits both operations together.
        # Any exception rolls back the entire transaction.

    finally:
        if engine.dialect.name == 'sqlite':
            engine.dispose()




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
    reviewed_at = datetime.now(timezone.utc).isoformat()
    engine = get_sqlalchemy_engine()

    try:
        with engine.begin() as conn:

            # 1. Retrieve the exact OCR run being reviewed.
            run = conn.execute(
                text("""
                    SELECT *
                    FROM ocr_runs
                    WHERE run_id = :run_id
                      AND record_id = :record_id
                """),
                {
                    "run_id": run_id,
                    "record_id": record_id,
                },
            ).mappings().first()

            if run is None:
                raise ValueError(
                    "OCR run not found for this submission"
                )

            if run["status"] != "completed":
                raise ValueError(
                    "Cannot review an unfinished OCR run"
                )

            # 2. Determine the teacher review status.
            if flagged:
                review_status = "flagged"

            elif (
                transcription != (run["verbatim"] or "")
                or interpretation != (run["adult_readable"] or "")
            ):
                review_status = "edited"

            else:
                review_status = "approved"

            # 3. Save a NEW review without overwriting
            # existing reviews.
            conn.execute(
                text("""
                    INSERT INTO teacher_reviews (
                        review_id,
                        run_id,
                        record_id,
                        teacher_transcription,
                        teacher_interpretation,
                        teacher_notes,
                        review_status,
                        reviewed_at
                    )
                    VALUES (
                        :review_id,
                        :run_id,
                        :record_id,
                        :transcription,
                        :interpretation,
                        :notes,
                        :review_status,
                        :reviewed_at
                    )
                """),
                {
                    "review_id": review_id,
                    "run_id": run_id,
                    "record_id": record_id,
                    "transcription": transcription,
                    "interpretation": interpretation,
                    "notes": notes,
                    "review_status": review_status,
                    "reviewed_at": reviewed_at,
                },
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

    finally:
        if engine.dialect.name == 'sqlite':
            engine.dispose()


def get_ocr_run(run_id: str):
    """Retrieve one OCR run by its unique ID."""

    engine = get_sqlalchemy_engine()

    try:
        with engine.connect() as conn:
            row = conn.execute(
                text("""
                    SELECT *
                    FROM ocr_runs
                    WHERE run_id = :run_id
                """),
                {"run_id": run_id},
            ).mappings().first()

            return dict(row) if row else None

    finally:
        if engine.dialect.name == 'sqlite':
            engine.dispose()




def get_run_reviews(run_id: str):
    """Retrieve all teacher reviews for one OCR run."""

    engine = get_sqlalchemy_engine()

    try:
        tie_breaker = (
            "rowid ASC"
            if engine.dialect.name == "sqlite"
            else "review_id ASC"
        )

        query = text(f"""
            SELECT *
            FROM teacher_reviews
            WHERE run_id = :run_id
            ORDER BY reviewed_at ASC, {tie_breaker}
        """)

        with engine.connect() as conn:
            rows = conn.execute(
                query,
                {"run_id": run_id},
            ).mappings().all()

            return [dict(row) for row in rows]

    finally:
        if engine.dialect.name == 'sqlite':
            engine.dispose()



def get_relevant_teacher_reviews(
    record_id: str,
    limit: int = 3,
    allowed_record_ids: list[str] | None = None,
) -> list[dict]:
    """
    Retrieve the latest usable teacher feedback per other composition.

    Callers can restrict candidates to matching manifest metadata. Mock
    predictions, current-document answers and superseded/flagged feedback
    are excluded. Adult-only edits and notes-only feedback are retained.
    """

    limit = max(1, min(limit, 5))
    if allowed_record_ids is not None and not allowed_record_ids:
        return []
    engine = get_sqlalchemy_engine()

    try:
        tie_breaker = "t.rowid" if engine.dialect.name == "sqlite" else "t.review_id"
        scope = "AND t.record_id IN :allowed_record_ids" if allowed_record_ids is not None else ""
        query = text(f"""
            WITH latest_feedback AS (
                SELECT
                    t.review_id, t.run_id, t.record_id, t.reviewed_at,
                    t.review_status,
                    r.verbatim AS original_text,
                    t.teacher_transcription AS corrected_text,
                    r.adult_readable AS original_interpretation,
                    t.teacher_interpretation AS corrected_interpretation,
                    t.teacher_notes,
                    ROW_NUMBER() OVER (
                        PARTITION BY t.record_id
                        ORDER BY t.reviewed_at DESC, {tie_breaker} DESC
                    ) AS feedback_rank
                FROM teacher_reviews AS t
                JOIN ocr_runs AS r
                  ON t.run_id = r.run_id AND t.record_id = r.record_id
                WHERE t.record_id != :record_id
                  AND r.status = 'completed'
                  AND r.is_mock = 0
                  {scope}
            )
            SELECT review_id, run_id, record_id, original_text, corrected_text,
                   original_interpretation, corrected_interpretation, teacher_notes
            FROM latest_feedback
            WHERE feedback_rank = 1
              AND review_status IN ('edited', 'approved')
              AND (
                  COALESCE(corrected_text, '') != COALESCE(original_text, '')
                  OR COALESCE(corrected_interpretation, '') != COALESCE(original_interpretation, '')
                  OR TRIM(COALESCE(teacher_notes, '')) != ''
              )
            ORDER BY reviewed_at DESC, review_id DESC
            LIMIT :limit
        """)
        parameters = {"record_id": record_id, "limit": limit}
        if allowed_record_ids is not None:
            query = query.bindparams(bindparam("allowed_record_ids", expanding=True))
            parameters["allowed_record_ids"] = allowed_record_ids
        with engine.connect() as conn:
            rows = conn.execute(
                query, parameters,
            ).mappings().all()

            return [dict(row) for row in rows]

    finally:
        if engine.dialect.name == "sqlite":
            engine.dispose()


def get_submission_priority(record_id: str):
    engine = get_sqlalchemy_engine()
    try:
        with engine.connect() as conn:
            row = conn.execute(text("""
                SELECT r.priority_assessment_json FROM ocr_runs r
                JOIN submissions s ON s.current_ocr_run_id=r.run_id AND s.record_id=r.record_id
                WHERE s.record_id=:record_id AND r.status='completed'
            """), {"record_id": record_id}).first()
            return json.loads(row[0]) if row and row[0] else None
    finally:
        if engine.dialect.name == 'sqlite': engine.dispose()


def save_uploaded_document(
    record_id: str,
    student_id: str,
    instrument: str,
    page_paths: list[str],
    filename: str | None,
    file_type: str,
    source_sha256: str,
    forced: bool,
    upload_checks: dict,
) -> None:
    """Record a scan a teacher uploaded; its pages are already saved."""

    engine = get_sqlalchemy_engine()

    try:
        with engine.begin() as conn:
            conn.execute(
                text("""
                    INSERT INTO uploaded_documents (
                        record_id, student_id, instrument, page_paths,
                        filename, file_type, source_sha256, forced,
                        upload_checks_json
                    ) VALUES (
                        :record_id, :student_id, :instrument, :page_paths,
                        :filename, :file_type, :source_sha256, :forced,
                        :upload_checks_json
                    )
                """),
                {
                    "record_id": record_id,
                    "student_id": student_id,
                    "instrument": instrument,
                    "page_paths": json.dumps(page_paths),
                    "filename": filename,
                    "file_type": file_type,
                    "source_sha256": source_sha256,
                    "forced": int(forced),
                    "upload_checks_json": json.dumps(upload_checks),
                },
            )
    finally:
        if engine.dialect.name == "sqlite":
            engine.dispose()


def list_uploaded_documents() -> list[dict]:
    """Return every uploaded scan, oldest first."""

    engine = get_sqlalchemy_engine()

    try:
        with engine.connect() as conn:
            rows = conn.execute(
                text("""
                    SELECT *
                    FROM uploaded_documents
                    ORDER BY created_at, record_id
                """)
            ).mappings().all()

            return [dict(row) for row in rows]
    finally:
        if engine.dialect.name == "sqlite":
            engine.dispose()


# ------------------------------------------------------------
# Handwriting image annotations
# ------------------------------------------------------------

def list_image_annotations(record_id: str, page_number: int) -> list[dict]:
    """Retrieve annotations for one handwriting page."""
    engine = get_sqlalchemy_engine()
    try:
        with engine.connect() as conn:
            rows = conn.execute(
                text("""
                    SELECT *
                    FROM image_annotations
                    WHERE record_id = :record_id
                      AND page_number = :page_number
                    ORDER BY created_at, annotation_id
                """),
                {
                    "record_id": record_id,
                    "page_number": page_number,
                },
            ).mappings().all()
            return [dict(row) for row in rows]
    finally:
        if engine.dialect.name == "sqlite":
            engine.dispose()


def create_image_annotation(
    record_id: str,
    page_number: int,
    x: int,
    y: int,
    note: str,
) -> dict:
    """Create a new handwriting annotation."""
    annotation_id = str(uuid.uuid4())
    engine = get_sqlalchemy_engine()

    try:
        with engine.begin() as conn:
            conn.execute(
                text("""
                    INSERT INTO image_annotations (
                        annotation_id, record_id, page_number,
                        x, y, note
                    )
                    VALUES (
                        :annotation_id, :record_id, :page_number,
                        :x, :y, :note
                    )
                """),
                {
                    "annotation_id": annotation_id,
                    "record_id": record_id,
                    "page_number": page_number,
                    "x": x,
                    "y": y,
                    "note": note,
                },
            )

            row = conn.execute(
                text("""
                    SELECT *
                    FROM image_annotations
                    WHERE annotation_id = :annotation_id
                """),
                {"annotation_id": annotation_id},
            ).mappings().one()

            return dict(row)
    finally:
        if engine.dialect.name == "sqlite":
            engine.dispose()


def update_image_annotation(
    annotation_id: str,
    note: str,
) -> dict | None:
    """Update an existing annotation."""
    engine = get_sqlalchemy_engine()

    try:
        with engine.begin() as conn:
            result = conn.execute(
                text("""
                    UPDATE image_annotations
                    SET note = :note,
                        updated_at = CURRENT_TIMESTAMP
                    WHERE annotation_id = :annotation_id
                """),
                {
                    "annotation_id": annotation_id,
                    "note": note,
                },
            )

            if result.rowcount == 0:
                return None

            row = conn.execute(
                text("""
                    SELECT *
                    FROM image_annotations
                    WHERE annotation_id = :annotation_id
                """),
                {"annotation_id": annotation_id},
            ).mappings().one()

            return dict(row)
    finally:
        if engine.dialect.name == "sqlite":
            engine.dispose()


def delete_image_annotation(annotation_id: str) -> bool:
    """Delete an annotation."""
    engine = get_sqlalchemy_engine()

    try:
        with engine.begin() as conn:
            result = conn.execute(
                text("""
                    DELETE FROM image_annotations
                    WHERE annotation_id = :annotation_id
                """),
                {"annotation_id": annotation_id},
            )
            return result.rowcount > 0
    finally:
        if engine.dialect.name == "sqlite":
            engine.dispose()
