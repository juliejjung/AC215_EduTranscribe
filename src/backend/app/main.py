
import csv
import hashlib
import io
import json
import logging
import time
import os
import re
import shutil
import uuid
from pathlib import Path
from typing import Literal

import fitz
import httpx
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import Response
from PIL import Image, ImageOps, UnidentifiedImageError
from pydantic import BaseModel
import asyncio

import google.auth.transport.requests
import google.oauth2.id_token


from app.database import (
    initialize_database,
    get_saved_submission,
    get_submission_states,
    get_submission_priority,
    save_teacher_review,
    list_image_annotations,
    create_image_annotation,
    update_image_annotation,
    delete_image_annotation,
    create_ocr_run,
    OCRAlreadyRunning,
    fail_ocr_run,
    get_ocr_history,
    finalize_ocr_run,
    save_run_review,
    get_ocr_run,
    get_run_reviews,
    get_relevant_teacher_reviews,
    list_uploaded_documents,
    save_uploaded_document,

)



MAX_UPLOAD_BYTES = int(
    os.getenv("MAX_UPLOAD_BYTES", str(20 * 1024 * 1024))
)

MAX_PDF_PAGES = int(os.getenv("MAX_PDF_PAGES", "10"))
OCR_SERVICE_URL = os.getenv("OCR_SERVICE_URL", "").rstrip("/")
OCR_AUTH_AUDIENCE = os.getenv(
    "OCR_AUTH_AUDIENCE", ""
).rstrip("/")
OCR_TIMEOUT_SECONDS = float(os.getenv("OCR_TIMEOUT_SECONDS", "60"))


DATA_OUTPUT_DIR = Path(
    os.getenv("DATA_OUTPUT_DIR", "/data/outputs")
).resolve()

MANIFEST_PATH = (
    DATA_OUTPUT_DIR / "reports" / "agent_input_manifest.csv"
)

# where uploaded scans' page images are saved: on Cloud Run, a writable
# mount of the processed bucket's uploads/ folder. Unset, nothing is saved.
UPLOAD_DIR = (
    Path(os.environ["UPLOAD_DIR"]).resolve()
    if os.getenv("UPLOAD_DIR")
    else None
)

from app import review_priority
from app.upload_checks import check_upload

app = FastAPI(
    title="AC215 Handwriting Assessment API",
    version="0.3.0",
)


# --------------------------------------------------
# Response models
# --------------------------------------------------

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
    transcription: str | None
    status: str
    is_mock: bool
    model: str
    # content checks run before OCR: passed, errors, warnings, pages
    upload_checks: dict | None = None


# --------------------------------------------------
# Upload and PDF preprocessing
# --------------------------------------------------

def normalize_upload(
    data: bytes,
) -> tuple[str, list[tuple[bytes, str]]]:
    """Return file type and list of image data."""

    if data.startswith(b"%PDF-"):
        try:
            document = fitz.open(
                stream=data,
                filetype="pdf",
            )

            with document:
                if document.needs_pass:
                    raise HTTPException(
                        400,
                        "Password-protected PDFs are not supported",
                    )

                if document.page_count == 0:
                    raise HTTPException(
                        400,
                        "PDF contains no pages",
                    )

                if document.page_count > MAX_PDF_PAGES:
                    raise HTTPException(
                        413,
                        f"PDF exceeds {MAX_PDF_PAGES} page limit",
                    )

                results = []

                for page in document:
                    pixels = page.get_pixmap(
                        matrix=fitz.Matrix(1.5, 1.5),
                        alpha=False,
                    )

                    if pixels.width * pixels.height > 20_000_000:
                        raise HTTPException(
                            413,
                            "PDF page is too large to render safely",
                        )

                    results.append(
                        (
                            pixels.tobytes("png"),
                            "image/png",
                        )
                    )

                return "pdf", results

        except (
            ValueError,
            RuntimeError,
            fitz.FileDataError,
        ) as exc:
            raise HTTPException(
                415,
                "Invalid or unreadable PDF",
            ) from exc

    try:
        with Image.open(io.BytesIO(data)) as img:
            fmt = img.format
            img.verify()

        if fmt not in ("PNG", "JPEG", "WEBP"):
            raise HTTPException(
                415,
                "Supported formats: PDF, PNG, JPEG, WEBP",
            )

        with Image.open(io.BytesIO(data)) as img:
            if img.width * img.height > 20_000_000:
                raise HTTPException(
                    413,
                    "Image dimensions exceed limit",
                )

        mime = {
            "PNG": "image/png",
            "JPEG": "image/jpeg",
            "WEBP": "image/webp",
        }[fmt]

        return fmt.lower(), [(data, mime)]

    except (
        UnidentifiedImageError,
        OSError,
        ValueError,
    ):
        raise HTTPException(
            415,
            "File must be a valid PDF, PNG, JPEG or WEBP",
        ) from None


