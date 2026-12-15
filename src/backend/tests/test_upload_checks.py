import io
import shutil

import fitz
import pytest
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw

from app import upload_checks
from app.main import app
from app.upload_checks import check_upload, id_matches, page_quality

client = TestClient(app)

requires_tesseract = pytest.mark.skipif(
    shutil.which("tesseract") is None,
    reason="Tesseract OCR is not installed",
)


def page_image(seed=0, size=(850, 1100), strokes=160, black_share=0.0):
    """Page-sized image: ruled lines, pseudo-handwriting, optional black block."""
    import random

    rng = random.Random(seed)
    image = Image.new("L", size, 255)
    draw = ImageDraw.Draw(image)

    for y in range(150, size[1] - 50, 45):
        draw.line((50, y, size[0] - 50, y), fill=0, width=2)

    for _ in range(strokes):
        x, y = rng.randint(60, size[0] - 90), rng.randint(160, size[1] - 80)
        draw.line((x, y, x + 10, y - 25, x + 22, y), fill=30, width=3)

    if black_share:
        draw.rectangle((0, 0, size[0], int(size[1] * black_share)), fill=0)

    return image


def png(image):
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def blank_png(size=(850, 1100)):
    return png(Image.new("L", size, 255))


def labeled_pdf(student_id, seed=0):
    """Letter page with a printed ID label at the top, like the K/G1 forms."""
    document = fitz.open()
    page = document.new_page(width=612, height=792)
    page.insert_image(page.rect, stream=png(page_image(seed=seed, size=(1275, 1650))))
    page.draw_rect(fitz.Rect(200, 20, 420, 85), color=(1, 1, 1), fill=(1, 1, 1))
    page.insert_text((215, 40), student_id, fontsize=12, fontname="helv")
    page.insert_text((215, 56), "Cottondale [G1] Braxton", fontsize=10)
    page.insert_text((215, 72), "2015-2016 Academic Writing", fontsize=10)
    data = document.tobytes()
    document.close()
    return data


# page-level checks

def test_written_page_is_ok():
    assert page_quality(page_image()) == "ok"


def test_white_page_is_blank():
    assert page_quality(Image.new("L", (850, 1100), 255)) == "blank"


def test_damaged_page_is_mostly_dark():
    # like 101018 TEWL: a large black region over the writing
    assert page_quality(page_image(black_share=0.8)) == "mostly_dark"


def test_clean_upload_passes():
    result = check_upload([png(page_image(seed=1)), png(page_image(seed=2))])

    assert result.errors == []
    assert result.warnings == []
    assert [p["quality"] for p in result.pages] == ["ok", "ok"]


def test_damaged_page_is_an_error():
    result = check_upload([png(page_image()), png(page_image(seed=3, black_share=0.8))])

    assert result.errors == [
        "Page 2 is mostly black, so the scan is probably damaged. Rescan this page."
    ]


def test_blank_back_side_is_only_a_warning():
    result = check_upload([png(page_image()), blank_png()])

    assert result.errors == []
    assert result.warnings == [
        "Page(s) 2 look blank (e.g. an empty back side) and will have no text."
    ]


def test_all_blank_upload_is_an_error():
    result = check_upload([blank_png(), blank_png()])

    assert result.errors == ["Every page is blank. Check that the right file was uploaded."]


def test_same_page_twice_is_an_error():
    # like 102032: the same back page scanned twice
    page = png(page_image(seed=5))
    result = check_upload([page, png(page_image(seed=6)), page])

    assert result.errors == ["Pages 1 and 3 are the same page. Remove the duplicate."]


def test_tiny_image_is_an_error():
    result = check_upload([png(page_image(size=(300, 400), strokes=40))])

    assert result.errors[0].startswith("Page 1 is too small to read handwriting (300 x 400")


# student ID label

@pytest.mark.parametrize(
    ("read", "expected", "matches"),
    [
        ("101001", "101001", True),
        ("401001", "101001", True),  # leading 1 misread as 4
        ("102001", "101001", False),
        ("401001", "401001", True),
    ],
)
def test_id_matches(read, expected, matches):
    assert id_matches(read, expected) is matches


def test_id_check_is_skipped_without_tesseract(monkeypatch):
    monkeypatch.setattr(upload_checks, "tesseract_available", lambda: False)

    result = check_upload([png(page_image())], expected_student_id="101018")

    assert result.errors == []
    assert result.warnings == [upload_checks.ID_CHECK_UNAVAILABLE]


def test_no_expected_student_means_no_id_check(monkeypatch):
    def fail(image):
        raise AssertionError("ID label should not be read")

    monkeypatch.setattr(upload_checks, "read_student_ids", fail)

    assert check_upload([png(page_image())]).warnings == []


def test_unreadable_label_is_a_warning(monkeypatch):
    monkeypatch.setattr(upload_checks, "tesseract_available", lambda: True)
    monkeypatch.setattr(upload_checks, "read_student_ids", lambda image: set())

    result = check_upload([png(page_image())], expected_student_id="101018")

    assert result.errors == []
    assert result.warnings == [
        "No student ID label could be read. Check that this scan belongs to student 101018."
    ]


