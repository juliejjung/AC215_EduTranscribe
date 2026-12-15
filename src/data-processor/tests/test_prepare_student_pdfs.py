import shutil
from pathlib import Path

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


# back sides, label detection, filename fallback

import csv

from processor.prepare_student_pdfs import has_label, side_suffix


@pytest.mark.parametrize(
    "text",
    [
        "101030 Cottondale [G2] Owens 2015-2016 Academic Writing",
        "Golson [G1]_ Green 2015-2016 Academic Writing",
        "100 oo aS Cottondale [G2] Owens",
        "2015-2016 eet Graceville [KG] Register",
    ],
)
def test_has_label_detects_printed_label(text):
    assert has_label(text)


@pytest.mark.parametrize("text", ["", None, "ire Het ig a os fe = ss a 2 Seer", "nan oo"])
def test_has_label_rejects_handwriting_and_blank(text):
    assert not has_label(text)


@pytest.mark.parametrize(
    ("side", "suffix"),
    [(None, ""), ("Front", ""), ("front", ""), ("Back", "_Back"), ("2", "_2")],
)
def test_side_suffix(side, suffix):
    assert side_suffix(side) == suffix


def make_scan(path, pages):
    """Write a Grade 3-style scan. Each page is one of:
    ("front", id)      printed label with a readable ID (bottom-left)
    ("unreadable",)    printed label but no ID digits
    ("back",)          no printed label, only writing
    """
    document = pymupdf.open()
    for page_spec in pages:
        page = document.new_page(width=612, height=792)
        page.insert_text((72, 300), "My favorite game is soccer.", fontsize=14)
        if page_spec[0] == "front":
            page.insert_text((30, 720), page_spec[1], fontsize=12, fontname="helv")
        if page_spec[0] in {"front", "unreadable"}:
            page.insert_text((30, 734), "School [G2] Teacher", fontsize=10)
            page.insert_text((30, 748), "2015-2016 Academic Writing", fontsize=10)
    path.parent.mkdir(parents=True, exist_ok=True)
    document.save(path)
    document.close()


def run_prepare(tmp_path, instrument_folders):
    settings = cohort("G2_cohort_Grade_3")
    output_dir = tmp_path / "output"
    prepare_student_pdfs(
        input_dir=tmp_path / "input",
        output_dir=output_dir,
        instrument_folders=instrument_folders,
        id_box=settings["id_box"],
        id_digits=6,
        min_confidence=85,
        psm=settings["ocr_psm"],
    )
    with (output_dir / "page_manifest.csv").open() as file:
        rows = list(csv.DictReader(file))
    students = sorted(p.name for p in (output_dir / "students").iterdir())
    return rows, students


def page_count(path):
    with pymupdf.open(path) as document:
        return len(document)


@requires_tesseract
def test_unlabeled_pages_become_back_of_previous_student(tmp_path):
    make_scan(
        tmp_path / "input" / "TEWL_KIT" / "class.pdf",
        [("front", "101030"), ("back",), ("front", "102057"), ("back",), ("back",)],
    )

    rows, students = run_prepare(tmp_path, {"TEWL": "TEWL_KIT"})

    assert [row["status"] for row in rows] == [
        "accepted", "accepted_back", "accepted", "accepted_back", "accepted_back",
    ]
    assert students == [
        "101030_TEWL.pdf", "101030_TEWL_Back.pdf",
        "102057_TEWL.pdf", "102057_TEWL_Back.pdf",
    ]
    # two unlabeled pages after 102057 both go into its back PDF, in order
    assert page_count(tmp_path / "output" / "students" / "102057_TEWL_Back.pdf") == 2


@requires_tesseract
def test_unreadable_front_stops_back_assignment(tmp_path):
    # the page after an unreadable front is that unknown student's back,
    # so it must not be attached to the earlier student (101030)
    make_scan(
        tmp_path / "input" / "TEWL_KIT" / "class.pdf",
        [("front", "101030"), ("unreadable",), ("back",)],
    )

    rows, students = run_prepare(tmp_path, {"TEWL": "TEWL_KIT"})

    assert [row["status"] for row in rows] == ["accepted", "review_no_id", "review_no_id"]
    assert students == ["101030_TEWL.pdf"]


@requires_tesseract
def test_unlabeled_first_page_goes_to_review(tmp_path):
    make_scan(tmp_path / "input" / "TEWL_KIT" / "class.pdf", [("back",), ("front", "101030")])

    rows, students = run_prepare(tmp_path, {"TEWL": "TEWL_KIT"})

    assert rows[0]["status"].startswith("review")
    assert students == ["101030_TEWL.pdf"]


