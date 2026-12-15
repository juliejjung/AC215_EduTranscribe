"""Content checks for an uploaded writing sample, run before OCR.

File-level validation (format, size, corrupt files) happens in
normalize_upload. These checks look at what is on the pages: damaged or
empty scans, the same page uploaded twice, images too small to read, and,
when the expected student is given, a scan labeled for another student.

Thresholds were calibrated on the project's scanned compositions (see the
data processor's page_quality module): damaged pages are about 80% black,
written pages 0%; blank pages have no ink, written pages at least 1.3%.
"""

from __future__ import annotations

import io
import re
import shutil
from dataclasses import dataclass, field

from PIL import Image, ImageOps

# grayscale levels: below DARK_LEVEL is black, below INK_LEVEL is ink
DARK_LEVEL = 64
INK_LEVEL = 160

# a page with more black than this share is a damaged scan
MOSTLY_DARK_SHARE = 0.25

# a page with less ink than this share is blank
BLANK_INK_SHARE = 0.002

# shorter side of a page image below this is too small to read handwriting
# (a letter page rendered from a PDF is 918 x 1188)
MIN_SHORT_SIDE = 600

# two pages whose thumbnails correlate at least this much are the same
# scan (same-page pairs scored 0.87-0.89 on real data, different <= 0.64)
DUPLICATE_CORRELATION = 0.8
THUMBNAIL_SIZE = (48, 62)

# where the printed student ID label sits: (left, top, right, bottom) as
# page fractions, and the Tesseract page segmentation mode that reads it.
# Top of the page for Kindergarten/Grade 1 forms, bottom-left for others.
ID_LABEL_BOXES = (
    ((0.0, 0.0, 1.0, 0.15), 6),
    ((0.0, 0.85, 0.5, 1.0), 11),
)
ID_DIGITS = 6

# Tesseract often reads the leading "1" of an ID such as 101001 as "4"
FIRST_DIGIT_MISREADS = {"4": "1"}

# message shown when the ID label cannot be checked at all
ID_CHECK_UNAVAILABLE = "Student ID check unavailable (Tesseract is not installed)."


@dataclass
class UploadChecks:
    """Result of the content checks for one upload."""

    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    # one dict per page: page_number, quality, student_ids_read
    pages: list[dict] = field(default_factory=list)
    # one dict per check, in a fixed order, for a checklist display:
    # name, label, status (passed, failed, warning, skipped), detail
    checks: list[dict] = field(default_factory=list)

    def record(
        self,
        name: str,
        label: str,
        status: str,
        detail: str | None = None,
    ) -> None:
        self.checks.append(
            {"name": name, "label": label, "status": status, "detail": detail}
        )

    def as_dict(self) -> dict:
        return {
            "passed": not self.errors,
            "errors": self.errors,
            "warnings": self.warnings,
            "pages": self.pages,
            "checks": self.checks,
        }


# list page numbers as "page 2" or "pages 1, 3"
def _pages(numbers: list[int]) -> str:
    word = "page" if len(numbers) == 1 else "pages"
    return f"{word} {', '.join(map(str, numbers))}"


# Classify a page as ok, blank, or mostly_dark
def page_quality(image: Image.Image) -> str:
    histogram = image.convert("L").histogram()
    total = sum(histogram) or 1

    if sum(histogram[:DARK_LEVEL]) / total > MOSTLY_DARK_SHARE:
        return "mostly_dark"

    if sum(histogram[:INK_LEVEL]) / total < BLANK_INK_SHARE:
        return "blank"

    return "ok"


# Small normalized grayscale thumbnail, as a flat list of pixel values
def thumbnail(image: Image.Image) -> list[int]:
    small = ImageOps.autocontrast(image.convert("L")).resize(
        THUMBNAIL_SIZE, Image.BILINEAR
    )
    return list(small.getdata())


# Pearson correlation of two equal-length pixel lists (None if one is flat)
def correlation(a: list[int], b: list[int]) -> float | None:
    n = len(a)
    mean_a, mean_b = sum(a) / n, sum(b) / n
    cov = sum((x - mean_a) * (y - mean_b) for x, y in zip(a, b))
    var_a = sum((x - mean_a) ** 2 for x in a)
    var_b = sum((y - mean_b) ** 2 for y in b)

    if var_a == 0 or var_b == 0:
        return None

    return cov / (var_a * var_b) ** 0.5


# Whether Tesseract can be used for the ID label check
def tesseract_available() -> bool:
    try:
        import pytesseract  # noqa: F401
    except ImportError:
        return False

    return shutil.which("tesseract") is not None


# Read six-digit numbers from the printed ID label areas of a page
# return - set of ID strings as read (before any correction)
def read_student_ids(image: Image.Image) -> set[str]:
    import pytesseract

    gray = image.convert("L")
    width, height = gray.size
    found = set()

    for (left, top, right, bottom), psm in ID_LABEL_BOXES:
        crop = gray.crop(
            (
                int(left * width),
                int(top * height),
                int(right * width),
                int(bottom * height),
            )
        )

        # labels are small print; upscale low-resolution crops before OCR
        if crop.width < 1500:
            scale = 1500 / crop.width
            crop = crop.resize(
                (1500, max(1, int(crop.height * scale))), Image.BICUBIC
            )

        try:
            text = pytesseract.image_to_string(
                crop, config=f"--psm {psm}", timeout=20
            )
        except RuntimeError:  # Tesseract timeout
            continue

        found.update(re.findall(rf"(?<!\d)\d{{{ID_DIGITS}}}(?!\d)", text))

    return found


