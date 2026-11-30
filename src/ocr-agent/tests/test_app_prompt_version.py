"""App inference must use the exact selected experiment prompt and report its identity."""
import hashlib
from types import SimpleNamespace

from fastapi.testclient import TestClient
from PIL import Image

from app import api, ocr_agent
from app.prompts import PROMPT_VERSION, SYSTEM_PROMPT, build_composition_prompt
from app.schemas import OCRResult


V5_SYSTEM_SHA = "bdd78ef782ebf6a1b2d031726faa833f775beb887fa665a064cb3110b458f3d6"
EXPERIMENT_USER_SHA = "03441a18496d7ddb004334565edc308b989254379066c8ca78c819553078ee9b"


def test_app_inputs_match_frozen_v5_experiment_without_memory():
    assert PROMPT_VERSION == "v5"
    assert hashlib.sha256(SYSTEM_PROMPT.encode()).hexdigest() == V5_SYSTEM_SHA
    assert hashlib.sha256(build_composition_prompt().encode()).hexdigest() == EXPERIMENT_USER_SHA


def test_live_response_identifies_actual_prompt_inputs(tmp_path, monkeypatch):
    image = tmp_path / "synthetic.png"
    Image.new("RGB", (16, 16), "white").save(image)
    captured = {}

    class FakeOpenAI:
        def __init__(self):
            self.responses = self

        def parse(self, **kwargs):
            captured.update(kwargs)
            return SimpleNamespace(output_parsed=OCRResult(
                verbatim="I lik dog", adult_readable="I like dog", description="Synthetic",
                uncertain_spans=[], notes=[], needs_review=False,
            ))

    monkeypatch.setattr(api, "OCR_MODE", "live")
    monkeypatch.setenv("OPENAI_API_KEY", "synthetic-key-never-sent")
    monkeypatch.setenv("OCR_MODEL", "synthetic-test-model")
    monkeypatch.setattr(ocr_agent, "OpenAI", FakeOpenAI)
    context = '[{"teacher_notes": "SYNTHETIC_FEEDBACK"}]'
    with TestClient(api.app) as client:
        response = client.post("/transcribe-composition", data={"retrieved_context": context},
                               files=[("files", ("synthetic.png", image.read_bytes(), "image/png"))])
    assert response.status_code == 200
    body = response.json()
    actual_user = captured["input"][0]["content"][0]["text"]
    assert captured["instructions"] == SYSTEM_PROMPT
    assert "SYNTHETIC_FEEDBACK" in actual_user
    assert "must not change verbatim" in actual_user
    assert captured["store"] is False
    assert body["model"] == "synthetic-test-model"
    assert body["prompt_version"] == "v5"
    assert body["system_prompt_sha256"] == hashlib.sha256(captured["instructions"].encode()).hexdigest()
    assert body["user_prompt_sha256"] == hashlib.sha256(actual_user.encode()).hexdigest()
    assert "SYNTHETIC_FEEDBACK" not in response.text


def test_mock_does_not_claim_selected_prompt_was_run(monkeypatch):
    monkeypatch.setattr(api, "OCR_MODE", "mock")
    with TestClient(api.app) as client:
        body = client.post("/transcribe-composition", files=[
            ("files", ("synthetic.png", b"mock-only", "image/png"))]).json()
        health = client.get("/health").json()
    assert body["is_mock"] is True
    assert body["prompt_version"] is None
    assert body["system_prompt_sha256"] is None
    assert health["configured_prompt_version"] == "v5"
    assert health["mode"] == "mock"
