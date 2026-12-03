# EduTranscribe: Testing

This document explains how EduTranscribe is tested, what the tests cover, and how to run them locally and in CI. For the application design, see [Application Design](application_design.md).

## Testing strategy

| Level | What it covers | Where |
| --- | --- | --- |
| Unit | Single functions and modules: scan checks, OCR prompt and parsing, review-priority features, text comparison, data preprocessing, display helpers | `src/*/tests/` |
| Integration | Several components together without Docker: FastAPI routes through `TestClient` with a temporary SQLite database and mock OCR, database migrations, Streamlit pages through `streamlit.testing` with a mock API client | [backend tests](../../src/backend/tests/), [frontend tests](../../src/frontend/tests/) |
| System (end-to-end) | Real user flows against the running containers: the API tests upload, check, transcribe and review a scan over HTTP; the browser tests use Playwright and Chromium to upload a scan in the Streamlit app, run OCR and save a review | [tests/e2e](../../tests/e2e/) |

Principles the tests follow:

- **No real student data.** All test data is synthetic. The end-to-end tests generate their own scans with made-up student IDs ([scans.py](../../tests/e2e/scans.py)), and the frontend uses fictional students in [mock_data](../../src/frontend/mock_data/).
- **No paid or external calls.** OCR and chat run in mock mode, and tests that touch the LLM client replace it with a fake. Tests check that mock mode never calls the provider.
- **Isolated state.** Each backend test uses a temporary database and folders. The end-to-end stack runs under its own Compose project, ports and volumes, so it never touches the app you run day to day.

**Tools:** pytest, pytest-cov (coverage), FastAPI `TestClient`, `streamlit.testing` (`AppTest`), Playwright with pytest-playwright (Chromium), ruff and pre-commit (linting), GitHub Actions (CI).

## Current results

| Suite | Tests | Notes |
| --- | --- | --- |
| Backend | 95 | 84% statement coverage of `src/backend/app` (minimum required: 50%) |
| Frontend | 96 | |
| OCR agent | 58 | |
| Data processor | 167 | |
| End-to-end | 12 | 9 API, 3 browser |

## Implemented tests

### Backend ([src/backend/tests](../../src/backend/tests/))

| File | Tests | What it checks |
| --- | --- | --- |
| [test_api.py](../../src/backend/tests/test_api.py) | 30 | API routes through `TestClient`: health, mock transcription, invalid and empty images, PDF uploads, manifest endpoints, OCR response mapping and auth headers, uploads saved as PNG pages, rejected and forced uploads, cleanup after a failed save, and upload → transcribe → review |
| [test_upload_checks.py](../../src/backend/tests/test_upload_checks.py) | 22 | Scan checks: blank, mostly dark, tiny and duplicate pages; student ID label matching; failed checks block OCR unless forced; the checklist shown to teachers |
| [test_ocr_history.py](../../src/backend/tests/test_ocr_history.py) | 7 | OCR run history: several runs per document, failed runs, teacher reviews kept separate from the AI prediction, rollback when saving a run fails |
| [test_review_priority.py](../../src/backend/tests/test_review_priority.py) | 8 | Review priority is scored from real OCR features, survives a restart, is not scored for incomplete results, and a failed new run keeps the old score |
| [test_document_chat.py](../../src/backend/tests/test_document_chat.py) | 4 | Chat history persists across restarts, separate conversations stay separate, duplicate and concurrent requests are handled, failures and context limits |
| [test_teacher_memory.py](../../src/backend/tests/test_teacher_memory.py) | 4 | Saved teacher feedback: persistence, which feedback is selected, and exactly what reaches the OCR request |
| [test_selected_memory_policy.py](../../src/backend/tests/test_selected_memory_policy.py) | 1 | Reviews and chat still work with OCR retrieval turned off |
| [test_team_migrations.py](../../src/backend/tests/test_team_migrations.py) | 2 | The Alembic chain upgrades fresh and older databases without losing rows, and downgrades safely |
| [test_db_schema.py](../../src/backend/tests/test_db_schema.py) | 3 | Database schema settings are validated and never fall back to the wrong schema or to SQLite |

