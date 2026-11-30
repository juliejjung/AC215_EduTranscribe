import json

import pandas as pd
import pytest

from processor.student_data import (
    attach_student_data,
    known_student_ids,
    load_student_data,
    normalize_instrument,
    normalize_student_id,
)


def write_workbook(path, rows):
    pd.DataFrame(rows).to_excel(path, index=False)
    return path


def row(st_id, instrument, grade, cohort, rating=3.0):
    return {
        "ST_ID": st_id,
        "instrument": instrument,
        "grade": grade,
        "cohort": cohort,
        "ideas_rating": rating,
        "verbatim_text": f"text {st_id} {instrument}",
        "adult_translation_text": f"translation {st_id} {instrument}",
    }


@pytest.fixture
def workbook(tmp_path):
    return write_workbook(
        tmp_path / "combined_data.xlsx",
        [
            row("101007", "TEWL", "G2", "G2", 2.0),
            row("101007", "Beaver", "G2", "G2", 4.0),
            row("101007", "TEWL", "G3", "G2", 5.0),
            row("201001", "WIAT", "G1", "K", 1.0),
            row("201001", "WIAT", "G2", "K", 3.0),
        ],
    )


# normalize helpers


@pytest.mark.parametrize(
    ("value", "expected"),
    [("101007", "101007"), (" 101007 ", "101007"), ("101007.0", "101007"), (101007, "101007")],
)
def test_normalize_student_id(value, expected):
    assert normalize_student_id(value) == expected


def test_normalize_student_id_missing():
    assert normalize_student_id(None) is None
    assert normalize_student_id(float("nan")) is None


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("TEWL", "TEWL"),
        ("tewl-3", "TEWL"),
        (" WIAT III ", "WIAT"),
        ("Beaver", "BEAVER"),
        ("other", "OTHER"),
    ],
)
def test_normalize_instrument(value, expected):
    assert normalize_instrument(value) == expected


# load_student_data


def test_load_student_data_keeps_all_grades(workbook):
    # Regression: grades other than G2 used to be dropped, so Kindergarten
    # (G1) and Grade 3 cohorts never matched any student data.
    data = load_student_data(workbook)

    assert sorted(data["grade"].unique()) == ["G1", "G2", "G3"]
    assert len(data) == 5


def test_load_student_data_normalizes_columns(workbook):
    data = load_student_data(workbook)

    assert set(data["instrument_key"]) == {"TEWL", "BEAVER", "WIAT"}
    # Excel row numbers: header is row 1, first data row is row 2
    assert data["student_data_source_row"].tolist() == [2, 3, 4, 5, 6]


def test_load_student_data_requires_columns(tmp_path):
    path = write_workbook(tmp_path / "bad.xlsx", [{"ST_ID": "1", "grade": "G2"}])

    with pytest.raises(ValueError, match="missing required columns"):
        load_student_data(path)


# attach_student_data


def test_attach_matches_on_grade_and_cohort(workbook):
    records = [{"student_id": "101007", "instrument": "TEWL"}]

    grade_2 = attach_student_data(records, workbook, grade_filter="G2", cohort_filter="G2")
    grade_3 = attach_student_data(records, workbook, grade_filter="G3", cohort_filter="G2")

    assert grade_2[0]["student_data_match_status"] == "matched"
    assert grade_2[0]["ideas_rating"] == 2.0
    assert grade_3[0]["student_data_match_status"] == "matched"
    assert grade_3[0]["ideas_rating"] == 5.0
    assert grade_3[0]["matched_student_data_source_row"] == 4


def test_attach_matches_kindergarten_grade_1(workbook):
    records = [{"student_id": "201001", "instrument": "WIAT"}]

    result = attach_student_data(records, workbook, grade_filter="G1", cohort_filter="K")

    assert result[0]["student_data_match_status"] == "matched"
    assert result[0]["verbatim_text"] == "text 201001 WIAT"
    assert result[0]["writing_quality_score"] == 1.0


