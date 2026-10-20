"""AC215 HTTP API: document upload, OCR orchestration and private manifest browsing."""
import csv
import io
import json
import os
import uuid
from pathlib import Path
from app.database import save_teacher_review

import fitz  # PyMuPDF; render PDF pages without OCR
import httpx
from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.responses import Response
from PIL import Image, UnidentifiedImageError
from pydantic import BaseModel

from app.database import (
    initialize_database,
    get_saved_submission,
    save_ocr_result,
)

MAX_UPLOAD_BYTES = int(os.getenv('MAX_UPLOAD_BYTES', str(20 * 1024 * 1024)))
MAX_PDF_PAGES = int(os.getenv('MAX_PDF_PAGES', '10'))
OCR_SERVICE_URL = os.getenv('OCR_SERVICE_URL', '').rstrip('/')
OCR_TIMEOUT_SECONDS = float(os.getenv('OCR_TIMEOUT_SECONDS', '60'))
# The private preprocessing output directory, NOT the raw PDF directory.
DATA_OUTPUT_DIR = Path(os.getenv('DATA_OUTPUT_DIR', '/data/outputs')).resolve()
MANIFEST_PATH = DATA_OUTPUT_DIR / 'reports' / 'agent_input_manifest.csv'

app = FastAPI(title='AC215 Handwriting Assessment API', version='0.2.0')


class PageResult(BaseModel):
    page_number: int
    transcription: str | None
    status: str
    model: str


class TranscriptionResponse(BaseModel):
    request_id: str
    filename: str
    file_type: str
    page_count: int
    pages: list[PageResult]
    transcription: str | None  # convenience for single-image clients
    status: str
    is_mock: bool
    model: str


def normalize_upload(data: bytes) -> tuple[str, list[tuple[bytes, str]]]:
    """Return (file type, [(PNG/JPEG data, MIME type), ...])."""
    if data.startswith(b'%PDF-'):
        try:
            document = fitz.open(stream=data, filetype='pdf')
            with document:
                if document.needs_pass:
                    raise HTTPException(400, 'Password-protected PDFs are not supported')
                if document.page_count == 0:
                    raise HTTPException(400, 'PDF contains no pages')
                if document.page_count > MAX_PDF_PAGES:
                    raise HTTPException(413, f'PDF exceeds {MAX_PDF_PAGES} page limit')
                results = []
                for page in document:
                    # 1.5x scale gives reasonable OCR input without massive images.
                    pixels = page.get_pixmap(matrix=fitz.Matrix(1.5, 1.5), alpha=False)
                    if pixels.width * pixels.height > 20_000_000:
                        raise HTTPException(413, 'PDF page is too large to render safely')
                    results.append((pixels.tobytes('png'), 'image/png'))
                return 'pdf', results
        except (ValueError, RuntimeError, fitz.FileDataError) as exc:
            raise HTTPException(415, 'Invalid or unreadable PDF') from exc
    try:
        with Image.open(io.BytesIO(data)) as img:
            fmt = img.format
            img.verify()
        if fmt not in ('PNG', 'JPEG', 'WEBP'):
            raise HTTPException(415, 'Supported formats: PDF, PNG, JPEG, WEBP')
        with Image.open(io.BytesIO(data)) as img:
            if img.width * img.height > 20_000_000:
                raise HTTPException(413, 'Image dimensions exceed limit')
        mime = {'PNG': 'image/png', 'JPEG': 'image/jpeg', 'WEBP': 'image/webp'}[fmt]
        return fmt.lower(), [(data, mime)]
    except (UnidentifiedImageError, OSError, ValueError):
        raise HTTPException(415, 'File must be a valid PDF, PNG, JPEG or WEBP') from None


async def call_ocr(image: bytes, mime: str, page_number: int) -> PageResult:
    if not OCR_SERVICE_URL:
        return PageResult(page_number=page_number, transcription=None, status='mock_only', model='none')
    try:
        async with httpx.AsyncClient(timeout=OCR_TIMEOUT_SECONDS) as client:
            reply = await client.post(
                f'{OCR_SERVICE_URL}/transcribe',
                files={'file': (f'page_{page_number:03d}.png', image, mime)},
            )
            reply.raise_for_status()
            payload = reply.json()
    except (httpx.TimeoutException, httpx.RequestError, httpx.HTTPStatusError, ValueError) as exc:
        raise HTTPException(502, 'OCR service failed or returned an invalid response') from exc
    if not isinstance(payload, dict) or not isinstance(payload.get('transcription'), str):
        raise HTTPException(502, 'OCR service response missing transcription')
    return PageResult(page_number=page_number, transcription=payload['transcription'],
                      status='completed', model=str(payload.get('model', 'external-ocr')))
    

