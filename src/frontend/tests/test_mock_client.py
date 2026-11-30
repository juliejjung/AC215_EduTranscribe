from core.api_client import HttpClient, get_client
from core.mock_client import MockClient
from core.schemas import AIStatus, ReviewStatus, TeacherReview


# Test that the synthetic data loads and covers all writing tasks
def test_list_submissions():
    submissions = MockClient().list_submissions()

    assert len(submissions) > 0
    assert {s.instrument.value for s in submissions} == {
        "BEAVER",
        "TEWL",
        "WIAT",
    }


# Test that record IDs follow the data processor format
def test_record_id_format():
    for s in MockClient().list_submissions():
        assert s.record_id == f"{s.student_id}_{s.instrument.value}"


# Test that each page renders as a PNG image
def test_page_image_is_png():
    client = MockClient()

    for s in client.list_submissions():
        for page in range(1, s.num_pages + 1):
            image = client.get_page_image(s.record_id, page)
            assert image.startswith(b"\x89PNG")


# Test that saving unchanged AI output marks the review as approved
def test_submit_review_approved():
    client = MockClient()
    s = client.get_submission("900001_BEAVER")

    updated = client.submit_review(
        s.record_id,
        TeacherReview(
            transcription=s.ai_transcription,
            interpretation=s.ai_interpretation,
        ),
    )

    assert updated.review_status == ReviewStatus.APPROVED
    assert updated.reviewed_at is not None


# Test that editing the AI output marks the review as edited
def test_submit_review_edited():
    client = MockClient()
    s = client.get_submission("900001_BEAVER")

    updated = client.submit_review(
        s.record_id,
        TeacherReview(
            transcription=s.ai_transcription,
            interpretation="The beaver built a dam.",
        ),
    )

    assert updated.review_status == ReviewStatus.EDITED
    assert client.get_submission(s.record_id).teacher_interpretation == (
        "The beaver built a dam."
    )


# Test that flagging takes priority over edits
def test_submit_review_flagged():
    client = MockClient()

    updated = client.submit_review(
        "900005_WIAT",
        TeacherReview(transcription="x", interpretation="y", flagged=True),
    )

    assert updated.review_status == ReviewStatus.FLAGGED


# Test that samples without AI output have no transcription
def test_incomplete_ai_has_no_output():
    for s in MockClient().list_submissions():
        if s.ai_status != AIStatus.COMPLETED:
            assert s.ai_transcription is None


# Test that the client is chosen from API_BASE_URL
def test_get_client(monkeypatch):
    monkeypatch.delenv("API_BASE_URL", raising=False)
    assert isinstance(get_client(), MockClient)

    monkeypatch.setenv("API_BASE_URL", "http://api:8000/")
    client = get_client()
    assert isinstance(client, HttpClient)
    assert client.base_url == "http://api:8000"


def test_mock_upload_says_checks_did_not_run():
    from core.mock_client import MockClient

    outcome = MockClient().upload_scan("scan.png", b"png", "image/png",
                                       student_id="101018", instrument="TEWL")

    assert outcome["accepted"] is True
    assert outcome["result"]["is_mock"] is True
    assert "not checked" in outcome["upload_checks"]["warnings"][0]


def test_mock_upload_is_added_to_the_list():
    from core.mock_client import MockClient
    from core.schemas import AIStatus, Instrument

    client = MockClient()
    before = len(client.list_submissions())
    record_id = client.upload_scan("scan.png", b"png", "image/png",
                                   student_id="101018", instrument="TEWL")["result"]["record_id"]

    assert len(client.list_submissions()) == before + 1
    saved = client.get_submission(record_id)
    assert saved.student_id == "101018"
    assert saved.instrument == Instrument.TEWL
    assert saved.ai_status == AIStatus.PENDING
    assert client.get_page_image(record_id, 1).startswith(b"\x89PNG")
