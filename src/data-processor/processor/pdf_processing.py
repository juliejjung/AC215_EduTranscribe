from __future__ import annotations
import re
from dataclasses import dataclass
from pathlib import Path
import pymupdf


FILENAME_PATTERN = re.compile(
    r"^(?P<student_id>\d+)_"
    r"(?P<instrument>TEWL|Beaver|WIAT)"
    r"(?:_(?P<side>Front|Back))?"
    r"\.pdf$",
    flags=re.IGNORECASE,
)

# for storing one student's composition information
@dataclass
class Composition:
    student_id: str
    instrument: str
    files: list[Path]

# Find and group PDFs into one record per student and instrument
# input_dir - directory path
# return - list of Composition objects
def find_compositions(input_dir: Path) -> list[Composition]:
    # group PDFs by student_id and instrument
    grouped: dict[tuple[str, str], list[Path]] = {}

    # search for all PDFs in the input directory and its subdirectories
    for pdf_path in sorted(input_dir.rglob("*.pdf")):
        match = FILENAME_PATTERN.match(pdf_path.name)

        if match is None:
            print(f"WARNING: Could not parse filename: {pdf_path.name}")
            continue

        student_id = match.group("student_id")
        instrument = match.group("instrument").upper()

        key = (student_id, instrument)
        grouped.setdefault(key, []).append(pdf_path)

    compositions = []

    # sort the groups and create Composition objects
    for (student_id, instrument), files in sorted(grouped.items()):
        files = sorted(files, key=front_before_back)

        compositions.append(
            Composition(
                student_id=student_id,
                instrument=instrument,
                files=files,
            )
        )

    return compositions

# Sort Front before Back
# path - PDF file path
# return - tuple of (order, filename) where order if 0 for Front and 1 for Back, and filename is the original filename
def front_before_back(path: Path) -> tuple[int, str]:
    # extract the side (Front or Back) from the filename
    match = FILENAME_PATTERN.match(path.name)

    # if the filename doesn't match the pattern
    if match is None:
        return (99, path.name)

    side = match.group("side")

    # if the side is not specified or is "Front", return 0, otherwise 1
    if side is None or side.lower() == "front":
        order = 0
    else:
        order = 1

    return (order, path.name)

# Render every PDF page into sequential PNG files
# composition - Composition object
# output_dir - directory to save rendered images
# dpi - dots per inch
# return - list of output PNG file paths
def render_composition(
    composition: Composition,
    output_dir: Path,
    dpi: int = 200,
) -> list[Path]:
    record_id = f"{composition.student_id}_{composition.instrument}"
    record_output_dir = output_dir / "processed" / "images" / record_id
    record_output_dir.mkdir(parents=True, exist_ok=True)

    output_paths = []
    page_number = 1

    for pdf_path in composition.files:
        with pymupdf.open(pdf_path) as document:
            for page in document:
                output_path = (
                    record_output_dir
                    / f"{record_id}_page_{page_number:03d}.png"
                )

                pixmap = page.get_pixmap(
                    dpi=dpi,
                    alpha=False,
                )

                pixmap.save(str(output_path))

                output_paths.append(output_path)
                page_number += 1

    return output_paths