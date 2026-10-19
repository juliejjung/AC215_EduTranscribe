
from unittest.mock import patch

from fastapi.testclient import TestClient
from app.api import app

client = TestClient(app)


def test_mock_composition_does_not_call_llm():
    with patch("app.api.OCR_MODE", "mock"):
        with patch("app.api.transcribe_composition") as real_ocr:
            response = client.post(
                "/transcribe-composition",
                files=[
                    (
                        "files",
                        ("page_001.png", b"synthetic-test", "image/png"),
                    ),
                    (
                        "files",
                        ("page_002.png", b"synthetic-test", "image/png"),
                    ),
                ],
            )

            assert response.status_code == 200
            assert response.json()["is_mock"] is True
            assert "SYNTHETIC MOCK" in response.json()["verbatim"]

            real_ocr.assert_not_called()
