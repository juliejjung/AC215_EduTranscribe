
"""Tests for MS3 OCR run history and API integration."""

import importlib
import json
import sqlite3
from unittest.mock import AsyncMock

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from app import database
from sqlalchemy.exc import IntegrityError

main = importlib.import_module("app.main")


@pytest.fixture
def client_and_record(tmp_path, monkeypatch):
    """Provide an isolated database and synthetic document."""

    # Never use the real assessment database in tests.
    monkeypatch.setattr(
        database,
        "DB_PATH",
        tmp_path / "test_assessment.db",
    )

    # Create a synthetic processed page.
    image_path = tmp_path / "page.png"
    image_path.write_bytes(b"synthetic-image-data")

    # Use a synthetic manifest record.
    record = {
        "record_id": "synthetic-001",
        "student_id": "synthetic-student",
        "instrument": "BEAVER",
        "rendered_page_paths": json.dumps(["page.png"]),
        "student_data_match_status": "matched",
    }

    monkeypatch.setattr(
        main,
        "DATA_OUTPUT_DIR",
        tmp_path,
    )

    monkeypatch.setattr(
        main,
        "get_record",
        lambda record_id: (
            record
            if record_id == "synthetic-001"
            else (_ for _ in ()).throw(
                HTTPException(404, "Record not found")
            )
        ),
    )

    # TestClient startup initializes the temporary DB.
    with TestClient(main.app) as client:
        yield client, record


def test_multiple_ocr_runs(client_and_record, monkeypatch):
    """Repeated transcription requests retain separate runs."""

    client, record = client_and_record
    record_id = record["record_id"]

    mock_ocr = AsyncMock(
        side_effect=[
            {
                "verbatim": "I lik my dog",
                "adult_readable": "I like my dog",
                "needs_review": True,
                "is_mock": True,
            },
            {
                "verbatim": "I like my dog",
                "adult_readable": "I like my dog",
                "needs_review": False,
                "is_mock": True,
            },
        ]
    )

    monkeypatch.setattr(
        main,
        "call_composition_ocr",
        mock_ocr,
    )

    # Transcribe the same document twice.
    response1 = client.post(
        f"/documents/{record_id}/transcribe"
    )
    response2 = client.post(
        f"/documents/{record_id}/transcribe"
    )

    assert response1.status_code == 200
    assert response2.status_code == 200

    run1 = response1.json()["run_id"]
    run2 = response2.json()["run_id"]

    # Each OCR execution must have a unique ID.
    assert run1 != run2

    # Retrieve run history through FastAPI.
    history_response = client.get(
        f"/submissions/{record_id}/runs"
    )

    assert history_response.status_code == 200

    runs = history_response.json()["runs"]

    assert len(runs) == 2
    assert all(run["status"] == "completed" for run in runs)

    # Verify predictions were not overwritten.
    predictions = {run["verbatim"] for run in runs}

    assert predictions == {
        "I lik my dog",
        "I like my dog",
    }

    # Verify model metadata.
    assert all(run["is_mock"] == 1 for run in runs)
    assert all(
        run["model_version"] == "mock-ocr"
        for run in runs
    )

    # Existing frontend gets the latest prediction.
    saved = database.get_saved_submission(record_id)

    assert saved["ai_transcription"] == "I like my dog"
    assert mock_ocr.await_count == 2


def test_failed_ocr_run(client_and_record, monkeypatch):
    """Failed OCR executions remain visible in history."""

    client, record = client_and_record
    record_id = record["record_id"]

    mock_ocr = AsyncMock(
        side_effect=HTTPException(
            status_code=502,
            detail="Synthetic OCR failure",
        )
    )

    monkeypatch.setattr(
        main,
        "call_composition_ocr",
        mock_ocr,
    )

    response = client.post(
        f"/documents/{record_id}/transcribe"
    )

    assert response.status_code == 502

    history_response = client.get(
        f"/submissions/{record_id}/runs"
    )

    assert history_response.status_code == 200

    runs = history_response.json()["runs"]

    assert len(runs) == 1
    assert runs[0]["status"] == "failed"
    assert runs[0]["error_message"] == "HTTPException"
    assert runs[0]["completed_at"] is not None