@requires_tesseract
def test_back_assignment_does_not_cross_files(tmp_path):
    make_scan(tmp_path / "input" / "TEWL_KIT" / "a.pdf", [("front", "101030"), ("front", "102057")])
    make_scan(tmp_path / "input" / "TEWL_KIT" / "b.pdf", [("back",), ("front", "103001")])

    rows, students = run_prepare(tmp_path, {"TEWL": "TEWL_KIT"})

    first_of_b = next(r for r in rows if r["source_pdf"].endswith("b.pdf"))
    assert first_of_b["status"].startswith("review")
    assert "102057_TEWL_Back.pdf" not in students


@requires_tesseract
def test_single_page_named_file_falls_back_to_filename(tmp_path):
    make_scan(tmp_path / "input" / "TEWL_KIT" / "102032_TEWL_Back.pdf", [("back",)])

    rows, students = run_prepare(tmp_path, {"TEWL": "TEWL_KIT"})

    assert rows[0]["status"] == "accepted_filename"
    assert students == ["102032_TEWL_Back.pdf"]


@requires_tesseract
def test_multi_page_named_file_ignores_filename(tmp_path):
    # class scans are sometimes named after only their first student
    make_scan(
        tmp_path / "input" / "TEWL_KIT" / "104008_TEWL.pdf",
        [("front", "104008"), ("front", "104012"), ("unreadable",)],
    )

    rows, students = run_prepare(tmp_path, {"TEWL": "TEWL_KIT"})

    assert [row["status"] for row in rows] == ["accepted", "accepted", "review_no_id"]
    assert students == ["104008_TEWL.pdf", "104012_TEWL.pdf"]


@requires_tesseract
def test_ocr_id_wins_over_single_page_filename(tmp_path):
    make_scan(tmp_path / "input" / "TEWL_KIT" / "999999_TEWL.pdf", [("front", "101030")])

    rows, students = run_prepare(tmp_path, {"TEWL": "TEWL_KIT"})

    assert rows[0]["status"] == "accepted"
    assert students == ["101030_TEWL.pdf"]


# combined "ALL Students" scans

from processor.prepare_student_pdfs import is_combined_source


@pytest.mark.parametrize(
    ("name", "combined"),
    [
        ("1st_ALL Students_OneDay_final.pdf", True),
        ("3rd_ALL Students_TEWL.pdf", True),
        ("3rd_all_students_x.pdf", False),
        ("1st_Golson_Green_TEWL.pdf", False),
        ("102032_OneDay_Back.pdf", False),
    ],
)
def test_is_combined_source(name, combined):
    assert is_combined_source(Path(name)) is combined


@requires_tesseract
def test_combined_scan_duplicates_are_dropped(tmp_path):
    folder = tmp_path / "input" / "TEWL_KIT"
    make_scan(folder / "3rd_Golson_Green_TEWL.pdf", [("front", "101030")])
    make_scan(
        folder / "3rd_ALL Students_TEWL.pdf",
        [("front", "101030"), ("front", "102057"), ("back",)],
    )

    rows, students = run_prepare(tmp_path, {"TEWL": "TEWL_KIT"})

    by_source = {(Path(r["source_pdf"]).name, r["source_page"]): r["status"] for r in rows}
    # 101030 is in the class scan, so the combined copy is skipped
    assert by_source[("3rd_ALL Students_TEWL.pdf", "1")] == "skipped_duplicate"
    # 102057 only exists in the combined scan, so it (and its back) is kept
    assert by_source[("3rd_ALL Students_TEWL.pdf", "2")] == "accepted"
    assert by_source[("3rd_ALL Students_TEWL.pdf", "3")] == "accepted_back"
    assert students == ["101030_TEWL.pdf", "102057_TEWL.pdf", "102057_TEWL_Back.pdf"]
    assert page_count(tmp_path / "output" / "students" / "101030_TEWL.pdf") == 1


@requires_tesseract
def test_front_only_in_combined_scan_is_kept_when_back_is_separate(tmp_path):
    # e.g. 102032: only a _Back file in the class folder, front in the ALL scan
    folder = tmp_path / "input" / "TEWL_KIT"
    make_scan(folder / "102032_TEWL_Back.pdf", [("back",)])
    make_scan(folder / "3rd_ALL Students_TEWL.pdf", [("front", "102032"), ("back",)])

    rows, students = run_prepare(tmp_path, {"TEWL": "TEWL_KIT"})

    statuses = {(Path(r["source_pdf"]).name, r["source_page"]): r["status"] for r in rows}
    assert statuses[("3rd_ALL Students_TEWL.pdf", "1")] == "accepted"
    # the combined scan's back duplicates the separate _Back file
    assert statuses[("3rd_ALL Students_TEWL.pdf", "2")] == "skipped_duplicate"
    assert students == ["102032_TEWL.pdf", "102032_TEWL_Back.pdf"]
    assert page_count(tmp_path / "output" / "students" / "102032_TEWL_Back.pdf") == 1


