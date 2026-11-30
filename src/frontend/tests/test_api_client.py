
import logging
from unittest.mock import Mock, patch

import pytest
import requests

from core.api_client import APIClientError, HttpClient


@pytest.fixture
def client():
    return HttpClient("http://localhost:8000", timeout=2.0)


# ---------- API Request Logging and Error Handling ----------


def test_successful_request_logs_status_and_duration(client, caplog):
    response = Mock(spec=requests.Response)
    response.status_code = 200
    response.raise_for_status.return_value = None

    with patch("core.api_client.requests.request", return_value=response):
        with caplog.at_level(logging.INFO):
            result = client._get("/submissions")

    assert result is response
    assert "API request successful" in caplog.text
    assert "status=200" in caplog.text
    assert "duration=" in caplog.text


def test_timeout_is_handled_and_logged(client, caplog):
    with patch(
        "core.api_client.requests.request",
        side_effect=requests.exceptions.Timeout,
    ):
        with caplog.at_level(logging.ERROR):
            with pytest.raises(APIClientError, match="too long"):
                client._get("/submissions")

    assert "API timeout" in caplog.text


def test_connection_error_is_handled_and_logged(client, caplog):
    with patch(
        "core.api_client.requests.request",
        side_effect=requests.exceptions.ConnectionError,
    ):
        with caplog.at_level(logging.ERROR):
            with pytest.raises(APIClientError, match="Unable to connect"):
                client._get("/submissions")

    assert "API connection failed" in caplog.text


def test_http_error_is_handled_and_logged(client, caplog):
    response = Mock(spec=requests.Response)
    response.status_code = 500
    response.raise_for_status.side_effect = requests.exceptions.HTTPError(
        response=response
    )

    with patch("core.api_client.requests.request", return_value=response):
        with caplog.at_level(logging.ERROR):
            with pytest.raises(APIClientError, match="could not complete"):
                client._get("/submissions")

    assert "API HTTP error" in caplog.text
    assert "status=500" in caplog.text


def test_review_text_is_not_logged(client, caplog):
    sensitive_text = "PRIVATE_STUDENT_WRITING"

    response = Mock(spec=requests.Response)
    response.status_code = 200
    response.raise_for_status.return_value = None

    with patch("core.api_client.requests.request", return_value=response):
        with caplog.at_level(logging.INFO):
            client._request(
                "POST",
                "/submissions/student123/review",
                json={"text": sensitive_text},
            )

    assert sensitive_text not in caplog.text
    assert "student123" not in caplog.text


# ---------- API Response Validation ----------


# Test invalid JSON returned by the backend
def test_invalid_json_is_handled(client, caplog):
    response = Mock(spec=requests.Response)
    response.status_code = 200
    response.raise_for_status.return_value = None
    response.json.side_effect = ValueError("Invalid JSON")

    with patch("core.api_client.requests.request", return_value=response):
        with caplog.at_level(logging.ERROR):
            with pytest.raises(APIClientError, match="invalid data"):
                client.get_submission("student123")

    assert "API response validation failed" in caplog.text
    assert "student123" not in caplog.text


# Test missing required submission fields
def test_missing_submission_fields_are_handled(client, caplog):
    response = Mock(spec=requests.Response)
    response.status_code = 200
    response.raise_for_status.return_value = None
    response.json.return_value = {}

    with patch("core.api_client.requests.request", return_value=response):
        with caplog.at_level(logging.ERROR):
            with pytest.raises(APIClientError, match="invalid data"):
                client.get_submission("student123")

    assert "API response validation failed" in caplog.text


# Test an unexpected submissions list format
def test_submissions_list_wrong_format_is_handled(client, caplog):
    response = Mock(spec=requests.Response)
    response.status_code = 200
    response.raise_for_status.return_value = None
    response.json.return_value = {"submissions": []}

    with patch("core.api_client.requests.request", return_value=response):
        with caplog.at_level(logging.ERROR):
            with pytest.raises(APIClientError, match="invalid data"):
                client.list_submissions()

    assert "API response validation failed" in caplog.text


# Test an empty handwriting image response
def test_empty_image_response_is_handled(client, caplog):
    response = Mock(spec=requests.Response)
    response.status_code = 200
    response.raise_for_status.return_value = None
    response.content = b""

    with patch("core.api_client.requests.request", return_value=response):
        with caplog.at_level(logging.ERROR):
            with pytest.raises(APIClientError, match="could not be loaded"):
                client.get_page_image("student123", 1)

    assert "empty image" in caplog.text
    assert "student123" not in caplog.text


