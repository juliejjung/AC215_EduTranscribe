# LLM-based Handwriting OCR Agent

## Overview
This module provides handwriting transcription and evaluation
for the AC215 Young Learners' Writing Assessment project.

## Features
- Single-page and multi-page OCR
- Hosted multimodal LLM integration
- Verbatim and adult-readable transcription
- Structured JSON outputs
- Optional memory/retrieval context
- CER/WER evaluation
- Batch experiment tracking
- Integration with the Data Processor manifest
- FastAPI OCR service with single-page and multi-page endpoints
- Local mock OCR integration with the backend

## Project Structure
- app/ocr_agent.py: OCR inference
- app/prompts.py: OCR prompts
- app/schemas.py: Structured outputs
- app/evaluate.py: CER/WER evaluation
- app/manifest_adapter.py: Data Processor integration
- app/run_experiment.py: Batch evaluation
- app/run_pipeline.py: CLI pipeline
- app/service.py: FastAPI HTTP service
- tests/: Automated tests
- tests/test_service.py: OCR service API tests

## Local Setup

From the repository root:

```bash
uv sync --package ocr-agent
cd src/ocr-agent
uv run python -m pytest tests/ -v
```

## Running the OCR Service

Start the local OCR service in mock mode:

```bash
cd src/ocr-agent
OCR_MODE=mock uv run uvicorn app.api:app --host 127.0.0.1 --port 8001
```

## Docker

From the repository root:

```bash
docker build -f src/ocr-agent/Dockerfile -t ac215-ocr:ms2 .
docker run --rm ac215-ocr:ms2
```

To run tests inside Docker:

```bash
docker run --rm ac215-ocr:ms2 \
  uv run --no-sync python -m pytest tests/ -v
```

## Pipeline Usage

The pipeline supports three modes:

- validate: Validate the manifest and image paths
- mock: Run an end-to-end pipeline with synthetic OCR output
- live: Call the hosted LLM API

Use:

```bash
uv run python -m app.run_pipeline --help
```

The input manifest follows the Data Processor format,
including record_id, rendered_page_paths, verbatim_text,
and preprocessing_version.

## Current Status

- Automated OCR tests: passing
- Real preprocessed image and manifest loading: validated
- Synthetic mock pipeline: working
- FastAPI OCR service: running locally
- Backend-to-OCR integration: successfully tested
- SQLite result persistence: verified
- Live LLM inference: pending valid API configuration and data-processing authorization

Mock evaluation metrics do not represent real OCR accuracy.
Full Docker Compose integration has not yet been verified.

## Data Privacy

Student images, ground-truth transcriptions, API credentials,
and individual prediction logs must not be committed to GitHub.
They must remain in approved restricted storage locations.