@requires_tesseract
def test_parallel_ocr_matches_sequential_across_chunks(tmp_path, monkeypatch):
    # a scan longer than one OCR chunk, with a back page right after the
    # chunk boundary, must give the same result in parallel
    import processor.prepare_student_pdfs as prepare_module

    monkeypatch.setattr(prepare_module, "OCR_CHUNK_PAGES", 2)
    pages = [("front", "101030"), ("back",), ("front", "102057"), ("back",), ("back",)]
    settings = cohort("G2_cohort_Grade_3")
    results = []

    for workers in (1, 3):
        root = tmp_path / f"workers_{workers}"
        make_scan(root / "input" / "TEWL_KIT" / "class.pdf", pages)
        prepare_student_pdfs(
            input_dir=root / "input",
            output_dir=root / "output",
            instrument_folders={"TEWL": "TEWL_KIT"},
            id_box=settings["id_box"],
            id_digits=6,
            min_confidence=85,
            psm=settings["ocr_psm"],
            workers=workers,
        )
        with (root / "output" / "page_manifest.csv").open() as file:
            rows = [(r["source_page"], r["student_id"], r["status"]) for r in csv.DictReader(file)]
        students = sorted(p.name for p in (root / "output" / "students").iterdir())
        results.append((rows, students))

    assert results[0] == results[1]
    assert [status for _, _, status in results[0][0]] == [
        "accepted", "accepted_back", "accepted", "accepted_back", "accepted_back",
    ]


# checking OCR'd IDs against the student data

from processor.prepare_student_pdfs import (
    load_page_overrides,
    resolve_student_id,
    select_copies,
)

KNOWN = {"101001", "102006", "106027"}


def test_known_id_is_kept():
    assert resolve_student_id("101001", "accepted", "101001 Cottondale", KNOWN, 6) == (
        "101001", "accepted",
    )


def test_leading_4_is_corrected_to_known_id():
    # the printed "1" in 101001 was read as "4"
    assert resolve_student_id("401001", "accepted", "401001 Cottondale", KNOWN, 6) == (
        "101001", "accepted_corrected",
    )


def test_low_confidence_read_is_corrected():
    # e.g. 102006, read as 402006 below the confidence threshold
    text = "402006 ecor0eD ee Golson [G1] Bryan 2015-2016"
    assert resolve_student_id(None, "review_low_confidence", text, KNOWN, 6) == (
        "102006", "accepted_corrected",
    )


def test_low_confidence_exact_known_id_is_accepted():
    assert resolve_student_id(None, "review_low_confidence", "106027 Sneads", KNOWN, 6) == (
        "106027", "accepted_known_id",
    )


def test_unknown_id_goes_to_review():
    assert resolve_student_id("999999", "accepted", "999999", KNOWN, 6) == (
        None, "review_unknown_id",
    )


def test_two_known_ids_on_one_page_stay_in_review():
    assert resolve_student_id(
        None, "review_multiple_ids", "101001 102006", KNOWN, 6
    ) == (None, "review_multiple_ids")


def test_without_known_ids_ocr_result_is_unchanged():
    assert resolve_student_id("401001", "accepted", "401001", None, 6) == (
        "401001", "accepted",
    )


# choosing between copies of the same composition

CLASS = Path("One Day/1st_GrandRidge_Nichols_OneDay.pdf")
OTHER_CLASS = Path("One Day/Scan0001.pdf")
COMBINED = Path("One Day/1st_ALL Students_OneDay_final.pdf")
BACK_FILE = Path("One Day/104044_OneDay_Back.pdf")


def test_clean_combined_copy_beats_damaged_class_copy():
    # e.g. 104044: the class scan's pages are damaged, the combined scan's are not
    grouped = {
        ("104044", "OneDay", ""): [(CLASS, 7), (COMBINED, 216)],
        ("104044", "OneDay", "_Back"): [(CLASS, 8), (COMBINED, 217)],
    }
    quality = {(CLASS, 7): "ok", (CLASS, 8): "mostly_dark"}

    selected, skipped, multiple = select_copies(grouped, quality)

    assert selected[("104044", "OneDay", "")] == [(COMBINED, 216)]
    assert selected[("104044", "OneDay", "_Back")] == [(COMBINED, 217)]
    assert skipped == {(CLASS, 7), (CLASS, 8)}
    assert multiple == {}


