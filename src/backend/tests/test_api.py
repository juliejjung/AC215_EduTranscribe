import io
from PIL import Image
from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)


def png_bytes():
    buffer = io.BytesIO()
    Image.new("RGB", (16, 16), "white").save(buffer, format="PNG")
    return buffer.getvalue()


def test_health():
    assert client.get("/health").json()["status"] == "ok"


def written_page_png(seed=0, size=(850, 1100)):
    """A page-sized image with ruled lines and pseudo-handwriting strokes."""
    import random
    from PIL import ImageDraw

    rng = random.Random(seed)
    image = Image.new("L", size, 255)
    draw = ImageDraw.Draw(image)

    for y in range(150, size[1] - 50, 45):
        draw.line((50, y, size[0] - 50, y), fill=0, width=2)

    for _ in range(160):
        x, y = rng.randint(60, size[0] - 90), rng.randint(160, size[1] - 80)
        draw.line((x, y, x + 10, y - 25, x + 22, y), fill=30, width=3)

    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def test_mock_transcription():
    response = client.post("/transcribe", files={"file": ("sample.png", written_page_png(), "image/png")})
    assert response.status_code == 200
    result = response.json()
    assert result["status"] == "mock_only"
    assert result["is_mock"] is True
    assert result["transcription"] is None


def test_invalid_image():
    response = client.post("/transcribe", files={"file": ("fake.png", b"not-an-image", "image/png")})
    assert response.status_code == 415


def test_empty_image():
    response = client.post("/transcribe", files={"file": ("empty.png", b"", "image/png")})
    assert response.status_code == 400


def pdf_bytes(pages=2):
    """Letter-size PDF with different pseudo-handwriting on each page."""
    import fitz
    doc = fitz.open()
    for i in range(pages):
        p = doc.new_page(width=612, height=792)
        p.insert_image(p.rect, stream=written_page_png(seed=i))
    data = doc.tobytes()
    doc.close()
    return data


def test_pdf_upload_two_pages():
    response = client.post('/transcribe', files={'file': ('pages.pdf', pdf_bytes(), 'application/pdf')})
    assert response.status_code == 200, response.text
    result = response.json()
    assert result['file_type'] == 'pdf'
    assert result['page_count'] == 2
    assert [p['page_number'] for p in result['pages']] == [1, 2]
    assert all(p['transcription'] is None for p in result['pages'])


def test_pdf_upload_bad_bytes():
    response = client.post('/transcribe', files={'file': ('bad.pdf', b'%PDF-bad', 'application/pdf')})
    assert response.status_code == 415


def test_manifest_endpoints(tmp_path, monkeypatch):
    import csv
    from app import main
    out = tmp_path / 'outputs'
    (out / 'reports').mkdir(parents=True)
    (out / 'processed' / 'images').mkdir(parents=True)
    image_path = out / 'processed' / 'images' / 'page.png'
    image_path.write_bytes(png_bytes())
    with (out / 'reports' / 'agent_input_manifest.csv').open('w', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=['record_id', 'instrument', 'rendered_page_paths', 'verbatim_text', 'preprocessing_version'])
        writer.writeheader()
        writer.writerow({'record_id': 'record1', 'instrument': 'writing', 'rendered_page_paths': '["processed/images/page.png"]', 'verbatim_text': 'PRIVATE LABEL', 'preprocessing_version': 'v1'})
    monkeypatch.setattr(main, 'DATA_OUTPUT_DIR', out)
    monkeypatch.setattr(main, 'MANIFEST_PATH', out / 'reports' / 'agent_input_manifest.csv')
    result = client.get('/responses').json()
    assert result['total'] == 1
    assert 'PRIVATE LABEL' not in str(result)
    assert client.get('/responses/record1').status_code == 200
    assert client.get('/responses/record1/pages/1/image').content == png_bytes()
    assert client.get('/responses/record1/pages/2/image').status_code == 404



from unittest.mock import AsyncMock, patch

from app.main import call_ocr


def test_ocr_response_mapping():
    """Verify backend maps the OCR HTTP response correctly."""
    import asyncio
    import httpx

    request = httpx.Request(
        "POST", "http://ocr-test/transcribe"
    )

    response = httpx.Response(
        200,
        json={
            "transcription": "I lik my dog",
            "adult_readable": "I like my dog",
            "model": "test-model",
        },
        request=request,
    )

    async def run_test():
        with patch("app.main.OCR_SERVICE_URL", "http://ocr-test"):
            with patch(
                "httpx.AsyncClient.post",
                new_callable=AsyncMock,
                return_value=response,
            ):
                return await call_ocr(
                    b"synthetic-image",
                    "image/png",
                    1,
                )

    result = asyncio.run(run_test())

    assert result.transcription == "I lik my dog"
    assert result.status == "completed"
    assert result.model == "test-model"



from fastapi.testclient import TestClient
from app.main import app