# --------------------------------------------------
# Saving uploaded pages
# --------------------------------------------------

# image modes PNG can store as they are; others are converted to RGB
PNG_MODES = {"1", "L", "LA", "P", "RGB", "RGBA", "I"}


def page_as_png(image: bytes, mime: str) -> bytes:
    """Return the page as PNG bytes, upright, so every page is served alike."""

    if mime == "image/png":
        return image

    with Image.open(io.BytesIO(image)) as opened:
        # phone photos store their rotation in EXIF, which PNG drops
        upright = ImageOps.exif_transpose(opened)

        if upright.mode not in PNG_MODES:
            upright = upright.convert("RGB")

        buffer = io.BytesIO()
        upright.save(buffer, format="PNG")

    return buffer.getvalue()


def save_upload_pages(
    record_id: str,
    images: list[tuple[bytes, str]],
) -> list[str]:
    """Save each page as UPLOAD_DIR/<record_id>/page_NNN.png.

    Returns the page paths relative to UPLOAD_DIR. On failure, removes the
    pages already written so no partial upload is left behind.
    """

    record_dir = UPLOAD_DIR / record_id
    paths = []

    try:
        record_dir.mkdir(parents=True, exist_ok=False)

        for number, (image, mime) in enumerate(images, start=1):
            name = f"page_{number:03d}.png"
            (record_dir / name).write_bytes(page_as_png(image, mime))
            paths.append(f"{record_id}/{name}")

    except (OSError, ValueError) as exc:
        shutil.rmtree(record_dir, ignore_errors=True)
        raise HTTPException(
            500,
            "Could not save the uploaded scan",
        ) from exc

    return paths


# --------------------------------------------------
# OCR service communication
# --------------------------------------------------



async def get_ocr_auth_headers() -> dict[str, str]:
    """Get an ID token when calling private Cloud Run OCR."""

    if not OCR_AUTH_AUDIENCE:
        # Local OCR services don't require Google authentication.
        return {}

    def fetch_token():
        request = google.auth.transport.requests.Request()
        return google.oauth2.id_token.fetch_id_token(
            request,
            OCR_AUTH_AUDIENCE,
        )

    try:
        token = await asyncio.to_thread(fetch_token)
    except Exception as exc:
        raise HTTPException(
            status_code=502,
            detail="Could not authenticate with OCR service",
        ) from exc

    return {"Authorization": f"Bearer {token}"}


async def call_ocr(
    image: bytes,
    mime: str,
    page_number: int,
) -> PageResult:
    """Call OCR for one image."""

    if not OCR_SERVICE_URL:
        return PageResult(
            page_number=page_number,
            transcription=None,
            status="mock_only",
            model="none",
        )

    try:
        async with httpx.AsyncClient(
            timeout=OCR_TIMEOUT_SECONDS
        ) as client:
            reply = await client.post(
                f"{OCR_SERVICE_URL}/transcribe",
                headers=await get_ocr_auth_headers(),
                files={
                    "file": (
                        f"page_{page_number:03d}.png",
                        image,
                        mime,
                    )
                },
            )

            reply.raise_for_status()
            payload = reply.json()

    except (
        httpx.TimeoutException,
        httpx.RequestError,
        httpx.HTTPStatusError,
        ValueError,
    ) as exc:
        raise HTTPException(
            502,
            "OCR service failed or returned an invalid response",
        ) from exc

    if (
        not isinstance(payload, dict)
        or not isinstance(payload.get("transcription"), str)
    ):
        raise HTTPException(
            502,
            "OCR service response missing transcription",
        )

    return PageResult(
        page_number=page_number,
        transcription=payload["transcription"],
        status="completed",
        model=str(payload.get("model", "external-ocr")),
    )



def format_teacher_context(
    reviews: list[dict],
) -> str | None:
    """Format previous corrections for the OCR model."""

    if not reviews:
        return None

    examples = []

    for review in reviews:
        example = {}
        original = review.get("original_text")
        corrected = review.get("corrected_text")
        if original != corrected:
            example.update(original_ocr=original, teacher_correction=corrected)
        original_adult = review.get("original_interpretation")
        corrected_adult = review.get("corrected_interpretation")
        if original_adult != corrected_adult:
            example.update(original_adult_readable=original_adult,
                           teacher_interpretation=corrected_adult)
        notes = (review.get("teacher_notes") or "").strip()
        if notes:
            example["teacher_notes"] = notes
        if example:
            examples.append(example)

    if not examples:
        return None

    return json.dumps(
        examples,
        ensure_ascii=False,
    )




