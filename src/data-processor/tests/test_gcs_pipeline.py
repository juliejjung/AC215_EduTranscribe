from pathlib import Path

import pytest

from processor import gcs_pipeline
from processor.gcs_pipeline import (
    download_gcs_file,
    download_gcs_prefix,
    split_gcs_uri,
    upload_directory,
)


# Minimal in-memory stand-ins for google.cloud.storage objects
class FakeBlob:
    def __init__(self, bucket, name, data=b""):
        self.bucket = bucket
        self.name = name
        self.data = data

    def download_to_filename(self, filename):
        Path(filename).write_bytes(self.data)

    def upload_from_filename(self, filename, content_type=None):
        self.data = Path(filename).read_bytes()
        self.content_type = content_type
        self.bucket.objects[self.name] = self


class FakeBucket:
    def __init__(self, name, objects=None):
        self.name = name
        self.objects = {}
        for object_name, data in (objects or {}).items():
            self.objects[object_name] = FakeBlob(self, object_name, data)

    def list_blobs(self, prefix=""):
        return [
            blob
            for name, blob in sorted(self.objects.items())
            if name.startswith(prefix)
        ]

    def blob(self, name):
        return self.objects.get(name) or FakeBlob(self, name)


class FakeClient:
    def __init__(self, buckets=None):
        self.buckets = buckets or {}

    def bucket(self, name):
        return self.buckets.setdefault(name, FakeBucket(name))


# split_gcs_uri


def test_split_gcs_uri_with_object_path():
    assert split_gcs_uri("gs://my-bucket/a/b.pdf") == ("my-bucket", "a/b.pdf")


def test_split_gcs_uri_bucket_only():
    assert split_gcs_uri("gs://my-bucket/") == ("my-bucket", "")
    assert split_gcs_uri("gs://my-bucket") == ("my-bucket", "")


def test_split_gcs_uri_rejects_non_gcs_uri():
    with pytest.raises(ValueError, match="gs://"):
        split_gcs_uri("s3://my-bucket/file.pdf")


def test_split_gcs_uri_rejects_missing_bucket():
    with pytest.raises(ValueError, match="Missing bucket"):
        split_gcs_uri("gs:///file.pdf")


# download_gcs_prefix


def test_download_prefix_only_downloads_pdfs(tmp_path):
    client = FakeClient(
        {
            "raw": FakeBucket(
                "raw",
                {
                    "G2 cohort_Grade 2/TEWL/101007_TEWL.pdf": b"pdf1",
                    "G2 cohort_Grade 2/Beaver/101007_Beaver.PDF": b"pdf2",
                    "combined_data.xlsx": b"xlsx",
                    "notes.txt": b"txt",
                },
            )
        }
    )

    count = download_gcs_prefix(client, "gs://raw/", tmp_path)

    assert count == 2
    assert (tmp_path / "G2 cohort_Grade 2/TEWL/101007_TEWL.pdf").read_bytes() == b"pdf1"
    assert (tmp_path / "G2 cohort_Grade 2/Beaver/101007_Beaver.PDF").exists()
    assert not (tmp_path / "combined_data.xlsx").exists()
    assert not (tmp_path / "notes.txt").exists()


def test_download_prefix_strips_prefix_from_local_paths(tmp_path):
    client = FakeClient(
        {
            "raw": FakeBucket(
                "raw",
                {
                    "input/Kindergarten cohort_Grade 1/WIAT/scan.pdf": b"a",
                    "other/ignored.pdf": b"b",
                },
            )
        }
    )

    count = download_gcs_prefix(client, "gs://raw/input", tmp_path)

    assert count == 1
    assert (tmp_path / "Kindergarten cohort_Grade 1/WIAT/scan.pdf").exists()
    assert not (tmp_path / "other").exists()


def test_download_prefix_does_not_match_sibling_prefix(tmp_path):
    # "input" must not match "input-old/..."
    client = FakeClient(
        {"raw": FakeBucket("raw", {"input-old/x.pdf": b"x", "input/y.pdf": b"y"})}
    )

    count = download_gcs_prefix(client, "gs://raw/input/", tmp_path)

    assert count == 1
    assert (tmp_path / "y.pdf").exists()