def test_composition_ocr_mapping():
    fake_result = {
        "verbatim": "I lik my dog",
        "adult_readable": "I like my dog",
        "description": "Synthetic handwriting example",
        "uncertain_spans": [],
        "notes": [],
        "needs_review": False,
    }

    # Test the OCR adapter independently of a real dataset.
    from app.main import call_composition_ocr
    import asyncio

    with patch(
        "app.main.OCR_SERVICE_URL",
        "http://test-ocr",
    ):
        with patch(
            "app.main.httpx.AsyncClient.post",
            new_callable=AsyncMock,
        ) as mock_post:
            import httpx

            request = httpx.Request(
                "POST",
                "http://test-ocr/transcribe-composition"
            )
            mock_post.return_value = httpx.Response(
                200,
                json=fake_result,
                request=request,
            )

            result = asyncio.run(
                call_composition_ocr([
                    (b"synthetic-page-1", "image/png"),
                    (b"synthetic-page-2", "image/png"),
                ])
            )

    assert result["verbatim"] == "I lik my dog"
    assert result["needs_review"] is False
    assert mock_post.call_count == 1
    assert len(mock_post.call_args.kwargs["files"]) == 2




from fastapi.testclient import TestClient




from app.main import to_submission


def test_submission_includes_saved_ocr():
    manifest_record = {
        "record_id": "synthetic_001",
        "student_id": "synthetic",
        "instrument": "BEAVER",
        "rendered_page_paths": '["processed/images/test.png"]',
    }

    saved_result = {
        "ai_status": "completed",
        "review_status": "not_reviewed",
        "ai_transcription": "[SYNTHETIC MOCK] I lik my dog",
        "ai_interpretation": "[SYNTHETIC MOCK] I like my dog",
        "teacher_transcription": None,
        "teacher_interpretation": None,
        "teacher_notes": None,
        "reviewed_at": None,
    }

    with patch(
        "app.main.get_saved_submission",
        return_value=saved_result,
    ):
        result = to_submission(manifest_record)

    assert result["ai_status"] == "completed"
    assert result["ai_transcription"] == (
        "[SYNTHETIC MOCK] I lik my dog"
    )
    assert result["review_status"] == "not_reviewed"


import pytest


@pytest.mark.asyncio
async def test_ocr_auth_headers():
    from app.main import get_ocr_auth_headers

    with patch(
        "app.main.OCR_AUTH_AUDIENCE",
        "https://ac215-ocr-1066449046945.us-east1.run.app",
    ), patch(
        "google.oauth2.id_token.fetch_id_token",
        return_value="synthetic-test-token",
    ) as mock_fetch:

        headers = await get_ocr_auth_headers()

        assert headers == {
            "Authorization": "Bearer synthetic-test-token"
        }

        assert mock_fetch.call_args.args[1] == (
            "https://ac215-ocr-1066449046945.us-east1.run.app"
        )



def test_composition_ocr_sends_retrieved_context(monkeypatch):
    import asyncio
    import httpx
    from app import main

    captured = {}

    def mock_ocr_service(request):
        captured["url"] = str(request.url)
        captured["body"] = request.content

        return httpx.Response(
            200,
            json={
                "verbatim": "I lik my dog",
                "adult_readable": "I like my dog",
                "needs_review": False,
                "is_mock": True,
            },
        )

    transport = httpx.MockTransport(mock_ocr_service)

    original_client = httpx.AsyncClient

    def test_client(*args, **kwargs):
        kwargs["transport"] = transport
        return original_client(*args, **kwargs)

    async def mock_auth_headers():
        return {"Authorization": "Bearer synthetic-token"}

    monkeypatch.setattr(
        main,
        "OCR_SERVICE_URL",
        "https://synthetic-ocr.example",
    )
    monkeypatch.setattr(
        main,
        "get_ocr_auth_headers",
        mock_auth_headers,
    )
    monkeypatch.setattr(httpx, "AsyncClient", test_client)

    context = (
        '[{"original_ocr": "I lik my dog", '
        '"teacher_correction": "I like my dog"}]'
    )

    result = asyncio.run(
        main.call_composition_ocr(
            [(b"synthetic-image-bytes", "image/png")],
            retrieved_context=context,
        )
    )

    assert result["verbatim"] == "I lik my dog"
    assert captured["url"].endswith("/transcribe-composition")
    assert b'name="retrieved_context"' in captured["body"]
    assert context.encode("utf-8") in captured["body"]

    print("OCR multipart context test PASSED!")



# --------------------------------------------------
# POST /uploads: check a scan and save its pages
# --------------------------------------------------

UPLOAD_FORM = {"student_id": "101018", "instrument": "TEWL"}


def use_upload_dir(tmp_path, monkeypatch):
    from app import main

    upload_dir = tmp_path / "uploads"
    monkeypatch.setattr(main, "UPLOAD_DIR", upload_dir)
    return upload_dir


