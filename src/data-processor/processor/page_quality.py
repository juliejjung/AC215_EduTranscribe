from __future__ import annotations
from io import BytesIO
import pymupdf
from PIL import Image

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
