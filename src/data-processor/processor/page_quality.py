from __future__ import annotations
from io import BytesIO
import numpy as np
import pymupdf
from PIL import Image, ImageOps

# Quality flags for one scanned page
OK = "ok"
BLANK = "blank"
MOSTLY_DARK = "mostly_dark"
RENDER_FAILED = "render_failed"

# grayscale levels: below DARK_LEVEL is a dark (black) pixel, below
# INK_LEVEL counts as writing or print
DARK_LEVEL = 64
INK_LEVEL = 160

# a page whose dark pixels cover more than this share is mostly black
# (damaged scan); a page with less ink than this share is blank
MOSTLY_DARK_SHARE = 0.25
BLANK_INK_SHARE = 0.002

# resolution used when a page is rendered only to check its quality
QUALITY_DPI = 40


# Classify a page image as ok, blank, or mostly dark
# image - PIL image of the page
# return - quality flag string
def assess_image(image: Image.Image) -> str:
    histogram = image.convert("L").histogram()
    total = sum(histogram)

    if total == 0:
        return BLANK

    dark_share = sum(histogram[:DARK_LEVEL]) / total
    ink_share = sum(histogram[:INK_LEVEL]) / total

    if dark_share > MOSTLY_DARK_SHARE:
        return MOSTLY_DARK

    if ink_share < BLANK_INK_SHARE:
        return BLANK

    return OK


# Classify PNG bytes as ok, blank, or mostly dark
# png_bytes - encoded page image
# return - quality flag string
def assess_png(png_bytes: bytes) -> str:
    with Image.open(BytesIO(png_bytes)) as image:
        return assess_image(image)


# Render a PDF page at low resolution and classify it
# page - pymupdf Page
# return - quality flag string (render_failed if the page cannot render)
def assess_page(page: pymupdf.Page) -> str:
    try:
        pixmap = page.get_pixmap(
            dpi=QUALITY_DPI,
            colorspace=pymupdf.csGRAY,
            alpha=False,
        )
    except Exception:
        return RENDER_FAILED

    image = Image.frombytes(
        "L",
        (pixmap.width, pixmap.height),
        pixmap.samples,
    )

    return assess_image(image)


# grayscale level below which a pixel counts as ink when measuring writing
HANDWRITING_LEVEL = INK_LEVEL

# printed form lines are ink runs at least this share of the page width
# (measured on a quarter-size image); handwriting strokes are shorter
FORM_LINE_SHARE = 0.095

# thumbnail size for comparing pages of the same composition
THUMBNAIL_SIZE = (48, 62)

# two pages whose thumbnails correlate at least this much are the same scan
# (on real data, same-page pairs scored 0.87-0.89; different pages <= 0.64)
DUPLICATE_CORRELATION = 0.8


# Pixels on long horizontal runs of ink in each row
# mask - 2D boolean array
# length - minimum run length in pixels
# return - boolean array, True where a pixel is part of such a run
def _long_runs(mask: np.ndarray, length: int) -> np.ndarray:
    width = mask.shape[1]

    if length > width:
        return np.zeros_like(mask)

    counts = np.cumsum(
        np.pad(mask.astype(np.int32), ((0, 0), (1, 0))), axis=1
    )
    # True at s when pixels s..s+length-1 are all ink
    full = (counts[:, length:] - counts[:, :-length]) == length
    starts = np.cumsum(
        np.pad(full.astype(np.int32), ((0, 0), (1, 0))), axis=1
    )
    column = np.arange(width)
    high = np.minimum(column, width - length) + 1
    low = np.clip(column - length + 1, 0, width - length + 1)
    return (starts[:, high] - starts[:, low]) > 0


# Share of the page covered by handwriting (ink that is not printed lines)
# image - PIL image of the page
# return - share between 0 and 1
def handwriting_ink(image: Image.Image) -> float:
    gray = image.convert("L")
    small = gray.resize(
        (max(1, gray.width // 4), max(1, gray.height // 4))
    )
    ink = np.asarray(small) < HANDWRITING_LEVEL
    length = max(2, int(ink.shape[1] * FORM_LINE_SHARE))
    form_lines = _long_runs(ink, length) | _long_runs(ink.T, length).T
    return float((ink & ~form_lines).mean())


# Small normalized grayscale thumbnail used to find repeated pages
# image - PIL image of the page
# return - uint8 array of THUMBNAIL_SIZE (reversed: rows, columns)
def thumbnail(image: Image.Image) -> np.ndarray:
    gray = ImageOps.autocontrast(image.convert("L"))
    return np.asarray(
        gray.resize(THUMBNAIL_SIZE, Image.BILINEAR), dtype=np.uint8
    )


# Measure a rendered page once for every check
# png_bytes - encoded page image
# return - (quality flag, handwriting ink share, thumbnail)
def measure_png(png_bytes: bytes) -> tuple[str, float, np.ndarray]:
    with Image.open(BytesIO(png_bytes)) as image:
        image.load()
        return assess_image(image), handwriting_ink(image), thumbnail(image)


# Find pages of one composition that are the same scan
# thumbnails - one thumbnail per page, or None for pages to ignore
#   (e.g. blank or failed pages, which all look alike)
# return - list of [page, page] pairs, 1-based
def duplicate_pages(thumbnails: list[np.ndarray | None]) -> list[list[int]]:
    pairs = []

    for first in range(len(thumbnails)):
        for second in range(first + 1, len(thumbnails)):
            a, b = thumbnails[first], thumbnails[second]

            if a is None or b is None:
                continue

            a = a.astype(float).ravel()
            b = b.astype(float).ravel()

            if a.std() == 0 or b.std() == 0:
                continue

            if np.corrcoef(a, b)[0, 1] >= DUPLICATE_CORRELATION:
                pairs.append([first + 1, second + 1])

    return pairs
