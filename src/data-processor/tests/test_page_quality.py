import pymupdf
from PIL import Image, ImageDraw

from processor.page_quality import (
    BLANK,
    MOSTLY_DARK,
    OK,
    assess_image,
    assess_page,
)


def page_image(black_share=0.0, lines=0):
    image = Image.new("L", (400, 500), 255)
    draw = ImageDraw.Draw(image)

    if black_share:
        draw.rectangle((0, 0, 399, int(500 * black_share)), fill=0)

    for i in range(lines):
        y = 40 + i * 20
        draw.line((30, y, 370, y), fill=40, width=2)

    return image


def test_white_page_is_blank():
    assert assess_image(page_image()) == BLANK


def test_written_page_is_ok():
    assert assess_image(page_image(lines=15)) == OK


def test_page_with_large_black_region_is_mostly_dark():
    # e.g. 101018: a scan with a large black region
    assert assess_image(page_image(black_share=0.5, lines=5)) == MOSTLY_DARK


def test_small_black_margin_is_ok():
    assert assess_image(page_image(black_share=0.05, lines=15)) == OK


def test_assess_page_renders_pdf_page():
    with pymupdf.open() as document:
        page = document.new_page(width=612, height=792)

        for i in range(20):
            page.insert_text((72, 100 + i * 30), "My dog likes to run in the park.", fontsize=16)

        assert assess_page(page) == OK
        assert assess_page(document.new_page(width=612, height=792)) == BLANK


# handwriting ink and repeated pages

from io import BytesIO

import numpy as np

from processor.page_quality import (
    duplicate_pages,
    handwriting_ink,
    measure_png,
    thumbnail,
)


def lined_page(words=0, seed=0):
    """A form page with full-width printed lines and `words` short strokes."""
    image = Image.new("L", (1700, 2200), 255)
    draw = ImageDraw.Draw(image)

    for y in range(300, 2100, 90):
        draw.line((100, y, 1600, y), fill=0, width=4)

    rng = np.random.default_rng(seed)

    for _ in range(words):
        x, y = int(rng.integers(120, 1500)), int(rng.integers(320, 2050))
        draw.line((x, y, x + 20, y - 50), fill=30, width=6)
        draw.line((x + 20, y - 50, x + 45, y), fill=30, width=6)

    return image


def test_printed_lines_are_not_handwriting():
    assert handwriting_ink(lined_page()) < 0.001


def test_handwriting_ink_grows_with_writing():
    assert handwriting_ink(lined_page(words=40)) < handwriting_ink(lined_page(words=200))


def test_same_scan_is_a_duplicate_and_different_pages_are_not():
    page = thumbnail(lined_page(words=120, seed=1))
    same = thumbnail(lined_page(words=120, seed=1))
    other = thumbnail(lined_page(words=120, seed=2))

    assert duplicate_pages([page, other, same]) == [[1, 3]]


def test_ignored_and_flat_pages_are_never_duplicates():
    blank = thumbnail(Image.new("L", (1700, 2200), 255))
    page = thumbnail(lined_page(words=50))

    assert duplicate_pages([blank, blank, None, None, page]) == []


def test_measure_png_returns_all_measures():
    output = BytesIO()
    lined_page(words=100).save(output, format="PNG")

    flag, ink, thumb = measure_png(output.getvalue())

    assert flag == OK
    assert ink > 0
    assert thumb.shape == (62, 48)
