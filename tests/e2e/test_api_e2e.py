"""End-to-end tests of the backend API, with the OCR agent behind it.

Each request goes to the running backend container, which calls the OCR
agent container (mock OCR mode, so nothing is sent to an outside service).
"""

import requests

from scans import OTHER_STUDENT_ID, STUDENT_ID, blank_scan, labeled_scan

TIMEOUT = 60


def upload(backend_url, content, filename="scan.pdf", mime="application/pdf",
           student_id=STUDENT_ID, instrument="ONEDAY", force=False):
    return requests.post(
        f"{backend_url}/uploads",
        files={"file": (filename, content, mime)},
        data={
            "student_id": student_id,
            "instrument": instrument,
            "force": str(force).lower(),
        },
        timeout=TIMEOUT,
    )


def statuses(upload_checks):
    return {check["name"]: check["status"] for check in upload_checks["checks"]}


# 1. the services are up and connected

def test_backend_is_healthy_and_has_ocr(backend_url):
    health = requests.get(f"{backend_url}/health", timeout=TIMEOUT).json()

    assert health["status"] == "ok"
    assert health["ocr_configured"] is True


def test_backend_reaches_ocr_agent(backend_url):
    # /transcribe only succeeds if the backend can call the OCR agent
    response = requests.post(
        f"{backend_url}/transcribe",
        files={"file": ("scan.pdf", labeled_scan(), "application/pdf")},
        data={"expected_student_id": STUDENT_ID},
        timeout=TIMEOUT,
    )

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["page_count"] == 1
    assert body["pages"][0]["transcription"]
    assert body["upload_checks"]["passed"] is True


# 2. a teacher uploads a scan

def test_good_scan_passes_every_check_and_is_saved(backend_url):
    response = upload(backend_url, labeled_scan(pages=2))

    assert response.status_code == 201, response.text
    body = response.json()
    assert body["record_id"].startswith("upload-")
    assert body["page_count"] == 2
    assert body["forced"] is False
    assert statuses(body["upload_checks"]) == {
        "damaged_pages": "passed",
        "blank_pages": "passed",
        "duplicate_pages": "passed",
        "resolution": "passed",
        # read from the printed label by Tesseract inside the container
        "student_id": "passed",
    }


def test_blank_scan_is_rejected_and_not_saved(backend_url):
    before = {s["record_id"] for s in requests.get(
        f"{backend_url}/submissions", timeout=TIMEOUT).json()}

    response = upload(backend_url, blank_scan(), "blank.png", "image/png")

    assert response.status_code == 422
    checks = response.json()["detail"]["upload_checks"]
    assert checks["passed"] is False
    assert statuses(checks)["blank_pages"] == "failed"

    after = {s["record_id"] for s in requests.get(
        f"{backend_url}/submissions", timeout=TIMEOUT).json()}
    assert after == before


def test_scan_for_another_student_is_rejected(backend_url):
    response = upload(backend_url, labeled_scan(student_id=OTHER_STUDENT_ID))

    assert response.status_code == 422
    checks = response.json()["detail"]["upload_checks"]
    assert statuses(checks)["student_id"] == "failed"
    assert OTHER_STUDENT_ID in checks["errors"][0]


def test_force_saves_a_failed_scan_and_keeps_the_errors(backend_url):
    response = upload(backend_url, blank_scan(), "blank.png", "image/png", force=True)

    assert response.status_code == 201, response.text
    body = response.json()
    assert body["forced"] is True
    assert body["upload_checks"]["errors"]


def test_bad_form_values_are_rejected(backend_url):
    assert upload(backend_url, labeled_scan(), student_id="12345").status_code == 422
    assert upload(backend_url, labeled_scan(), instrument="ESSAY").status_code == 422


# 3. the teacher reviews the saved scan

def test_upload_transcribe_and_review(backend_url):
    record_id = upload(backend_url, labeled_scan()).json()["record_id"]

    # the saved scan is listed with the other submissions
    listed = requests.get(f"{backend_url}/submissions", timeout=TIMEOUT).json()
    assert record_id in {s["record_id"] for s in listed}

    submission = requests.get(
        f"{backend_url}/submissions/{record_id}", timeout=TIMEOUT).json()
    assert submission["student_id"] == STUDENT_ID
    assert submission["instrument"] == "ONEDAY"
    assert submission["num_pages"] == 1

    # its page image is served back
    image = requests.get(
        f"{backend_url}/submissions/{record_id}/pages/1", timeout=TIMEOUT)
    assert image.status_code == 200
    assert image.headers["content-type"].startswith("image/")
    assert image.content[:8] == b"\x89PNG\r\n\x1a\n"

    # OCR runs through the OCR agent and is recorded
    run = requests.post(
        f"{backend_url}/documents/{record_id}/transcribe", timeout=TIMEOUT)
    assert run.status_code == 200, run.text
    run_id = run.json()["run_id"]
    assert run.json()["saved"] is True

    runs = requests.get(
        f"{backend_url}/submissions/{record_id}/runs", timeout=TIMEOUT).json()
    assert run_id in {r["run_id"] for r in runs["runs"]}

    # the mock transcription now shows on the submission
    transcribed = requests.get(
        f"{backend_url}/submissions/{record_id}", timeout=TIMEOUT).json()
    assert transcribed["ai_status"] == "completed"
    assert transcribed["ai_transcription"]

    # the teacher's review is saved and read back
    review = {
        "transcription": "I lik my dog",
        "interpretation": "I like my dog.",
        "notes": "e2e test review",
        "flagged": False,
    }
    saved = requests.post(
        f"{backend_url}/runs/{run_id}/reviews", json=review, timeout=TIMEOUT)
    assert saved.status_code == 201, saved.text

    reviews = requests.get(
        f"{backend_url}/runs/{run_id}/reviews", timeout=TIMEOUT).json()["reviews"]
    assert [r["teacher_notes"] for r in reviews] == ["e2e test review"]

    updated = requests.post(
        f"{backend_url}/submissions/{record_id}/review", json=review, timeout=TIMEOUT)
    assert updated.status_code == 200, updated.text

    reloaded = requests.get(
        f"{backend_url}/submissions/{record_id}", timeout=TIMEOUT).json()
    assert reloaded["teacher_notes"] == "e2e test review"
    assert reloaded["review_status"] != "not_reviewed"


def test_unknown_record_is_not_found(backend_url):
    response = requests.get(
        f"{backend_url}/submissions/upload-does-not-exist", timeout=TIMEOUT)

    assert response.status_code == 404