async def call_composition_ocr(
    images: list[tuple[bytes, str]],
    retrieved_context: str | None = None,
) -> dict:
    """Send a complete composition to the OCR service."""

    if not OCR_SERVICE_URL:
        raise HTTPException(
            503,
            "OCR service is not configured",
        )

    files = []

    for number, (image, mime) in enumerate(
        images,
        start=1,
    ):
        extension = (
            ".png"
            if mime == "image/png"
            else ".jpg"
            if mime == "image/jpeg"
            else ".webp"
        )

        files.append(
            (
                "files",
                (
                    f"page_{number:03d}{extension}",
                    image,
                    mime,
                ),
            )
        )

    try:
        async with httpx.AsyncClient(
            timeout=OCR_TIMEOUT_SECONDS
        ) as client:
            response = await client.post(
                f"{OCR_SERVICE_URL}/transcribe-composition",
                headers=await get_ocr_auth_headers(),
                files=files,
                data=(
                    {"retrieved_context": retrieved_context}
                    if retrieved_context
                    else {}
                ),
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
            502,
            "OCR service request failed",
        ) from exc

    if (
        not isinstance(result, dict)
        or not isinstance(result.get("verbatim"), str)
    ):
        raise HTTPException(
            502,
            "Invalid OCR response",
        )

    return result


# --------------------------------------------------
# Health and model information
# --------------------------------------------------

@app.get("/health")
def health():
    return {
        "status": "ok",
        "ocr_configured": bool(OCR_SERVICE_URL),
        "manifest_available": MANIFEST_PATH.is_file(),
        "revision": os.getenv("K_REVISION"),
        "review_priority_enabled": os.getenv("ENABLE_REVIEW_PRIORITY", "true").lower() == "true",
        "review_priority_model_sha256": review_priority.MODEL_SHA,
    }


@app.get("/models/info")
def model_info():
    return {
        "ocr_mode": "remote" if OCR_SERVICE_URL else "mock",
        "model": "external-ocr" if OCR_SERVICE_URL else "none",
    }


# --------------------------------------------------
# Direct file transcription
# --------------------------------------------------

async def read_and_check_upload(
    file: UploadFile,
    expected_student_id: str | None,
    force: bool,
    override_hint: str,
):
    """Read, normalize and content-check an upload.

    Returns (content, file_type, images, checks). Raises 422 with the check results
    when the checks found errors and force is not set.
    """

    content = await file.read(MAX_UPLOAD_BYTES + 1)

    if not content:
        raise HTTPException(
            400,
            "Upload is empty",
        )

    if len(content) > MAX_UPLOAD_BYTES:
        raise HTTPException(
            413,
            "Upload exceeds size limit",
        )

    file_type, images = normalize_upload(content)

    checks = check_upload(
        [image for image, _ in images],
        expected_student_id=expected_student_id,
    )

    if checks.errors and not force:
        raise HTTPException(
            422,
            {
                "message": (
                    "The upload did not pass the content checks. Fix the "
                    f"scan, or resend with force=true to {override_hint}."
                ),
                "upload_checks": checks.as_dict(),
            },
        )

    return content, file_type, images, checks


@app.post(
    "/transcribe",
    response_model=TranscriptionResponse,
)
async def transcribe(
    file: UploadFile = File(...),
    # student the scan is for; when given, the printed ID label is checked
    expected_student_id: str | None = Form(None),
    # transcribe even if content checks found errors
    force: bool = Form(False),
):
    # check page content before sending anything to OCR
    _, file_type, images, checks = await read_and_check_upload(
        file,
        expected_student_id,
        force,
        override_hint="transcribe anyway",
    )

    pages = []

    for number, (image, mime) in enumerate(
        images,
        start=1,
    ):
        pages.append(
            await call_ocr(image, mime, number)
        )

    mock = not OCR_SERVICE_URL

    return TranscriptionResponse(
        request_id=str(uuid.uuid4()),
        filename=Path(file.filename or "upload").name,
        file_type=file_type,
        page_count=len(pages),
        pages=pages,
        transcription=(
            pages[0].transcription
            if len(pages) == 1
            else None
        ),
        status="mock_only" if mock else "completed",
        is_mock=mock,
        model=pages[0].model,
        upload_checks=checks.as_dict(),
    )


