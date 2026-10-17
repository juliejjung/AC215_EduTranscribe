from __future__ import annotations
import argparse
import json
from pathlib import Path
import pandas as pd
from .manifest import sha256_file
from .pdf_processing import find_compositions, render_composition

# Run the data processing pipeline
# input_dir - path to the input directory containing compositions
# output_dir - path to the output directory where processed files will be saved
# return - None
def run_pipeline(input_dir: Path, output_dir: Path) -> None:
    compositions = find_compositions(input_dir)
    records = []

    # process each composition and generate manifest
    for composition in compositions:
        record_id = (
            f"{composition.student_id}_{composition.instrument}"
        )

        # render composition into PNG files and get the list of rendered page paths
        rendered_pages = render_composition(
            composition=composition,
            output_dir=output_dir,
        )

        # create record for the manifested composition
        records.append(
            {
                "record_id": record_id,
                "student_id": composition.student_id,
                "instrument": composition.instrument,
                "source_files": json.dumps(
                    [str(path) for path in composition.files]
                ),
                "source_file_hashes": json.dumps(
                    [sha256_file(path) for path in composition.files]
                ),
                "number_of_source_pdfs": len(composition.files),
                "number_of_rendered_pages": len(rendered_pages),
                "rendered_page_paths": json.dumps(
                    [
                        str(path.relative_to(output_dir))
                        for path in rendered_pages
                    ]
                ),
                "preprocessing_version": "pdf-render-v1.0",
            }
        )

    # create a DataFrame from the records
    manifest = pd.DataFrame(records)

    report_dir = output_dir / "reports"
    report_dir.mkdir(parents=True, exist_ok=True)

    # save as csv
    manifest.to_csv(
        report_dir / "processed_manifest.csv",
        index=False,
    )

    # quality report for the processed compositions
    quality_report = {
        "number_of_compositions": len(compositions),
        "number_of_rendered_pages": int(
            manifest["number_of_rendered_pages"].sum()
        )
        if not manifest.empty
        else 0,
        "number_of_front_back_pairs": sum(
            len(composition.files) > 1
            for composition in compositions
        ),
        "preprocessing_version": "pdf-render-v1.0",
    }

    # save quality report as json
    with (report_dir / "quality_report.json").open("w") as file:
        json.dump(quality_report, file, indent=2)

    print(json.dumps(quality_report, indent=2))

# MAIN FUNCTION
def main() -> None:
    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--input",
        type=Path,
        required=True,
    )

    parser.add_argument(
        "--output",
        type=Path,
        required=True,
    )

    args = parser.parse_args()

    run_pipeline(
        input_dir=args.input,
        output_dir=args.output,
    )


if __name__ == "__main__":
    main()