@pytest.mark.parametrize(
    ("record_instrument", "workbook_instrument"),
    [("TEWL", "TEWL_SKA"), ("ONEDAY", "OneDay"), ("PETS", "Pets")],
)
def test_attach_matches_kindergarten_instruments(
    tmp_path, record_instrument, workbook_instrument
):
    # prepared Kindergarten PDFs are named with the instrument key
    # (e.g. 101001_OneDay.pdf) while the workbook uses its own spelling
    path = write_workbook(
        tmp_path / "k.xlsx",
        [row("101001", workbook_instrument, "G1", "K")],
    )
    records = [{"student_id": "101001", "instrument": record_instrument}]

    result = attach_student_data(records, path, grade_filter="G1", cohort_filter="K")

    assert result[0]["student_data_match_status"] == "matched"


def test_attach_ambiguous_without_filters(workbook):
    records = [{"student_id": "101007", "instrument": "TEWL"}]

    result = attach_student_data(records, workbook)

    assert result[0]["student_data_match_status"] == "ambiguous"
    assert result[0]["ideas_rating"] is None


def test_attach_missing_student(workbook):
    records = [{"student_id": "999999", "instrument": "TEWL"}]

    result = attach_student_data(records, workbook, grade_filter="G2", cohort_filter="G2")

    assert result[0]["student_data_match_status"] == "missing"
    assert result[0]["matched_workbook_instruments"] == "[]"
    assert result[0]["verbatim_text"] is None


def test_attach_normalizes_instrument_and_keeps_record_fields(workbook):
    records = [{"student_id": "101007", "instrument": "beaver", "record_id": "x"}]

    result = attach_student_data(records, workbook, grade_filter="G2", cohort_filter="G2")

    assert result[0]["record_id"] == "x"
    assert result[0]["student_data_match_status"] == "matched"
    assert json.loads(result[0]["matched_workbook_instruments"]) == ["Beaver"]
    # input records are not mutated
    assert "student_data_match_status" not in records[0]


def write_duplicate_workbook(path, adult_texts):
    rows = [
        {
            "ST_ID": "101013",
            "grade": "G1",
            "cohort": "K",
            "instrument": "TEWL_SKA",
            "ideas_rating": 4,
            "verbatim_text": "i lik my dog",
            "adult_translation_text": adult,
        }
        for adult in adult_texts
    ]
    pd.DataFrame(rows).to_excel(path, index=False)
    return path


def test_identical_duplicate_rows_count_as_one_match(tmp_path):
    path = write_duplicate_workbook(tmp_path / "data.xlsx", ["I like my dog."] * 2)

    [record] = attach_student_data(
        [{"student_id": "101013", "instrument": "TEWL"}], path, "G1", "K"
    )

    assert record["student_data_match_status"] == "matched"
    assert record["adult_translation_text"] == "I like my dog."
    assert record["matched_student_data_source_row"] == 2


def test_duplicate_rows_with_different_texts_stay_ambiguous(tmp_path):
    path = write_duplicate_workbook(
        tmp_path / "data.xlsx", ["I like my dog.", "I lick my dog."]
    )

    [record] = attach_student_data(
        [{"student_id": "101013", "instrument": "TEWL"}], path, "G1", "K"
    )

    assert record["student_data_match_status"] == "ambiguous"
    assert record["verbatim_text"] is None


def test_known_student_ids_filters_grade_and_cohort(tmp_path):
    path = tmp_path / "data.xlsx"
    pd.DataFrame(
        [
            {"ST_ID": "101001", "grade": "G1", "cohort": "K", "instrument": "OneDay",
             "ideas_rating": 1, "verbatim_text": "", "adult_translation_text": ""},
            {"ST_ID": "101002", "grade": "G2", "cohort": "K", "instrument": "OneDay",
             "ideas_rating": 1, "verbatim_text": "", "adult_translation_text": ""},
            {"ST_ID": "101003", "grade": "G1", "cohort": "G2", "instrument": "OneDay",
             "ideas_rating": 1, "verbatim_text": "", "adult_translation_text": ""},
        ]
    ).to_excel(path, index=False)

    assert known_student_ids(path, "G1", "K") == {"101001"}
