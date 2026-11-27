from __future__ import annotations
import argparse
import csv
import os
import re
from collections import defaultdict
from functools import partial
from pathlib import Path
import pymupdf
import pytesseract
from PIL import Image
from pytesseract import Output

from .page_quality import OK, RENDER_FAILED, assess_page
from .parallel import default_workers, parallel_map
from .pdf_processing import parse_filename

# pages per OCR task; small enough to spread one long scan across workers
OCR_CHUNK_PAGES = 8

# Text printed on every student ID label (school year, "Academic Writing",
# "[G2]"-style grade). Pages without it have no label, i.e. back sides.
LABEL_PATTERN = re.compile(
    r"Academic|Writing|20\d\d|\[\s*[GK0-9]",
    flags=re.IGNORECASE,
)


# Check whether OCR text from the ID box contains a printed student label
# ocr_text - text recognized in the ID box
# return - True if label text is present
def has_label(ocr_text: str) -> bool:
    return bool(LABEL_PATTERN.search(ocr_text or ""))


# Back pages in some scans have the student ID handwritten with "back",
# e.g. "102032 Back"
BACK_MARK_PATTERN = re.compile(r"\bback\b", flags=re.IGNORECASE)


# Check whether OCR text is a handwritten "<ID> back" mark on a page
# without a printed label
# ocr_text - text recognized in the ID box
# return - True if the page is marked as a back side
def is_marked_back(ocr_text: str) -> bool:
    # drop ID-like numbers first: "102032" would otherwise look like a
    # printed school year ("2032")
    without_ids = re.sub(r"\d{5,}", " ", ocr_text or "")
    return not has_label(without_ids) and bool(
        BACK_MARK_PATTERN.search(without_ids)
    )


# Combined scans of a whole grade, e.g. "1st_ALL Students_OneDay_final.pdf"
COMBINED_SOURCE_PATTERN = re.compile(r"all\s*students", flags=re.IGNORECASE)


# Check whether a source PDF is a combined all-students scan
# path - source PDF path
# return - True if its filename marks it as a combined scan
def is_combined_source(path: Path) -> bool:
    return bool(COMBINED_SOURCE_PATTERN.search(Path(path).name))


# Filename suffix for a side parsed from a filename
# side - None, "Front", "Back", or a page number
# return - "" for fronts, "_Back" for backs, "_<n>" for page numbers
def side_suffix(side: str | None) -> str:
    if side is None or side.lower() == "front":
        return ""

    if side.lower() == "back":
        return "_Back"

    return f"_{side}"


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

# Leading-digit misreads seen on the printed labels: Tesseract often reads
# the leading "1" of an ID such as 101001 as "4" (401001)
FIRST_DIGIT_MISREADS = {"4": "1"}


# Check an OCR'd student ID against the IDs in the student data
# student_id - ID accepted by extract_student_id, or None
# status - status from extract_student_id
# ocr_text - all text read in the ID box
# known_ids - student IDs in this cohort's student data, or None to skip
# id_digits - number of digits in student ID
# return - (student ID or None, status). A read that is not a known ID is
#   corrected when exactly one known ID fits it (status
#   "accepted_corrected"), otherwise sent to review ("review_unknown_id").
#   A low-confidence or multiple-ID read is accepted when exactly one of
#   the numbers read is (or corrects to) a known ID.
def resolve_student_id(
    student_id: str | None,
    status: str,
    ocr_text: str,
    known_ids: set[str] | None,
    id_digits: int,
) -> tuple[str | None, str]:
    if known_ids is None:
        return student_id, status

    if student_id is not None and student_id in known_ids:
        return student_id, status

    tokens = re.findall(
        rf"(?<!\d)\d{{{id_digits}}}(?!\d)",
        ocr_text or "",
    )

    if student_id is not None:
        tokens.insert(0, student_id)

    exact = set()
    corrected = set()

    for token in tokens:
        if token in known_ids:
            exact.add(token)
            continue

        replacement = FIRST_DIGIT_MISREADS.get(token[0])

        if replacement is not None and replacement + token[1:] in known_ids:
            corrected.add(replacement + token[1:])

    matches = exact | corrected

    if len(matches) == 1:
        match = matches.pop()
        return match, (
            "accepted_known_id" if match in exact else "accepted_corrected"
        )

    if student_id is not None:
        return None, "review_unknown_id"

    return None, status


