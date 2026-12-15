from pathlib import Path

from streamlit.testing.v1 import AppTest

# local imports
from core.api_client import APIClientError
from core.navigation import UPLOAD_PAGE
from core.schemas import Instrument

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
FAILED = {**PASSED, "passed": False, "errors": [], "checks": FAILED_CHECKLIST}
WRONG_STUDENT = (
    "This scan is labeled for student 101030, but it was uploaded for "
    "student 101018. Check that this is the right student's work."
)
FAILED["errors"] = [WRONG_STUDENT]


class FakeClient:
    """Records upload calls; rejects the first unforced upload if asked."""

    def __init__(self, reject=False, fail=False):
        self.reject = reject
        self.fail = fail
        self.calls = []

    def list_submissions(self):
        return []

    def upload_scan(self, filename, content, content_type, student_id, instrument, force=False):
        self.calls.append({"filename": filename, "student_id": student_id,
                           "instrument": instrument, "force": force})

        if self.fail:
            raise APIClientError("Unable to connect to the server. Please try again later.")

        if self.reject and not force:
            return {"accepted": False, "result": None, "message": "did not pass",
                    "upload_checks": FAILED}

        return {"accepted": True, "message": None,
                "upload_checks": FAILED if force else PASSED,
                "result": {"record_id": "upload-abc", "page_count": 2,
                           "student_id": student_id, "instrument": instrument,
                           "forced": force}}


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


def fill(at, student_id="101018", instrument=Instrument.TEWL):
    at.text_input(key="upload_student_id").set_value(student_id).run()
    if instrument is not None:
        at.selectbox(key="upload_instrument").set_value(instrument).run()
    return at


def button(at, label):
    return next(b for b in at.button if b.label == label)


def check_button(at):
    return button(at, "Check and save")


def ready(monkeypatch, client=None):
    """Upload page with a file, student ID and writing task filled in."""
    return fill(upload(open_upload(monkeypatch, client)))


def test_upload_page_is_in_navigation(monkeypatch):
    at = open_upload(monkeypatch)

    assert not at.exception
    assert at.title[0].value == "Upload Scan"
    assert [i.value for i in at.info] == ["Choose a PDF or image to begin."]
    assert check_button(at).disabled


def test_invalid_student_id_is_rejected(monkeypatch):
    at = fill(upload(open_upload(monkeypatch, FakeClient())), student_id="12ab")

    assert [e.value for e in at.error] == ["A student ID has exactly 6 digits."]
    assert check_button(at).disabled


def test_student_id_and_writing_task_are_required(monkeypatch):
    at = upload(open_upload(monkeypatch, FakeClient()))

    assert check_button(at).disabled
    assert "Enter the student ID and choose the writing task to continue." in [i.value for i in at.info]

    fill(at, instrument=None)
    assert check_button(at).disabled

    fill(at)
    assert not check_button(at).disabled


def test_writing_task_options_use_display_labels(monkeypatch):
    at = open_upload(monkeypatch, FakeClient())

    assert at.selectbox(key="upload_instrument").options == ["Beaver", "TEWL", "WIAT", "One Day", "Pets"]


def test_passing_scan_is_saved(monkeypatch):
    client = FakeClient()
    at = ready(monkeypatch, client)
    check_button(at).click().run()

    assert not at.exception
    assert client.calls == [{"filename": "scan.pdf", "student_id": "101018",
                             "instrument": "TEWL", "force": False}]
    assert at.subheader[0].value == "Scan saved"
    assert [s.value for s in at.success] == ["The scan passed every check."]
    assert any("Saved 2 pages for student 101018 (TEWL)" in m.value for m in at.markdown)


def test_saved_scan_cannot_be_sent_twice(monkeypatch):
    client = FakeClient()
    at = ready(monkeypatch, client)
    check_button(at).click().run()

    assert check_button(at).disabled
    assert len(client.calls) == 1