# download_gcs_file


def test_download_gcs_file_creates_parent_dirs(tmp_path):
    client = FakeClient({"raw": FakeBucket("raw", {"combined_data.xlsx": b"xlsx"})})
    destination = tmp_path / "metadata" / "combined_data.xlsx"

    download_gcs_file(client, "gs://raw/combined_data.xlsx", destination)

    assert destination.read_bytes() == b"xlsx"


# upload_directory


def test_upload_directory_preserves_structure_and_prefix(tmp_path):
    (tmp_path / "reports").mkdir()
    (tmp_path / "reports" / "quality_report.json").write_text("{}")
    (tmp_path / "images" / "101007_TEWL").mkdir(parents=True)
    (tmp_path / "images" / "101007_TEWL" / "page_001.png").write_bytes(b"png")

    client = FakeClient()
    count = upload_directory(client, tmp_path, "gs://processed/out/")

    objects = client.bucket("processed").objects
    assert count == 2
    assert set(objects) == {
        "out/reports/quality_report.json",
        "out/images/101007_TEWL/page_001.png",
    }
    assert objects["out/images/101007_TEWL/page_001.png"].content_type == "image/png"
    assert objects["out/reports/quality_report.json"].content_type == "application/json"


def test_upload_directory_to_bucket_root(tmp_path):
    (tmp_path / "a.csv").write_text("x")

    client = FakeClient()
    upload_directory(client, tmp_path, "gs://processed/")

    assert set(client.bucket("processed").objects) == {"a.csv"}


# main


def test_main_runs_all_cohorts_and_uploads(monkeypatch):
    monkeypatch.setenv("GCS_INPUT_URI", "gs://raw/")
    monkeypatch.setenv("GCS_METADATA_URI", "gs://raw/combined_data.xlsx")
    monkeypatch.setenv("GCS_OUTPUT_URI", "gs://processed/")

    calls = {}

    monkeypatch.setattr(gcs_pipeline.storage, "Client", lambda: "client")
    monkeypatch.setattr(
        gcs_pipeline,
        "download_gcs_prefix",
        lambda client, gcs_uri, local_dir: calls.setdefault("prefix", (gcs_uri, local_dir)),
    )
    monkeypatch.setattr(
        gcs_pipeline,
        "download_gcs_file",
        lambda client, gcs_uri, local_path: calls.setdefault("file", (gcs_uri, local_path)),
    )

    def fake_run_all_cohorts(**kwargs):
        calls["run"] = kwargs
        # simulate pipeline output so upload has something to send
        kwargs["output_dir"].mkdir(parents=True)
        (kwargs["output_dir"] / "done.txt").write_text("ok")

    monkeypatch.setattr(gcs_pipeline, "run_all_cohorts", fake_run_all_cohorts)
    monkeypatch.setattr(
        gcs_pipeline,
        "upload_directory",
        lambda client, local_dir, gcs_uri: calls.setdefault(
            "upload", (gcs_uri, sorted(p.name for p in local_dir.iterdir()))
        ),
    )

    gcs_pipeline.main()

    assert calls["prefix"][0] == "gs://raw/"
    assert calls["file"][0] == "gs://raw/combined_data.xlsx"
    assert calls["run"]["input_dir"] == calls["prefix"][1]
    assert calls["run"]["student_data_path"] == calls["file"][1]
    assert calls["run"]["source_uri_prefix"] == "gs://raw/"
    assert calls["run"]["output_uri_prefix"] == "gs://processed/"
    assert calls["upload"] == ("gs://processed/", ["done.txt"])


@pytest.mark.parametrize(
    "missing",
    ["GCS_INPUT_URI", "GCS_METADATA_URI", "GCS_OUTPUT_URI"],
)
def test_main_requires_env_vars(monkeypatch, missing):
    for name in ["GCS_INPUT_URI", "GCS_METADATA_URI", "GCS_OUTPUT_URI"]:
        monkeypatch.setenv(name, "gs://bucket/")
    monkeypatch.delenv(missing)

    with pytest.raises(KeyError, match=missing):
        gcs_pipeline.main()
