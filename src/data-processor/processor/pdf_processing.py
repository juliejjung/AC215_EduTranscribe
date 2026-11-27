from __future__ import annotations
import re
from dataclasses import dataclass
from pathlib import Path
import pymupdf

from shared.image_preprocessing import preprocess_image_bytes

from .page_quality import RENDER_FAILED, measure_png

# Regex pattern to match PDF filenames
FILENAME_PATTERN = re.compile(
    r"^(?P<student_id>\d+)_"
    r"(?P<instrument>TEWL|Beaver|WIAT|OneDay|Pets)"
    # side may be separated by "_" or " " (e.g. "102220_WIAT Front.pdf");
    # a page number is also accepted (e.g. "102153_Beaver_2.pdf")
    r"(?:[_ ](?P<side>Front|Back|\d+))?"
    r"\.pdf$",
    flags=re.IGNORECASE,
)


# class to represent a composition of PDF files for a student-instrument
@dataclass
class Composition:
    student_id: str
    instrument: str
    files: list[Path]


# Extract student ID, instrument, and side from a PDF filename
# path - PDF file path
# return - dict with student_id, instrument, side if filename matches pattern, else None
def parse_filename(path: Path | str) -> dict | None:
    path = Path(path)

    # match filename against regex pattern
    match = FILENAME_PATTERN.match(path.name)

    if match is None:
        return None

    # return dict with extracted values
    return {
        "student_id": match.group("student_id"),
        "instrument": match.group("instrument").upper(),
        "side": match.group("side"),
    }

# Sort front files before back files
# path - PDF file path
# return - tuple with 0 for front, 1 for back, 1 + n for page n, and filename
def front_before_back(path: Path) -> tuple[int, str]:
    parsed = parse_filename(path)

    if parsed is None:
        return (99, path.name)

    side = parsed["side"]

    # page numbers sort numerically (_1, _2, ..., _10), after front/back
    if side is not None and side.isdigit():
        order = 1 + int(side)
    elif side is None or side.lower() == "front":
        order = 0
    else:
        order = 1

    return (order, path.name)

# Group PDFs into one composition per student-instrument
# input_dir - directory containing PDF files
# return - list of Composition objects
def find_compositions(input_dir: Path) -> list[Composition]:
    # groups PDFs by student ID-instrument
    grouped: dict[tuple[str, str], list[Path]] = {}

    # iterate through all files in input_dir and subdirectories
    for pdf_path in sorted(input_dir.rglob("*")):
        if not pdf_path.is_file():
            continue

        if pdf_path.suffix.lower() != ".pdf":
            continue

        parsed = parse_filename(pdf_path)

        # if filename doesn't match pattern
        if parsed is None:
            print(
                f"WARNING: Could not parse filename: "
                f"{pdf_path.name}"
            )
            continue

        # group PDFs by student ID-instrument
        key = (
            parsed["student_id"],
            parsed["instrument"],
        )

        grouped.setdefault(key, []).append(pdf_path)

    compositions = []

    # sort groups and create Composition objects
    for (student_id, instrument), files in sorted(
        grouped.items()
    ):
        files = sorted(files, key=front_before_back)

        compositions.append(
            Composition(
                student_id=student_id,
                instrument=instrument,
                files=files,
            )
        )

    return compositions


# Render every PDF page into PNG files
# composition - Composition object containing student ID, instrument, PDF files
# output_dir - directory to save rendered PNG files
# dpi - resolution of rendered PNG files
# source_bytes - optional contents of composition.files, already read
#   (avoids reading each PDF again, which is slow on mounted buckets)
# page_measures - optional list; one (quality flag, handwriting ink share,
#   thumbnail) tuple per source page is appended to it (a page that fails
#   to render gets ("render_failed", 0.0, None) and no PNG)
# return - list of Paths to rendered PNG files
def render_composition(
    composition: Composition,
    output_dir: Path,
    dpi: int = 200,
    source_bytes: list[bytes] | None = None,
    page_measures: list[tuple] | None = None,
) -> list[Path]:
    """Render every PDF page into PNG files."""

    record_id = (
        f"{composition.student_id}_"
        f"{composition.instrument}"
    )

    record_output_dir = (
        output_dir
        / "processed"
        / "images"
        / record_id
    )

    record_output_dir.mkdir(
        parents=True,
        exist_ok=True,
    )

    if source_bytes is None:
        source_bytes = [path.read_bytes() for path in composition.files]

    output_paths = []
    page_number = 1

    # render each page in memory, normalize it, and write the PNG once
    for data in source_bytes:
        with pymupdf.open(stream=data, filetype="pdf") as document:
            for page in document:
                output_path = (
                    record_output_dir
                    / f"{record_id}_page_"
                    f"{page_number:03d}.png"
                )

                try:
                    pixmap = page.get_pixmap(
                        dpi=dpi,
                        alpha=False,
                    )
                except Exception as error:
                    print(
                        f"WARNING: could not render {output_path.name}: {error}",
                        flush=True,
                    )

                    if page_measures is not None:
                        page_measures.append((RENDER_FAILED, 0.0, None))

                    page_number += 1
                    continue

                processed_bytes, _ = preprocess_image_bytes(
                    pixmap.tobytes("png")
                )
                output_path.write_bytes(processed_bytes)

                if page_measures is not None:
                    page_measures.append(measure_png(processed_bytes))

                output_paths.append(output_path)
                page_number += 1

    return output_paths
