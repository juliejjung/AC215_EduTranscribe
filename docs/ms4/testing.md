# Testing

## Strategy

| Type | What it tests | Where |
| --- | --- | --- |
| Unit | Individual functions | `src/*/tests/` |
| Integration | API routes with a test database; Streamlit pages with a mock backend | `src/backend/tests/`, `src/frontend/tests/` |
| System (end-to-end) | Full user flows against the running Docker app, through the API and in a browser | `tests/e2e/` |

All tests use synthetic data and mock OCR.

**Tools:** pytest, pytest-cov, Playwright, ruff.

## Results

| Suite | Tests |
| --- | --- |
| Backend | 95 (84% coverage) |
| Frontend | 96 |
| OCR agent | 58 |
| Data processor | 167 |
| End-to-end | 12 |

## Run the tests

```bash
cd src/backend && PYTHONPATH=. uv run --group dev pytest --cov=app
cd src/frontend && uv run --group dev pytest
cd src/ocr-agent && uv run --group dev pytest
cd src/data-processor && PYTHONPATH=.. uv run --package data-processor --group dev pytest
tests/e2e/run.sh    # needs Docker
```

## CI

[GitHub Actions](../../.github/workflows/ci.yml) runs on every pull request. It lints the code, runs every test suite with backend coverage, and runs the end-to-end tests.
