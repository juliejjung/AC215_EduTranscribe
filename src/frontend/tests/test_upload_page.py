from pathlib import Path

from streamlit.testing.v1 import AppTest

# local imports
from core.api_client import APIClientError
from core.navigation import UPLOAD_PAGE

APP_PATH = str(Path(__file__).resolve().parent.parent / "app.py")

CHECKLIST = [
    {"name": "damaged_pages", "label": "No damaged pages", "status": "passed", "detail": None},
    {"name": "student_id", "label": "Student ID matches", "status": "passed",
     "detail": "read 101018 on page 1"},
]
FAILED_CHECKLIST = [
    {"name": "damaged_pages", "label": "No damaged pages", "status": "passed", "detail": None},
    {"name": "student_id", "label": "Student ID matches", "status": "failed",
     "detail": "label reads 101030, expected 101018"},
]
PASSED = {"passed": True, "errors": [], "warnings": [], "pages": [], "checks": CHECKLIST}
WRONG_STUDENT = (
    "This scan is labeled for student 101030, but it was uploaded for "
    "student 101018. Check that this is the right student's work."
)


class FakeClient:
    """Records upload calls; rejects the first unforced upload if asked."""

    def __init__(self, reject=False, fail=False):
        self.reject = reject
        self.fail = fail
        self.calls = []

    def list_submissions(self):
        return []

    def upload_scan(self, filename, content, content_type, expected_student_id=None, force=False):
        self.calls.append({"filename": filename, "expected_student_id": expected_student_id,
                           "force": force})

        if self.fail:
            raise APIClientError("Unable to connect to the server. Please try again later.")

        if self.reject and not force:
            return {"accepted": False, "result": None, "message": "did not pass",
                    "upload_checks": {**PASSED, "passed": False, "errors": [WRONG_STUDENT], "checks": FAILED_CHECKLIST}}

        checks = ({**PASSED, "passed": False, "errors": [WRONG_STUDENT], "checks": FAILED_CHECKLIST} if force else PASSED)
        return {"accepted": True, "message": None, "upload_checks": checks,
                "result": {"is_mock": False, "pages": [
                    {"page_number": 1, "transcription": "I lik my dog", "status": "completed"},
                    {"page_number": 2, "transcription": None, "status": "completed"},
                ]}}


def open_upload(monkeypatch, client=None):
    monkeypatch.delenv("API_BASE_URL", raising=False)
    at = AppTest.from_file(APP_PATH, default_timeout=30)
    if client is not None:
        at.session_state["client"] = client
    at.run()
    at.switch_page(UPLOAD_PAGE)
    at.run()
    return at


def upload(at, name="scan.pdf", content=b"%PDF-1.4", mime="application/pdf"):
    at.file_uploader(key="upload_file").upload(name, content, mime).run()
    return at


def check_button(at):
    return next(b for b in at.button if b.label == "Check and transcribe")


def test_upload_page_is_in_navigation(monkeypatch):
    at = open_upload(monkeypatch)

    assert not at.exception
    assert at.title[0].value == "⬆️ Upload Scan"
    assert [i.value for i in at.info] == ["Choose a PDF or image to begin."]
    assert check_button(at).disabled


def test_invalid_student_id_is_rejected(monkeypatch):
    at = upload(open_upload(monkeypatch, FakeClient()))
    at.text_input(key="upload_student_id").set_value("12ab").run()

    assert [e.value for e in at.error] == ["A student ID has exactly 6 digits."]
    assert check_button(at).disabled


def test_passing_scan_shows_transcription(monkeypatch):
    client = FakeClient()
    at = upload(open_upload(monkeypatch, client))
    at.text_input(key="upload_student_id").set_value("101018").run()
    check_button(at).click().run()

    assert not at.exception
    assert client.calls == [{"filename": "scan.pdf", "expected_student_id": "101018", "force": False}]
    assert [s.value for s in at.success] == ["The scan passed every check."]
    assert at.text_area[0].value == "I lik my dog"
    assert "No transcription returned for this page." in [c.value for c in at.caption]


def test_failed_checks_are_shown_and_can_be_overridden(monkeypatch):
    client = FakeClient(reject=True)
    at = upload(open_upload(monkeypatch, client))
    at.text_input(key="upload_student_id").set_value("101018").run()
    check_button(at).click().run()

    assert [e.value for e in at.error] == [WRONG_STUDENT]
    assert at.subheader[0].value == "The scan did not pass the checks"
    assert len(at.text_area) == 0

    next(b for b in at.button if b.label == "Transcribe anyway").click().run()

    assert [c["force"] for c in client.calls] == [False, True]
    assert [e.value for e in at.error] == [f"Transcribed anyway: {WRONG_STUDENT}"]
    assert at.text_area[0].value == "I lik my dog"


def test_backend_error_is_shown(monkeypatch):
    at = upload(open_upload(monkeypatch, FakeClient(fail=True)))
    check_button(at).click().run()

    assert not at.exception
    assert [e.value for e in at.error] == ["Unable to connect to the server. Please try again later."]


def test_mock_mode_upload_explains_nothing_was_checked(monkeypatch):
    at = upload(open_upload(monkeypatch), name="scan.png", content=b"png", mime="image/png")
    check_button(at).click().run()

    assert not at.exception
    assert any("not checked or transcribed" in w.value for w in at.warning)
    assert any("Mock OCR" in i.value for i in at.info)


def test_upload_instructions_are_available(monkeypatch):
    at = open_upload(monkeypatch)

    assert at.expander[0].label == "How to upload"
    text = at.expander[0].markdown[0].value
    assert "One student per upload" in text
    assert "All pages in one PDF" in text
    assert "HEIC" in text


def checklist_text(at):
    return next(m.value for m in at.markdown if m.value.startswith("**Checks**"))


def test_passing_scan_shows_every_check(monkeypatch):
    at = upload(open_upload(monkeypatch, FakeClient()))
    at.text_input(key="upload_student_id").set_value("101018").run()
    check_button(at).click().run()

    text = checklist_text(at)
    assert "✅ **No damaged pages**" in text
    assert "✅ **Student ID matches** — read 101018 on page 1" in text


def test_failed_scan_checklist_marks_the_failure(monkeypatch):
    at = upload(open_upload(monkeypatch, FakeClient(reject=True)))
    check_button(at).click().run()

    text = checklist_text(at)
    assert "✅ **No damaged pages**" in text
    assert "❌ **Student ID matches** — label reads 101030, expected 101018" in text


def test_mock_mode_checklist_says_nothing_was_checked(monkeypatch):
    at = upload(open_upload(monkeypatch), name="scan.png", content=b"png", mime="image/png")
    check_button(at).click().run()

    assert "➖ **No damaged pages** — not checked in mock mode" in checklist_text(at)
