from unittest.mock import Mock

import pytest
import requests

from core.api_client import APIClientError, HttpClient


def response(body, status=200):
    r = Mock(spec=requests.Response)
    r.status_code = status
    r.json.return_value = body
    return r


def test_list_cache_is_session_local_expires_and_is_not_mutable(monkeypatch):
    now = [0.0]
    monkeypatch.setattr("core.api_client.time.monotonic", lambda: now[0])
    request = Mock(return_value=response([]))
    monkeypatch.setattr("core.api_client.requests.request", request)
    a, b = HttpClient("http://backend"), HttpClient("http://backend")
    a.list_submissions().append("do not contaminate cache")
    assert a.list_submissions() == []
    assert request.call_count == 1
    b.list_submissions()
    assert request.call_count == 2
    now[0] = 15.0
    a.list_submissions()
    assert request.call_count == 3


@pytest.mark.parametrize("path", ["/uploads", "/documents/x/transcribe", "/submissions/x/review"])
def test_writes_invalidate_list(path, monkeypatch):
    request = Mock(return_value=response([]))
    monkeypatch.setattr("core.api_client.requests.request", request)
    client = HttpClient("http://backend")
    client.list_submissions()
    client._request("POST", path)
    client.list_submissions()
    assert request.call_count == 3


def test_failed_refresh_does_not_serve_stale_data(monkeypatch):
    now = [0.0]
    monkeypatch.setattr("core.api_client.time.monotonic", lambda: now[0])
    request = Mock(return_value=response([]))
    monkeypatch.setattr("core.api_client.requests.request", request)
    client = HttpClient("http://backend")
    client.list_submissions()
    now[0] = 20.0
    request.side_effect = requests.exceptions.Timeout
    with pytest.raises(APIClientError):
        client.list_submissions()
    assert client._submissions_cache is None


def test_documents_use_authenticated_transport(monkeypatch):
    client = HttpClient("https://tagged-backend.example", auth_mode="google")
    monkeypatch.setenv("API_AUTH_AUDIENCE", "https://canonical-backend.example")
    token = Mock(return_value="synthetic-token")
    monkeypatch.setattr("google.oauth2.id_token.fetch_id_token", token)
    item = dict(record_id="synthetic", num_pages=1, instrument="PETS", match_status="matched")
    request = Mock(return_value=response([item]))
    monkeypatch.setattr("core.api_client.requests.request", request)
    assert client.list_documents() == [item]
    assert token.call_args.args[1] == "https://canonical-backend.example"
    assert request.call_args.kwargs["headers"]["Authorization"] == "Bearer synthetic-token"
    request.return_value = response({"saved": True, "ocr_result": {}})
    assert client.transcribe_document("synthetic")["saved"] is True
    request.return_value.content = b"image"
    assert client.get_document_page("synthetic", 1) == b"image"
    assert request.call_count == 3
    assert all(c.kwargs["headers"].get("Authorization") == "Bearer synthetic-token" for c in request.call_args_list)


def test_failed_write_also_invalidates_cached_list(monkeypatch):
    request = Mock(return_value=response([]))
    monkeypatch.setattr("core.api_client.requests.request", request)
    client = HttpClient("http://backend")
    client.list_submissions()
    request.side_effect = requests.exceptions.Timeout
    with pytest.raises(APIClientError):
        client._request("POST", "/submissions/x/review")
    assert client._submissions_cache is None
