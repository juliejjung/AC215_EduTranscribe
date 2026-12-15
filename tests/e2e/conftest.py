"""Shared setup for the end-to-end tests.

These tests talk to a running copy of the whole app (frontend, backend and
OCR agent in Docker). Start it with tests/e2e/run.sh, or point BACKEND_URL
and FRONTEND_URL at another running stack.
"""

import os
import time

import pytest
import requests

BACKEND_URL = os.getenv("BACKEND_URL", "http://127.0.0.1:18000").rstrip("/")
FRONTEND_URL = os.getenv("FRONTEND_URL", "http://127.0.0.1:18501").rstrip("/")
STARTUP_TIMEOUT = float(os.getenv("E2E_STARTUP_TIMEOUT", "120"))


@pytest.fixture(scope="session")
def browser_type_launch_args(browser_type_launch_args):
    """Allow a preinstalled Chromium for local runs; CI keeps Playwright defaults."""
    executable = os.getenv("CHROMIUM_PATH")
    if executable:
        return {**browser_type_launch_args, "executable_path": executable}
    return browser_type_launch_args


def _wait_for(url: str) -> None:
    deadline = time.monotonic() + STARTUP_TIMEOUT
    last_error = None

    while time.monotonic() < deadline:
        try:
            if requests.get(url, timeout=5).status_code == 200:
                return
        except requests.RequestException as exc:
            last_error = exc
        time.sleep(2)

    pytest.fail(
        f"{url} did not respond within {STARTUP_TIMEOUT:.0f}s ({last_error}). "
        "Start the app with tests/e2e/run.sh."
    )


@pytest.fixture(scope="session")
def backend_url() -> str:
    _wait_for(f"{BACKEND_URL}/health")
    return BACKEND_URL


@pytest.fixture(scope="session")
def frontend_url() -> str:
    _wait_for(f"{FRONTEND_URL}/_stcore/health")
    return FRONTEND_URL
