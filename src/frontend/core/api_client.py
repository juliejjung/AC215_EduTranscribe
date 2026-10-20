from __future__ import annotations
import os
from typing import Protocol
import requests

# local imports
from .schemas import Submission, TeacherReview


# Interface used by the Streamlit pages
# Pages only call these methods, so the mock data can be swapped for the
# real backend without changing any page code.
class ReviewClient(Protocol):
    def list_submissions(self) -> list[Submission]: ...

    def get_submission(self, record_id: str) -> Submission: ...

    def get_page_image(self, record_id: str, page: int) -> bytes: ...

    def submit_review(
        self,
        record_id: str,
        review: TeacherReview,
    ) -> Submission: ...


# Client for the backend API (not available yet for MS2)
# Proposed endpoints - update once the backend team finalizes the API.
class HttpClient:
    def __init__(self, base_url: str, timeout: float = 10.0) -> None:
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout

    def _get(self, path: str) -> requests.Response:
        response = requests.get(
            f"{self.base_url}{path}",
            timeout=self.timeout,
        )
        response.raise_for_status()
        return response

    def list_submissions(self) -> list[Submission]:
        return [
            Submission.model_validate(item)
            for item in self._get("/submissions").json()
        ]

    def get_submission(self, record_id: str) -> Submission:
        return Submission.model_validate(
            self._get(f"/submissions/{record_id}").json()
        )

    # page is 1-indexed, matching the data processor PNG file names
    def get_page_image(self, record_id: str, page: int) -> bytes:
        return self._get(
            f"/submissions/{record_id}/pages/{page}"
        ).content

    def submit_review(
        self,
        record_id: str,
        review: TeacherReview,
    ) -> Submission:
        response = requests.post(
            f"{self.base_url}/submissions/{record_id}/review",
            json=review.model_dump(),
            timeout=self.timeout,
        )
        response.raise_for_status()
        return Submission.model_validate(response.json())


# Choose the client based on the API_BASE_URL environment variable
# return - HttpClient if API_BASE_URL is set, otherwise MockClient
def get_client() -> ReviewClient:
    base_url = os.environ.get("API_BASE_URL")

    if base_url:
        return HttpClient(base_url)

    from .mock_client import MockClient

    return MockClient()
