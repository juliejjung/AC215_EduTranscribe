from __future__ import annotations

import argparse
import json
import tempfile
from pathlib import Path
import pandas as pd

from .manifest import sha256_file
from .pdf_processing import (
    find_compositions,
    render_composition,
)
from .prepare_student_pdfs import prepare_student_pdfs
from .student_data import attach_student_data


# folder names are relative to the input directory
COHORTS = [
    {
        "folder": "G2 cohort_Grade 2",
        "name": "G2_cohort_Grade_2",
        "grade": "G2",
        "cohort": "G2",
        "prepare": False,
    },
    {
        "folder": "Kindergarten cohort_Grade 1",
        "name": "Kindergarten_cohort_Grade_1",
        "grade": "G1",
        "cohort": "K",
        "prepare": True,
        # printed student ID label is at the top of the page
        # (left, top, right, bottom as fractions of the page)
        "id_box": (0.0, 0.0, 1.0, 0.15),
        "ocr_psm": 6,
        # instrument key -> folder name in the raw data
        "instrument_folders": {
            "TEWL": "TEWL_SKA",
            "OneDay": "One Day",
            "Pets": "Pets",
        },
    },
    {
        "folder": "G2 cohort_Grade 3",
        "name": "G2_cohort_Grade_3",
        "grade": "G3",
        "cohort": "G2",
        "prepare": True,
        # printed student ID label is in the bottom-left corner on a
        # halftone background; sparse-text OCR (psm 11) reads it reliably
        "id_box": (0.0, 0.85, 0.5, 1.0),
        "ocr_psm": 11,
        # instrument key -> folder name in the raw data
        "instrument_folders": {
            "TEWL": "TEWL_KIT",
            "Beaver": "Beaver",
            "WIAT": "WIAT",
        },
    },
]


# Process one cohort of PDFs
# input_dir - directory containing cohort's PDFs
# output_dir - directory for processed PDFs, images, reports
# student_data_path - path to Excel file with student data
# source_uri_prefix - optional prefix for source file URIs in manifest
# grade_filter - optional filter for student grade in manifest
# cohort_filter - optional filter for student cohort in manifest
def run_pipeline(
    input_dir: Path,
    output_dir: Path,
    student_data_path: Path,
    source_uri_prefix: str | None = None,
    grade_filter: str | None = None,
    cohort_filter: str | None = None,
) -> None:
    compositions = find_compositions(input_dir)
    records = []

    # process each composition and generate manifest records
    for index, composition in enumerate(
        compositions,
        start=1,
    ):
        record_id = (
            f"{composition.student_id}_"
            f"{composition.instrument}"
        )

        print(
            f"[{index}/{len(compositions)}] "
            f"Processing {record_id}",
            flush=True,
        )

        rendered_pages = render_composition(
            composition=composition,
            output_dir=output_dir,
        )

        source_file_names = []

        # collect source file names and hashes for manifest
        for path in composition.files:
            relative_path = path.relative_to(
                input_dir
            ).as_posix()

            if source_uri_prefix is not None:
                source_file_names.append(
                    f"{source_uri_prefix.rstrip('/')}/"
                    f"{relative_path}"
                )
            else:
                source_file_names.append(
                    str(path)
                )

        # create manifest record for composition
        records.append(
            {
                "record_id": record_id,
                "student_id": composition.student_id,
                "instrument": composition.instrument,
                "source_files": json.dumps(
                    source_file_names
                ),
                "source_file_hashes": json.dumps(
                    [
                        sha256_file(path)
                        for path in composition.files
                    ]
                ),
                "number_of_source_pdfs": len(
                    composition.files
                ),
                "number_of_rendered_pages": len(
                    rendered_pages
                ),
                "rendered_page_paths": json.dumps(
                    [
                        str(
                            path.relative_to(
                                output_dir
                            )
                        )
                        for path in rendered_pages
                    ]
                ),
                "preprocessing_version": (
                    "multi-cohort-v2.0"
                ),
            }
        )

    # attach student data to manifest records
    records = attach_student_data(
        records=records,
        student_data_path=student_data_path,
        grade_filter=grade_filter,
        cohort_filter=cohort_filter,
    )

    manifest = pd.DataFrame(records)

    # create reports directory and save manifest and quality report
    report_dir = output_dir / "reports"
    report_dir.mkdir(
        parents=True,
        exist_ok=True,
    )

    # save manifest to CSV file
    manifest.to_csv(
        report_dir / "agent_input_manifest.csv",
        index=False,
    )

    # generate quality report with summary stats
    quality_report = {
        "number_of_compositions": len(
            compositions
        ),
        "number_of_rendered_pages": int(
            manifest[
                "number_of_rendered_pages"
            ].sum()
        )
        if not manifest.empty
        else 0,
        "number_of_front_back_pairs": sum(
            len(composition.files) > 1
            for composition in compositions
        ),
        "preprocessing_version": (
            "multi-cohort-v2.0"
        ),
    }

    with (
        report_dir / "quality_report.json"
    ).open(
        "w",
        encoding="utf-8",
    ) as file:
        json.dump(
            quality_report,
            file,
            indent=2,
        )

    print(
        json.dumps(
            quality_report,
            indent=2,
        )
    )