def test_teacher_review_preserves_ai_prediction(
    client_and_record,
    monkeypatch,
):
    """Teacher corrections must not overwrite OCR predictions."""

    client, record = client_and_record
    record_id = record["record_id"]

    mock_ocr = AsyncMock(
        return_value={
            "verbatim": "I lik my dog",
            "adult_readable": "I like my dog",
            "needs_review": True,
            "is_mock": False,
        }
    )

    monkeypatch.setattr(
        main,
        "call_composition_ocr",
        mock_ocr,
    )

    response = client.post(
        f"/documents/{record_id}/transcribe"
    )

    assert response.status_code == 200

    # Submit teacher corrections through FastAPI.
    review_response = client.post(
        f"/submissions/{record_id}/review",
        json={
            "transcription": "I like my dog",
            "interpretation": "I like my dog",
            "notes": "Corrected spelling",
            "flagged": False,
        },
    )

    assert review_response.status_code == 200

    saved = database.get_saved_submission(record_id)

    # Original AI prediction remains unchanged.
    assert saved["ai_transcription"] == "I lik my dog"

    # Teacher corrections are stored separately.
    assert saved["teacher_transcription"] == "I like my dog"
    assert saved["review_status"] == "edited"

    # Historical OCR prediction is also preserved.
    history = database.get_ocr_history(record_id)

    assert len(history) == 1
    assert history[0]["verbatim"] == "I lik my dog"
    # The regular Streamlit review endpoint must also create
    # a historical review associated with this OCR run.
    reviews = database.get_run_reviews(history[0]["run_id"])

    assert len(reviews) == 1
    assert reviews[0]["review_status"] == "edited"
    assert reviews[0]["teacher_transcription"] == "I like my dog"

    # Retrieval must exclude the same submission.
    same_record_context = database.get_relevant_teacher_reviews(
        record_id=record_id,
    )
    assert same_record_context == []

    # A different submission can retrieve this correction.
    other_record_context = database.get_relevant_teacher_reviews(
        record_id="synthetic-other-submission",
    )

    assert len(other_record_context) == 1
    assert other_record_context[0]["original_text"] == "I lik my dog"
    assert other_record_context[0]["corrected_text"] == "I like my dog"

    # Verify the correction can be formatted for the OCR agent.
    formatted = main.format_teacher_context(other_record_context)
    context = json.loads(formatted)

    assert context == [
        {
            "original_ocr": "I lik my dog",
            "teacher_correction": "I like my dog",
        }
    ]




def test_finalize_ocr_run_rolls_back_on_failure(tmp_path, monkeypatch):
    """Both database updates must roll back if one fails."""

    # Use an isolated test database.
    monkeypatch.setattr(
        database,
        "DB_PATH",
        tmp_path / "rollback_test.db",
    )

    database.initialize_database()

    record_id = "synthetic-rollback-test"

    # Create a pending OCR run.
    run_id = database.create_ocr_run(
        record_id=record_id,
        model_version="test-model",
        is_mock=True,
    )

    # Simulate a database failure when saving the
    # latest prediction in the submissions table.
    with database.get_connection() as conn:
        conn.execute("""
            CREATE TRIGGER simulate_submission_failure
            BEFORE INSERT ON submissions
            BEGIN
                SELECT RAISE(
                    ABORT,
                    'Synthetic database failure'
                );
            END;
        """)

    # The combined transaction must fail.
    with pytest.raises(IntegrityError):
        database.finalize_ocr_run(
            run_id=run_id,
            record_id=record_id,
            verbatim="Synthetic text",
            adult_readable="Synthetic text",
            needs_review=False,
            is_mock=True,
            model_version="test-model",
        )

    # Check that the historical run was NOT completed.
    history = database.get_ocr_history(record_id)

    assert len(history) == 1
    assert history[0]["status"] == "pending"
    assert history[0]["verbatim"] is None

    # Check that no latest prediction was saved.
    saved = database.get_saved_submission(record_id)

    assert saved is None

def test_run_review_api(client_and_record, monkeypatch):
    """Teacher reviews are saved and retrieved for a specific OCR run."""

    client, record = client_and_record
    record_id = record["record_id"]

    run_id = database.create_ocr_run(record_id=record_id)

    database.finalize_ocr_run(
        run_id=run_id,
        record_id=record_id,
        verbatim="I lik my dog",
        adult_readable="I like my dog",
        needs_review=True,
        is_mock=True,
        model_version="mock-ocr",
    )

    response = client.post(
        f"/runs/{run_id}/reviews",
        json={
            "transcription": "I like my dog",
            "interpretation": "I like my dog",
            "notes": "Corrected spelling",
            "flagged": False,
        },
    )

    assert response.status_code == 201
    assert response.json()["review_status"] == "edited"

    history_response = client.get(
        f"/runs/{run_id}/reviews"
    )

    assert history_response.status_code == 200

    reviews = history_response.json()["reviews"]

    assert len(reviews) == 1
    assert reviews[0]["run_id"] == run_id
    assert reviews[0]["teacher_transcription"] == "I like my dog"

    # The original AI prediction remains unchanged.
    run = database.get_ocr_run(run_id)
    assert run["verbatim"] == "I lik my dog"