@requires_tesseract
def test_right_student_passes():
    response = client.post(
        "/transcribe",
        files={"file": ("scan.pdf", labeled_pdf("101018"), "application/pdf")},
        data={"expected_student_id": "101018"},
    )

    assert response.status_code == 200, response.text
    checks = response.json()["upload_checks"]
    assert checks["passed"] is True
    assert "101018" in checks["pages"][0]["student_ids_read"]


@requires_tesseract
def test_wrong_student_is_rejected():
    response = client.post(
        "/transcribe",
        files={"file": ("scan.pdf", labeled_pdf("101030"), "application/pdf")},
        data={"expected_student_id": "101018"},
    )

    assert response.status_code == 422
    errors = response.json()["detail"]["upload_checks"]["errors"]
    assert errors == [
        "This scan is labeled for student 101030, but it was uploaded for "
        "student 101018. Check that this is the right student's work."
    ]


# endpoint behaviour

def test_failed_checks_block_ocr_and_explain(monkeypatch):
    from app import main

    async def no_ocr(*args, **kwargs):
        raise AssertionError("OCR must not run when checks fail")

    monkeypatch.setattr(main, "call_ocr", no_ocr)

    response = client.post(
        "/transcribe",
        files={"file": ("blank.png", blank_png(), "image/png")},
    )

    assert response.status_code == 422
    detail = response.json()["detail"]
    assert "force=true" in detail["message"]
    assert detail["upload_checks"]["passed"] is False


def test_force_transcribes_anyway_and_reports_checks():
    response = client.post(
        "/transcribe",
        files={"file": ("blank.png", blank_png(), "image/png")},
        data={"force": "true"},
    )

    assert response.status_code == 200, response.text
    checks = response.json()["upload_checks"]
    assert checks["passed"] is False
    assert checks["errors"] == ["Every page is blank. Check that the right file was uploaded."]


def test_passing_upload_reports_checks():
    response = client.post(
        "/transcribe",
        files={"file": ("page.png", png(page_image()), "image/png")},
    )

    assert response.status_code == 200, response.text
    assert response.json()["upload_checks"] == {
        "passed": True,
        "errors": [],
        "warnings": [],
        "pages": [{"page_number": 1, "quality": "ok", "student_ids_read": []}],
        "checks": [
            {"name": "damaged_pages", "label": "No damaged pages", "status": "passed", "detail": None},
            {"name": "blank_pages", "label": "No blank pages", "status": "passed", "detail": None},
            {"name": "duplicate_pages", "label": "No duplicate pages", "status": "passed", "detail": None},
            {"name": "resolution", "label": "Readable resolution", "status": "passed", "detail": None},
            {"name": "student_id", "label": "Student ID matches", "status": "skipped",
             "detail": "no student ID entered"},
        ],
    }


# checklist

def statuses(result):
    return {c["name"]: (c["status"], c["detail"]) for c in result.checks}


def test_checklist_marks_each_failed_check():
    page = png(page_image(seed=5))
    result = check_upload([
        page,
        png(page_image(seed=3, black_share=0.8)),
        page,
        blank_png(),
        png(page_image(size=(300, 400), strokes=40)),
    ])

    assert statuses(result) == {
        "damaged_pages": ("failed", "page 2 mostly black"),
        "blank_pages": ("warning", "page 4 blank"),
        "duplicate_pages": ("failed", "pages 1 and 3 are the same"),
        "resolution": ("failed", "page 5 too small"),
        "student_id": ("skipped", "no student ID entered"),
    }


def test_checklist_every_page_blank_is_failed():
    assert statuses(check_upload([blank_png(), blank_png()]))["blank_pages"] == (
        "failed", "every page is blank",
    )


def test_checklist_student_id_outcomes(monkeypatch):
    monkeypatch.setattr(upload_checks, "tesseract_available", lambda: True)
    reads = iter([{"401018"}, set()])
    monkeypatch.setattr(upload_checks, "read_student_ids", lambda image: next(reads))

    matched = check_upload([png(page_image(seed=1)), png(page_image(seed=2))], "101018")
    assert statuses(matched)["student_id"] == ("passed", "read 101018 on page 1")

    monkeypatch.setattr(upload_checks, "read_student_ids", lambda image: {"101030"})
    wrong = check_upload([png(page_image())], "101018")
    assert statuses(wrong)["student_id"] == ("failed", "label reads 101030, expected 101018")

    monkeypatch.setattr(upload_checks, "read_student_ids", lambda image: set())
    unread = check_upload([png(page_image())], "101018")
    assert statuses(unread)["student_id"] == ("warning", "no ID label could be read")


def test_checklist_without_tesseract(monkeypatch):
    monkeypatch.setattr(upload_checks, "tesseract_available", lambda: False)

    result = check_upload([png(page_image())], "101018")

    assert statuses(result)["student_id"] == ("skipped", "Tesseract not installed")
