
"""Behavioral regressions for classroom polish and session-scoped reads."""
from unittest.mock import Mock

import pytest
from PIL import Image

from core.read_cache import SessionReadCache
from core.theme import note_crop, paper_placeholder
from test_pages import run_app, run_dashboard, open_review, dashboard_table


def test_read_cache_bounds_memory_and_does_not_cache_failures(monkeypatch):
    now = [0.0]
    monkeypatch.setattr("core.read_cache.time.monotonic", lambda: now[0])
    cache = SessionReadCache(max_bytes=6, max_entries=2)
    first = Mock(return_value=b"1234")
    assert cache.get("first", first) == b"1234"
    cache.get("first", first)
    assert first.call_count == 1
    cache.get("second", lambda: b"abcd")
    assert "first" not in cache.items and cache.size == 4
    cache.get("oversized", lambda: b"1234567")
    assert "oversized" not in cache.items and cache.size <= 6
    now[0] = 16
    with pytest.raises(ValueError):
        cache.get("second", Mock(side_effect=ValueError("failed")))
    assert "second" not in cache.items


def test_read_cache_returns_independent_values_and_clears():
    cache = SessionReadCache()
    value = cache.get("draft", lambda: {"text": ["original"]})
    value["text"].append("changed")
    assert cache.get("draft", lambda: pytest.fail("unexpected reload")) == {"text": ["original"]}
    cache.clear()
    assert not cache.items and cache.size == 0


@pytest.mark.parametrize("x,y", [(0, 0), (799, 599), (400, 300)])
def test_note_crop_stays_inside_page(x, y):
    crop = note_crop(Image.new("RGB", (800, 600), "white"), x, y)
    assert 0 < crop.width <= 481 and 0 < crop.height <= 201
    assert crop.mode == "RGB"


def test_paper_preview_is_local_and_dashboard_never_downloads_images(monkeypatch):
    from core.mock_client import MockClient
    monkeypatch.setattr(MockClient, "get_page_image", lambda *a: pytest.fail("dashboard downloaded image"))
    assert paper_placeholder().startswith("data:image/png;base64,")
    at = run_app(monkeypatch)
    assert not at.exception


def test_dashboard_filters_survive_review_navigation(monkeypatch):
    at = run_dashboard(monkeypatch)
    at.text_input(key="search").set_value("900002").run()
    at = open_review(at, "900002_WIAT")
    at.button(key="back").click().run()
    assert at.text_input(key="search").value == "900002"
    assert set(dashboard_table(at)["Student ID"]) == {"900002"}


def test_only_selected_handwriting_page_is_fetched(monkeypatch):
    from core.mock_client import MockClient
    original = MockClient.get_page_image
    calls = []

    def get_page(self, rid, page):
        calls.append(page)
        return original(self, rid, page)

    monkeypatch.setattr(MockClient, "get_page_image", get_page)
    at = open_review(run_app(monkeypatch), "900002_WIAT")
    assert calls == [1]
    at.selectbox(key="handwriting_page_900002_WIAT").set_value(2).run()
    assert calls == [1, 2]


def test_images_reused_but_reloaded_after_a_write(monkeypatch):
    import requests
    from core.api_client import HttpClient

    response = Mock(spec=requests.Response)
    response.status_code = 200
    response.content = b"synthetic image"
    request = Mock(return_value=response)
    monkeypatch.setattr("core.api_client.requests.request", request)

    client = HttpClient("http://backend")
    assert client.get_page_image("a", 1) == b"synthetic image"
    client.get_page_image("a", 1)
    assert request.call_count == 1
    client._request("POST", "/submissions/a/annotations")
    client.get_page_image("a", 1)
    assert request.call_count == 3
