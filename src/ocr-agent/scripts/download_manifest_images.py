"""Download the page images referenced by an evaluation manifest."""

import argparse
import csv
import json
import subprocess
import tempfile
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from PIL import Image


def download_images(manifest_path, bucket_uri, output_dir):
    if not bucket_uri.startswith("gs://"):
        raise ValueError("Expected a gs:// bucket URI")
    output_dir = Path(output_dir).resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    images = {}
    with Path(manifest_path).open(encoding="utf-8-sig", newline="") as file:
        for row in csv.DictReader(file):
            if row["student_data_match_status"] != "matched" or not row["verbatim_text"].strip():
                continue
            paths = json.loads(row["rendered_page_paths"])
            if not isinstance(paths, list) or not paths:
                raise ValueError("Invalid rendered_page_paths")
            if len(paths) != int(row["number_of_rendered_pages"]):
                raise ValueError("Page count mismatch")
            for relative in paths:
                if not isinstance(relative, str) or not relative or Path(relative).is_absolute():
                    raise ValueError("Expected a relative image path")
                destination = (output_dir / relative).resolve()
                if not destination.is_relative_to(output_dir):
                    raise ValueError("Image path outside output directory")
                images[destination] = f"{bucket_uri.rstrip('/')}/{relative}"

    def download(destination, uri):
        if destination.is_file():
            try:
                with Image.open(destination) as image:
                    image.verify()
                return
            except (OSError, ValueError):
                pass
        destination.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=destination.parent, suffix=".part", delete=False) as file:
            temporary = Path(file.name)
        try:
            subprocess.run(
                ["gcloud", "storage", "cp", uri, str(temporary)],
                check=True, stdout=subprocess.DEVNULL,
            )
            with Image.open(temporary) as image:
                image.verify()
            temporary.replace(destination)
        finally:
            temporary.unlink(missing_ok=True)

    with ThreadPoolExecutor(max_workers=4) as executor:
        futures = [executor.submit(download, destination, uri) for destination, uri in images.items()]
        try:
            for count, future in enumerate(as_completed(futures), start=1):
                future.result()
                print(f"Images ready: {count}/{len(images)}", flush=True)
        except Exception:
            for future in futures:
                future.cancel()
            raise


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", required=True)
    parser.add_argument("--bucket", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    download_images(args.manifest, args.bucket, args.output)