def saved_files(upload_dir):
    if not upload_dir.exists():
        return []
    return sorted(
        path.relative_to(upload_dir).as_posix()
        for path in upload_dir.rglob("*")
        if path.is_file()
    )


def upload(filename, content, mime, **form):
    return client.post(
        "/uploads",
        data={**UPLOAD_FORM, **form},
        files={"file": (filename, content, mime)},
    )


def test_transcribe_saves_nothing(tmp_path, monkeypatch):
    upload_dir = use_upload_dir(tmp_path, monkeypatch)
    response = client.post("/transcribe", files={"file": ("sample.png", written_page_png(), "image/png")})

    assert response.status_code == 200
    assert saved_files(upload_dir) == []


def test_upload_needs_upload_dir(monkeypatch):
    from app import main

    monkeypatch.setattr(main, "UPLOAD_DIR", None)
    response = upload("sample.png", written_page_png(), "image/png")

    assert response.status_code == 503


def test_upload_saves_png_page(tmp_path, monkeypatch):
    upload_dir = use_upload_dir(tmp_path, monkeypatch)
    page = written_page_png()
    response = upload("sample.png", page, "image/png")

    assert response.status_code == 201
    result = response.json()
    record_id = result["record_id"]

    assert record_id.startswith("upload-")
    assert result["student_id"] == "101018"
    assert result["instrument"] == "TEWL"
    assert result["page_count"] == 1
    assert result["forced"] is False
    assert result["page_paths"] == [f"{record_id}/page_001.png"]
    assert saved_files(upload_dir) == result["page_paths"]
    assert (upload_dir / record_id / "page_001.png").read_bytes() == page


def test_upload_saves_every_pdf_page(tmp_path, monkeypatch):
    upload_dir = use_upload_dir(tmp_path, monkeypatch)
    response = upload("pages.pdf", pdf_bytes(), "application/pdf")

    assert response.status_code == 201
    record_id = response.json()["record_id"]
    assert saved_files(upload_dir) == [
        f"{record_id}/page_001.png",
        f"{record_id}/page_002.png",
    ]


def test_upload_saves_jpeg_as_upright_png(tmp_path, monkeypatch):
    upload_dir = use_upload_dir(tmp_path, monkeypatch)

    # a landscape JPEG whose EXIF says to rotate it to portrait, as phones do
    with Image.open(io.BytesIO(written_page_png())) as page:
        landscape = page.convert("RGB").rotate(90, expand=True)
    exif = Image.Exif()
    exif[0x0112] = 6
    buffer = io.BytesIO()
    landscape.save(buffer, format="JPEG", exif=exif)

    response = upload("photo.jpg", buffer.getvalue(), "image/jpeg", force="true")

    assert response.status_code == 201
    saved = upload_dir / response.json()["page_paths"][0]

    with Image.open(saved) as image:
        assert image.format == "PNG"
        assert image.width < image.height


def test_upload_requires_student_and_instrument(tmp_path, monkeypatch):
    upload_dir = use_upload_dir(tmp_path, monkeypatch)
    page = written_page_png()

    for form in (
        {"instrument": "TEWL"},
        {"student_id": "101018"},
        {"student_id": "1010", "instrument": "TEWL"},
        {"student_id": "101018", "instrument": "ESSAY"},
    ):
        response = client.post(
            "/uploads",
            data=form,
            files={"file": ("sample.png", page, "image/png")},
        )
        assert response.status_code == 422, form

    assert saved_files(upload_dir) == []


def test_rejected_upload_is_not_saved(tmp_path, monkeypatch):
    upload_dir = use_upload_dir(tmp_path, monkeypatch)

    # a tiny blank image fails the content checks
    response = upload("blank.png", png_bytes(), "image/png")

    assert response.status_code == 422
    assert response.json()["detail"]["upload_checks"]["errors"]
    assert "save anyway" in response.json()["detail"]["message"]
    assert saved_files(upload_dir) == []


def test_forced_upload_is_saved(tmp_path, monkeypatch):
    upload_dir = use_upload_dir(tmp_path, monkeypatch)
    response = upload("blank.png", png_bytes(), "image/png", force="true")

    assert response.status_code == 201
    result = response.json()
    assert result["forced"] is True
    assert result["upload_checks"]["errors"]
    assert saved_files(upload_dir) == result["page_paths"]


def test_failed_save_leaves_no_partial_upload(tmp_path, monkeypatch):
    from app import main

    upload_dir = use_upload_dir(tmp_path, monkeypatch)
    real_page_as_png = main.page_as_png
    calls = []

    def fail_on_second_page(image, mime):
        calls.append(mime)
        if len(calls) == 2:
            raise OSError("disk full")
        return real_page_as_png(image, mime)

    monkeypatch.setattr(main, "page_as_png", fail_on_second_page)
    response = upload("pages.pdf", pdf_bytes(), "application/pdf")

    assert response.status_code == 500
    assert list(upload_dir.iterdir()) == []
