
import logging
from unittest.mock import Mock, patch

import pytest
import requests

from core.api_client import APIClientError, HttpClient


@pytest.fixture
def client():
    return HttpClient("http://localhost:8000", timeout=2.0)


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
