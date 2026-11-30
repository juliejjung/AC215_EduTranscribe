"""Teacher-feedback persistence, selection, and the final model-request boundary."""
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
from types import ModuleType, SimpleNamespace

import httpx
from PIL import Image
import pytest
from fastapi.testclient import TestClient

from app import database, main


@pytest.fixture
def memory_app(tmp_path, monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("INSTANCE_UNIX_SOCKET", raising=False)
    monkeypatch.setattr(database, "DB_PATH", tmp_path/"memory.db")
    monkeypatch.setenv("ENABLE_OCR_RETRIEVAL", "true")
    Image.new("RGB", (24, 24), "white").save(tmp_path/"page.png")
    records = {
        key: {"record_id": key, "student_id": key+"-student",
              "cohort": cohort, "instrument": instrument,
              "student_data_match_status": "matched",
              "rendered_page_paths": '["page.png"]',
              "verbatim_text": "REFERENCE_MUST_NOT_REACH_MODEL",
              "adult_translation_text": "ADULT_REFERENCE_MUST_NOT_REACH_MODEL"}
        for key, cohort, instrument in [
            ("source", "cohort-A", "PETS"), ("target", "cohort-A", "PETS"),
            ("other-year", "cohort-B", "PETS"), ("other-task", "cohort-A", "TEWL"),
        ]
    }
    monkeypatch.setattr(main, "DATA_OUTPUT_DIR", tmp_path)
    monkeypatch.setattr(main, "load_manifest", lambda: list(records.values()))
    monkeypatch.setattr(main, "get_record", lambda key: records[key])
    with TestClient(main.app) as client:
        yield client, records, tmp_path


def seed_run(record_id, *, mock=False):
    run_id = database.create_ocr_run(record_id)
    database.finalize_ocr_run(run_id, record_id, "I lik dog", "I like dog",
                             True, is_mock=mock, model_version="synthetic-test")
    return run_id


@pytest.mark.parametrize("kind", ["adult_only", "notes_only"])
def test_adult_and_notes_feedback_survive_a_new_process(memory_app, kind):
    client, _, tmp_path = memory_app
    seed_run("source")
    body = {"transcription": "I lik dog", "interpretation": "I like dog",
            "notes": "", "flagged": False}
    if kind == "adult_only":
        body["interpretation"] = "I like a dog"
    else:
        body["notes"] = "Preserve repetitions."
    assert client.post("/submissions/source/review", json=body).status_code == 200
    # A fresh Python process reads the same database, with no session memory.
    environment = {key: value for key, value in os.environ.items()
                   if key not in {"DATABASE_URL", "INSTANCE_UNIX_SOCKET"}}
    environment["DATABASE_PATH"] = str(tmp_path/"memory.db")
    environment["PYTHONPATH"] = str(Path(__file__).resolve().parents[1])
    output = subprocess.check_output([sys.executable, "-c",
        "import json; from app.database import get_relevant_teacher_reviews; "
        "print(json.dumps(get_relevant_teacher_reviews('target', allowed_record_ids=['source'])))"],
        env=environment, text=True)
    reviews = json.loads(output)
    assert len(reviews) == 1
    context = json.loads(main.format_teacher_context(reviews))[0]
    assert "original_ocr" not in context  # unchanged verbatim is not copied as a correction
    if kind == "adult_only":
        assert context["teacher_interpretation"] == "I like a dog"
    else:
        assert context["teacher_notes"] == "Preserve repetitions."


def test_latest_feedback_replaces_old_and_flagging_revokes_it(memory_app):
    _, _, _ = memory_app
    run = seed_run("source")
    first = database.save_run_review(run, "source", "First correction", "I like dog")
    second = database.save_run_review(run, "source", "Latest correction", "I like dog")
    reviews = database.get_relevant_teacher_reviews("target", allowed_record_ids=["source"])
    assert [r["review_id"] for r in reviews] == [second["review_id"]]
    assert first["review_id"] != second["review_id"]
    database.save_run_review(run, "source", "Latest correction", "I like dog", flagged=True)
    assert database.get_relevant_teacher_reviews("target", allowed_record_ids=["source"]) == []


def test_mock_same_document_and_empty_scope_are_excluded(memory_app):
    client, _, _ = memory_app
    seed_run("source", mock=True)
    assert client.post("/submissions/source/review", json={
        "transcription": "I like dog", "interpretation": "I like dog"}).status_code == 200
    assert database.get_relevant_teacher_reviews("target") == []
    seed_run("target")
    assert client.post("/submissions/target/review", json={
        "transcription": "I like dog", "interpretation": "I like dog"}).status_code == 200
    assert database.get_relevant_teacher_reviews("target") == []
    assert database.get_relevant_teacher_reviews("source", allowed_record_ids=[]) == []


def test_feedback_reaches_actual_ocr_form_and_model_input(memory_app, monkeypatch):
    client, _, _ = memory_app
    # Load the actual OCR app under temporary module aliases because both services
    # use the package name `app`. Only external inference and dotenv are replaced.
    ocr_root = Path(__file__).resolve().parents[2]/"ocr-agent"/"app"
    captured = []
    fake_openai = ModuleType("openai")

    class FakeOpenAI:
        def __init__(self):
            self.responses = self

        def parse(self, **kwargs):
            captured.append(kwargs)
            result = sys.modules["app.schemas"].OCRResult(
                verbatim="I lik dog", adult_readable="I like dog",
                description="Synthetic model response", uncertain_spans=[],
                notes=[], needs_review=False)
            return SimpleNamespace(output_parsed=result)

    fake_openai.OpenAI = FakeOpenAI
    fake_dotenv = ModuleType("dotenv")
    fake_dotenv.load_dotenv = lambda *args, **kwargs: None
    monkeypatch.setitem(sys.modules, "openai", fake_openai)
    monkeypatch.setitem(sys.modules, "dotenv", fake_dotenv)
    for name in ["schemas", "prompts", "ocr_agent", "chat_service", "api"]:
        spec = importlib.util.spec_from_file_location("app."+name, ocr_root/(name+".py"))
        module = importlib.util.module_from_spec(spec)
        monkeypatch.setitem(sys.modules, "app."+name, module)
        spec.loader.exec_module(module)
    ocr_api = sys.modules["app.api"]
    monkeypatch.setattr(ocr_api, "OCR_MODE", "live")
    monkeypatch.setenv("OCR_MEMORY_AUDIT", "true")
    monkeypatch.setenv("OPENAI_API_KEY", "synthetic-key-never-sent")
    monkeypatch.setattr(main, "OCR_SERVICE_URL", "http://synthetic-ocr")

    async def headers():
        return {}

    monkeypatch.setattr(main, "get_ocr_auth_headers", headers)
    original_client = httpx.AsyncClient

    def ocr_client(*args, **kwargs):
        kwargs["transport"] = httpx.ASGITransport(app=ocr_api.app)
        return original_client(*args, **kwargs)

    monkeypatch.setattr(httpx, "AsyncClient", ocr_client)
    for key in ["source", "other-year", "other-task"]:
        seed_run(key)
        assert client.post(f"/submissions/{key}/review", json={
            "transcription": "I lik dog", "interpretation": "I like a dog",
            "notes": "SOURCE_FEEDBACK" if key == "source" else "UNRELATED_FEEDBACK",
        }).status_code == 200
    response = client.post("/documents/target/transcribe")
    assert response.status_code == 200, response.text
    assert response.json()["memory"]["retrieved_review_count"] == 1
    assert response.json()["ocr_result"]["memory_context_received"] is True
    assert response.json()["memory"]["context_sha256"] == response.json()["ocr_result"]["memory_context_sha256"]
    assert response.json()["ocr_result"]["prompt_version"] == "v5"
    assert len(captured) == 1
    assert captured[0]["instructions"] == (ocr_root/"prompt_templates/v5.txt").read_text()
    text = captured[0]["input"][0]["content"][0]["text"]
    assert "SOURCE_FEEDBACK" in text
    assert '"teacher_interpretation": "I like a dog"' in text
    assert "UNRELATED_FEEDBACK" not in text
    assert "REFERENCE_MUST_NOT_REACH_MODEL" not in text
    assert "must not change verbatim" in text
    assert captured[0]["store"] is False
    assert database.get_saved_submission("source")["ai_transcription"] == "I lik dog"
    # The same code path must send no memory when the flag is off.
    monkeypatch.setenv("ENABLE_OCR_RETRIEVAL", "false")
    response = client.post("/documents/target/transcribe")
    assert response.status_code == 200
    assert response.json()["memory"] == {
        "enabled": False, "retrieved_review_count": 0, "source_review_ids": [], "context_sha256": None}
    assert "SOURCE_FEEDBACK" not in captured[-1]["input"][0]["content"][0]["text"]