# Process all configured cohorts of PDFs
# input_dir - parent directory containing cohort folders
# output_dir - directory for processed PDFs, images, reports
# student_data_path - path to Excel file with student data
# source_uri_prefix - optional prefix for source file URIs in manifest
def run_all_cohorts(
    input_dir: Path,
    output_dir: Path,
    student_data_path: Path,
    source_uri_prefix: str | None = None,
) -> None:
    input_dir = input_dir.resolve()
    output_dir = output_dir.resolve()
    student_data_path = (
        student_data_path.resolve()
    )

    if not student_data_path.is_file():
        raise FileNotFoundError(
            student_data_path
        )

    # validate cohort folders before processing
    for cohort in COHORTS:
        cohort_input = (
            input_dir / cohort["folder"]
        )

        if not cohort_input.is_dir():
            raise NotADirectoryError(
                cohort_input
            )

        if cohort["prepare"]:
            for folder_name in (
                cohort[
                    "instrument_folders"
                ].values()
            ):
                instrument_dir = (
                    cohort_input / folder_name
                )

                if not instrument_dir.is_dir():
                    raise NotADirectoryError(
                        instrument_dir
                    )

    # each run gets a fresh directory
    runs_dir = output_dir / "runs"
    runs_dir.mkdir(
        parents=True,
        exist_ok=True,
    )

    run_dir = Path(
        tempfile.mkdtemp(
            prefix="preprocessing_",
            dir=runs_dir,
        )
    )

    manifests = []

    # process each cohort and generate combined manifest
    for cohort in COHORTS:
        cohort_name = cohort["name"]
        cohort_input = (
            input_dir / cohort["folder"]
        )
        cohort_output = (
            run_dir / cohort_name
        )

        print(
            f"\nProcessing cohort: {cohort_name}",
            flush=True,
        )

        # if cohort requires prep, generate prepared PDFs first
        if cohort["prepare"]:
            prepared_dir = (
                cohort_output / "prepared"
            )

            prepare_student_pdfs(
                input_dir=cohort_input,
                output_dir=prepared_dir,
                instrument_folders=(
                    cohort[
                        "instrument_folders"
                    ]
                ),
                id_box=cohort["id_box"],
                id_digits=6,
                min_confidence=85,
                psm=cohort["ocr_psm"],
            )

            composition_input = (
                prepared_dir / "students"
            )

            # These are newly generated local PDFs,
            # so do not claim they are directly under
            # the original GCS prefix.
            cohort_source_uri = None

        else:
            composition_input = cohort_input

            if source_uri_prefix is not None:
                cohort_source_uri = (
                    f"{source_uri_prefix.rstrip('/')}/"
                    f"{cohort['folder']}"
                )
            else:
                cohort_source_uri = None

        # process cohort's compositions and generate manifest
        run_pipeline(
            input_dir=composition_input,
            output_dir=cohort_output,
            student_data_path=student_data_path,
            source_uri_prefix=cohort_source_uri,
            grade_filter=cohort["grade"],
            cohort_filter=cohort["cohort"],
        )

        manifest_path = (
            cohort_output
            / "reports"
            / "agent_input_manifest.csv"
        )

        try:
            manifest = pd.read_csv(
                manifest_path,
                dtype={"student_id": "string"},
            )
        except pd.errors.EmptyDataError:
            manifest = pd.DataFrame()

        if manifest.empty:
            raise RuntimeError(
                f"Cohort {cohort_name} produced no compositions. "
                "If it needs preparation, check prepared/page_manifest.csv "
                "for pages sent to review (e.g. wrong id_box)."
            )

        manifest["cohort"] = cohort_name

        # make record IDs unique across cohorts
        manifest["record_id"] = (
            cohort_name
            + "_"
            + manifest[
                "record_id"
            ].astype(str)
        )

        # Paths currently refer to cohort_output
        # Convert them to paths relative to the final output directory
        prefix = cohort_output.relative_to(
            output_dir
        )

        manifest[
            "rendered_page_paths"
        ] = manifest[
            "rendered_page_paths"
        ].map(
            lambda value: json.dumps(
                [
                    (
                        prefix / Path(path)
                    ).as_posix()
                    for path in json.loads(
                        value
                    )
                ]
            )
        )

        manifests.append(manifest)

    if not manifests:
        raise RuntimeError(
            "No cohort manifests were created."
        )

    combined = pd.concat(
        manifests,
        ignore_index=True,
    )

    # Publish the combined manifest only after every cohort finishes successfully
    report_dir = output_dir / "reports"
    report_dir.mkdir(
        parents=True,
        exist_ok=True,
    )

    manifest_path = (
        report_dir / "agent_input_manifest.csv"
    )
    temporary_manifest = (
        report_dir
        / "agent_input_manifest.csv.tmp"
    )

    combined.to_csv(
        temporary_manifest,
        index=False,
    )
    temporary_manifest.replace(
        manifest_path
    )

    # generate quality report with summary stats for all cohorts
    quality_report = {
        "run_directory": str(
            run_dir.relative_to(output_dir)
        ),
        "number_of_compositions": len(
            combined
        ),
        "number_of_rendered_pages": int(
            combined[
                "number_of_rendered_pages"
            ].sum()
        ),
        "compositions_by_cohort": {
            str(key): int(value)
            for key, value in (
                combined[
                    "cohort"
                ].value_counts().items()
            )
        },
        "preprocessing_version": (
            "multi-cohort-v2.0"
        ),
    }

    temporary_report = (
        report_dir
        / "quality_report.json.tmp"
    )

    with temporary_report.open(
        "w",
        encoding="utf-8",
    ) as file:
        json.dump(
            quality_report,
            file,
            indent=2,
        )

    temporary_report.replace(
        report_dir / "quality_report.json"
    )

    print(
        json.dumps(
            quality_report,
            indent=2,
        )
    )
    print(
        f"Combined manifest: {manifest_path}"
    )


def main() -> None:
    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--input",
        type=Path,
        required=True,
        help=(
            "Parent directory containing "
            "the cohort folders."
        ),
    )

    parser.add_argument(
        "--output",
        type=Path,
        required=True,
        help=(
            "Directory for prepared PDFs, "
            "images, and reports."
        ),
    )

    parser.add_argument(
        "--student-data",
        type=Path,
        required=True,
        help=(
            "Path to the student Excel "
            "data file."
        ),
    )

    args = parser.parse_args()

    run_all_cohorts(
        input_dir=args.input,
        output_dir=args.output,
        student_data_path=(
            args.student_data
        ),
    )


if __name__ == "__main__":
    main()