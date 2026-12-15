# Testing and coverage

## Frozen-lock evidence and counts

The audited base is `final-integration` commit `30a3e06a148dee9ac6107babd34f4a61d21e90f3`.
The latest verified frozen-lock CI is [PR #21, run 49162450398](https://github.com/juliejjung/AC215_EduTranscribe/actions/runs/49162450398),
head `7246f632e338cf362cceb03d9b09a9a00d1c77a2`. Its backend and workflow are unchanged from the audited base;
its frontend source difference is removal of one unused import. Its additional chat build assets are a separate overlay.
This is not evidence that a final merge into `main` passed.

| Suite | Passed | Skipped | Collected | Evidence |
| --- | ---: | ---: | ---: | --- |
| Backend | 95 | 0 | 95 | Frozen CI and fresh locked local run |
| Frontend | 96 | 0 | 96 | Frozen CI and fresh locked local run |
| OCR | 58 | 0 | 58 | Frozen CI run above |
| Preprocessing | 150 | 17 | 167 | Frozen CI run above |
| HTTP API integration | 9 | 0 | 9 | Fresh local HTTP services; mock OCR, synthetic scans |
| PostgreSQL migration integration | 3 | 0 | 3 | Fresh PostgreSQL 16 container; disposable schemas |

Do not report 167 preprocessing tests as 167 passed. The older 53-backend result was an earlier local snapshot, not this CI run.
See [machine-readable CI provenance](evidence/frozen-ci-summary.json) and [local results](evidence/local-test-summary.json).

The local container image build hit the workspace disk quota. Local HTTP verification therefore used two running host processes;
the new CI HTTP job builds and tests the containers on a clean GitHub runner. Its final success must be checked on this PR.
A local OCR frozen-lock rerun could not complete under the same disk limit; the OCR/preprocessing counts above come from the verified CI logs, not an invented local run.

## Backend line coverage

**938 / 1,112 executable lines covered = 84.35%**, 174 missed lines, for the backend unit suite.
The CI terminal rounds this to 84%. `--cov-fail-under=70` now enforces the assignment floor.
This is line coverage, not a test count or a claim that every branch/cloud path is covered.
[Raw coverage JSON](evidence/backend-coverage.json) includes exact missed lines. The separate PostgreSQL/HTTP suites are not added to this unit coverage denominator.

| Module | Line coverage | Functions containing missed lines |
| --- | ---: | --- |
| `app/chat_memory.py` | 94.85% | `snapshot`, `list_conversations`, `reserve_turn` |
| `app/chat_routes.py` | 80.60% | `build_chat_router`, `conversations`, `create`, `turn` |
| `app/database.py` | 77.02% | `get_cached_postgres_engine`, `get_sqlalchemy_engine`, `initialize_database`, `save_teacher_review`, `complete_ocr_run`, `fail_ocr_run`, `finalize_ocr_run`, `save_run_review`, `list_image_annotations`, `create_image_annotation`, `update_image_annotation`, `delete_image_annotation` |
| `app/db_engine.py` | 78.38% | `create_database_engine` |
| `app/main.py` | 81.50% | `normalize_upload`, `page_as_png`, `get_ocr_auth_headers`, `call_ocr`, `format_teacher_context`, `call_composition_ocr`, `model_info`, `read_and_check_upload`, `page_root`, `get_record`, `get_annotation_record`, `list_responses`, `response_page_image`, `to_submission`, `list_documents`, `get_document_page`, `transcribe_document`, `submit_teacher_review`, `list_annotations`, `create_annotation`, `edit_annotation`, `remove_annotation`, `create_run_review`, `list_run_reviews` |
| `app/review_priority.py` | 96.43% | `for_submission` |
| `app/upload_checks.py` | 96.45% | `correlation`, `tesseract_available`, `read_student_ids` |

These functions are **partially covered or uncovered**, not necessarily wholly untested. Fully covered modules are omitted from this gap table.
Remaining gaps include the Cloud SQL socket/identity path, some PostgreSQL annotation CRUD branches, external OCR/authentication paths, and selected failure/validation branches.
The local PostgreSQL integration test adds schema/history/review/chat checks but is not real Cloud SQL verification.

## Reproduce unit suites

Use the committed lockfiles and the CI Python versions. Install Tesseract for backend upload tests.

```bash
(cd src/backend && uv run --frozen --group dev python -m pytest --cov=app --cov-report=term-missing --cov-report=json:coverage.json --cov-report=xml:coverage.xml --cov-fail-under=70 --junitxml=junit.xml -q)
(cd src/frontend && uv run --frozen --group dev python -m pytest --junitxml=junit.xml -q)
(cd src/ocr-agent && uv run --frozen --package ocr-agent --group dev python -m pytest --junitxml=junit.xml -q)
(cd src/data-processor && PYTHONPATH=..:. uv run --frozen --package data-processor --group dev python -m pytest --junitxml=junit.xml -q)
```

## HTTP API integration on every PR

The new CI job runs `tests/e2e/test_api_e2e.py` against backend + mock OCR containers using isolated upload/database volumes.
It verifies service connectivity, upload validation, page retrieval, OCR run history, and teacher-review persistence over HTTP.
It makes no paid model call and loads no private dataset. JUnit and synthetic service logs are uploaded as artifacts.

To reproduce:

```bash
touch .env
docker compose -p ms5-api-ci -f docker-compose.yml -f tests/e2e/docker-compose.e2e.yml up -d --build backend ocr-agent
(cd src/backend && BACKEND_URL=http://127.0.0.1:18000 uv run --frozen --group dev python -m pytest ../../tests/e2e/test_api_e2e.py --junitxml=../../artifacts/api-integration-junit.xml -q)
docker compose -p ms5-api-ci -f docker-compose.yml -f tests/e2e/docker-compose.e2e.yml down -v --remove-orphans
```

The separate Playwright browser suite remains available through `tests/e2e/run.sh`; it is not claimed as a fresh passing browser run here.

## PostgreSQL and Cloud SQL

The `postgres-migrations` CI job runs the real Alembic chain on PostgreSQL 16.
See [Cloud SQL validation](cloud-sql-validation.md) for using the same tests with a dedicated Cloud SQL test database.
An absent `TEST_DATABASE_URL` produces skips and must not be called migration validation.

## Final merged-main check

After final feature integration and merge, inspect the **push** workflow whose `head_sha` exactly equals the submitted `main` commit.
Record that commit and run URL in the evidence index. A passing feature PR or historical CI run does not close this item.
