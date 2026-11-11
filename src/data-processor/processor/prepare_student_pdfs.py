from __future__ import annotations
import argparse
import csv
import re
from collections import defaultdict
from pathlib import Path
import pymupdf
import pytesseract
from PIL import Image
from pytesseract import Output


# Read ID box and return student ID, status, OCR text
# page - Page object
# id_box - fractions of page
# id_digits - number of digits in student ID
# min_confidence - min confidence for OCR result to be accepted
def extract_student_id(
    page: pymupdf.Page,
    id_box: tuple[float, float, float, float],
    id_digits: int,
    min_confidence: float,
    psm: int = 6,
) -> tuple[str | None, str, str]:
    # Box coordinates are fractions of the displayed page:
    # left, top, right, bottom.
    rect = page.rect
    left, top, right, bottom = id_box

    clip = pymupdf.Rect(
        rect.x0 + left * rect.width,
        rect.y0 + top * rect.height,
        rect.x0 + right * rect.width,
        rect.y0 + bottom * rect.height,
    )

    # render clipped area of page to pixmap
    pixmap = page.get_pixmap(
        dpi=300,
        clip=clip,
        colorspace=pymupdf.csRGB,
        alpha=False,
    )

    # convert pixmap to PIL Image for pytesseract
    image = Image.frombytes(
        "RGB",
        (pixmap.width, pixmap.height),
        pixmap.samples,
    )

    # treat the cropped box as a small block of printed text
    data = pytesseract.image_to_data(
        image,
        config=f"--psm {psm}",
        output_type=Output.DICT,
        timeout=30,
    )

    # use regex to find candidate student ID in recognized text
    pattern = re.compile(rf"[0-9]{{{id_digits}}}")
    candidates = []
    recognized_text = []

    # iterate through recognized text and confidence values
    for text, confidence in zip(data["text"], data["conf"]):
        text = text.strip()

        if not text:
            continue

        # collect all recognized text
        recognized_text.append(text)

        # check if text matches expected student ID
        if pattern.fullmatch(text):
            candidates.append((text, float(confidence)))

    # sort candidates by confidence
    ocr_text = " ".join(recognized_text)

    # handle cases with no or multiple candidates OR low confidence
    if not candidates:
        return None, "review_no_id", ocr_text
    
    if len(candidates) != 1:
        return None, "review_multiple_ids", ocr_text

    student_id, confidence = candidates[0]

    # if confidence is below threshold, mark for review
    if confidence < min_confidence:
        return None, "review_low_confidence", ocr_text

    # keep IDs as strings to preserve leading zeros
    return student_id, "accepted", ocr_text