# ---------- Google Cloud Run Authentication ----------


def test_google_auth_adds_id_token_to_request():
    client = HttpClient(
        "https://backend.example.run.app",
        auth_mode="google",
    )

    response = Mock(spec=requests.Response)
    response.status_code = 200
    response.raise_for_status.return_value = None

    with (
        patch(
            "google.oauth2.id_token.fetch_id_token",
            return_value="test-id-token",
        ) as mock_token,
        patch(
            "core.api_client.requests.request",
            return_value=response,
        ) as mock_request,
    ):
        client._get("/submissions")

    mock_token.assert_called_once()
    assert mock_token.call_args.args[1] == (
        "https://backend.example.run.app"
    )
    assert mock_request.call_args.kwargs["headers"][
        "Authorization"
    ] == "Bearer test-id-token"


def test_no_auth_does_not_add_authorization_header():
    client = HttpClient(
        "http://localhost:8000",
        auth_mode="none",
    )

    response = Mock(spec=requests.Response)
    response.status_code = 200
    response.raise_for_status.return_value = None

    with patch(
        "core.api_client.requests.request",
        return_value=response,
    ) as mock_request:
        client._get("/submissions")

    assert "Authorization" not in (
        mock_request.call_args.kwargs["headers"]
    )


def test_google_auth_failure_is_handled():
    from google.auth.exceptions import DefaultCredentialsError

    client = HttpClient(
        "https://backend.example.run.app",
        auth_mode="google",
    )

    with (
        patch(
            "google.oauth2.id_token.fetch_id_token",
            side_effect=DefaultCredentialsError(
                "No credentials available"
            ),
        ),
        patch(
            "core.api_client.requests.request",
        ) as mock_request,
    ):
        with pytest.raises(
            APIClientError,
            match="Unable to authenticate",
        ):
            client._get("/submissions")

    mock_request.assert_not_called()

def test_transcribe_document_calls_backend(monkeypatch):
    from unittest.mock import Mock
    from core.api_client import HttpClient

    client = HttpClient("https://synthetic-backend.example")

    mock_response = Mock()
    mock_response.json.return_value = {
        "record_id": "synthetic_BEAVER",
        "run_id": "synthetic-run",
        "ocr_result": {
            "verbatim": "I like my dog",
            "adult_readable": "I like my dog",
        },
        "saved": True,
    }

    captured = {}

    def fake_request(method, path, **kwargs):
        captured["method"] = method
        captured["path"] = path
        captured["timeout"] = kwargs.get("timeout")
        return mock_response

    monkeypatch.setattr(client, "_request", fake_request)

    result = client.transcribe_document("synthetic_BEAVER")

    assert captured["method"] == "POST"
    assert captured["path"] == "/documents/synthetic_BEAVER/transcribe"
    assert captured["timeout"] == 180
    assert result["saved"] is True


# ---------- OCR Review Priority History ----------


def test_get_ocr_runs_success(client):
    response = Mock(spec=requests.Response)
    response.status_code = 200
    response.raise_for_status.return_value = None
    response.json.return_value = {
        "record_id": "synthetic-001",
        "runs": [
            {
                "run_id": "run-001",
                "status": "completed",
                "priority_score": 0.82,
                "priority_flag": 1,
                "priority_model_version": "review-priority-test",
            }
        ],
    }

    with patch(
        "core.api_client.requests.request",
        return_value=response,
    ) as mock_request:
        runs = client.get_ocr_runs("synthetic-001")

    assert len(runs) == 1
    assert runs[0]["priority_score"] == 0.82
    assert runs[0]["priority_flag"] == 1

    assert (
        mock_request.call_args.args[1]
        == "http://localhost:8000/submissions/synthetic-001/runs"
    )


def test_get_ocr_runs_empty_history(client):
    response = Mock(spec=requests.Response)
    response.status_code = 200
    response.raise_for_status.return_value = None
    response.json.return_value = {
        "record_id": "synthetic-001",
        "runs": [],
    }

    with patch(
        "core.api_client.requests.request",
        return_value=response,
    ):
        assert client.get_ocr_runs("synthetic-001") == []


def test_get_ocr_runs_invalid_response(client):
    response = Mock(spec=requests.Response)
    response.status_code = 200
    response.raise_for_status.return_value = None
    response.json.return_value = {"unexpected": "format"}

    with patch(
        "core.api_client.requests.request",
        return_value=response,
    ):
        with pytest.raises(
            APIClientError,
            match="Unable to load OCR history",
        ):
            client.get_ocr_runs("synthetic-001")