def test_class_copy_wins_when_both_are_clean():
    grouped = {("101018", "OneDay", ""): [(COMBINED, 15), (CLASS, 3)]}

    selected, skipped, _ = select_copies(grouped, {})

    assert selected[("101018", "OneDay", "")] == [(CLASS, 3)]
    assert skipped == {(COMBINED, 15)}


def test_side_missing_from_best_copy_comes_from_another_copy():
    # front only in the combined scan, back in its own file
    grouped = {
        ("102032", "OneDay", ""): [(COMBINED, 0)],
        ("102032", "OneDay", "_Back"): [(BACK_FILE, 0), (COMBINED, 1)],
    }

    selected, skipped, multiple = select_copies(grouped, {})

    assert selected[("102032", "OneDay", "")] == [(COMBINED, 0)]
    assert selected[("102032", "OneDay", "_Back")] == [(BACK_FILE, 0)]
    assert skipped == {(COMBINED, 1)}
    assert multiple == {}


def test_two_class_scans_keep_one_copy_and_are_reported():
    # e.g. 102130 TEWL read from two different class scans
    grouped = {("102130", "TEWL", ""): [(CLASS, 0), (OTHER_CLASS, 0)]}

    selected, skipped, multiple = select_copies(grouped, {})

    assert selected[("102130", "TEWL", "")] == [(CLASS, 0)]
    assert skipped == {(OTHER_CLASS, 0)}
    assert multiple == {("102130", "TEWL"): ([CLASS, OTHER_CLASS], CLASS)}


# manual page overrides

