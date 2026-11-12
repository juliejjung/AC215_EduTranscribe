from __future__ import annotations

import logging
import mimetypes
import os
import tempfile
from pathlib import Path

from google.cloud import storage
from .main import run_all_cohorts


# set up logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


# Split a GCS URI into bucket and object path
# uri - GCS URI
# returns - tuple of (bucket_name, object_path)
def split_gcs_uri(uri: str) -> tuple[str, str]:
    # validate URI format
    if not uri.startswith("gs://"):
        raise ValueError(f"Expected a gs:// URI, received: {uri}")

    # remove prefix and split into bucket and object path
    value = uri.removeprefix("gs://")
    bucket_name, _, object_path = value.partition("/")

    # validate bucket name
    if not bucket_name:
        raise ValueError(f"Missing bucket name in URI: {uri}")

    return bucket_name, object_path


# Download all objects under GCS prefix to local directory
# client - GCS client
# gcs_uri - GCS URI prefix
# local_dir - local directory to download files to
# returns - number of files downloaded
def download_gcs_prefix(
    client: storage.Client,
    gcs_uri: str,
    local_dir: Path,
) -> int:
    # split GCS URI into bucket and prefix
    bucket_name, prefix = split_gcs_uri(gcs_uri)
    prefix = prefix.strip("/")

    if prefix:
        prefix = f"{prefix}/"

    # get bucket and list blobs under prefix
    bucket = client.bucket(bucket_name)
    downloaded = 0

    # iterate over blobs and download to local directory
    for blob in bucket.list_blobs(prefix=prefix):
        if not blob.name.lower().endswith(".pdf"):
                    continue
        
        if prefix:
            relative_path = blob.name.removeprefix(prefix)
        else:
            relative_path = blob.name

        # create local directory and download blob to file
        destination = local_dir / relative_path
        destination.parent.mkdir(
            parents=True,
            exist_ok=True,
        )

        blob.download_to_filename(str(destination))
        downloaded += 1

    # log number of files downloaded
    logger.info(
        "Downloaded %s files from %s",
        downloaded,
        gcs_uri,
    )

    return downloaded


# Download single GCS object to local file
# client - GCS client
# gcs_uri - GCS URI of object to download
# local_path - local file path to download to
def download_gcs_file(
    client: storage.Client,
    gcs_uri: str,
    local_path: Path,
) -> None:
    # split GCS URI into bucket and object name
    bucket_name, object_name = split_gcs_uri(gcs_uri)

    bucket = client.bucket(bucket_name)
    blob = bucket.blob(object_name)

    # create local directory and download blob to file
    local_path.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    # download blob to local file
    blob.download_to_filename(str(local_path))

    # log download completion
    logger.info(
        "Downloaded %s to %s",
        gcs_uri,
        local_path,
    )


# Upload local directory recursively to GCS
# client - GCS client
# local_dir - local directory to upload
# gcs_uri - GCS URI prefix to upload to
# returns - number of files uploaded
def upload_directory(
    client: storage.Client,
    local_dir: Path,
    gcs_uri: str,
) -> int:
    # split GCS URI into bucket and prefix
    bucket_name, prefix = split_gcs_uri(gcs_uri)
    prefix = prefix.rstrip("/")

    # get bucket and upload files recursively
    bucket = client.bucket(bucket_name)
    uploaded = 0

    # iterate over local files and upload to GCS
    for local_path in local_dir.rglob("*"):
        if not local_path.is_file():
            continue

        # compute relative path and object name for GCS
        relative_path = local_path.relative_to(local_dir)
        object_name = str(relative_path).replace("\\", "/")

        # prepend prefix to object name
        if prefix:
            object_name = f"{prefix}/{object_name}"

        # guess content type
        content_type, _ = mimetypes.guess_type(
            str(local_path)
        )

        # upload file to GCS
        blob = bucket.blob(object_name)
        blob.upload_from_filename(
            str(local_path),
            content_type=content_type,
        )

        uploaded += 1

    # log number of files uploaded
    logger.info(
        "Uploaded %s files to %s",
        uploaded,
        gcs_uri,
    )

    return uploaded


def main() -> None:
    # read GCS URIs from environment variables
    input_uri = os.environ["GCS_INPUT_URI"]
    metadata_uri = os.environ["GCS_METADATA_URI"]
    output_uri = os.environ["GCS_OUTPUT_URI"]

    # create GCS client
    client = storage.Client()

    # create temp directory for processing
    with tempfile.TemporaryDirectory(
        prefix="preprocessing-"
    ) as temporary_directory:
        temporary_dir = Path(temporary_directory)

        # create local directories for input, metadata, output
        local_input_dir = temporary_dir / "input"
        local_metadata_path = (
            temporary_dir
            / "metadata"
            / "combined_data.xlsx"
        )
        local_output_dir = temporary_dir / "output"

        # download input files and metadata from GCS to local directories
        download_gcs_prefix(
            client=client,
            gcs_uri=input_uri,
            local_dir=local_input_dir,
        )

        # download metadata file from GCS to local path
        download_gcs_file(
            client=client,
            gcs_uri=metadata_uri,
            local_path=local_metadata_path,
        )

        # run preprocessing for every configured cohort (prepares the
        # multi-student scans for Kindergarten/Grade 3 before processing)
        run_all_cohorts(
            input_dir=local_input_dir,
            output_dir=local_output_dir,
            student_data_path=local_metadata_path,
            source_uri_prefix=input_uri,
            output_uri_prefix=output_uri,
        )

        # upload processed output files from local directory to GCS
        upload_directory(
            client=client,
            local_dir=local_output_dir,
            gcs_uri=output_uri,
        )

    logger.info("Cloud Run preprocessing completed successfully.")


if __name__ == "__main__":
    main()