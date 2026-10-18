
import csv
import json
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont


def create_demo_data():
    base = Path("samples/demo_processed")
    pages_dir = base / "pages"
    reports_dir = base / "reports"

    pages_dir.mkdir(parents=True, exist_ok=True)
    reports_dir.mkdir(parents=True, exist_ok=True)

    # Synthetic examples, not real student data
    texts = [
        "I lik my dog",
        "We went to the prak"
    ]

    font = ImageFont.load_default(size=40)

    for i, text in enumerate(texts, start=1):
        image = Image.new("RGB", (800, 200), "white")
        draw = ImageDraw.Draw(image)

        draw.text((40, 70), text, fill="black", font=font)

        image.save(pages_dir / f"page{i}.png")

    # Follow Julie's manifest format
    record = {
        "record_id": "demo_001",
        "student_id": "demo",
        "instrument": "DEMO",
        "rendered_page_paths": json.dumps([
            "pages/page1.png",
            "pages/page2.png"
        ]),
        "number_of_rendered_pages": 2,
        "student_data_match_status": "matched",
        "verbatim_text": " ".join(texts),
        "adult_translation_text":
            "I like my dog. We went to the park.",
        "preprocessing_version": "pdf-render-v1.0",
    }

    manifest_path = reports_dir / "agent_input_manifest.csv"

    with manifest_path.open(
        "w", newline="", encoding="utf-8"
    ) as file:
        writer = csv.DictWriter(
            file, fieldnames=record.keys()
        )
        writer.writeheader()
        writer.writerow(record)

    print("Demo data generated successfully!")
    print(f"Manifest: {manifest_path}")
    print(f"Images: {pages_dir}")


if __name__ == "__main__":
    create_demo_data()
