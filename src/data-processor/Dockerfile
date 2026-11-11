FROM python:3.13-slim

COPY --from=ghcr.io/astral-sh/uv:0.12.10 /uv /uvx /bin/

ENV UV_PYTHON_DOWNLOADS=0
ENV UV_LINK_MODE=copy
ENV PYTHONUNBUFFERED=1
ENV PYTHONPATH=/workspace/src/data-processor:/workspace/src

WORKDIR /workspace

RUN apt-get update \
    && apt-get install -y --no-install-recommends tesseract-ocr \
    && rm -rf /var/lib/apt/lists/*

COPY pyproject.toml uv.lock README.md ./

COPY src/data-processor/pyproject.toml \
     src/data-processor/pyproject.toml

COPY src/data-processor/processor \
     src/data-processor/processor

COPY src/shared \
     src/shared

RUN uv sync --frozen --package data-processor --no-dev

# Takes --input/--output/--student-data paths: local folders with
# docker-compose, or Cloud Storage FUSE mounts on Cloud Run (deploy_job.sh).
# processor.gcs_pipeline (download/upload via env vars) remains available
# by overriding the command.
ENTRYPOINT ["uv", "run", "--no-sync", "--package", "data-processor", "python", "-m", "processor.main"]