# --------------------------------------------------
# Saving uploaded scans for the rest of the app
# --------------------------------------------------

# writing task types, matching the data processor's instrument keys
Instrument = Literal["BEAVER", "TEWL", "WIAT", "ONEDAY", "PETS"]


class UploadResponse(BaseModel):
    record_id: str
    filename: str
    file_type: str
    page_count: int
    student_id: str
    instrument: Instrument
    # saved page images, relative to UPLOAD_DIR
    page_paths: list[str]
    # true when the teacher saved the scan despite failed checks
    forced: bool
    upload_checks: dict


@app.post(
    "/uploads",
    response_model=UploadResponse,
    status_code=201,
)
async def create_upload(
    file: UploadFile = File(...),
    # student the scan is for; the printed ID label must match it
    student_id: str = Form(..., pattern=r"^\d{6}$"),
    instrument: Instrument = Form(...),
    # save even if content checks found errors
    force: bool = Form(False),
):
    """Check a scan, save its pages and record it for the other pages.

    The scan then appears in /submissions and /documents like a manifest
    record; it is transcribed later with /documents/{record_id}/transcribe.
    """

    if UPLOAD_DIR is None:
        raise HTTPException(
            503,
            "Saving uploads is not configured (set UPLOAD_DIR)",
        )

    content, file_type, images, checks = await read_and_check_upload(
        file,
        student_id,
        force,
        override_hint="save anyway",
    )

    # "upload-" keeps these IDs apart from the data processor's record IDs
    record_id = f"upload-{uuid.uuid4().hex}"
    filename = Path(file.filename or "upload").name
    page_paths = await asyncio.to_thread(
        save_upload_pages,
        record_id,
        images,
    )

    # record the upload only once its pages exist, so no record points to
    # missing images; if recording fails, remove the pages again
    try:
        await asyncio.to_thread(
            save_uploaded_document,
            record_id=record_id,
            student_id=student_id,
            instrument=instrument,
            page_paths=page_paths,
            filename=filename,
            file_type=file_type,
            source_sha256=hashlib.sha256(content).hexdigest(),
            forced=bool(checks.errors),
            upload_checks=checks.as_dict(),
        )
    except Exception as exc:
        shutil.rmtree(UPLOAD_DIR / record_id, ignore_errors=True)
        raise HTTPException(
            500,
            "Could not record the uploaded scan",
        ) from exc

    return UploadResponse(
        record_id=record_id,
        filename=filename,
        file_type=file_type,
        page_count=len(page_paths),
        student_id=student_id,
        instrument=instrument,
        page_paths=page_paths,
        forced=bool(checks.errors),
        upload_checks=checks.as_dict(),
    )


# --------------------------------------------------
# Database initialization
# --------------------------------------------------

@app.on_event("startup")
def startup():
    initialize_database()
    if os.getenv("ENABLE_CHAT_MEMORY", "false").lower() == "true":
        from app.chat_memory import initialize_chat_storage
        initialize_chat_storage()


# --------------------------------------------------
# Manifest and record helpers
# --------------------------------------------------

# student_data_match_status of uploaded scans: the teacher named the student
UPLOADED_STATUS = "uploaded"

# statuses whose student is known, so the record can be listed and reviewed
VERIFIED_STATUSES = {"matched", UPLOADED_STATUS}

# Local-only support for annotation testing with frontend synthetic records.
# Keep disabled in deployed environments.
ALLOW_SYNTHETIC_ANNOTATION_RECORDS = (
    os.getenv("ALLOW_SYNTHETIC_ANNOTATION_RECORDS", "false").lower() == "true"
)
SYNTHETIC_RECORD_ID_PATTERN = re.compile(
    r"\d{6}_(?:BEAVER|TEWL|WIAT|ONEDAY|PETS)"
)

# page_root of uploaded scans: their page paths are relative to UPLOAD_DIR
UPLOADS_ROOT = "uploads"


def upload_manifest_row(upload: dict) -> dict:
    """Shape a saved upload like a manifest row.

    It has no cohort, so OCR retrieval never uses it, and no reference
    text, so it never enters OCR evaluation.
    """

    return {
        "record_id": upload["record_id"],
        "student_id": upload["student_id"],
        "instrument": upload["instrument"],
        "rendered_page_paths": upload["page_paths"],
        "student_data_match_status": UPLOADED_STATUS,
        "preprocessing_version": "upload",
        "cohort": "",
        "page_root": UPLOADS_ROOT,
        "forced": bool(upload["forced"]),
        "uploaded_at": upload["created_at"],
    }


