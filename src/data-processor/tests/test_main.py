import pandas as pd
import pytest

from processor.main import COHORTS, run_all_cohorts
from processor.pdf_processing import parse_filename


EXPECTED_FOLDERS = {
    "G2 cohort_Grade 2",
    "G2 cohort_Grade 3",
    "Kindergarten cohort_Grade 1",
}


def test_cohorts_cover_all_raw_folders():
    assert {cohort["folder"] for cohort in COHORTS} == EXPECTED_FOLDERS


def test_cohort_names_are_unique():
    names = [cohort["name"] for cohort in COHORTS]

    assert len(names) == len(set(names))


def cohort_by_folder(folder):
    return next(c for c in COHORTS if c["folder"] == folder)


def test_grade_3_instrument_folders_match_raw_data():
    assert cohort_by_folder("G2 cohort_Grade 3")["instrument_folders"] == {
        "TEWL": "TEWL_KIT",
        "Beaver": "Beaver",
        "WIAT": "WIAT",
    }


def test_kindergarten_instrument_folders_match_raw_data():
    assert cohort_by_folder("Kindergarten cohort_Grade 1")["instrument_folders"] == {
        "TEWL": "TEWL_SKA",
        "OneDay": "One Day",
        "Pets": "Pets",
    }


def test_prepared_instrument_keys_are_parseable():
    # prepare_student_pdfs writes <id>_<instrument>.pdf, which
    # find_compositions must be able to parse afterwards
    for cohort in COHORTS:
        for instrument in cohort.get("instrument_folders", {}):
            assert parse_filename(f"101001_{instrument}.pdf") is not None, instrument


def make_input_tree(root, skip=None):
    for cohort in COHORTS:
        cohort_dir = root / cohort["folder"]
        cohort_dir.mkdir(parents=True)
        for folder in cohort.get("instrument_folders", {}).values():
            if skip != (cohort["folder"], folder):
                (cohort_dir / folder).mkdir()


@pytest.fixture
def student_data(tmp_path):
    path = tmp_path / "combined_data.xlsx"
    pd.DataFrame([{"ST_ID": "1"}]).to_excel(path, index=False)
    return path


def test_run_all_cohorts_requires_student_data(tmp_path):
    make_input_tree(tmp_path / "input")

    with pytest.raises(FileNotFoundError):
        run_all_cohorts(
            input_dir=tmp_path / "input",
            output_dir=tmp_path / "output",
            student_data_path=tmp_path / "missing.xlsx",
        )


def test_run_all_cohorts_requires_every_cohort_folder(tmp_path, student_data):
    (tmp_path / "input" / "G2 cohort_Grade 2").mkdir(parents=True)

    with pytest.raises(NotADirectoryError):
        run_all_cohorts(
            input_dir=tmp_path / "input",
            output_dir=tmp_path / "output",
            student_data_path=student_data,
        )

    # validation happens before any output is written
    assert not (tmp_path / "output").exists()


def test_run_all_cohorts_requires_instrument_folders(tmp_path, student_data):
    make_input_tree(
        tmp_path / "input",
        skip=("Kindergarten cohort_Grade 1", "Pets"),
    )

    with pytest.raises(NotADirectoryError, match="Pets"):
        run_all_cohorts(
            input_dir=tmp_path / "input",
            output_dir=tmp_path / "output",
            student_data_path=student_data,
        )
