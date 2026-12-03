
from __future__ import annotations

import logging
import os
import time
from typing import Protocol

import requests
from pydantic import ValidationError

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
    def __init__(
        self,
        base_url: str,
        timeout: float = 60.0,
        auth_mode: str = "none",
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.auth_mode = auth_mode.lower()

        if self.auth_mode not in ("none", "google"):
            raise ValueError(
                "API_AUTH_MODE must be 'none' or 'google'."
            )

    def _auth_headers(self) -> dict[str, str]:
        """Generate an ID token for a private Cloud Run backend."""
        if self.auth_mode == "none":
            return {}

        try:
            import google.auth.exceptions
            from google.auth.transport.requests import Request
            from google.oauth2 import id_token

            token = id_token.fetch_id_token(
                Request(),
                os.getenv("API_AUTH_AUDIENCE") or self.base_url,
            )

            return {
                "Authorization": f"Bearer {token}",
            }

        except (
            google.auth.exceptions.GoogleAuthError,
            requests.exceptions.RequestException,
            OSError,
            ValueError,
        ) as exc:
            logger.error(
                "API authentication failed: endpoint=backend"
            )

            raise APIClientError(
                "Unable to authenticate with the server. "
                "Please try again later."
            ) from exc

    def _request(
        self,
        method: str,
        path: str,
        allowed_statuses: tuple[int, ...] = (),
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

        # Preserve any existing headers while adding authentication.
        headers = dict(kwargs.pop("headers", {}) or {})
        headers.update(self._auth_headers())

        try:
            request_timeout = kwargs.pop("timeout", self.timeout)
            response = requests.request(
                method,
                f"{self.base_url}{path}",
                timeout=request_timeout,
                headers=headers,
                **kwargs,
)

            # statuses the caller handles itself (e.g. 422 upload checks)
            if response.status_code not in allowed_statuses:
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

    def _parse_submission(
        self,
        response: requests.Response,
    ) -> Submission:
        try:
            return Submission.model_validate(response.json())

        except (ValueError, ValidationError, TypeError) as exc:
            logger.error(
                "API response validation failed: endpoint=/submissions"
            )
            raise APIClientError(
                "The server returned invalid data. Please try again later."
            ) from exc

    def list_submissions(self) -> list[Submission]:
        try:
            data = self._get("/submissions").json()

            if not isinstance(data, list):
                raise ValueError("Expected a list of submissions")

            return [
                Submission.model_validate(item)
                for item in data
            ]

        except (ValueError, ValidationError, TypeError) as exc:
            logger.error(
                "API response validation failed: endpoint=/submissions"
            )
            raise APIClientError(
                "The server returned invalid data. Please try again later."
            ) from exc

    def get_submission(self, record_id: str) -> Submission:
        response = self._get(f"/submissions/{record_id}")
        return self._parse_submission(response)

    def get_ocr_runs(self, record_id: str) -> list[dict]:
        """Retrieve historical OCR executions for a submission."""

        response = self._get(
            f"/submissions/{record_id}/runs"
        )

        if response.status_code != 200:
            logger.error(
                "Failed to retrieve OCR runs: endpoint=/submissions/%s/runs",
                record_id
            )
            raise APIClientError(
                "Unable to retrieve OCR history. Please try again later."
            )

        try:
            data = response.json()
            if not isinstance(data, dict):
                raise ValueError("Expected OCR history object")

            runs = data.get("runs")
            if not isinstance(runs, list):
                raise ValueError("Expected OCR runs list")

            if not all(isinstance(run, dict) for run in runs):
                raise ValueError("Invalid OCR run")

            return runs

        except (ValueError, TypeError) as exc:
            logger.error(
                "Invalid OCR history response"
            )
            raise APIClientError(
                "Unable to load OCR history."
            ) from exc


        try:
            data = response.json()

            if not isinstance(data, dict):
                raise ValueError("Expected OCR history object")

            runs = data.get("runs")

            if not isinstance(runs, list):
                raise ValueError("Expected OCR runs list")

            if not all(isinstance(run, dict) for run in runs):
                raise ValueError("Invalid OCR run")

            return runs

        except (ValueError, TypeError) as exc:
            logger.error(
                "Invalid OCR history response"
            )
            raise APIClientError(
                "Unable to load OCR history."
            ) from exc

    def get_page_image(self, record_id: str, page: int) -> bytes:
        response = self._get(
            f"/submissions/{record_id}/pages/{page}"
        )

        if not response.content:
            logger.error(
                "API returned an empty image: endpoint=/submissions/pages"
            )
            raise APIClientError(
                "The handwriting image could not be loaded."
            )

        return response.content

    def transcribe_document(self, record_id: str) -> dict:
        """Trigger OCR for a processed writing composition."""

        response = self._request(
            "POST",
            f"/documents/{record_id}/transcribe",
            timeout=180,
        )

        try:
            result = response.json()
            if not isinstance(result, dict) or not result.get("saved"):
                raise ValueError("OCR result was not saved")
            return result
        except ValueError as exc:
            raise APIClientError(
                "The OCR result could not be verified."
            ) from exc

    def upload_scan(
        self,
        filename: str,
        content: bytes,
        content_type: str,
        student_id: str,
        instrument: str,
        force: bool = False,
    ) -> dict:
        """Check an uploaded scan and save it if it passes.

        A saved scan appears with the other writing samples and is
        transcribed from Writing Review. Returns {"accepted": bool,
        "upload_checks": {...}, "result": dict or None, "message": str or
        None}; result holds the new record_id. A scan that fails the
        content checks (HTTP 422) is not an error here: the checks are
        returned so the page can show them.
        """

        response = self._request(
            "POST",
            "/uploads",
            allowed_statuses=(422, 503),
            files={"file": (filename, content, content_type)},
            data={
                "student_id": student_id,
                "instrument": instrument,
                "force": "true" if force else "false",
            },
            timeout=120,
        )

        if response.status_code == 503:
            logger.error("Upload saving unavailable: endpoint=/uploads")
            raise APIClientError(
                "Saving scans is not set up on the server yet. Ask the "
                "app's administrator to configure upload storage."
            )

        try:
            body = response.json()

            if response.status_code == 422:
                detail = body.get("detail")

                # 422s without upload checks are ordinary validation errors
                if not isinstance(detail, dict) or "upload_checks" not in detail:
                    raise ValueError("Unexpected validation error")

                return {
                    "accepted": False,
                    "upload_checks": detail["upload_checks"],
                    "result": None,
                    "message": detail.get("message"),
                }

            if not isinstance(body, dict) or not isinstance(body.get("record_id"), str):
                raise ValueError("Unexpected upload response")

            return {
                "accepted": True,
                "upload_checks": body.get("upload_checks") or {},
                "result": body,
                "message": None,
            }

        except (ValueError, TypeError, AttributeError) as exc:
            logger.error("API response validation failed: endpoint=/uploads")
            raise APIClientError(
                "The server could not check this file. Please try again."
            ) from exc

    def _chat_json(self, method: str, path: str, field: str, field_type: type, **kwargs) -> dict:
        try:
            result = self._request(method, path, **kwargs).json()
            if not isinstance(result, dict) or not isinstance(result.get(field), field_type):
                raise ValueError("Invalid chat response")
            return result
        except (ValueError, TypeError) as exc:
            raise APIClientError("The server returned invalid conversation data.") from exc

    def list_document_conversations(self, record_id: str) -> dict:
        return self._chat_json("GET", f"/submissions/{record_id}/chat/conversations", "items", list)

    def create_document_conversation(self, record_id: str) -> dict:
        return self._chat_json("POST", f"/submissions/{record_id}/chat/conversations", "conversation_id", str)

    def get_document_conversation(self, record_id: str, conversation_id: str) -> dict:
        return self._chat_json("GET", f"/submissions/{record_id}/chat/conversations/{conversation_id}", "messages", list)

    def send_document_question(self, record_id: str, conversation_id: str, *, request_id: str, message: str) -> dict:
        return self._chat_json("POST", f"/submissions/{record_id}/chat/conversations/{conversation_id}/turns", "answer", str,
                               json={"request_id": request_id, "message": message}, timeout=190)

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

        return self._parse_submission(response)


def get_client() -> ReviewClient:
    base_url = os.environ.get("API_BASE_URL")

    if base_url:
        auth_mode = os.environ.get(
            "API_AUTH_MODE", "none"
        )

        return HttpClient(
            base_url,
            auth_mode=auth_mode,
        )

    from .mock_client import MockClient

    return MockClient()