def load_manifest() -> list[dict]:
    """Return the data processor's manifest rows, then uploaded scans."""

    if MANIFEST_PATH.is_file():
        with MANIFEST_PATH.open(
            newline="",
            encoding="utf-8-sig",
        ) as stream:
            rows = list(csv.DictReader(stream))

    elif UPLOAD_DIR is None:
        raise HTTPException(
            503,
            "Processed manifest unavailable. "
            "Run preprocessing and mount output data.",
        )

    else:
        rows = []

    if UPLOAD_DIR is not None:
        rows.extend(
            upload_manifest_row(upload)
            for upload in list_uploaded_documents()
        )

    return rows


def page_root(row: dict) -> Path:
    """Directory a record's page paths are relative to."""

    if row.get("page_root") != UPLOADS_ROOT:
        return DATA_OUTPUT_DIR

    if UPLOAD_DIR is None:
        raise HTTPException(
            503,
            "Uploaded scans are not configured (set UPLOAD_DIR)",
        )

    return UPLOAD_DIR


def safe_record(row: dict) -> dict:
    """Expose non-identifying operational metadata."""

    paths = json.loads(
        row.get("rendered_page_paths") or "[]"
    )

    return {
        "record_id": row.get("record_id"),
        "instrument": row.get("instrument"),
        "page_count": len(paths),
        "preprocessing_version": row.get(
            "preprocessing_version"
        ),
    }


def get_record(record_id: str) -> dict:
    for row in load_manifest():
        if row.get("record_id") == record_id:
            return row

    raise HTTPException(
        404,
        "Record not found",
    )


def get_annotation_record(record_id: str) -> dict:
    """Resolve a real record, or an explicitly enabled local mock record.

    Synthetic records are accepted only when the processed manifest is
    unavailable, the local opt-in flag is enabled, and the ID matches the
    frontend's known synthetic-record format. This does not change the
    normal submission, review, OCR, or document endpoints.
    """
    try:
        return get_record(record_id)
    except HTTPException as exc:
        if (
            exc.status_code != 503
            or not ALLOW_SYNTHETIC_ANNOTATION_RECORDS
            or SYNTHETIC_RECORD_ID_PATTERN.fullmatch(record_id) is None
        ):
            raise

        return {
            "record_id": record_id,
            "student_data_match_status": "matched",
            "_synthetic_mock_record": True,
        }


# --------------------------------------------------
# Response metadata endpoints
# --------------------------------------------------

@app.get("/responses")
def list_responses(
    limit: int = 50,
    offset: int = 0,
):
    if not 1 <= limit <= 100 or offset < 0:
        raise HTTPException(
            422,
            "limit must be 1..100 and offset must be nonnegative",
        )

    records = load_manifest()

    return {
        "total": len(records),
        "items": [
            safe_record(row)
            for row in records[offset:offset + limit]
        ],
    }


@app.get("/responses/{record_id}")
def response_metadata(record_id: str):
    return safe_record(
        get_record(record_id)
    )


@app.get("/responses/{record_id}/pages/{page_number}/image")
def response_page_image(
    record_id: str,
    page_number: int,
):
    row = get_record(record_id)

    try:
        paths = json.loads(
            row.get("rendered_page_paths") or "[]"
        )
    except (ValueError, TypeError):
        raise HTTPException(
            500,
            "Manifest contains invalid page paths",
        ) from None

    if page_number < 1 or page_number > len(paths):
        raise HTTPException(
            404,
            "Page not found",
        )

    root = page_root(row)
    image_path = (
        root / paths[page_number - 1]
    ).resolve()

    if (
        not image_path.is_relative_to(root)
        or image_path.suffix.lower() != ".png"
    ):
        raise HTTPException(
            403,
            "Unsafe manifest image path",
        )

    if not image_path.is_file():
        raise HTTPException(
            404,
            "Processed page image not found",
        )

    return Response(
        content=image_path.read_bytes(),
        media_type="image/png",
        headers={"Cache-Control": "no-store"},
    )


# --------------------------------------------------
# Frontend-compatible submission endpoints
# --------------------------------------------------