def write_overrides(path, rows):
    with path.open("w", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(["cohort", "source_pdf", "source_page", "student_id", "side"])
        writer.writerows(rows)
    return path


def test_load_page_overrides_keeps_only_the_cohort(tmp_path):
    path = write_overrides(
        tmp_path / "overrides.csv",
        [
            ["Kindergarten_cohort_Grade_1", "One Day/a.pdf", "3", "101001", "Front"],
            ["Kindergarten_cohort_Grade_1", "One Day/a.pdf", "4", "", "skip"],
            ["G2_cohort_Grade_3", "TEWL_KIT/b.pdf", "1", "101030", "back"],
        ],
    )

    assert load_page_overrides(path, "Kindergarten_cohort_Grade_1") == {
        ("One Day/a.pdf", 3): ("101001", "front"),
        ("One Day/a.pdf", 4): (None, "skip"),
    }


@pytest.mark.parametrize(
    ("student_id", "side", "message"),
    [("101001", "sideways", "front, back, or skip"), ("", "front", "student_id")],
)
def test_load_page_overrides_rejects_bad_rows(tmp_path, student_id, side, message):
    path = write_overrides(
        tmp_path / "overrides.csv",
        [["G2_cohort_Grade_3", "TEWL_KIT/b.pdf", "1", student_id, side]],
    )

    with pytest.raises(ValueError, match=message):
        load_page_overrides(path, "G2_cohort_Grade_3")


@requires_tesseract
def test_page_overrides_assign_and_skip_pages(tmp_path):
    make_scan(
        tmp_path / "input" / "TEWL_KIT" / "class.pdf",
        [("unreadable",), ("back",), ("front", "102057"), ("back",)],
    )
    settings = cohort("G2_cohort_Grade_3")
    output_dir = tmp_path / "output"

    prepare_student_pdfs(
        input_dir=tmp_path / "input",
        output_dir=output_dir,
        instrument_folders={"TEWL": "TEWL_KIT"},
        id_box=settings["id_box"],
        id_digits=6,
        psm=settings["ocr_psm"],
        page_overrides={
            ("TEWL_KIT/class.pdf", 1): ("101030", "front"),
            ("TEWL_KIT/class.pdf", 2): ("101030", "back"),
            ("TEWL_KIT/class.pdf", 4): (None, "skip"),
        },
    )

    with (output_dir / "page_manifest.csv").open() as file:
        rows = list(csv.DictReader(file))
    students = sorted(p.name for p in (output_dir / "students").iterdir())

    assert [row["status"] for row in rows] == [
        "accepted_override", "accepted_override", "accepted", "skipped_override",
    ]
    assert students == ["101030_TEWL.pdf", "101030_TEWL_Back.pdf", "102057_TEWL.pdf"]
    assert list((output_dir / "review").iterdir()) == []


@requires_tesseract
def test_misread_id_is_corrected_with_known_ids(tmp_path):
    make_scan(
        tmp_path / "input" / "TEWL_KIT" / "class.pdf",
        [("front", "401030"), ("back",), ("front", "999999")],
    )
    settings = cohort("G2_cohort_Grade_3")
    output_dir = tmp_path / "output"

    prepare_student_pdfs(
        input_dir=tmp_path / "input",
        output_dir=output_dir,
        instrument_folders={"TEWL": "TEWL_KIT"},
        id_box=settings["id_box"],
        id_digits=6,
        psm=settings["ocr_psm"],
        known_ids={"101030"},
    )

    with (output_dir / "page_manifest.csv").open() as file:
        rows = list(csv.DictReader(file))
    students = sorted(p.name for p in (output_dir / "students").iterdir())

    assert [(row["student_id"], row["status"]) for row in rows] == [
        ("101030", "accepted_corrected"),
        ("101030", "accepted_back"),
        ("", "review_unknown_id"),
    ]
    assert students == ["101030_TEWL.pdf", "101030_TEWL_Back.pdf"]


def test_damaged_sides_of_losing_copy_are_dropped():
    # 104044 as scanned: the class scan has a black front and three blank
    # backs; the combined scan has a clean front only
    grouped = {
        ("104044", "OneDay", ""): [(CLASS, 7), (COMBINED, 216)],
        ("104044", "OneDay", "_Back"): [(CLASS, 8), (CLASS, 9), (CLASS, 10)],
    }
    quality = {
        (CLASS, 7): "mostly_dark",
        (CLASS, 8): "blank",
        (CLASS, 9): "blank",
        (CLASS, 10): "blank",
    }

    selected, skipped, _ = select_copies(grouped, quality)

    assert selected == {("104044", "OneDay", ""): [(COMBINED, 216)]}
    assert skipped == {(CLASS, 7), (CLASS, 8), (CLASS, 9), (CLASS, 10)}


def test_only_copy_is_kept_even_if_damaged():
    # 101018 TEWL: one scan, black front and blank back; nothing better exists
    grouped = {
        ("101018", "TEWL", ""): [(CLASS, 3)],
        ("101018", "TEWL", "_Back"): [(CLASS, 4)],
    }
    quality = {(CLASS, 3): "mostly_dark", (CLASS, 4): "blank"}

    selected, skipped, _ = select_copies(grouped, quality)

    assert selected == grouped
    assert skipped == set()


def test_directly_read_copy_beats_corrected_copy():
    # 102124: a low-confidence read in one class scan matched the ID that
    # another class scan reads clearly
    durham = Path("One Day/1st_Golson_Durham_OneDay.pdf")
    plant = Path("One Day/1st_Golson_Plant_OneDay.pdf")
    grouped = {("102124", "OneDay", ""): [(durham, 4), (plant, 2)]}
    status = {(durham, 4): "accepted_known_id", (plant, 2): "accepted"}

    selected, skipped, multiple = select_copies(grouped, {}, status)

    assert selected[("102124", "OneDay", "")] == [(plant, 2)]
    assert skipped == {(durham, 4)}
    assert multiple[("102124", "OneDay")][1] == plant


# handwritten "<ID> Back" marks

from processor.prepare_student_pdfs import is_marked_back


@pytest.mark.parametrize(
    ("text", "marked"),
    [
        ("102032 back Ugh day then Sof home", True),
        ("102138 Back :", True),
        ("102138 2015-2016 Golson [G1] Bryan 2015-2016 Academic Writing", False),
        ("102006 Golson [G1] Bryan backpack", False),
        ("", False),
    ],
)
def test_is_marked_back(text, marked):
    assert is_marked_back(text) is marked


@requires_tesseract
def test_marked_back_page_is_not_a_second_front(tmp_path):
    # 102032: the ALL scan has "102032 Back" handwritten on the back page,
    # and the back is also scanned as its own file
    folder = tmp_path / "input" / "TEWL_KIT"
    make_scan(folder / "101030_TEWL_Back.pdf", [("back",)])
    document = pymupdf.open()
    page = document.new_page(width=612, height=792)
    page.insert_text((72, 300), "My favorite game is soccer.", fontsize=14)
    page.insert_text((30, 720), "101030 Back", fontsize=12, fontname="helv")
    folder.mkdir(parents=True, exist_ok=True)
    document.save(folder / "3rd_ALL Students_TEWL.pdf")
    document.close()

    rows, students = run_prepare(tmp_path, {"TEWL": "TEWL_KIT"})

    statuses = {Path(r["source_pdf"]).name: r["status"] for r in rows}
    assert statuses["3rd_ALL Students_TEWL.pdf"] == "skipped_duplicate"
    assert students == ["101030_TEWL_Back.pdf"]
