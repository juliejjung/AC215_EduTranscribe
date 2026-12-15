
import csv
import json
from dataclasses import dataclass
from pathlib import Path


@dataclass
class CompositionSample:
    record_id: str
    image_paths: list[Path]
    verbatim_text: str
    preprocessing_version: str
    adult_translation_text: str | None = None


def load_manifest(
    manifest_path: str,
    output_dir: str
) -> list[CompositionSample]:
    """
    Read the manifest created by Julie's data processor.

    Only use compositions with matched student data
    and a non-empty verbatim transcription.
    """

    manifest_path = Path(manifest_path)
    output_dir = Path(output_dir).resolve()

    if not manifest_path.is_file():
        raise FileNotFoundError(
            f"Manifest not found: {manifest_path}"
        )

    samples = []
    skipped = 0

    with manifest_path.open(
        "r", encoding="utf-8-sig", newline=""
    ) as file:

        reader = csv.DictReader(file)

        required = {
            "record_id",
            "rendered_page_paths",
            "number_of_rendered_pages",
            "student_data_match_status",
            "verbatim_text",
            "preprocessing_version",
        }

        missing = required - set(reader.fieldnames or [])

        if missing:
            raise ValueError(
                f"Missing manifest columns: {sorted(missing)}"
            )

        for row in reader:

            # Skip unmatched or ambiguous compositions
            if row["student_data_match_status"] != "matched":
                skipped += 1
                continue

            reference = row["verbatim_text"]

            if not reference or not reference.strip():
                skipped += 1
                continue

            # Julie stores paths as a JSON list inside CSV
            page_names = json.loads(
                row["rendered_page_paths"]
            )

            if not isinstance(page_names, list) or not page_names:
                raise ValueError("Invalid rendered_page_paths")

            image_paths = []

            for page_name in page_names:
                if not isinstance(page_name, str):
                    raise ValueError("Invalid page path")

                relative_path = Path(page_name)

                if relative_path.is_absolute():
                    raise ValueError("Expected relative page path")

                image_path = (
                    output_dir / relative_path
                ).resolve()

                if not image_path.is_relative_to(output_dir):
                    raise ValueError("Image path outside output directory")

                if not image_path.is_file():
                    raise FileNotFoundError(
                        f"Processed image missing: {image_path}"
                    )

                image_paths.append(image_path)

            if len(image_paths) != int(
                row["number_of_rendered_pages"]
            ):
                raise ValueError("Page count mismatch")

            samples.append(
                CompositionSample(
                    record_id=row["record_id"],
                    image_paths=image_paths,
                    verbatim_text=reference,
                    preprocessing_version=row["preprocessing_version"],
                    adult_translation_text=row.get("adult_translation_text") or None,
                )
            )

    print(f"Loaded {len(samples)} compositions")
    print(f"Skipped {skipped} unmatched/empty records")

    return samples