def to_submission(row: dict, *, states: dict | None = None) -> dict:
    """Combine manifest metadata with saved application state."""

    try:
        page_paths = json.loads(
            row.get("rendered_page_paths") or "[]"
        )
    except (ValueError, TypeError):
        raise HTTPException(
            500,
            "Invalid page paths in manifest",
        )

    if not isinstance(page_paths, list):
        raise HTTPException(
            500,
            "Invalid page list in manifest",
        )

    record_id = row["record_id"]

    if states is None:
        saved = get_saved_submission(record_id) or {}
        priority = get_submission_priority(record_id)
    else:
        saved, priority = states.get(record_id, ({}, None))

    return {
        "record_id": record_id,
        "student_id": row["student_id"],
        "instrument": row["instrument"],
        "num_pages": len(page_paths),
        "priority_assessment": review_priority.for_submission(
            priority, saved, len(page_paths)),
        "ai_status": saved.get(
            "ai_status",
            "pending",
        ),
        "review_status": saved.get(
            "review_status",
            "not_reviewed",
        ),
        "ai_transcription": saved.get(
            "ai_transcription"
        ),
        "ai_interpretation": saved.get(
            "ai_interpretation"
        ),
        "teacher_transcription": saved.get(
            "teacher_transcription"
        ),
        "teacher_interpretation": saved.get(
            "teacher_interpretation"
        ),
        "teacher_notes": saved.get(
            "teacher_notes"
        ),
        "reviewed_at": saved.get(
            "reviewed_at"
        ),
    }


@app.get("/submissions")
def list_submissions():
    """Return submissions for Streamlit."""

    started = time.perf_counter()
    records = [
        row for row in load_manifest()
        if row.get("student_data_match_status") in VERIFIED_STATUSES
    ]
    manifest_done = time.perf_counter()
    states = get_submission_states(
        [row["record_id"] for row in records],
        include_priority=True,
    )
    database_done = time.perf_counter()
    result = [to_submission(row, states=states) for row in records]
    finished = time.perf_counter()
    logging.getLogger(__name__).info(
        "submissions_list count=%d manifest_ms=%.1f database_ms=%.1f "
        "serialize_ms=%.1f total_ms=%.1f",
        len(result), (manifest_done - started) * 1000,
        (database_done - manifest_done) * 1000,
        (finished - database_done) * 1000, (finished - started) * 1000,
    )
    return result


@app.get("/submissions/{record_id}")
def get_submission(record_id: str):
    row = get_record(record_id)
    return to_submission(row)


@app.get("/submissions/{record_id}/pages/{page}")
def get_submission_page(
    record_id: str,
    page: int,
):
    return response_page_image(
        record_id,
        page,
    )


# --------------------------------------------------
# Document browsing endpoints
# --------------------------------------------------

@app.get("/documents")
def list_documents():
    records = load_manifest()
    documents = []

    for row in records:
        try:
            paths = json.loads(
                row.get("rendered_page_paths") or "[]"
            )
        except (ValueError, TypeError):
            raise HTTPException(
                500,
                "Invalid page paths in manifest",
            )

        if not isinstance(paths, list):
            raise HTTPException(
                500,
                "Invalid page list in manifest",
            )

        documents.append(
            {
                "record_id": row["record_id"],
                "instrument": row.get("instrument"),
                "num_pages": len(paths),
                "match_status": row.get(
                    "student_data_match_status"
                ),
                "preprocessing_version": row.get(
                    "preprocessing_version"
                ),
            }
        )

    return documents


@app.get("/documents/{record_id}/pages/{page}")
def get_document_page(
    record_id: str,
    page: int,
):
    return response_page_image(
        record_id,
        page,
    )


# --------------------------------------------------
# MS3: OCR transcription with historical run tracking
# --------------------------------------------------