### Frontend ([src/frontend/tests](../../src/frontend/tests/))

| File | Tests | What it checks |
| --- | --- | --- |
| [test_pages.py](../../src/frontend/tests/test_pages.py) | 22 | Streamlit pages run with `AppTest`: dashboard search, previews and navigation; in Writing Review, saving, Previous/Next, Save and Next, the unsaved-changes dialog, Back to Dashboard, and keeping edits when a save fails |
| [test_upload_page.py](../../src/frontend/tests/test_upload_page.py) | 16 | Upload Scan: navigation, required fields, student ID validation, the checklist, saving a failed scan anyway, opening a saved scan in Writing Review, backend errors, and mock mode |
| [test_api_client.py](../../src/frontend/tests/test_api_client.py) | 22 | HTTP client: successful requests, timeouts, connection and HTTP errors, invalid responses, Google ID-token auth, uploads, and never logging review text |
| [test_mock_client.py](../../src/frontend/tests/test_mock_client.py) | 10 | Mock client returns valid synthetic submissions, page images and reviews |
| [test_display.py](../../src/frontend/tests/test_display.py) | 10 | Display helpers: truncation, search matching, thumbnails, writing tasks and review-priority labels |
| [test_review_priority.py](../../src/frontend/tests/test_review_priority.py) | 8 | Priority display matches synthetic reference vectors and ignores teacher edits and pending OCR |
| [test_text_comparison.py](../../src/frontend/tests/test_text_comparison.py) | 6 | Word-level comparison: identical text, replaced, added and deleted words |
| [test_document_chat_client.py](../../src/frontend/tests/test_document_chat_client.py), [test_document_chat_ui.py](../../src/frontend/tests/test_document_chat_ui.py) | 2 | Chat client keeps request IDs and rejects invalid responses; chat UI reloads history per document |

### OCR agent ([src/ocr-agent/tests](../../src/ocr-agent/tests/))

| File | Tests | What it checks |
| --- | --- | --- |
| [test_service.py](../../src/ocr-agent/tests/test_service.py), [test_api_mock.py](../../src/ocr-agent/tests/test_api_mock.py), [test_composition.py](../../src/ocr-agent/tests/test_composition.py) | 6 | Service endpoints: health, single and multi-page OCR, invalid images, and mock mode never calling the LLM |
| [test_app_prompt_version.py](../../src/ocr-agent/tests/test_app_prompt_version.py), [test_pipeline_prompt.py](../../src/ocr-agent/tests/test_pipeline_prompt.py) | 5 | The app uses the selected prompt and reports which prompt actually ran |
| [test_document_chat_service.py](../../src/ocr-agent/tests/test_document_chat_service.py) | 2 | Chat rejects injected roles and reference columns; disabled and mock chat make no provider calls |
| [test_evaluate.py](../../src/ocr-agent/tests/test_evaluate.py), [test_spacing_metrics.py](../../src/ocr-agent/tests/test_spacing_metrics.py) | 13 | CER/WER evaluation and the spacing-tolerant metrics |
| [test_run_experiment.py](../../src/ocr-agent/tests/test_run_experiment.py), [test_rescore_experiment.py](../../src/ocr-agent/tests/test_rescore_experiment.py), [test_live_experiment.py](../../src/ocr-agent/tests/test_live_experiment.py) | 10 | Experiment runs, checkpoints, rescoring and cost tracking, offline |
| [test_remote_ocr.py](../../src/ocr-agent/tests/test_remote_ocr.py), [test_manifest_adapter.py](../../src/ocr-agent/tests/test_manifest_adapter.py), [test_download_manifest_images.py](../../src/ocr-agent/tests/test_download_manifest_images.py) | 5 | Calling the private Cloud Run service with Google auth, loading the manifest, and safe image downloads |

