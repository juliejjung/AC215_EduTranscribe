import shutil

import pymupdf
import pytest

from processor.main import COHORTS
from processor.prepare_student_pdfs import extract_student_id, prepare_student_pdfs

requires_tesseract = pytest.mark.skipif(
    shutil.which("tesseract") is None,
    reason="Tesseract OCR is not installed",
)


def cohort(name):
    return next(c for c in COHORTS if c["name"] == name)


def make_page_pdf(path, labels):
    """Write a PDF with one letter-size page per label.

    Each label is (student_id, position) where position is "top" or
    "bottom-left", mimicking where each cohort's printed ID label sits.
    """
    document = pymupdf.open()
    for student_id, position in labels:
        page = document.new_page(width=612, height=792)
        page.insert_text((72, 300), "Once upon a time there was a dog.", fontsize=14)
        if position == "top":
            origin = (220, 40)
        else:
            origin = (30, 720)
        page.insert_text(origin, student_id, fontsize=12, fontname="helv")
        page.insert_text((origin[0], origin[1] + 14), "School [G2] Teacher", fontsize=10)
    path.parent.mkdir(parents=True, exist_ok=True)
    document.save(path)
    document.close()
    return path


def test_prepared_cohorts_define_ocr_settings():
    for c in COHORTS:
        if c["prepare"]:
            left, top, right, bottom = c["id_box"]
            assert 0 <= left < right <= 1
            assert 0 <= top < bottom <= 1
            assert c["ocr_psm"] in {6, 11}


def test_grade_3_reads_id_from_bottom_left():
    # Grade 3 scans have the printed ID label in the bottom-left corner
    left, top, right, bottom = cohort("G2_cohort_Grade_3")["id_box"]
    assert top >= 0.8 and right <= 0.6


@requires_tesseract
@pytest.mark.parametrize(
    ("cohort_name", "position"),
    [
        ("Kindergarten_cohort_Grade_1", "top"),
        ("G2_cohort_Grade_3", "bottom-left"),
    ],
)
def test_extract_student_id_uses_cohort_box(tmp_path, cohort_name, position):
    settings = cohort(cohort_name)
    pdf = make_page_pdf(tmp_path / "page.pdf", [("101030", position)])

    with pymupdf.open(pdf) as document:
        student_id, status, _ = extract_student_id(
            page=document[0],
            id_box=settings["id_box"],
            id_digits=6,
            min_confidence=85,
            psm=settings["ocr_psm"],
        )

    assert (student_id, status) == ("101030", "accepted")


@requires_tesseract
def test_extract_student_id_wrong_box_sends_page_to_review(tmp_path):
    # Regression: Grade 3 used the top-of-page box and found no IDs
    pdf = make_page_pdf(tmp_path / "page.pdf", [("101030", "bottom-left")])

    with pymupdf.open(pdf) as document:
        student_id, status, _ = extract_student_id(
            page=document[0],
            id_box=(0.0, 0.0, 1.0, 0.15),
            id_digits=6,
            min_confidence=85,
        )

    assert student_id is None
    assert status.startswith("review")


@requires_tesseract
def test_prepare_student_pdfs_splits_by_student(tmp_path):
    settings = cohort("G2_cohort_Grade_3")
    input_dir = tmp_path / "input"
    make_page_pdf(
        input_dir / "TEWL_KIT" / "class_a.pdf",
        [("101030", "bottom-left"), ("102057", "bottom-left")],
    )
    make_page_pdf(input_dir / "Beaver" / "class_a.pdf", [("101030", "bottom-left")])
    make_page_pdf(input_dir / "WIAT" / "class_a.pdf", [("102057", "bottom-left")])

    output_dir = tmp_path / "output"
    prepare_student_pdfs(
        input_dir=input_dir,
        output_dir=output_dir,
        instrument_folders=settings["instrument_folders"],
        id_box=settings["id_box"],
        id_digits=6,
        min_confidence=85,
        psm=settings["ocr_psm"],
    )

    created = sorted(p.name for p in (output_dir / "students").iterdir())
    assert created == [
        "101030_Beaver.pdf",
        "101030_TEWL.pdf",
        "102057_TEWL.pdf",
        "102057_WIAT.pdf",
    ]
    assert (output_dir / "page_manifest.csv").exists()


def test_prepare_student_pdfs_rejects_nonempty_output(tmp_path):
    (tmp_path / "input" / "TEWL").mkdir(parents=True)
    (tmp_path / "output").mkdir()
    (tmp_path / "output" / "old.txt").write_text("x")

    with pytest.raises(ValueError, match="empty output"):
        prepare_student_pdfs(
            input_dir=tmp_path / "input",
            output_dir=tmp_path / "output",
            instrument_folders={"TEWL": "TEWL"},
            id_box=(0, 0, 1, 0.15),
            id_digits=6,
        )