@app.post("/documents/{record_id}/transcribe")
async def transcribe_document(record_id: str):
    """Transcribe a processed document and record the OCR run."""

    row = get_record(record_id)

    try:
        relative_paths = json.loads(
            row.get("rendered_page_paths") or "[]"
        )
    except (ValueError, TypeError):
        raise HTTPException(
            500,
            "Invalid page paths",
        ) from None

    if (
        not isinstance(relative_paths, list)
        or not relative_paths
    ):
        raise HTTPException(
            422,
            "Document has no valid pages",
        )

    if len(relative_paths) > MAX_PDF_PAGES:
        raise HTTPException(
            413,
            "Too many pages",
        )

    images = []
    root = page_root(row)

    for relative in relative_paths:
        if not isinstance(relative, str):
            raise HTTPException(
                500,
                "Invalid image path",
            )

        path = (
            root / relative
        ).resolve()

        if not path.is_relative_to(root):
            raise HTTPException(
                403,
                "Unsafe image path",
            )

        if (
            not path.is_file()
            or path.suffix.lower() != ".png"
        ):
            raise HTTPException(
                404,
                "Page image unavailable",
            )

        images.append(
            (
                path.read_bytes(),
                "image/png",
            )
        )

    # Claim once across sessions/replicas; a second concurrent click cannot
    # start another model request. Existing teacher reviews remain unchanged.
    try:
        run_id = create_ocr_run(record_id=record_id, exclusive=True,
                                lease_seconds=max(300, OCR_TIMEOUT_SECONDS + 60))
    except OCRAlreadyRunning:
        raise HTTPException(409, "OCR is already running for this document.") from None

    try:
        # Retrieve previous teacher corrections only when
        # explicitly enabled for the test environment.
        retrieved_context = None
        reviews = []
        retrieval_enabled = os.getenv("ENABLE_OCR_RETRIEVAL", "false").lower() == "true"

        if retrieval_enabled:
            # Match document metadata rather than blindly using global recency.
            # Never retrieve benchmark references from manifest text columns.
            candidates = [
                item["record_id"] for item in load_manifest()
                if item.get("record_id") != record_id
                and item.get("student_data_match_status") == "matched"
                and item.get("instrument") == row.get("instrument")
                and row.get("cohort")
                and item.get("cohort") == row.get("cohort")
            ]
            reviews = get_relevant_teacher_reviews(
                record_id=record_id,
                limit=3,
                allowed_record_ids=candidates,
            )
            retrieved_context = format_teacher_context(reviews)

        # Send the composition and optional context to OCR.
        result = await call_composition_ocr(
            images,
            retrieved_context=retrieved_context,
        )

        # Extract actual OCR metadata.
        is_mock = bool(
            result.get("is_mock", False)
        )

        model_version = (
            "mock-ocr"
            if is_mock
            else "llm-ocr"
        )

        priority_assessment = review_priority.assess_result(
            len(images), result,
            enabled=os.getenv("ENABLE_REVIEW_PRIORITY", "true").lower() == "true",
            memory_enabled=retrieval_enabled,
        )

        # Save the historical and latest results atomically.
        finalize_ocr_run(
            run_id=run_id,
            record_id=record_id,
            verbatim=result["verbatim"],
            adult_readable=result["adult_readable"],
            needs_review=result.get("needs_review", False),
            is_mock=is_mock,
            model_version=model_version,
            priority_assessment=priority_assessment,
        )

    except Exception as error:
        # Record failed executions without storing student text.
        fail_ocr_run(
            run_id=run_id,
            error_message=type(error).__name__,
        )
        raise

    return {
        "record_id": record_id,
        "run_id": run_id,
        "page_count": len(images),
        "ocr_result": result,
        "saved": True,
        "priority_assessment": {**priority_assessment, "run_id": run_id},
        "memory": {
            "enabled": retrieval_enabled,
            "retrieved_review_count": len(reviews),
            "source_review_ids": [review["review_id"] for review in reviews],
            "context_sha256": (
                hashlib.sha256(retrieved_context.encode("utf-8")).hexdigest()
                if retrieved_context else None
            ),
        },
    }


# --------------------------------------------------
# MS3: Retrieve OCR execution history
# --------------------------------------------------

@app.get("/submissions/{record_id}/runs")
def list_submission_runs(record_id: str):
    """Return all previous OCR runs for a submission."""

    get_record(record_id)

    return {
        "record_id": record_id,
        "runs": get_ocr_history(record_id),
    }


# --------------------------------------------------
# Teacher review endpoints
# --------------------------------------------------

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

    row = get_record(record_id)

    if row.get("student_data_match_status") not in VERIFIED_STATUSES:
        raise HTTPException(
            status_code=409,
            detail="Submission metadata is not verified",
        )

    try:
        save_teacher_review(
            record_id=record_id,
            transcription=review.transcription,
            interpretation=review.interpretation,
            notes=review.notes,
            flagged=review.flagged,
        )

    except ValueError as error:
        raise HTTPException(
            status_code=409,
            detail=str(error),
        ) from error

    return to_submission(row)

# --------------------------------------------------
# Handwriting image annotation endpoints
# --------------------------------------------------

class ImageAnnotationCreate(BaseModel):
    page_number: int
    x: int
    y: int
    note: str


class ImageAnnotationUpdate(BaseModel):
    note: str


