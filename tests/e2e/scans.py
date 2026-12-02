"""Synthetic scans for the end-to-end tests. No real student work."""

import io
import random

import fitz
from PIL import Image, ImageDraw

# made-up student ID, not in the study's ID range
STUDENT_ID = "900123"
OTHER_STUDENT_ID = "900456"


def _writing(seed: int, size=(1275, 1650)) -> bytes:
    """Ruled page with pseudo-handwriting strokes, as PNG bytes."""
    rng = random.Random(seed)
    image = Image.new("L", size, 255)
    draw = ImageDraw.Draw(image)

    for y in range(200, size[1] - 60, 60):
        draw.line((60, y, size[0] - 60, y), fill=0, width=2)

    for _ in range(220):
        x, y = rng.randint(80, size[0] - 120), rng.randint(220, size[1] - 100)
        draw.line((x, y, x + 14, y - 32, x + 30, y), fill=30, width=4)

    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def labeled_scan(student_id: str = STUDENT_ID, pages: int = 1) -> bytes:
    """PDF of written pages with a printed ID label at the top, like the
    Kindergarten/Grade 1 forms."""
    document = fitz.open()

    for number in range(pages):
        page = document.new_page(width=612, height=792)
        page.insert_image(page.rect, stream=_writing(seed=number))
        page.draw_rect(fitz.Rect(200, 20, 420, 85), color=(1, 1, 1), fill=(1, 1, 1))
        page.insert_text((215, 40), student_id, fontsize=12, fontname="helv")
        page.insert_text((215, 56), "E2E School [G1] Test", fontsize=10)
        page.insert_text((215, 72), "Synthetic Writing Sample", fontsize=10)

    data = document.tobytes()
    document.close()
    return data


def blank_scan() -> bytes:
    """One empty white page, as PNG bytes."""
    buffer = io.BytesIO()
    Image.new("L", (1275, 1650), 255).save(buffer, format="PNG")
    return buffer.getvalue()
