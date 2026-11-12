
"""HTTP interface for the existing OCR agent."""

import os
import tempfile
from pathlib import Path

from fastapi import FastAPI, File, Form, HTTPException, UploadFile

from app.ocr_agent import transcribe_composition

app = FastAPI(title="AC215 OCR Service")


OCR_MODE = os.getenv("OCR_MODE", "mock").lower()

if OCR_MODE not in {"mock", "live"}:
    raise RuntimeError("OCR_MODE must be 'mock' or 'live'")


def mock_ocr_result():
    """Return synthetic output without calling an external AI model."""
    return {
        "verbatim": "[SYNTHETIC MOCK] I lik my dog",
        "adult_readable": "[SYNTHETIC MOCK] I like my dog",
        "description": "Synthetic placeholder response for integration testing.",
        "uncertain_spans": [],
        "notes": ["Mock mode: no handwriting was transcribed."],
        "needs_review": False,
        "is_mock": True,
    }

@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/transcribe")
async def transcribe(file: UploadFile = File(...)):
    """Transcribe one uploaded handwriting image."""

    image_bytes = await file.read()

    if not image_bytes:
        raise HTTPException(400, "Empty image")
    
    if OCR_MODE == "mock":
        return {
            **mock_ocr_result(),
            "transcription": "[SYNTHETIC MOCK] I lik my dog",
            "model": "mock-ocr",
        }

    suffix = Path(file.filename or "image.png").suffix.lower()

    if suffix not in {".png", ".jpg", ".jpeg", ".webp"}:
        raise HTTPException(415, "Unsupported image format")

    with tempfile.TemporaryDirectory() as tmp:
        image_path = Path(tmp) / f"page{suffix}"
        image_path.write_bytes(image_bytes)

        try:
            result = transcribe_composition([image_path])
        except Exception:
            raise HTTPException(502, "OCR inference failed")

    return {
        "transcription": result.verbatim,
        "adult_readable": result.adult_readable,
        "description": result.description,
        "uncertain_spans": [
            span.model_dump()
            for span in result.uncertain_spans
        ],
        "notes": result.notes,
        "needs_review": result.needs_review,
        "model": os.getenv("OCR_MODEL", "gpt-4o-mini"),
    }



@app.post("/transcribe-composition")
async def transcribe_composition_endpoint(
    files: list[UploadFile] = File(...),
    retrieved_context: str | None = Form(None),
):
    """Transcribe all pages of one student composition."""

    if not files or len(files) > 10:
        raise HTTPException(400, "Expected 1 to 10 pages")
    
    if OCR_MODE == "mock":
        return mock_ocr_result()

    with tempfile.TemporaryDirectory() as tmp:
        image_paths = []

        for number, file in enumerate(files, start=1):
            image_bytes = await file.read()

            if not image_bytes:
                raise HTTPException(400, "Empty image")

            suffix = Path(file.filename or "").suffix.lower()

            if suffix not in {".png", ".jpg", ".jpeg", ".webp"}:
                raise HTTPException(415, "Unsupported image format")

            image_path = Path(tmp) / f"page_{number:03d}{suffix}"
            image_path.write_bytes(image_bytes)
            image_paths.append(image_path)

        try:
            result = transcribe_composition(
                image_paths,
                retrieved_context=retrieved_context,
            )
        except Exception as exc:
            raise HTTPException(
                502, "OCR inference failed"
            ) from exc

    return result.model_dump()
