
from types import SimpleNamespace

from PIL import Image
import pytest

from app import ocr_agent
from app.schemas import OCRResult


@pytest.mark.parametrize("system_prompt", [None, "Synthetic candidate instructions"])
@pytest.mark.parametrize("single_page", [False, True])
def test_multi_page_ocr(tmp_path, monkeypatch, system_prompt, single_page):

    # Create two fake handwriting pages
    page_paths = []

    for i in range(2):
        path = tmp_path / f"page_{i + 1}.png"

        image = Image.new(
            "RGB", (200, 100), "white"
        )
        image.save(path)

        page_paths.append(str(path))

    # Fake API key for testing only
    monkeypatch.setenv(
        "OPENAI_API_KEY", "test-key-not-real"
    )

    captured = {}

    # Mock the LLM API response
    class FakeResponses:
        def parse(self, **kwargs):
            captured.update(kwargs)

            fake_result = OCRResult(
                verbatim="I lik my dog",
                adult_readable="I like my dog",
                description="A short handwritten response",
                uncertain_spans=[],
                notes=[],
                needs_review=False,
            )

            return SimpleNamespace(
                output_parsed=fake_result
            )

    class FakeClient:
        def __init__(self):
            self.responses = FakeResponses()

    monkeypatch.setattr(
        ocr_agent, "OpenAI", FakeClient
    )

    # Run multi-page OCR
    if single_page:
        result = ocr_agent.transcribe_image(page_paths[0], system_prompt=system_prompt)
    else:
        result = ocr_agent.transcribe_composition(page_paths, system_prompt=system_prompt)

    # Check structured output
    assert result.verbatim == "I lik my dog"

    # Confirm two pages were sent
    contents = captured["input"][0]["content"]

    images = [
        item for item in contents
        if item["type"] == "input_image"
    ]

    assert len(images) == (1 if single_page else 2)
    assert captured["store"] is False
    assert captured["instructions"] == (
        ocr_agent.SYSTEM_PROMPT if system_prompt is None else system_prompt
    )
