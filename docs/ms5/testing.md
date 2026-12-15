# Testing and coverage

## Latest audited main CI

Source: `54ca0f2966276474a58daa405c872d482d20dc57`.
[AC215 CI 49642940517](https://github.com/juliejjung/AC215_EduTranscribe/actions/runs/49642940517)
passed all 10 jobs, including GKE deployment. Its successful completion
automatically triggered [ML run 49643141618](https://github.com/juliejjung/AC215_EduTranscribe/actions/runs/49643141618),
which also succeeded with real runtime verification.

| Suite | Passed | Skipped | Current evidence |
| --- | ---: | ---: | --- |
| Backend | 104 | 0 | Frozen backend CI; line coverage 85.57% |
| Frontend | 139 | 0 | Frozen frontend CI |
| OCR | 58 | 0 | Frozen OCR CI |
| Preprocessing | 150 | 17 | Frozen preprocessing CI; 167 collected |
| HTTP API integration | 9 | 0 | Exposed real backend/mock OCR in isolated containers |
| PostgreSQL migrations | 3 | 0 | Ephemeral CI PostgreSQL schemas |
| ML export/gate/rollback regressions | 15 | 0 | Synthetic ML workflow tests |

The dedicated real Cloud SQL migration run is a separate owner-recorded
[3-test result](../final-evidence/database/README.md). Full browser E2E and
component suites below are historical/local checks: the current CI file no
longer schedules those two jobs. They must not be counted as current CI jobs.

## Integrated release and validation scope

The release merged through PR #23 extends **milestone4** (`755f962`) with the latest landing/workspace/annotation source, final-integration infrastructure, compact chat/touch overlay materialized into canonical source, and PR #22 documentation/CI checks.
See [the complete PR/branch audit](integration-audit.md). Local results below were measured on this integrated source, not copied from the older baseline.

| Suite | Passed | Skipped | Evidence |
| --- | ---: | ---: | --- |
| Backend | 104 | 0 | `uv run --frozen --group dev`; coverage enabled |
| Frontend | 139 | 0 | `uv run --frozen --group dev`; includes follow-up history, document isolation and multi-reply selection/cancel/edit behavior |
| HTTP + browser end-to-end | 12 | 0 | Real local backend/OCR/frontend processes; mock OCR and synthetic uploads |
| Synthetic component/browser regressions | 3 | 0 | Table safety/loading; annotations/drawing/stickers/erase; desktop/mobile navigation and OCR retry |
| PostgreSQL migrations | 3 | 0 | PostgreSQL 16 container; fresh and historical schemas, preserved review/chat storage |
| OCR | 58 | 0 | Historical frozen-lock CI; OCR source/tests unchanged by this release integration |
| Preprocessing | 150 | 17 | Historical frozen-lock CI; source/tests unchanged; 167 collected is not 167 passed |

[Machine-readable local results](evidence/local-test-summary.json) and [historical frozen CI](evidence/frozen-ci-summary.json) retain the scopes separately.
The merged-main commit `aeba17f` passed all 11 jobs in [push run 49588533999](https://github.com/juliejjung/AC215_EduTranscribe/actions/runs/49588533999), including the containerized end-to-end and independent browser jobs. The local measurements above retain their original scope; see [run metadata](evidence/main-ci-summary.json) for remote validation provenance.

## Historical remote CI

PR #21 head `7246f632e338cf362cceb03d9b09a9a00d1c77a2` passed [frozen-lock run 49162450398](https://github.com/juliejjung/AC215_EduTranscribe/actions/runs/49162450398): backend 95, frontend 96, OCR 58, preprocessing 150 passed/17 skipped.
PR #22 head `4c9b1661ac4808c894eb746681eda22358710ca0` passed all eight jobs in [run 49459176410](https://github.com/juliejjung/AC215_EduTranscribe/actions/runs/49459176410), including HTTP API and PostgreSQL integration.
Neither historical PR run establishes success for the new integrated candidate or final merged main SHA.

## Backend line coverage

**996 / 1164 executable lines = 85.57%**, with 168 missed lines, from
main CI 49642940517. The earlier local snapshot was 995/1163 =85.55%. CI enforces `--cov-fail-under=70`.
This report covers the backend unit suite, not combined HTTP/PostgreSQL integration coverage. [Current raw JSON](evidence/final-main-backend-coverage.json) lists exact missed lines.

| Module | Line coverage | Functions containing missed lines |
| --- | ---: | --- |
| `app/chat_memory.py` | 94.85% | `snapshot`, `list_conversations`, `reserve_turn` |
| `app/chat_routes.py` | 80.60% | `build_chat_router`, `conversations`, `create`, `turn` |
| `app/database.py` | 82.04% | `get_cached_postgres_engine`, `get_sqlalchemy_engine`, `initialize_database`, `save_teacher_review`, `create_ocr_run`, `complete_ocr_run`, `fail_ocr_run`, `finalize_ocr_run`, `save_run_review`, `list_image_annotations`, `create_image_annotation`, `update_image_annotation`, `delete_image_annotation` |
| `app/db_engine.py` | 78.38% | `create_database_engine` |
| `app/main.py` | 82.09% | `normalize_upload`, `page_as_png`, `get_ocr_auth_headers`, `call_ocr`, `format_teacher_context`, `call_composition_ocr`, `model_info`, `read_and_check_upload`, `page_root`, `get_record`, `get_annotation_record`, `list_responses`, `response_page_image`, `to_submission`, `list_documents`, `get_document_page`, `transcribe_document`, `submit_teacher_review`, `list_annotations`, `create_annotation`, `edit_annotation`, `remove_annotation`, `create_run_review`, `list_run_reviews` |
| `app/review_priority.py` | 96.49% | `for_submission` |
| `app/upload_checks.py` | 96.45% | `correlation`, `tesseract_available`, `read_student_ids` |

These functions are partly covered or uncovered, not necessarily entirely untested. Fully covered modules are omitted.
Remaining gaps include the real Cloud SQL socket/identity path, some PostgreSQL annotation CRUD paths, external live-model/authentication calls, and selected failure branches.

## Reproduce the locked unit suites

Tesseract is required for backend upload checks. Backend/frontend use Python 3.12; the root OCR/preprocessing workspace requires Python 3.13.

```bash
(cd src/backend && uv run --frozen --group dev python -m pytest --cov=app --cov-report=term-missing --cov-report=json:coverage.json --cov-report=xml:coverage.xml --cov-fail-under=70 --junitxml=junit.xml -q)
(cd src/frontend && uv run --frozen --group dev python -m pytest --junitxml=junit.xml -q)
(cd src/ocr-agent && uv run --frozen --package ocr-agent --group dev python -m pytest --junitxml=junit.xml -q)
(cd src/data-processor && PYTHONPATH=..:. uv run --frozen --package data-processor --group dev python -m pytest --junitxml=junit.xml -q)
```

## Integration and browser checks

CI retains the milestone4 end-to-end job and adds PR #22 HTTP API and PostgreSQL jobs. Synthetic workspace/handwriting browser regressions run in a separate job so they can report and be rerun without rebuilding the Docker stack. JUnit and coverage artifacts are uploaded.

```bash
# Docker + API + browser tests; mock OCR and isolated test volumes:
tests/e2e/run.sh --junitxml=artifacts/end-to-end-junit.xml

# Full history is required for source inclusion:
python3 scripts/check_release_sources.py

# With frontend dependencies, pytest, Playwright and Chromium installed:
CHROMIUM_PATH=/usr/bin/chromium python -m pytest tests/ui -q
```

`CHROMIUM_PATH` is optional; when unset, browser tests use the Playwright-installed Chromium. For local HTTP services, set `BACKEND_URL` and `FRONTEND_URL` and run `python -m pytest tests/e2e -q` in an environment with pytest-playwright and the synthetic scan dependencies.

See [Cloud SQL validation](cloud-sql-validation.md) for migration tests against a dedicated test database. No Cloud SQL run is claimed here.

## Final main release evidence

PR #23 merged with a merge commit. The push run for exact merged-main SHA `aeba17f49498f4891b24df8c3e8d310103b7f9ba` succeeded; the evidence index links that run. Later documentation or code commits require their own green run. Updating GitHub source does not itself rebuild or deploy the Cloud Run app.
