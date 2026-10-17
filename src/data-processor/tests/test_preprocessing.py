from pathlib import Path
from processor.pdf_processing import parse_filename


# Test parsing of a single PDF filename
def test_single_pdf_filename():
    parsed = parse_filename(
        Path("101008_WIAT.pdf")
    )

    assert parsed == {
        "student_id": "101008",
        "instrument": "WIAT",
        "side": None,
    }


# Test parsing of a PDF filename with a side indicator (Front)
def test_front_filename():
    parsed = parse_filename(
        Path("102045_WIAT_Front.pdf")
    )

    assert parsed == {
        "student_id": "102045",
        "instrument": "WIAT",
        "side": "Front",
    }


# Test parsing of a PDF filename with a side indicator (Back)
def test_back_filename():
    parsed = parse_filename(
        Path("102045_WIAT_Back.pdf")
    )

    assert parsed == {
        "student_id": "102045",
        "instrument": "WIAT",
        "side": "Back",
    }