def test_teacher_edit_reaches_next_ocr_request(
    client_and_record,
    monkeypatch,
):
    """Correction from synthetic A reaches OCR for synthetic B."""

    client, record_a = client_and_record

    record_b = {
        **record_a,
        "record_id": "synthetic-002",
        "student_id": "synthetic-student-002",
    }

    records = {
        record_a["record_id"]: record_a,
        record_b["record_id"]: record_b,
    }

    def fake_get_record(record_id):
        if record_id not in records:
            raise HTTPException(404, "Record not found")
        return records[record_id]

    monkeypatch.setattr(main, "get_record", fake_get_record)
    monkeypatch.setenv("ENABLE_OCR_RETRIEVAL", "true")

    captured_contexts = []

    async def fake_composition_ocr(images, retrieved_context=None):
        captured_contexts.append(retrieved_context)

        return {
            "verbatim": "I lik my dog",
            "adult_readable": "I like my dog",
            "needs_review": True,
            "is_mock": False,
        }

    monkeypatch.setattr(
        main,
        "call_composition_ocr",
        fake_composition_ocr,
    )

    # Transcribe synthetic A.
    response_a = client.post(
        "/documents/synthetic-001/transcribe"
    )
    assert response_a.status_code == 200
    assert captured_contexts[0] is None

    # Save teacher correction through the regular review endpoint.
    review_response = client.post(
        "/submissions/synthetic-001/review",
        json={
            "transcription": "I like my dog",
            "interpretation": "I like my dog",
            "notes": "Corrected spelling",
            "flagged": False,
        },
    )
    assert review_response.status_code == 200

    # Transcribe synthetic B.
    response_b = client.post(
        "/documents/synthetic-002/transcribe"
    )
    assert response_b.status_code == 200

    # B must receive A's correction.
    assert len(captured_contexts) == 2
    assert captured_contexts[1] is not None

    context = json.loads(captured_contexts[1])

    assert context == [
        {
            "original_ocr": "I lik my dog",
            "teacher_correction": "I like my dog",
        }
    ]


def test_review_priority_classifier_integration(
    client_and_record, monkeypatch
):
    """OCR endpoint returns advisory classifier predictions."""

    client, record = client_and_record
    record_id = record["record_id"]

    # Enable the feature for this test only.
    monkeypatch.setenv("ENABLE_REVIEW_PRIORITY", "true")
    monkeypatch.setenv(
        "REVIEW_PRIORITY_MODEL_PATH",
        "/fake/model.joblib",
    )
    monkeypatch.setenv("ENABLE_OCR_RETRIEVAL", "false")

    # Simulate an OCR response without calling the OCR service.
    ocr_result = {
        "verbatim": "I lik my dog",
        "adult_readable": "I like my dog",
        "uncertain_spans": [
            {"text": "lik", "reason": "Ambiguous handwriting"}
        ],
        "needs_review": True,
        "is_mock": True,
    }

    mock_ocr = AsyncMock(return_value=ocr_result)

    monkeypatch.setattr(
        main,
        "call_composition_ocr",
        mock_ocr,
    )

    # Replace actual classifier inference with a controlled result.
    from app import review_priority

    captured = {}

    def fake_predict_review_priority(
        *, model_path, page_count, ocr_result
    ):
        captured["model_path"] = model_path
        captured["page_count"] = page_count
        captured["ocr_result"] = ocr_result

        return {
            "priority_score": 0.82,
            "priority_flag": True,
            "priority_model_version": "review-priority-test",
        }

    monkeypatch.setattr(
        review_priority,
        "predict_review_priority",
        fake_predict_review_priority,
    )

    # Execute the full FastAPI endpoint.
    response = client.post(
        f"/documents/{record_id}/transcribe"
    )

    assert response.status_code == 200

    body = response.json()

    # Verify the classifier was called correctly.
    assert captured["model_path"] == "/fake/model.joblib"
    assert captured["page_count"] == 1
    assert captured["ocr_result"] == ocr_result

    # Verify the new classifier fields.
    assert body["review_priority"] == {
        "priority_score": 0.82,
        "priority_flag": True,
        "priority_model_version": "review-priority-test",
    }

    # Existing OCR output must remain unchanged.
    assert body["ocr_result"]["verbatim"] == "I lik my dog"
    assert body["ocr_result"]["needs_review"] is True
    assert body["saved"] is True

    # Verify the OCR result was persisted.
    saved = database.get_saved_submission(record_id)

    assert saved["ai_transcription"] == "I lik my dog"
    assert saved["ai_needs_review"] == 1
    
        # Verify classifier predictions are persisted with the OCR run.
    history_response = client.get(
        f"/submissions/{record_id}/runs"
    )

    assert history_response.status_code == 200

    runs = history_response.json()["runs"]
    assert len(runs) == 1

    run = runs[0]

    assert run["priority_score"] == pytest.approx(0.82)
    assert run["priority_flag"] == 1
    assert run["priority_model_version"] == "review-priority-test"

    mock_ocr.assert_awaited_once()