# prepare one cohort/grade folder for existing PDF preprocessing
# input_dir - path to input folder containing instrument subfolders
# output_dir - path to output folder for processed PDFs and manifest
# instrument_folders - dict mapping instrument names to subfolder names
# id_box - fractions of page for student ID box
# id_digits - number of digits in student ID
# min_confidence - min confidence for OCR result to be accepted
def prepare_student_pdfs(
    input_dir: Path,
    output_dir: Path,
    instrument_folders: dict[str, str],
    id_box: tuple[float, float, float, float],
    id_digits: int,
    min_confidence: float = 85,
    psm: int = 6,
) -> None:
    # validate input and output directories
    input_dir = input_dir.expanduser().resolve()
    output_dir = output_dir.expanduser().resolve()

    if not input_dir.is_dir():
        raise NotADirectoryError(input_dir)

    # prevent generated PDFs from becoming inputs on another run
    if (
        output_dir == input_dir
        or input_dir in output_dir.parents
        or output_dir in input_dir.parents
    ):
        raise ValueError(
            "Input and output must be separate, non-nested folders."
        )

    # prevent overwriting existing output files
    if output_dir.exists() and any(output_dir.iterdir()):
        raise ValueError("Choose an empty output folder for this run.")

    sources = []
    seen_paths = set()

    # iterate through instrument subfolders and collect PDF paths
    for instrument, folder_name in instrument_folders.items():
        folder = (input_dir / folder_name).resolve()

        # validate that instrument folder is inside the input directory and is a directory
        if input_dir not in folder.parents:
            raise ValueError(f"Subfolder must be inside input: {folder}")

        # validate that folder exists and is a directory
        if not folder.is_dir():
            raise NotADirectoryError(folder)

        # collect all PDF files in instrument folder and subfolders
        pdf_paths = sorted(
            path
            for path in folder.rglob("*")
            if path.is_file() and path.suffix.lower() == ".pdf"
        )

        # validate that at least one PDF was found
        if not pdf_paths:
            raise ValueError(f"No PDFs found in {folder}")

        # validate that each PDF path is unique and add to sources list
        for path in pdf_paths:
            resolved = path.resolve()

            # validate that PDF path inside input directory
            if resolved in seen_paths:
                raise ValueError(f"PDF included more than once: {path}")

            seen_paths.add(resolved)
            sources.append((instrument, path))

    # validate that Tesseract OCR is accessible
    pytesseract.get_tesseract_version()

    # create output subfolders for student PDFs and review PDFs
    students_dir = output_dir / "students"
    review_dir = output_dir / "review"
    students_dir.mkdir(parents=True, exist_ok=True)
    review_dir.mkdir(parents=True, exist_ok=True)

    # each group stores source PDF paths and zero-based page numbers
    grouped = defaultdict(list)
    rows = []

    # iterate through each source PDF and extract student IDs from pages
    for source_number, (instrument, pdf_path) in enumerate(sources, start=1):
        print(f"Reading: {pdf_path.relative_to(input_dir)}")

        # iterate through each page in PDF and extract student ID, status, and OCR text
        with pymupdf.open(pdf_path) as document:
            for page_index, page in enumerate(document):
                # extract student ID, status, OCR text from page
                student_id, status, ocr_text = extract_student_id(
                    page=page,
                    id_box=id_box,
                    id_digits=id_digits,
                    min_confidence=min_confidence,
                    psm=psm,
                )

                # group pages by student ID and instrument
                if student_id is not None:
                    grouped[(student_id, instrument)].append(
                        (pdf_path, page_index)
                    )
                    relative_output = (
                        Path("students") / f"{student_id}_{instrument}.pdf"
                    )
                else:
                    # create review PDF for pages needing manual review
                    review_name = (
                        f"{instrument}_source_{source_number:04d}"
                        f"_page_{page_index + 1:04d}.pdf"
                    )
                    relative_output = Path("review") / review_name

                    with pymupdf.open() as review_pdf:
                        review_pdf.insert_pdf(
                            document,
                            from_page=page_index,
                            to_page=page_index,
                        )
                        review_pdf.save(output_dir / relative_output)

                # append page info to manifest rows
                rows.append(
                    {
                        "source_pdf": str(pdf_path.relative_to(input_dir)),
                        "source_page": page_index + 1,
                        "instrument": instrument,
                        "student_id": student_id or "",
                        "status": status,
                        "ocr_text": ocr_text,
                        "output_pdf": str(relative_output),
                    }
                )

    # copy original pages, keeping source-file and page order
    for (student_id, instrument), page_refs in sorted(grouped.items()):
        with pymupdf.open() as student_pdf:
            refs_by_source = defaultdict(list)

            # group page references by source PDF to minimize file openings
            for source_path, page_index in page_refs:
                refs_by_source[source_path].append(page_index)

            # insert pages from each source PDF into student PDF
            for source_path, page_indexes in refs_by_source.items():
                with pymupdf.open(source_path) as source:
                    for page_index in page_indexes:
                        student_pdf.insert_pdf(
                            source,
                            from_page=page_index,
                            to_page=page_index,
                        )

            # save combined student PDF to output folder
            student_pdf.save(
                students_dir / f"{student_id}_{instrument}.pdf"
            )

    # write manifest CSV file with page info
    manifest_path = output_dir / "page_manifest.csv"

    with manifest_path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)

    review_count = sum(row["status"] != "accepted" for row in rows)

    print(f"Pages processed: {len(rows)}")
    print(f"Student/instrument PDFs created: {len(grouped)}")
    print(f"Pages requiring review: {review_count}")
    print(f"Manifest: {manifest_path}")


def main() -> None:
    # parse command-line arguments
    parser = argparse.ArgumentParser(
        description="Extract student IDs and group scanned PDF pages."
    )
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument(
        "--instrument",
        action="append",
        required=True,
        help='Repeat as needed: --instrument "TEWL=TEWL folder name"',
    )
    parser.add_argument(
        "--id-box",
        type=float,
        nargs=4,
        required=True,
        metavar=("LEFT", "TOP", "RIGHT", "BOTTOM"),
        help="ID-box position as page fractions between 0 and 1.",
    )
    parser.add_argument("--id-digits", type=int, required=True)
    parser.add_argument("--min-confidence", type=float, default=85)
    args = parser.parse_args()

    left, top, right, bottom = args.id_box

    # validate ID box coordinates
    if not (0 <= left < right <= 1 and 0 <= top < bottom <= 1):
        parser.error("--id-box must satisfy 0 <= left < right <= 1 "
                     "and 0 <= top < bottom <= 1.")

    if args.id_digits < 1:
        parser.error("--id-digits must be positive.")

    if not 0 <= args.min_confidence <= 100:
        parser.error("--min-confidence must be between 0 and 100.")

    instrument_folders = {}

    # parse instrument arguments and validate format
    for value in args.instrument:
        instrument, separator, folder = value.partition("=")
        instrument = instrument.strip().upper()
        folder = folder.strip()

        if (
            not separator
            or instrument not in {"TEWL", "BEAVER", "WIAT", "ONEDAY", "PETS"}
            or not folder
        ):
            parser.error(
                'Use --instrument "TEWL=folder", "Beaver=folder", '
                '"WIAT=folder", "OneDay=folder", or "Pets=folder".'
            )

        if instrument in instrument_folders:
            parser.error(f"Duplicate instrument: {instrument}")

        instrument_folders[instrument] = folder

    # call main processing function
    prepare_student_pdfs(
        input_dir=args.input,
        output_dir=args.output,
        instrument_folders=instrument_folders,
        id_box=tuple(args.id_box),
        id_digits=args.id_digits,
        min_confidence=args.min_confidence,
    )


if __name__ == "__main__":
    main()