def test_saved_scan_opens_in_writing_review(monkeypatch):
    at = ready(monkeypatch, FakeClient())
    check_button(at).click().run()
    button(at, "Open in Writing Review").click().run()

    assert at.session_state["selected_record_id"] == "upload-abc"


def test_failed_checks_are_shown_and_can_be_overridden(monkeypatch):
    client = FakeClient(reject=True)
    at = ready(monkeypatch, client)
    check_button(at).click().run()

    assert [e.value for e in at.error] == [WRONG_STUDENT]
    assert at.subheader[0].value == "The scan did not pass the checks"
    assert not any(b.label == "Open in Writing Review" for b in at.button)

    button(at, "Save anyway").click().run()

    assert [c["force"] for c in client.calls] == [False, True]
    assert at.subheader[0].value == "Scan saved"
    assert [e.value for e in at.error] == [f"Saved anyway: {WRONG_STUDENT}"]


def test_changing_the_student_clears_the_outcome(monkeypatch):
    at = ready(monkeypatch, FakeClient())
    check_button(at).click().run()
    fill(at, student_id="101019")

    assert not any(s.value == "Scan saved" for s in at.subheader)
    assert not check_button(at).disabled


def test_backend_error_is_shown(monkeypatch):
    at = ready(monkeypatch, FakeClient(fail=True))
    check_button(at).click().run()

    assert not at.exception
    assert [e.value for e in at.error] == ["Unable to connect to the server. Please try again later."]


def test_mock_mode_upload_explains_nothing_was_checked(monkeypatch):
    at = fill(upload(open_upload(monkeypatch), name="scan.png", content=b"png", mime="image/png"))
    check_button(at).click().run()

    assert not at.exception
    assert any("not checked or saved" in w.value for w in at.warning)


def test_mock_mode_upload_opens_in_writing_review(monkeypatch):
    at = fill(upload(open_upload(monkeypatch), name="scan.png", content=b"png", mime="image/png"))
    check_button(at).click().run()
    button(at, "Open in Writing Review").click().run()

    assert not at.exception
    record_id = at.session_state["selected_record_id"]
    assert record_id.startswith("upload-mock-")
    assert at.title[0].value == "Student 101018 · TEWL"
    assert button(at, "Transcribe writing")
    assert not at.info


def test_upload_instructions_are_available(monkeypatch):
    at = open_upload(monkeypatch)

    assert at.expander[0].label == "How to upload"
    text = at.expander[0].markdown[0].value
    assert "One student per upload" in text
    assert "All pages in one PDF" in text
    assert "HEIC" in text
    assert "both are required" in text


def checklist_text(at):
    return next(m.value for m in at.markdown if m.value.startswith("**Checks**"))


def test_passing_scan_shows_every_check(monkeypatch):
    at = ready(monkeypatch, FakeClient())
    check_button(at).click().run()

    text = checklist_text(at)
    assert '<span class="workspace-badge workspace-badge--done">Ready</span> **No damaged pages**' in text
    assert '<span class="workspace-badge workspace-badge--done">Ready</span> **Student ID matches** — read 101018 on page 1' in text


def test_failed_scan_checklist_marks_the_failure(monkeypatch):
    at = ready(monkeypatch, FakeClient(reject=True))
    check_button(at).click().run()

    text = checklist_text(at)
    assert '<span class="workspace-badge workspace-badge--done">Ready</span> **No damaged pages**' in text
    assert '<span class="workspace-badge workspace-badge--retry">Needs attention</span> **Student ID matches** — label reads 101030, expected 101018' in text


def test_mock_mode_checklist_says_nothing_was_checked(monkeypatch):
    at = fill(upload(open_upload(monkeypatch), name="scan.png", content=b"png", mime="image/png"))
    check_button(at).click().run()

    assert ('<span class="workspace-badge workspace-badge--neutral">Not checked</span> '
            '**No damaged pages** — not checked in mock mode') in checklist_text(at)
