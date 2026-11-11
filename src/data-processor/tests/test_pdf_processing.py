from pathlib import Path

import pytest

from processor.manifest import sha256_file
from processor.pdf_processing import (
    find_compositions,
    front_before_back,
    parse_filename,
)


# parse_filename


@pytest.mark.parametrize(
    ("filename", "instrument"),
    [
        ("101007_Beaver.pdf", "BEAVER"),
        ("101007_beaver.PDF", "BEAVER"),
        ("101007_tewl.pdf", "TEWL"),
        ("101007_Wiat.pdf", "WIAT"),
        ("101007_OneDay.pdf", "ONEDAY"),
        ("101007_Pets.pdf", "PETS"),
    ],
)
def test_parse_filename_is_case_insensitive(filename, instrument):
    parsed = parse_filename(filename)

    assert parsed["student_id"] == "101007"
    assert parsed["instrument"] == instrument


@pytest.mark.parametrize(
    "filename",
    [
        "101007_Unknown.pdf",
        "TEWL_101007.pdf",
        "101007_TEWL.png",
        "101007_TEWL_Middle.pdf",
        "abc_TEWL.pdf",
        "scan_0001.pdf",
    ],
)
def test_parse_filename_rejects_unexpected_names(filename):
    assert parse_filename(filename) is None


@pytest.mark.parametrize(
    ("filename", "side"),
    [
        ("102220_WIAT Front.pdf", "Front"),
        ("102220_WIAT Back.pdf", "Back"),
        ("102220_WIAT_Front.pdf", "Front"),
    ],
)
def test_parse_filename_accepts_space_before_side(filename, side):
    assert parse_filename(filename) == {
        "student_id": "102220",
        "instrument": "WIAT",
        "side": side,
    }


def test_find_compositions_pairs_space_and_underscore_sides(tmp_path):
    touch(tmp_path / "102220_WIAT Front.pdf")
    touch(tmp_path / "102220_WIAT_Back.pdf")

    compositions = find_compositions(tmp_path)

    assert len(compositions) == 1
    assert [f.name for f in compositions[0].files] == [
        "102220_WIAT Front.pdf",
        "102220_WIAT_Back.pdf",
    ]


def test_parse_filename_uses_only_the_file_name():
    parsed = parse_filename(Path("G2 cohort_Grade 2/TEWL/101007_TEWL.pdf"))

    assert parsed == {"student_id": "101007", "instrument": "TEWL", "side": None}


# front_before_back


def test_front_before_back_orders_front_first():
    files = [
        Path("102045_WIAT_Back.pdf"),
        Path("102045_WIAT_Front.pdf"),
    ]

    assert sorted(files, key=front_before_back) == [
        Path("102045_WIAT_Front.pdf"),
        Path("102045_WIAT_Back.pdf"),
    ]


def test_front_before_back_puts_unparseable_last():
    files = [Path("junk.pdf"), Path("102045_WIAT_Back.pdf"), Path("102045_WIAT.pdf")]

    ordered = sorted(files, key=front_before_back)

    assert ordered[0] == Path("102045_WIAT.pdf")
    assert ordered[-1] == Path("junk.pdf")


# find_compositions


def touch(path: Path, data: bytes = b"") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return path


def test_find_compositions_groups_front_and_back(tmp_path):
    touch(tmp_path / "WIAT" / "102045_WIAT_Back.pdf")
    touch(tmp_path / "WIAT" / "102045_WIAT_Front.pdf")
    touch(tmp_path / "TEWL" / "102045_TEWL.pdf")

    compositions = find_compositions(tmp_path)

    assert [(c.student_id, c.instrument) for c in compositions] == [
        ("102045", "TEWL"),
        ("102045", "WIAT"),
    ]
    wiat = compositions[1]
    assert [f.name for f in wiat.files] == [
        "102045_WIAT_Front.pdf",
        "102045_WIAT_Back.pdf",
    ]


def test_find_compositions_merges_instrument_case_variants(tmp_path):
    touch(tmp_path / "a" / "101007_Beaver.pdf")
    touch(tmp_path / "b" / "101007_BEAVER_Back.pdf")

    compositions = find_compositions(tmp_path)

    assert len(compositions) == 1
    assert compositions[0].instrument == "BEAVER"
    assert len(compositions[0].files) == 2


