from __future__ import annotations
import argparse
import json
from pathlib import Path
import pandas as pd
import tempfile

# local imports
from .manifest import sha256_file
from .pdf_processing import (
    find_compositions,
    render_composition,
)
from .student_data import attach_student_data
from .prepare_student_pdfs import prepare_student_pdfs

# folder names are relative to the directory mounted at /pdf_data
COHORTS = [
    {
        "folder": "G2 cohort_Grade 2",
        "name": "G2_cohort_Grade_2",
        "prepare": False,
    },
    {
        "folder": "Kindergarten cohort_Grade 1",
        "name": "Kindergarten_cohort_Grade_1",
        "prepare": True,
        "instrument_folders": {
            "TEWL": "TEWL",
            "BEAVER": "Beaver",
            "WIAT": "WIAT",
        },
    },
    {
        "folder": "G2 cohort_Grade 3",
        "name": "G2_cohort_Grade_3",
        "prepare": True,
        "instrument_folders": {
            "TEWL": "TEWL",
            "BEAVER": "Beaver",
            "WIAT": "WIAT",
        },
    },
]

# run entire pipeline for all cohorts, saving outputs to single directory
# input_dir - parent directory containing cohort folders
# output_dir - directory to save outputs for all cohorts
# student_data_path - path to Excel file with student data
def run_all_cohorts(
    input_dir: Path,
    output_dir: Path,
    student_data_path: Path,
) -> None:
    # resolve paths to absolute paths
    input_dir = input_dir.resolve()
    output_dir = output_dir.resolve()
    student_data_path = student_data_path.resolve()

    if not student_data_path.is_file():
        raise FileNotFoundError(student_data_path)

    # check folder names before processing anything
    for cohort in COHORTS:
        cohort_input = input_dir / cohort["folder"]

        if not cohort_input.is_dir():
            raise NotADirectoryError(cohort_input)

        if cohort["prepare"]:
            for folder_name in cohort["instrument_folders"].values():
                instrument_dir = cohort_input / folder_name

                if not instrument_dir.is_dir():
                    raise NotADirectoryError(instrument_dir)

    # each run gets a fresh directory
    # avoids overwriting previous outputs and satisfies prepare_student_pdfs' empty-folder requirement
    runs_dir = output_dir / "runs"
    runs_dir.mkdir(parents=True, exist_ok=True)

    run_dir = Path(
        tempfile.mkdtemp(prefix="preprocessing_", dir=runs_dir)
    )

    manifests = []

    # process each cohort in order, saving outputs to run directory
    for cohort in COHORTS:
        cohort_name = cohort["name"]
        cohort_input = input_dir / cohort["folder"]
        cohort_output = run_dir / cohort_name

        print(f"\nProcessing cohort: {cohort_name}", flush=True)

        # if cohort requires prep, run prepare_students_pdfs
        if cohort["prepare"]:
            prepared_dir = cohort_output / "prepared"

            prepare_student_pdfs(
                input_dir=cohort_input,
                output_dir=prepared_dir,
                instrument_folders=cohort["instrument_folders"],
                id_box=(0.0, 0.0, 1.0, 0.15),
                id_digits=6,
                min_confidence=85,
            )

            composition_input = prepared_dir / "students"
        else:
            composition_input = cohort_input

        # rendering and student-data matching pipeline
        run_pipeline(
            input_dir=composition_input,
            output_dir=cohort_output,
            student_data_path=student_data_path,
        )

        manifest_path = (
            cohort_output / "reports" / "agent_input_manifest.csv"
        )
        manifest = pd.read_csv(
            manifest_path,
            dtype={"student_id": str},
        )

        # add cohort information to the combined manifest
        manifest["cohort"] = cohort_name

        # make record IDs unique across cohorts/grades
        manifest["record_id"] = (
            cohort_name + "_" + manifest["record_id"].astype(str)
        )

        # existing paths are relative to cohort_output
        # combined manifest needs paths relative to /outputs
        prefix = cohort_output.relative_to(output_dir)

        manifest["rendered_page_paths"] = manifest[
            "rendered_page_paths"
        ].map(
            lambda value: json.dumps(
                [
                    (prefix / Path(path)).as_posix()
                    for path in json.loads(value)
                ]
            )
        )

        manifests.append(manifest)

    combined = pd.concat(manifests, ignore_index=True)

    # publish a combined manifest only after all cohorts finish
    report_dir = output_dir / "reports"
    report_dir.mkdir(parents=True, exist_ok=True)

    manifest_path = report_dir / "agent_input_manifest.csv"
    temporary_manifest = report_dir / "agent_input_manifest.csv.tmp"

    combined.to_csv(temporary_manifest, index=False)
    temporary_manifest.replace(manifest_path)

    # publish quality report with summary stats about run
    quality_report = {
        "run_directory": str(run_dir.relative_to(output_dir)),
        "number_of_compositions": len(combined),
        "number_of_rendered_pages": int(
            combined["number_of_rendered_pages"].sum()
        ),
        "compositions_by_cohort": {
            str(key): int(value)
            for key, value in combined["cohort"].value_counts().items()
        },
        "preprocessing_version": "multi-cohort-v2.0",
    }

    temporary_report = report_dir / "quality_report.json.tmp"

    with temporary_report.open("w", encoding="utf-8") as file:
        json.dump(quality_report, file, indent=2)

    temporary_report.replace(report_dir / "quality_report.json")

    print(json.dumps(quality_report, indent=2))
    print(f"Combined manifest: {manifest_path}")


def main() -> None:
    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--input",
        type=Path,
        required=True,
        help="Parent directory containing the three cohort folders.",
    )
    parser.add_argument(
        "--output",
        type=Path,
        required=True,
        help="Directory for prepared PDFs, images, and reports.",
    )
    parser.add_argument(
        "--student-data",
        type=Path,
        required=True,
        help="Path to the student Excel data file.",
    )

    args = parser.parse_args()

    run_all_cohorts(
        input_dir=args.input,
        output_dir=args.output,
        student_data_path=args.student_data,
    )


if __name__ == "__main__":
    main()