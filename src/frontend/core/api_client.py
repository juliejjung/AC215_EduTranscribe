
from __future__ import annotations

import logging
import os
import time
from typing import Protocol

import requests

from .schemas import Submission, TeacherReview


# Configure frontend API logging
logger = logging.getLogger(__name__)

if not logging.getLogger().handlers:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )


class ReviewClient(Protocol):
    def list_submissions(self) -> list[Submission]: ...

    def get_submission(self, record_id: str) -> Submission: ...

    def get_page_image(self, record_id: str, page: int) -> bytes: ...

    def submit_review(
        self,
        record_id: str,
        review: TeacherReview,
    ) -> Submission: ...


class APIClientError(Exception):
    """A safe, user-facing error for backend API failures."""


class HttpClient:
    def __init__(self, base_url: str, timeout: float = 10.0) -> None:
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout

    def _request(
        self,
        method: str,
        path: str,
        **kwargs,
    ) -> requests.Response:
        # Do not log student data, review text, or credentials.
        # Use a generic endpoint label instead of record IDs.
        endpoint = (
            "/submissions/review"
            if method == "POST"
            else "/submissions"
        )

        start_time = time.perf_counter()

        try:
            response = requests.request(
                method,
                f"{self.base_url}{path}",
                timeout=self.timeout,
                **kwargs,
            )

            response.raise_for_status()

            elapsed = time.perf_counter() - start_time

            logger.info(
                "API request successful: method=%s endpoint=%s "
                "status=%s duration=%.3fs",
                method,
                endpoint,
                response.status_code,
                elapsed,
            )

            return response

        except requests.exceptions.Timeout as exc:
            elapsed = time.perf_counter() - start_time

            logger.error(
                "API timeout: method=%s endpoint=%s duration=%.3fs",
                method,
                endpoint,
                elapsed,
            )

            raise APIClientError(
                "The server took too long to respond. Please try again."
            ) from exc

        except requests.exceptions.ConnectionError as exc:
            elapsed = time.perf_counter() - start_time

            logger.error(
                "API connection failed: method=%s endpoint=%s "
                "duration=%.3fs",
                method,
                endpoint,
                elapsed,
            )

            raise APIClientError(
                "Unable to connect to the server. Please try again later."
            ) from exc

        except requests.exceptions.HTTPError as exc:
            elapsed = time.perf_counter() - start_time
            status_code = (
                exc.response.status_code
                if exc.response is not None
                else "unknown"
            )

            logger.error(
                "API HTTP error: method=%s endpoint=%s "
                "status=%s duration=%.3fs",
                method,
                endpoint,
                status_code,
                elapsed,
            )

            raise APIClientError(
                "The server could not complete the request. "
                "Please try again."
            ) from exc

        except requests.exceptions.RequestException as exc:
            elapsed = time.perf_counter() - start_time

            logger.error(
                "API request failed: method=%s endpoint=%s "
                "duration=%.3fs",
                method,
                endpoint,
                elapsed,
            )

            raise APIClientError(
                "An unexpected connection problem occurred."
            ) from exc

    def _get(self, path: str) -> requests.Response:
        return self._request("GET", path)

    def list_submissions(self) -> list[Submission]:
        return [
            Submission.model_validate(item)
            for item in self._get("/submissions").json()
        ]

    def get_submission(self, record_id: str) -> Submission:
        return Submission.model_validate(
            self._get(f"/submissions/{record_id}").json()
        )

    def get_page_image(self, record_id: str, page: int) -> bytes:
        return self._get(
            f"/submissions/{record_id}/pages/{page}"
        ).content

    def submit_review(
        self,
        record_id: str,
        review: TeacherReview,
    ) -> Submission:
        response = self._request(
            "POST",
            f"/submissions/{record_id}/review",
            json=review.model_dump(),
        )

        return Submission.model_validate(response.json())


def get_client() -> ReviewClient:
    base_url = os.environ.get("API_BASE_URL")

    if base_url:
        return HttpClient(base_url)

    from .mock_client import MockClient

    return MockClient()