# Read the page overrides file for one cohort
# path - CSV with columns cohort, source_pdf, source_page, student_id, side
#   (side is front, back, or skip; source_pdf is relative to the cohort
#   folder, as in prepared/page_manifest.csv)
# cohort_name - only rows for this cohort are returned
# return - dict (source_pdf, page number) -> (student ID or None, side)
def load_page_overrides(
    path: Path,
    cohort_name: str,
) -> dict[tuple[str, int], tuple[str | None, str]]:
    overrides = {}

    with path.open(newline="", encoding="utf-8-sig") as file:
        for line_number, row in enumerate(csv.DictReader(file), start=2):
            if (row.get("cohort") or "").strip() != cohort_name:
                continue

            side = (row.get("side") or "").strip().lower()
            student_id = (row.get("student_id") or "").strip() or None

            if side not in {"front", "back", "skip"}:
                raise ValueError(
                    f"{path}:{line_number}: side must be front, back, or skip"
                )

            if side != "skip" and student_id is None:
                raise ValueError(
                    f"{path}:{line_number}: student_id is required "
                    f"unless side is skip"
                )

            key = (
                (row.get("source_pdf") or "").strip(),
                int(row["source_page"]),
            )
            overrides[key] = (student_id, side)

    return overrides


# OCR the ID box on some pages of one PDF (runs in a worker process)
# task - (pdf path, zero-based page indexes)
# return - (student ID, status, OCR text, page quality) for those pages,
#   in order
def ocr_pages(
    task: tuple[Path, list[int]],
    id_box: tuple[float, float, float, float],
    id_digits: int,
    min_confidence: float,
    psm: int,
) -> list[tuple[str | None, str, str, str]]:
    pdf_path, page_indexes = task
    print(
        f"OCR: {pdf_path.name} pages "
        f"{page_indexes[0] + 1}-{page_indexes[-1] + 1}",
        flush=True,
    )

    results = []

    with pymupdf.open(pdf_path) as document:
        for page_index in page_indexes:
            page = document[page_index]
            quality = assess_page(page)

            if quality == RENDER_FAILED:
                results.append((None, "review_no_id", "", quality))
                continue

            results.append(
                extract_student_id(
                    page=page,
                    id_box=id_box,
                    id_digits=id_digits,
                    min_confidence=min_confidence,
                    psm=psm,
                )
                + (quality,)
            )

    return results


# statuses of pages whose ID was not read directly with high confidence
INFERRED_ID_STATUSES = {"accepted_corrected", "accepted_known_id"}


# Keep one copy of each student's composition when it was scanned more
# than once (class scan, combined "ALL Students" scan, separate files)
# grouped - (student ID, instrument, suffix) -> [(source PDF, page index)]
# page_quality - (source PDF, page index) -> quality flag
# page_status - optional (source PDF, page index) -> page status
# return - (grouped with duplicates removed, skipped page refs,
#   {(student ID, instrument): (class-scan sources, kept source)} for
#   compositions found in more than one non-combined scan)
#
# Each source PDF's pages for a student form one copy. The best copy has
# the fewest damaged pages, then the fewest IDs that were corrected or read
# with low confidence, then prefers a class scan over the combined scan. Every side (front, back, page n) the best copy has comes from it;
# a side only other copies have comes from the best of those (e.g. a
# front that exists only in the combined scan, with a separate _Back file),
# unless all of that side's pages are damaged.
def select_copies(
    grouped: dict[tuple[str, str, str], list[tuple[Path, int]]],
    page_quality: dict[tuple[Path, int], str],
    page_status: dict[tuple[Path, int], str] | None = None,
) -> tuple[
    dict[tuple[str, str, str], list[tuple[Path, int]]],
    set[tuple[Path, int]],
    dict[tuple[str, str], tuple[list[Path], Path]],
]:
    # copies[(student, instrument)][source][suffix] -> page refs
    copies = defaultdict(lambda: defaultdict(lambda: defaultdict(list)))

    for (student_id, instrument, suffix), page_refs in grouped.items():
        for ref in page_refs:
            copies[(student_id, instrument)][ref[0]][suffix].append(ref)

    selected = {}
    skipped = set()
    multiple_copies = {}

    for (student_id, instrument), by_source in copies.items():
        def rank(source: Path) -> tuple[int, int, bool, str]:
            refs = [
                ref for side in by_source[source].values() for ref in side
            ]
            damaged = sum(page_quality.get(ref, OK) != OK for ref in refs)
            inferred = sum(
                (page_status or {}).get(ref) in INFERRED_ID_STATUSES
                for ref in refs
            )
            return (damaged, inferred, is_combined_source(source), source.name)

        ranked = sorted(by_source, key=rank)

        for position, source in enumerate(ranked):
            for suffix, refs in by_source[source].items():
                key = (student_id, instrument, suffix)

                # a side from a lower-ranked copy whose pages are all
                # damaged is dropped (e.g. blank "backs" of a damaged
                # class scan when the combined scan's copy was chosen)
                all_damaged = all(
                    page_quality.get(ref, OK) != OK for ref in refs
                )

                if key in selected or (position > 0 and all_damaged):
                    skipped.update(refs)
                else:
                    selected[key] = refs

        class_sources = [s for s in ranked if not is_combined_source(s)]

        # a separate single-page _Back or page-n file is not a second copy
        overlapping = [
            s for s in class_sources
            if "" in by_source[s]
        ]

        if len(overlapping) > 1:
            multiple_copies[(student_id, instrument)] = (
                overlapping,
                next(s for s in ranked if "" in by_source[s]),
            )

    return selected, skipped, multiple_copies


