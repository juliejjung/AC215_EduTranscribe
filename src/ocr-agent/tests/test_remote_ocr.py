from types import SimpleNamespace
import subprocess

import httpx
import pytest

from app.ocr_agent import transcribe_service_composition


@pytest.mark.parametrize("is_mock", [False, True])
def test_private_service_uses_google_auth_and_rejects_mock(tmp_path, monkeypatch, is_mock):
    image = tmp_path / "page.png"
    image.write_bytes(b"synthetic-image")
    monkeypatch.setattr(
        "app.ocr_agent.subprocess.run",
        lambda *args, **kwargs: SimpleNamespace(stdout="synthetic-token\n"),
    )

    def respond(request):
        assert request.headers["authorization"] == "Bearer synthetic-token"
        assert request.url.path == "/transcribe-composition"
        assert b"synthetic-image" in request.read()
        return httpx.Response(200, json={
            "verbatim": "I lik", "adult_readable": "I like",
            "description": "Synthetic", "uncertain_spans": [],
            "notes": [], "needs_review": False, "is_mock": is_mock,
        })

    real_client = httpx.Client
    monkeypatch.setattr(
        httpx, "Client",
        lambda **kwargs: real_client(transport=httpx.MockTransport(respond), **kwargs),
    )
    if is_mock:
        with pytest.raises(RuntimeError, match="mock output"):
            transcribe_service_composition([image], "https://synthetic.example")
    else:
        result = transcribe_service_composition([image], "https://synthetic.example")
        assert result.verbatim == "I lik"


def test_authentication_failure_keeps_gcloud_diagnostics_visible(tmp_path, monkeypatch):
    def fail_authentication(command, **kwargs):
        assert kwargs["stdout"] == subprocess.PIPE
        assert kwargs.get("stderr") is None
        assert not kwargs.get("capture_output")
        raise subprocess.CalledProcessError(1, command)

    monkeypatch.setattr("app.ocr_agent.subprocess.run", fail_authentication)
    with pytest.raises(RuntimeError, match="Restore Cloud Shell authorization"):
        transcribe_service_composition([tmp_path / "page.png"], "https://synthetic.example")
