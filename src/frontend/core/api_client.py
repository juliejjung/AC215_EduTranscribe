
from __future__ import annotations

import logging
from copy import deepcopy
import os
import time
from typing import Protocol

import requests
from pydantic import ValidationError

from .schemas import Submission, TeacherReview
from .read_cache import SessionReadCache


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

    def list_image_annotations(
        self, record_id: str, page_number: int
    ) -> list[dict]: ...

    def create_image_annotation(
        self,
        record_id: str,
        page_number: int,
        x: int,
        y: int,
        note: str,
    ) -> dict: ...

    def update_image_annotation(
        self, annotation_id: str, note: str
    ) -> dict: ...

    def delete_image_annotation(
        self, annotation_id: str
    ) -> bool: ...


class APIClientError(Exception):
    """A safe, user-facing error for backend API failures."""


class OCRAlreadyRunning(APIClientError):
    """The existing server request should be observed, not resubmitted."""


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
        # This client belongs to one Streamlit session; never share student data
        # through a process-wide cache. Other sessions' changes expire in 15s.
        self._reads = SessionReadCache()
        self._submissions_cache = None
        self._submissions_cached_at = 0.0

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
        endpoint = (
            "/submissions/review"
            if method == "POST"
            else "/submissions"
        )

        if method.upper() not in ("GET", "HEAD"):
            # A failed response can still follow a committed backend mutation.
            self.invalidate_submissions()

        start_time = time.perf_counter()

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

    def invalidate_submissions(self) -> None:
        """Refresh after local mutations or an explicit teacher refresh."""
        self._submissions_cache = None
        self._reads.clear()

    def list_submissions(self) -> list[Submission]:
        if (self._submissions_cache is not None
                and time.monotonic() - self._submissions_cached_at < 15):
            return deepcopy(self._submissions_cache)
        # Do not serve expired data if refresh fails.
        self._submissions_cache = None
        try:
            data = self._get("/submissions").json()

            if not isinstance(data, list):
                raise ValueError("Expected a list of submissions")

            items = [Submission.model_validate(item) for item in data]
            self._submissions_cache = items
            self._submissions_cached_at = time.monotonic()
            return deepcopy(items)

        except (ValueError, ValidationError, TypeError) as exc:
            logger.error(
                "API response validation failed: endpoint=/submissions"
            )
            raise APIClientError(
                "The server returned invalid data. Please try again later."
            ) from exc

    def get_submission(self, record_id: str) -> Submission:
        return self._reads.get(
            ("submission", record_id),
            lambda: self._parse_submission(self._get(f"/submissions/{record_id}")),
        )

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

    def get_page_image(self, record_id: str, page: int) -> bytes:
        return self._reads.get(("page", record_id, page), lambda: self._fetch_page_image(record_id, page))

    def _fetch_page_image(self, record_id: str, page: int) -> bytes:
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

    def list_documents(self) -> list[dict]:
        return self._reads.get(("documents",), self._fetch_documents)

    def _fetch_documents(self) -> list[dict]:
        """Use the same authenticated transport as the dashboard."""
        try:
            data = self._get("/documents").json()
            if not isinstance(data, list) or not all(
                isinstance(item, dict) and isinstance(item.get("record_id"), str)
                and isinstance(item.get("num_pages"), int)
                and item["num_pages"] >= 0 and "instrument" in item
                and "match_status" in item for item in data
            ):
                raise ValueError("Invalid documents response")
            return data
        except (ValueError, TypeError) as exc:
            raise APIClientError("The server returned invalid document data.") from exc

    def get_document_page(self, record_id: str, page: int) -> bytes:
        return self._reads.get(("document_page", record_id, page), lambda: self._fetch_document_page(record_id, page))

    def _fetch_document_page(self, record_id: str, page: int) -> bytes:
        response = self._get(f"/documents/{record_id}/pages/{page}")
        if not response.content:
            raise APIClientError("The document image could not be loaded.")
        return response.content

    def transcribe_document(self, record_id: str) -> dict:
        """Trigger OCR for a processed writing composition."""

        response = self._request(
            "POST",
            f"/documents/{record_id}/transcribe",
            timeout=240, allowed_statuses=(409,),
        )
        if response.status_code == 409:
            raise OCRAlreadyRunning("Transcription is already in progress. Checking progress instead of starting again.")

        try:
            result = response.json()
            if not isinstance(result, dict) or not result.get("saved"):
                raise ValueError("OCR result was not saved")
            return result
        except ValueError as exc:
            raise APIClientError(
                "The transcription result could not be verified."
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
        """Check an uploaded scan and save it if it passes."""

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

    def _chat_json(
        self, method: str, path: str, field: str, field_type: type, **kwargs
    ) -> dict:
        try:
            result = self._request(method, path, **kwargs).json()
            if (
                not isinstance(result, dict)
                or not isinstance(result.get(field), field_type)
            ):
                raise ValueError("Invalid chat response")
            return result
        except (ValueError, TypeError) as exc:
            raise APIClientError(
                "The server returned invalid conversation data."
            ) from exc

    def list_document_conversations(self, record_id: str) -> dict:
        return self._chat_json(
            "GET",
            f"/submissions/{record_id}/chat/conversations",
            "items",
            list,
        )

    def create_document_conversation(self, record_id: str) -> dict:
        return self._chat_json(
            "POST",
            f"/submissions/{record_id}/chat/conversations",
            "conversation_id",
            str,
        )

    def get_document_conversation(
        self, record_id: str, conversation_id: str
    ) -> dict:
        return self._chat_json(
            "GET",
            f"/submissions/{record_id}/chat/conversations/{conversation_id}",
            "messages",
            list,
        )

    def send_document_question(
        self,
        record_id: str,
        conversation_id: str,
        *,
        request_id: str,
        message: str,
    ) -> dict:
        return self._chat_json(
            "POST",
            f"/submissions/{record_id}/chat/conversations/{conversation_id}/turns",
            "answer",
            str,
            json={"request_id": request_id, "message": message},
            timeout=190,
        )

    # --------------------------------------------------------
    # Handwriting image annotations
    # --------------------------------------------------------

    def list_image_annotations(self, record_id: str, page_number: int) -> list[dict]:
        return self._reads.get(
            ("annotations", record_id, page_number),
            lambda: self._fetch_image_annotations(record_id, page_number),
        )

    def _fetch_image_annotations(self, record_id: str, page_number: int) -> list[dict]:
        """Retrieve saved annotations for one handwriting page."""
        response = self._request(
            "GET",
            f"/submissions/{record_id}/annotations",
            params={"page_number": page_number},
        )

        try:
            data = response.json()
            annotations = (
                data.get("annotations")
                if isinstance(data, dict)
                else None
            )

            if not isinstance(annotations, list) or not all(
                isinstance(item, dict) for item in annotations
            ):
                raise ValueError("Invalid annotations response")

            return annotations

        except (ValueError, TypeError) as exc:
            logger.error(
                "API response validation failed: endpoint=/submissions/annotations"
            )
            raise APIClientError(
                "The server returned invalid annotation data. Please try again."
            ) from exc

    def create_image_annotation(
        self,
        record_id: str,
        page_number: int,
        x: int,
        y: int,
        note: str,
    ) -> dict:
        """Save a new annotation at an image coordinate."""
        response = self._request(
            "POST",
            f"/submissions/{record_id}/annotations",
            json={
                "page_number": page_number,
                "x": x,
                "y": y,
                "note": note,
            },
        )

        try:
            data = response.json()
            if not isinstance(data, dict) or not data.get("annotation_id"):
                raise ValueError("Invalid annotation response")
            return data

        except (ValueError, TypeError) as exc:
            logger.error(
                "API response validation failed: endpoint=/submissions/annotations"
            )
            raise APIClientError(
                "The server could not confirm that the annotation was saved."
            ) from exc

    def update_image_annotation(
        self,
        annotation_id: str,
        note: str,
    ) -> dict:
        """Update the text of an existing annotation."""
        response = self._request(
            "PATCH",
            f"/annotations/{annotation_id}",
            json={"note": note},
        )

        try:
            data = response.json()
            if (
                not isinstance(data, dict)
                or data.get("annotation_id") != annotation_id
            ):
                raise ValueError("Invalid annotation response")
            return data

        except (ValueError, TypeError) as exc:
            logger.error(
                "API response validation failed: endpoint=/annotations"
            )
            raise APIClientError(
                "The server could not confirm that the annotation was updated."
            ) from exc

    def delete_image_annotation(
        self,
        annotation_id: str,
    ) -> bool:
        """Delete an existing annotation."""
        response = self._request(
            "DELETE",
            f"/annotations/{annotation_id}",
        )

        try:
            data = response.json()
            if (
                not isinstance(data, dict)
                or not isinstance(data.get("deleted"), bool)
            ):
                raise ValueError("Invalid delete response")
            return data["deleted"]

        except (ValueError, TypeError) as exc:
            logger.error(
                "API response validation failed: endpoint=/annotations"
            )
            raise APIClientError(
                "The server returned an invalid annotation deletion response."
            ) from exc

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

class HybridClient:
    """Use synthetic data locally and persist annotations via API."""

    def __init__(self, mock_client, annotation_client):
        self.mock = mock_client
        self.annotations = annotation_client

    def __getattr__(self, name):
        return getattr(self.mock, name)

    def list_image_annotations(self, record_id, page_number):
        return self.annotations.list_image_annotations(
            record_id, page_number
        )

    def create_image_annotation(
        self, record_id, page_number, x, y, note
    ):
        return self.annotations.create_image_annotation(
            record_id, page_number, x, y, note
        )

    def update_image_annotation(self, annotation_id, note):
        return self.annotations.update_image_annotation(
            annotation_id, note
        )

    def delete_image_annotation(self, annotation_id):
        return self.annotations.delete_image_annotation(
            annotation_id
        )

def get_client() -> ReviewClient:
    annotation_url = os.environ.get(
        "ANNOTATION_API_BASE_URL"
    )

    if annotation_url:
        from .mock_client import MockClient

        annotation_client = HttpClient(
            annotation_url,
            auth_mode=os.environ.get(
                "ANNOTATION_API_AUTH_MODE", "none"
            ),
        )

        return HybridClient(
            MockClient(),
            annotation_client,
        )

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