# prepare one cohort/grade folder for existing PDF preprocessing
# input_dir - path to input folder containing instrument subfolders
# output_dir - path to output folder for processed PDFs and manifest
# instrument_folders - dict mapping instrument names to subfolder names
# id_box - fractions of page for student ID box
# id_digits - number of digits in student ID
# min_confidence - min confidence for OCR result to be accepted
# workers - number of processes running OCR in parallel
# known_ids - student IDs in this cohort's student data; OCR'd IDs are
#   checked against them (see resolve_student_id). None skips the check.
# page_overrides - manual corrections from load_page_overrides, applied
#   before OCR results
def prepare_student_pdfs(
    input_dir: Path,
    output_dir: Path,
    instrument_folders: dict[str, str],
    id_box: tuple[float, float, float, float],
    id_digits: int,
    min_confidence: float = 85,
    psm: int = 6,
    workers: int = 1,
    known_ids: set[str] | None = None,
    page_overrides: dict[tuple[str, int], tuple[str | None, str]] | None = None,
) -> None:
    page_overrides = page_overrides or {}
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

    # OCR every page up front, split into chunks so worker processes share
    # the load (pages are assigned to students in order further below).
    # One Tesseract thread per process avoids oversubscribing the CPUs.
    if workers > 1:
        os.environ.setdefault("OMP_THREAD_LIMIT", "1")

    tasks = []

    for _, pdf_path in sources:
        with pymupdf.open(pdf_path) as document:
            page_count = len(document)

        for start in range(0, page_count, OCR_CHUNK_PAGES):
            tasks.append(
                (pdf_path, list(range(start, min(start + OCR_CHUNK_PAGES, page_count))))
            )

    ocr_results = defaultdict(list)
    chunk_results = parallel_map(
        partial(
            ocr_pages,
            id_box=id_box,
            id_digits=id_digits,
            min_confidence=min_confidence,
            psm=psm,
        ),
        tasks,
        workers=workers,
    )

    for (pdf_path, _), results in zip(tasks, chunk_results):
        ocr_results[pdf_path].extend(results)

    # create output subfolders for student PDFs and review PDFs
    students_dir = output_dir / "students"
    review_dir = output_dir / "review"
    students_dir.mkdir(parents=True, exist_ok=True)
    review_dir.mkdir(parents=True, exist_ok=True)

    # each group, keyed by (student ID, instrument, filename suffix such as
    # "" or "_Back"), stores source PDF paths and zero-based page numbers
    grouped = defaultdict(list)
    rows = []

    # quality flag of every page, keyed by (source PDF, zero-based page)
    page_quality = {}

    # iterate through each source PDF and extract student IDs from pages
    for source_number, (instrument, pdf_path) in enumerate(sources, start=1):
        print(f"Reading: {pdf_path.relative_to(input_dir)}")

        # student whose labeled front page most recently preceded this page
        # in the same PDF; unlabeled pages after it are that student's back
        previous_student = None

        # iterate through each page in PDF and extract student ID, status, and OCR text
        with pymupdf.open(pdf_path) as document:
            # a single-page file named by student (e.g. 102032_OneDay_Back.pdf)
            # can fall back to its filename. Multi-page files are class scans
            # named after only their first student, so their names are ignored.
            named = parse_filename(pdf_path) if len(document) == 1 else None

            relative_pdf = str(pdf_path.relative_to(input_dir))

            for page_index, page in enumerate(document):
                suffix = ""

                # student ID, status, OCR text, quality read from the page above
                student_id, status, ocr_text, quality = (
                    ocr_results[pdf_path][page_index]
                )
                page_quality[(pdf_path, page_index)] = quality

                # a read that is not in the student data is corrected or
                # sent to review (e.g. 401001 read for 101001)
                student_id, status = resolve_student_id(
                    student_id, status, ocr_text, known_ids, id_digits
                )

                override = page_overrides.get((relative_pdf, page_index + 1))

                if override is not None:
                    override_id, side = override

                    if side == "skip":
                        student_id = None
                        status = "skipped_override"
                        previous_student = None
                    else:
                        student_id = override_id
                        status = "accepted_override"

                        if side == "back":
                            suffix = "_Back"
                        else:
                            previous_student = student_id

                elif student_id is not None and is_marked_back(ocr_text):
                    # handwritten "<ID> Back" on an unlabeled page: a back
                    # side, not a new front (e.g. 102032 in the ALL scan)
                    suffix = "_Back"
                    status = "accepted_marked_back"
                elif student_id is not None:
                    previous_student = student_id
                elif named is not None:
                    student_id = named["student_id"]
                    suffix = side_suffix(named["side"])
                    status = "accepted_filename"
                elif has_label(ocr_text):
                    # a front page whose ID could not be read: later
                    # unlabeled pages must not attach to an earlier student
                    previous_student = None
                elif previous_student is not None:
                    # no printed label: back side (or later page) of
                    # the preceding front page's composition
                    student_id = previous_student
                    suffix = "_Back"
                    status = "accepted_back"

                # group pages by student ID, instrument, and side
                if status == "skipped_override":
                    relative_output = ""
                elif student_id is not None:
                    grouped[(student_id, instrument, suffix)].append(
                        (pdf_path, page_index)
                    )
                    relative_output = (
                        Path("students")
                        / f"{student_id}_{instrument}{suffix}.pdf"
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
                        "page_quality": quality,
                        "ocr_text": ocr_text,
                        "output_pdf": str(relative_output),
                    }
                )

    page_status = {
        (input_dir / row["source_pdf"], row["source_page"] - 1): row["status"]
        for row in rows
    }
    grouped, skipped, multiple_copies = select_copies(
        grouped, page_quality, page_status
    )

    skipped_pages = {
        (str(path.relative_to(input_dir)), page_index + 1)
        for path, page_index in skipped
    }

    for row in rows:
        if (row["source_pdf"], row["source_page"]) in skipped_pages:
            row["status"] = "skipped_duplicate"
            row["output_pdf"] = ""

    # compositions found in more than one class scan, for manual checking
    conflicts_path = output_dir / "multiple_copies.csv"

    with conflicts_path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)
        writer.writerow(["student_id", "instrument", "source_pdfs", "kept_pdf"])

        for (student_id, instrument), (sources, kept) in sorted(
            multiple_copies.items()
        ):
            writer.writerow(
                [
                    student_id,
                    instrument,
                    ";".join(str(p.relative_to(input_dir)) for p in sources),
                    str(kept.relative_to(input_dir)),
                ]
            )

    # copy original pages, keeping source-file and page order
    for (student_id, instrument, suffix), page_refs in sorted(grouped.items()):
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
                students_dir / f"{student_id}_{instrument}{suffix}.pdf"
            )

    # write manifest CSV file with page info
    manifest_path = output_dir / "page_manifest.csv"

    with manifest_path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)

    review_count = sum(
        row["status"].startswith("review") for row in rows
    )
    print(f"Duplicate pages skipped: {len(skipped)}")
    print(f"Compositions in more than one class scan: {len(multiple_copies)}")
    back_count = sum(row["status"] == "accepted_back" for row in rows)

    print(f"Pages processed: {len(rows)}")
    print(f"Student/instrument PDFs created: {len(grouped)}")
    print(f"Unlabeled pages assigned as backs: {back_count}")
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
    parser.add_argument("--workers", type=int, default=default_workers())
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
        workers=args.workers,
    )


if __name__ == "__main__":
    main()