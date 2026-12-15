import csv
import json
import subprocess

import pytest
from PIL import Image

from scripts.download_manifest_images import download_images


def write_manifest(path, page):
    row = {
        "student_data_match_status": "matched",
        "verbatim_text": "Synthetic",
        "rendered_page_paths": json.dumps([page]),
        "number_of_rendered_pages": "1",
    }
    with path.open("w", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=row)
        writer.writeheader()
        writer.writerow(row)


@pytest.mark.parametrize("page", ["../escape.png", "/absolute.png"])
def test_rejects_unsafe_download_paths_before_gcloud(tmp_path, monkeypatch, page):
    manifest = tmp_path / "manifest.csv"
    write_manifest(manifest, page)
    calls = []
    monkeypatch.setattr(subprocess, "run", lambda *args, **kwargs: calls.append(args))
    with pytest.raises(ValueError):
        download_images(manifest, "gs://synthetic", tmp_path / "images")
    assert calls == []


def test_failed_download_can_be_retried_without_using_partial_file(tmp_path, monkeypatch):
    manifest = tmp_path / "manifest.csv"
    write_manifest(manifest, "pages/one.png")
    attempts = []

    def fake_gcloud(command, **kwargs):
        from pathlib import Path

        attempts.append(command)
        Image.new("RGB", (10, 10), "white").save(Path(command[-1]), format="PNG")
        if len(attempts) == 1:
            raise subprocess.CalledProcessError(1, command)

    monkeypatch.setattr(subprocess, "run", fake_gcloud)
    images = tmp_path / "images"
    with pytest.raises(subprocess.CalledProcessError):
        download_images(manifest, "gs://synthetic", images)
    assert not (images / "pages/one.png").exists()
    assert not list(images.rglob("*.part"))
    download_images(manifest, "gs://synthetic", images)
    download_images(manifest, "gs://synthetic", images)
    assert len(attempts) == 2
    (images / "pages/one.png").write_bytes(b"corrupt-image")
    download_images(manifest, "gs://synthetic", images)
    assert len(attempts) == 3
    with Image.open(images / "pages/one.png") as image:
        image.verify()
