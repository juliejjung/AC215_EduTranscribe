"""Local, mock-only OCR HTTP service for backend integration tests.

No external API is called; no uploaded image or transcript is stored.
"""
import io

from fastapi import FastAPI, File, HTTPException, UploadFile
from PIL import Image, UnidentifiedImageError

from app.schemas import OCRResult

MAX_PAGES = 10
MAX_TOTAL_BYTES = 20 * 1024 * 1024
MAX_IMAGE_PIXELS = 20_000_000

app = FastAPI(title="AC215 OCR Service", version="0.1.0")


class ServiceOCRResult(OCRResult):
    is_mock: bool
    model: str


async def validate_uploads(files: list[UploadFile]) -> None:
    """Validate uploaded images without sending or saving them."""
    if not 1 <= len(files) <= MAX_PAGES:
        raise HTTPException(422, f"Upload 1 to {MAX_PAGES} pages")

    total_bytes = 0
    for uploaded_file in files:
        content = await uploaded_file.read(MAX_TOTAL_BYTES - total_bytes + 1)
        total_bytes += len(content)
        if total_bytes > MAX_TOTAL_BYTES:
            raise HTTPException(413, "Total upload exceeds 20 MB")
        if not content:
            raise HTTPException(400, "Empty image")

        try:
            with Image.open(io.BytesIO(content)) as image:
                if image.format not in ("PNG", "JPEG", "WEBP"):
                    raise HTTPException(415, "Only PNG, JPEG, WEBP are supported")
                if image.width * image.height > MAX_IMAGE_PIXELS:
                    raise HTTPException(413, "Image too large")
                image.verify()
        except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError):
            raise HTTPException(415, "Invalid or corrupted image") from None


def mock_prediction() -> ServiceOCRResult:
    """Placeholder in the same structured format as live OCR."""
    return ServiceOCRResult(
        verbatim="[MOCK OUTPUT]",
        adult_readable="[MOCK OUTPUT]",
        description="Mock response only; no handwriting was recognized.",
        uncertain_spans=[],
        notes=["Synthetic placeholder. Do not use for assessment or CER/WER reporting."],
        needs_review=True,
        is_mock=True,
        model="mock-ocr",
    )


@app.get("/health")
def health():
    return {"status": "ok", "mode": "mock"}


@app.post("/transcribe", response_model=ServiceOCRResult)
async def transcribe(file: UploadFile = File(...)):
    """Single-page endpoint expected by the backend."""
    await validate_uploads([file])
    result = mock_prediction()
    return result


@app.post("/transcribe-composition", response_model=ServiceOCRResult)
async def transcribe_composition(files: list[UploadFile] = File(...)):
    """Multi-page endpoint expected by the backend."""
    await validate_uploads(files)
    return mock_prediction()
