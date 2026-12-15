
import csv
import json
import pytest

from PIL import Image

from app.manifest_adapter import load_manifest


@pytest.mark.parametrize("adult_reference", [None, "", "I like my dog"])
def test_load_manifest(tmp_path, adult_reference):

    # Create synthetic preprocessing output
    output_dir = tmp_path / "processed"
    pages_dir = output_dir / "pages"
    pages_dir.mkdir(parents=True)

    # Create two synthetic pages
    for name in ["page1.png", "page2.png"]:
        image = Image.new("RGB", (100, 100), "white")
        image.save(pages_dir / name)

    # Create a fake manifest matching Julie's schema
    manifest_path = tmp_path / "agent_input_manifest.csv"

    row = {
        "record_id": "demo_001",
        "rendered_page_paths": json.dumps([
            "pages/page1.png",
            "pages/page2.png"
        ]),
        "number_of_rendered_pages": 2,
        "student_data_match_status": "matched",
        "verbatim_text": "I lik my dog",
        "preprocessing_version": "pdf-render-v1.0",
    }
    if adult_reference is not None:
        row["adult_translation_text"] = adult_reference

    with manifest_path.open("w", newline="") as file:
        writer = csv.DictWriter(
            file,
            fieldnames=row.keys()
        )
        writer.writeheader()
        writer.writerow(row)

    # Test your adapter
    samples = load_manifest(
        manifest_path=str(manifest_path),
        output_dir=str(output_dir)
    )

    assert len(samples) == 1
    assert samples[0].record_id == "demo_001"
    assert len(samples[0].image_paths) == 2
    assert samples[0].verbatim_text == "I lik my dog"
    assert samples[0].adult_translation_text == (adult_reference or None)

    assert samples[0].image_paths[0].name == "page1.png"
    assert samples[0].image_paths[1].name == "page2.png"