### Data processor ([src/data-processor/tests](../../src/data-processor/tests/))

| File | Tests | What it checks |
| --- | --- | --- |
| [test_main.py](../../src/data-processor/tests/test_main.py) | 38 | Cohort configuration matches the raw data folders; running all or selected cohorts; CLI options; partial reruns; pruning old runs; review and training reports; parallel output matches sequential |
| [test_prepare_student_pdfs.py](../../src/data-processor/tests/test_prepare_student_pdfs.py) | 40 | Reading student ID boxes per cohort and sending unreadable pages to review |
| [test_pdf_processing.py](../../src/data-processor/tests/test_pdf_processing.py) | 18 | File-name parsing and grouping pages into compositions |
| [test_student_data.py](../../src/data-processor/tests/test_student_data.py) | 15 | Normalizing student IDs and writing tasks, loading student data |
| [test_page_quality.py](../../src/data-processor/tests/test_page_quality.py) | 10 | Blank and mostly dark page detection |
| [test_parallel.py](../../src/data-processor/tests/test_parallel.py) | 4 | Parallel processing keeps input order |

Some functions are parametrized, so pytest reports more test cases than the number of test functions listed here.

### End-to-end ([tests/e2e](../../tests/e2e/))

| File | Tests | What it checks |
| --- | --- | --- |
| [test_api_e2e.py](../../tests/e2e/test_api_e2e.py) | 9 | Against the running containers: backend health and its connection to the OCR agent; a good scan passes every check and is saved; blank and wrong-student scans are rejected and not saved; `force` saves a failed scan with its errors; bad form values are rejected; upload → transcribe → review; unknown records return 404 |
| [test_frontend_e2e.py](../../tests/e2e/test_frontend_e2e.py) | 3 | In Chromium: all pages load in the sidebar; upload a scan, run OCR in Writing Review and save a review; a blank scan shows the failed checklist |

## Running the tests locally

Each service has its own environment, managed with [uv](https://docs.astral.sh/uv/). Run these from the repository root.

```bash
# Backend, with coverage
cd src/backend && PYTHONPATH=. uv run --group dev pytest --cov=app --cov-report=term-missing

# Frontend
cd src/frontend && uv run --group dev pytest -q

# OCR agent
cd src/ocr-agent && uv run --group dev pytest -q

# Data processor
cd src/data-processor && PYTHONPATH=.. uv run --package data-processor --group dev pytest -q

# Lint (same hooks as CI)
uvx pre-commit run --all-files
```

The end-to-end tests need Docker and uv. The script builds a separate copy of the app on ports 18501 (frontend) and 18000 (backend), with its own empty volumes, runs the tests, then removes that copy.

```bash
tests/e2e/run.sh                     # API and browser tests
tests/e2e/run.sh -k api              # API tests only
KEEP_E2E_STACK=1 tests/e2e/run.sh    # leave the stack running afterwards
```

## Continuous integration

[GitHub Actions](../../.github/workflows/ci.yml) runs on every pull request and on pushes to `main` and `integration/full-pipeline`. Each job reports pass or fail on the pull request and in the Actions tab.

| Job | What it does |
| --- | --- |
| Lint and file checks | pre-commit hooks: ruff, YAML/TOML checks, whitespace, end of files, large files |
| Backend tests and coverage | Backend tests with a coverage report, printed in the log and uploaded as the `backend-coverage` artifact (`coverage.xml`) |
| Frontend tests | Frontend test suite |
| OCR agent tests | OCR agent test suite |
| Data processor tests | Preprocessing test suite |
| Docker Compose validation | Checks the Compose configuration |
| End-to-end tests | Builds and starts the frontend, backend and mock-OCR containers, runs the API and Playwright browser tests, prints container logs if a test fails, and always shuts the stack down |