def test_find_compositions_skips_non_pdfs_and_bad_names(tmp_path, capsys):
    touch(tmp_path / "101007_TEWL.pdf")
    touch(tmp_path / "notes.txt")
    touch(tmp_path / "scan_0001.pdf")

    compositions = find_compositions(tmp_path)

    assert len(compositions) == 1
    assert "Could not parse filename: scan_0001.pdf" in capsys.readouterr().out


def test_find_compositions_empty_dir(tmp_path):
    assert find_compositions(tmp_path) == []


# sha256_file


def test_sha256_file_matches_known_digest(tmp_path):
    path = touch(tmp_path / "file.bin", b"abc")

    assert sha256_file(path) == (
        "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"
    )


# numbered pages (e.g. 102153_Beaver_1.pdf, 102153_Beaver_2.pdf)


@pytest.mark.parametrize(("filename", "side"), [("102153_Beaver_1.pdf", "1"), ("102153_Beaver_2.pdf", "2")])
def test_parse_filename_accepts_page_numbers(filename, side):
    assert parse_filename(filename) == {
        "student_id": "102153",
        "instrument": "BEAVER",
        "side": side,
    }


def test_front_before_back_sorts_page_numbers_numerically():
    files = [Path(f"102153_Beaver_{n}.pdf") for n in (10, 2, 1)]

    assert [f.name for f in sorted(files, key=front_before_back)] == [
        "102153_Beaver_1.pdf",
        "102153_Beaver_2.pdf",
        "102153_Beaver_10.pdf",
    ]


def test_find_compositions_groups_numbered_pages(tmp_path):
    touch(tmp_path / "Beaver" / "102153_Beaver_2.pdf")
    touch(tmp_path / "Beaver" / "102153_Beaver_1.pdf")

    compositions = find_compositions(tmp_path)

    assert len(compositions) == 1
    assert (compositions[0].student_id, compositions[0].instrument) == ("102153", "BEAVER")
    assert [f.name for f in compositions[0].files] == [
        "102153_Beaver_1.pdf",
        "102153_Beaver_2.pdf",
    ]


def test_tester_translation_is_still_skipped():
    assert parse_filename("103027_TEWL_tester_translation.pdf") is None


# render_composition


def make_pdf(path: Path, pages: int) -> Path:
    import pymupdf

    document = pymupdf.open()
    for number in range(pages):
        document.new_page(width=200, height=200).insert_text((20, 100), f"page {number}")
    path.parent.mkdir(parents=True, exist_ok=True)
    document.save(path)
    document.close()
    return path


def test_render_composition_writes_each_page_once(tmp_path, monkeypatch):
    from PIL import Image

    from processor.pdf_processing import Composition, render_composition

    front = make_pdf(tmp_path / "in" / "101007_WIAT_Front.pdf", 2)
    back = make_pdf(tmp_path / "in" / "101007_WIAT_Back.pdf", 1)
    composition = Composition("101007", "WIAT", [front, back])

    writes = []
    real_write = Path.write_bytes
    monkeypatch.setattr(
        Path, "write_bytes", lambda self, data: writes.append(self.name) or real_write(self, data)
    )

    pages = render_composition(composition, tmp_path / "out", dpi=50)

    assert [p.name for p in pages] == [
        "101007_WIAT_page_001.png",
        "101007_WIAT_page_002.png",
        "101007_WIAT_page_003.png",
    ]
    assert sorted(writes) == sorted(p.name for p in pages)
    for page in pages:
        with Image.open(page) as image:
            assert (image.format, image.mode) == ("PNG", "RGB")


def test_render_composition_uses_given_bytes(tmp_path):
    from processor.pdf_processing import Composition, render_composition

    source = make_pdf(tmp_path / "in" / "101007_TEWL.pdf", 2)
    data = source.read_bytes()
    source.unlink()  # rendering must not need the file again

    pages = render_composition(
        Composition("101007", "TEWL", [source]), tmp_path / "out", dpi=50, source_bytes=[data]
    )

    assert len(pages) == 2