async def call_composition_ocr(
    images: list[tuple[bytes, str]]
) -> dict:
    """Send a complete composition to the OCR service."""

    if not OCR_SERVICE_URL:
        raise HTTPException(
            503, "OCR service is not configured"
        )

    files = []

    for number, (image, mime) in enumerate(images, start=1):
        extension = ".png" if mime == "image/png" else (
            ".jpg" if mime == "image/jpeg" else ".webp"
        )
        files.append(
            (
                "files",
                (f"page_{number:03d}{extension}", image, mime),
            )
        )

    try:
        async with httpx.AsyncClient(
            timeout=OCR_TIMEOUT_SECONDS
        ) as client:
            response = await client.post(
                f"{OCR_SERVICE_URL}/transcribe-composition",
                files=files,
            )
            response.raise_for_status()
            result = response.json()

    except (
        httpx.TimeoutException,
        httpx.RequestError,
        httpx.HTTPStatusError,
        ValueError,
    ) as exc:
        raise HTTPException(
            502, "OCR service request failed"
        ) from exc

    if not isinstance(result, dict) or not isinstance(
        result.get("verbatim"), str
    ):
        raise HTTPException(
            502, "Invalid OCR response"
        )

    return result



@app.get('/health')
def health():
    return {'status': 'ok', 'ocr_configured': bool(OCR_SERVICE_URL),
            'manifest_available': MANIFEST_PATH.is_file()}


@app.get('/models/info')
def model_info():
    return {'ocr_mode': 'remote' if OCR_SERVICE_URL else 'mock',
            'model': 'external-ocr' if OCR_SERVICE_URL else 'none'}


@app.post('/transcribe', response_model=TranscriptionResponse)
async def transcribe(file: UploadFile = File(...)):
    content = await file.read(MAX_UPLOAD_BYTES + 1)
    if not content:
        raise HTTPException(400, 'Upload is empty')
    if len(content) > MAX_UPLOAD_BYTES:
        raise HTTPException(413, 'Upload exceeds size limit')
    file_type, images = normalize_upload(content)
    pages = []
    for number, (image, mime) in enumerate(images, start=1):
        pages.append(await call_ocr(image, mime, number))
    mock = not OCR_SERVICE_URL
    return TranscriptionResponse(
        request_id=str(uuid.uuid4()), filename=Path(file.filename or 'upload').name,
        file_type=file_type, page_count=len(pages), pages=pages,
        transcription=pages[0].transcription if len(pages) == 1 else None,
        status='mock_only' if mock else 'completed', is_mock=mock,
        model=pages[0].model,
    )

@app.on_event("startup")
def startup():
    initialize_database()

def load_manifest() -> list[dict]:
    if not MANIFEST_PATH.is_file():
        raise HTTPException(503, 'Processed manifest unavailable. Run preprocessing and mount output data.')
    with MANIFEST_PATH.open(newline='', encoding='utf-8-sig') as stream:
        return list(csv.DictReader(stream))


def safe_record(row: dict) -> dict:
    """Expose non-identifying operational metadata, not ground-truth student text."""
    paths = json.loads(row.get('rendered_page_paths') or '[]')
    return {'record_id': row.get('record_id'), 'instrument': row.get('instrument'),
            'page_count': len(paths), 'preprocessing_version': row.get('preprocessing_version')}


def get_record(record_id: str) -> dict:
    for row in load_manifest():
        if row.get('record_id') == record_id:
            return row
    raise HTTPException(404, 'Record not found')


@app.get('/responses')
def list_responses(limit: int = 50, offset: int = 0):
    if not 1 <= limit <= 100 or offset < 0:
        raise HTTPException(422, 'limit must be 1..100 and offset must be nonnegative')
    records = load_manifest()
    return {'total': len(records), 'items': [safe_record(r) for r in records[offset:offset + limit]]}


@app.get('/responses/{record_id}')
def response_metadata(record_id: str):
    return safe_record(get_record(record_id))


@app.get('/responses/{record_id}/pages/{page_number}/image')
def response_page_image(record_id: str, page_number: int):
    row = get_record(record_id)
    try:
        paths = json.loads(row.get('rendered_page_paths') or '[]')
    except (ValueError, TypeError):
        raise HTTPException(500, 'Manifest contains invalid page paths') from None
    if page_number < 1 or page_number > len(paths):
        raise HTTPException(404, 'Page not found')
    image_path = (DATA_OUTPUT_DIR / paths[page_number - 1]).resolve()
    if not image_path.is_relative_to(DATA_OUTPUT_DIR) or image_path.suffix.lower() != '.png':
        raise HTTPException(403, 'Unsafe manifest image path')
    if not image_path.is_file():
        raise HTTPException(404, 'Processed page image not found')
    # Avoid revealing private paths on disk or providing arbitrary files.
    return Response(content=image_path.read_bytes(), media_type='image/png',
                    headers={'Cache-Control': 'no-store'})



# ----------------------------------------
# Frontend-compatible submission endpoints
# ----------------------------------------