# Whether an ID read from a label is the expected student's ID, allowing
# for the known leading-digit misread
def id_matches(read: str, expected: str) -> bool:
    if read == expected:
        return True

    replacement = FIRST_DIGIT_MISREADS.get(read[0])
    return replacement is not None and replacement + read[1:] == expected


# Run every content check on the rendered pages of one upload
# images - page images as encoded bytes, in page order
# expected_student_id - the student the upload is for, or None to skip
#   the ID label check
# return - UploadChecks with blocking errors and non-blocking warnings
def check_upload(
    images: list[bytes],
    expected_student_id: str | None = None,
) -> UploadChecks:
    result = UploadChecks()
    thumbnails = []
    blank_pages = []
    dark_pages = []
    small_pages = []
    duplicate_pairs = []
    expected = (expected_student_id or "").strip() or None
    read_ids = expected is not None and tesseract_available()

    if expected is not None and not read_ids:
        result.warnings.append(ID_CHECK_UNAVAILABLE)

    for number, data in enumerate(images, start=1):
        with Image.open(io.BytesIO(data)) as image:
            image.load()
            quality = page_quality(image)
            page = {"page_number": number, "quality": quality, "student_ids_read": []}

            if min(image.size) < MIN_SHORT_SIDE:
                small_pages.append(number)
                result.errors.append(
                    f"Page {number} is too small to read handwriting "
                    f"({image.width} x {image.height} pixels). Scan at a "
                    f"higher resolution."
                )

            if quality == "mostly_dark":
                dark_pages.append(number)
                result.errors.append(
                    f"Page {number} is mostly black, so the scan is probably "
                    f"damaged. Rescan this page."
                )
            elif quality == "blank":
                blank_pages.append(number)

            thumbnails.append(thumbnail(image) if quality == "ok" else None)

            if read_ids and quality == "ok":
                page["student_ids_read"] = sorted(read_student_ids(image))

            result.pages.append(page)

    if blank_pages and len(blank_pages) == len(images):
        result.errors.append(
            "Every page is blank. Check that the right file was uploaded."
        )
    elif blank_pages:
        result.warnings.append(
            "Page(s) "
            + ", ".join(map(str, blank_pages))
            + " look blank (e.g. an empty back side) and will have no text."
        )

    for first in range(len(thumbnails)):
        for second in range(first + 1, len(thumbnails)):
            a, b = thumbnails[first], thumbnails[second]

            if a is None or b is None:
                continue

            score = correlation(a, b)

            if score is not None and score >= DUPLICATE_CORRELATION:
                duplicate_pairs.append((first + 1, second + 1))
                result.errors.append(
                    f"Pages {first + 1} and {second + 1} are the same page. "
                    f"Remove the duplicate."
                )

    result.record(
        "damaged_pages", "No damaged pages",
        "failed" if dark_pages else "passed",
        f"{_pages(dark_pages)} mostly black" if dark_pages else None,
    )

    if blank_pages and len(blank_pages) == len(images):
        result.record("blank_pages", "No blank pages", "failed", "every page is blank")
    elif blank_pages:
        result.record(
            "blank_pages", "No blank pages", "warning",
            f"{_pages(blank_pages)} blank",
        )
    else:
        result.record("blank_pages", "No blank pages", "passed")

    result.record(
        "duplicate_pages", "No duplicate pages",
        "failed" if duplicate_pairs else "passed",
        ", ".join(f"pages {a} and {b} are the same" for a, b in duplicate_pairs)
        or None,
    )
    result.record(
        "resolution", "Readable resolution",
        "failed" if small_pages else "passed",
        f"{_pages(small_pages)} too small" if small_pages else None,
    )

    if expected is None:
        result.record(
            "student_id", "Student ID matches", "skipped", "no student ID entered"
        )
    elif not read_ids:
        result.record(
            "student_id", "Student ID matches", "skipped", "Tesseract not installed"
        )

    if read_ids:
        all_read = {
            value for page in result.pages for value in page["student_ids_read"]
        }
        matching_pages = [
            page["page_number"]
            for page in result.pages
            if any(id_matches(value, expected) for value in page["student_ids_read"])
        ]

        if matching_pages:
            result.record(
                "student_id", "Student ID matches", "passed",
                f"read {expected} on {_pages(matching_pages)}",
            )
        elif all_read:
            result.record(
                "student_id", "Student ID matches", "failed",
                f"label reads {', '.join(sorted(all_read))}, expected {expected}",
            )
            result.errors.append(
                f"This scan is labeled for student "
                f"{', '.join(sorted(all_read))}, but it was uploaded for "
                f"student {expected}. Check that this is the right student's "
                f"work."
            )
        else:
            result.record(
                "student_id", "Student ID matches", "warning",
                "no ID label could be read",
            )
            result.warnings.append(
                f"No student ID label could be read. Check that this scan "
                f"belongs to student {expected}."
            )

    return result
