#!/usr/bin/env bash
# Run the end-to-end tests against a throwaway copy of the whole app.
#
#   tests/e2e/run.sh              API and browser tests
#   tests/e2e/run.sh -k api       only the API tests
#   KEEP_E2E_STACK=1 tests/e2e/run.sh   leave the stack running afterwards
#
# In CI (CI is set), it also installs the system libraries Chromium needs.
# Needs Docker and uv. The stack uses ports 18000 and 18501 and its own
# volumes, so it does not touch the app you run with `docker compose up`.
set -euo pipefail

cd "$(dirname "$0")/../.."

COMPOSE=(docker compose -p edutranscribe-e2e
         -f docker-compose.yml -f tests/e2e/docker-compose.e2e.yml)

cleanup() {
  if [[ "${KEEP_E2E_STACK:-}" != "1" ]]; then
    "${COMPOSE[@]}" down -v --remove-orphans >/dev/null 2>&1 || true
  fi
}
trap cleanup EXIT

echo "Starting the e2e stack (frontend :18501, backend :18000)..."
"${COMPOSE[@]}" up -d --build frontend backend ocr-agent

uv run --no-project --python 3.12 \
  --with pytest --with requests --with pymupdf --with pillow \
  --with pytest-playwright \
  python -m playwright install ${CI:+--with-deps} chromium >/dev/null

uv run --no-project --python 3.12 \
  --with pytest --with requests --with pymupdf --with pillow \
  --with pytest-playwright \
  python -m pytest tests/e2e -v "$@"
