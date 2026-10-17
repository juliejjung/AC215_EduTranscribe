from __future__ import annotations
import argparse
import json
from pathlib import Path
import pandas as pd

# local imports
from .manifest import sha256_file
from .pdf_processing import (
    find_compositions,
    render_composition,
)
from .student_data import attach_student_data

# Run the PDF preprocessing and student-data matching pipeline
# input_dir - directory containing composition PDFs
# output_dir - directory containing PNGs and reports
# student_data_path - path to student Excel data file
def run_pipeline(
    input_dir: Path,
    output_dir: Path,
    student_data_path: Path,
) -> None:
    # find all compositions in input directory
    compositions = find_compositions(input_dir)
    records = []

    # process each composition and render to PNGs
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
            f"Processing {record_id}"
        )

        # render composition to PNGs and return paths to rendered pages
        rendered_pages = render_composition(
            composition=composition,
            output_dir=output_dir,
        )

        # create record for composition with relevant metadata
        records.append(
            {
                "record_id": record_id,
                "student_id": composition.student_id,
                "instrument": composition.instrument,
                "source_files": json.dumps(
                    [
                        str(path)
                        for path in composition.files
                    ]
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
                    "pdf-render-v1.0"
                ),
            }
        )

    # match each processed composition to student data
    records = attach_student_data(
        records=records,
        student_data_path=student_data_path,
    )

    # create manifest DataFrame from records and save to CSV
    manifest = pd.DataFrame(records)

    report_dir = output_dir / "reports"
    report_dir.mkdir(
        parents=True,
        exist_ok=True,
    )

    manifest.to_csv(
        report_dir / "agent_input_manifest.csv",
        index=False,
    )

    # generate quality report with summary stats and save to JSON
    quality_report = {
        "number_of_compositions": len(
            compositions
        ),
        "number_of_rendered_pages": (
            int(
                manifest[
                    "number_of_rendered_pages"
                ].sum()
            )
            if not manifest.empty
            else 0
        ),
        "number_of_front_back_pairs": sum(
            len(composition.files) > 1
            for composition in compositions
        ),
        "student_data_match_counts": (
            manifest[
                "student_data_match_status"
            ]
            .value_counts()
            .to_dict()
            if (
                not manifest.empty
                and "student_data_match_status"
                in manifest.columns
            )
            else {}
        ),
        "preprocessing_version": (
            "pdf-render-v1.0"
        ),
    }

    with (
        report_dir / "quality_report.json"
    ).open("w") as file:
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

# MAIN FUNCTION
def main() -> None:
    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--input",
        type=Path,
        required=True,
        help="Directory containing composition PDFs.",
    )

    parser.add_argument(
        "--output",
        type=Path,
        required=True,
        help="Directory for PNGs and reports.",
    )

    parser.add_argument(
        "--student-data",
        type=Path,
        required=True,
        help="Path to the student Excel data file.",
    )

    args = parser.parse_args()

    run_pipeline(
        input_dir=args.input,
        output_dir=args.output,
        student_data_path=args.student_data,
    )


if __name__ == "__main__":
    main()