@app.get("/submissions/{record_id}/annotations")
def list_annotations(
    record_id: str,
    page_number: int,
):
    """Retrieve annotations for a handwriting page."""

    row = get_annotation_record(record_id)

    if not 1 <= page_number <= MAX_PDF_PAGES:
        raise HTTPException(
            status_code=422,
            detail="Invalid page number",
        )

    if row.get("student_data_match_status") not in VERIFIED_STATUSES:
        raise HTTPException(
            status_code=409,
            detail="Submission metadata is not verified",
        )

    return {
        "record_id": record_id,
        "page_number": page_number,
        "annotations": list_image_annotations(
            record_id,
            page_number,
        ),
    }


@app.post(
    "/submissions/{record_id}/annotations",
    status_code=201,
)
def create_annotation(
    record_id: str,
    annotation: ImageAnnotationCreate,
):
    """Create a handwriting image annotation."""

    row = get_annotation_record(record_id)

    if row.get("student_data_match_status") not in VERIFIED_STATUSES:
        raise HTTPException(
            status_code=409,
            detail="Submission metadata is not verified",
        )

    if row.get("_synthetic_mock_record"):
        valid_page = 1 <= annotation.page_number <= MAX_PDF_PAGES
    else:
        page_paths = json.loads(
            row.get("rendered_page_paths") or "[]"
        )
        valid_page = (
            isinstance(page_paths, list)
            and 1 <= annotation.page_number <= len(page_paths)
        )

    if not valid_page:
        raise HTTPException(
            status_code=422,
            detail="Invalid page number",
        )

    if annotation.x < 0 or annotation.y < 0:
        raise HTTPException(
            status_code=422,
            detail="Image coordinates must be non-negative",
        )

    if not annotation.note.strip():
        raise HTTPException(
            status_code=422,
            detail="Note cannot be empty",
        )

    return create_image_annotation(
        record_id=record_id,
        page_number=annotation.page_number,
        x=annotation.x,
        y=annotation.y,
        note=annotation.note.strip(),
    )


@app.patch("/annotations/{annotation_id}")
def edit_annotation(
    annotation_id: str,
    annotation: ImageAnnotationUpdate,
):
    """Update an existing handwriting annotation."""

    if not annotation.note.strip():
        raise HTTPException(
            status_code=422,
            detail="Note cannot be empty",
        )

    updated = update_image_annotation(
        annotation_id,
        annotation.note.strip(),
    )

    if updated is None:
        raise HTTPException(
            status_code=404,
            detail="Annotation not found",
        )

    return updated


@app.delete("/annotations/{annotation_id}")
def remove_annotation(annotation_id: str):
    """Delete a handwriting annotation."""

    deleted = delete_image_annotation(annotation_id)

    if not deleted:
        raise HTTPException(
            status_code=404,
            detail="Annotation not found",
        )

    return {"deleted": True}

# --------------------------------------------------
# MS3: Run-specific teacher review history
# --------------------------------------------------

class RunReviewRequest(BaseModel):
    transcription: str
    interpretation: str
    notes: str = ""
    flagged: bool = False


@app.post("/runs/{run_id}/reviews", status_code=201)
def create_run_review(
    run_id: str,
    review: RunReviewRequest,
):
    """Save a teacher review for a particular OCR run."""

    # Retrieve the exact OCR run being reviewed.
    run = get_ocr_run(run_id)

    if run is None:
        raise HTTPException(
            status_code=404,
            detail="OCR run not found",
        )

    # Verify the document still exists in the manifest.
    record = get_record(run["record_id"])

    if record.get("student_data_match_status") not in VERIFIED_STATUSES:
        raise HTTPException(
            status_code=409,
            detail="Submission metadata is not verified",
        )

    try:
        saved_review = save_run_review(
            run_id=run_id,
            record_id=run["record_id"],
            transcription=review.transcription,
            interpretation=review.interpretation,
            notes=review.notes,
            flagged=review.flagged,
        )

    except ValueError as error:
        raise HTTPException(
            status_code=409,
            detail=str(error),
        ) from error

    return saved_review


@app.get("/runs/{run_id}/reviews")
def list_run_reviews(run_id: str):
    """Retrieve teacher reviews for a particular OCR run."""

    run = get_ocr_run(run_id)

    if run is None:
        raise HTTPException(
            status_code=404,
            detail="OCR run not found",
        )

    # Verify the document is recognized by the manifest.
    get_record(run["record_id"])

    return {
        "run_id": run_id,
        "record_id": run["record_id"],
        "reviews": get_run_reviews(run_id),
    }


from app.chat_routes import build_chat_router

app.include_router(build_chat_router(
    lambda record_id: get_record(record_id),
    lambda record_id: get_saved_submission(record_id),
    lambda: OCR_SERVICE_URL,
    lambda: get_ocr_auth_headers(),
))
