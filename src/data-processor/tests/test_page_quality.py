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