def to_submission(row: dict) -> dict:
    """Combine manifest metadata with saved application state."""

    try:
        page_paths = json.loads(
            row.get("rendered_page_paths") or "[]"
        )
    except (ValueError, TypeError):
        raise HTTPException(500, "Invalid page paths in manifest")

    if not isinstance(page_paths, list):
        raise HTTPException(500, "Invalid page list in manifest")

    record_id = row["record_id"]

    # Read saved OCR and review results from SQLite.
    saved = get_saved_submission(record_id) or {}

    return {
        "record_id": record_id,
        "student_id": row["student_id"],
        "instrument": row["instrument"],
        "num_pages": len(page_paths),

        "ai_status": saved.get("ai_status", "pending"),
        "review_status": saved.get(
            "review_status", "not_reviewed"
        ),

        "ai_transcription": saved.get("ai_transcription"),
        "ai_interpretation": saved.get("ai_interpretation"),

        "teacher_transcription": saved.get(
            "teacher_transcription"
        ),
        "teacher_interpretation": saved.get(
            "teacher_interpretation"
        ),
        "teacher_notes": saved.get("teacher_notes"),
        "reviewed_at": saved.get("reviewed_at"),
    }



@app.get("/submissions")
def list_submissions():
    """Return submissions in the format expected by Streamlit."""
    records = load_manifest()
    return [
        to_submission(row)
        for row in records
        if row.get("student_data_match_status") == "matched"
    ]


@app.get("/submissions/{record_id}")
def get_submission(record_id: str):
    """Return one student composition."""
    row = get_record(record_id)
    return to_submission(row)


@app.get("/submissions/{record_id}/pages/{page}")
def get_submission_page(record_id: str, page: int):
    """Return a PNG image for the requested page."""
    return response_page_image(record_id, page)

# -----------------------------------------
# Document browsing (no verified labels needed)
# -----------------------------------------

@app.get("/documents")
def list_documents():
    """List processed documents without assuming metadata is verified."""
    records = load_manifest()

    documents = []

    for row in records:
        try:
            paths = json.loads(
                row.get("rendered_page_paths") or "[]"
            )
        except (ValueError, TypeError):
            raise HTTPException(
                500, "Invalid page paths in manifest"
            )

        if not isinstance(paths, list):
            raise HTTPException(
                500, "Invalid page list in manifest"
            )

        documents.append({
            "record_id": row["record_id"],
            "instrument": row.get("instrument"),
            "num_pages": len(paths),
            "match_status": row.get(
                "student_data_match_status"
            ),
            "preprocessing_version": row.get(
                "preprocessing_version"
            ),
        })

    return documents


@app.get("/documents/{record_id}/pages/{page}")
def get_document_page(record_id: str, page: int):
    """Retrieve a processed page image."""
    return response_page_image(record_id, page)



@app.post("/documents/{record_id}/transcribe")
async def transcribe_document(record_id: str):
    """Transcribe a processed document using its page images."""

    row = get_record(record_id)

    try:
        relative_paths = json.loads(
            row.get("rendered_page_paths") or "[]"
        )
    except (ValueError, TypeError):
        raise HTTPException(500, "Invalid page paths") from None

    if not isinstance(relative_paths, list) or not relative_paths:
        raise HTTPException(422, "Document has no valid pages")

    if len(relative_paths) > MAX_PDF_PAGES:
        raise HTTPException(413, "Too many pages")

    images = []

    for relative in relative_paths:
        if not isinstance(relative, str):
            raise HTTPException(500, "Invalid image path")

        path = (DATA_OUTPUT_DIR / relative).resolve()

        if not path.is_relative_to(DATA_OUTPUT_DIR):
            raise HTTPException(403, "Unsafe image path")

        if not path.is_file() or path.suffix.lower() != ".png":
            raise HTTPException(404, "Page image unavailable")

        images.append((path.read_bytes(), "image/png"))

    result = await call_composition_ocr(images)

    # Do not mistake synthetic responses for real OCR output.
    is_mock = bool(result.get("is_mock", False))

    save_ocr_result(
        record_id=record_id,
        verbatim=result["verbatim"],
        adult_readable=result["adult_readable"],
        needs_review=result.get("needs_review", False),
        is_mock=is_mock,
        model_version="mock-ocr" if is_mock else "llm-ocr",
    )

    return {
        "record_id": record_id,
        "page_count": len(images),
        "ocr_result": result,
        "saved": True,
    }


class TeacherReviewRequest(BaseModel):
    transcription: str
    interpretation: str
    notes: str = ""
    flagged: bool = False


@app.post("/submissions/{record_id}/review")
def submit_teacher_review(
    record_id: str,
    review: TeacherReviewRequest,
):
    """Save a teacher review and return the updated submission."""

    # Only allow reviews for records in the current manifest.
    row = get_record(record_id)

    if row.get("student_data_match_status") != "matched":
        raise HTTPException(
            409, "Submission metadata is not verified"
        )

    try:
        save_teacher_review(
            record_id=record_id,
            transcription=review.transcription,
            interpretation=review.interpretation,
            notes=review.notes,
            flagged=review.flagged,
        )
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc

    return to_submission(row)
