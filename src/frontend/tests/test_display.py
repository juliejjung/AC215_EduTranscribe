from core.display import matches_search, thumbnail_data_uri, truncate
from core.mock_client import MockClient


# Test that short text is unchanged and missing text shows a dash
def test_truncate_short_and_missing():
    assert truncate("I lik my dog") == "I lik my dog"
    assert truncate(None) == "—"
    assert truncate("") == "—"


# Test that long text is cut at a word boundary with an ellipsis
def test_truncate_long():
    text = "my favrit game is tag becus I run fast and my frends chas me"
    preview = truncate(text, limit=20)

    assert preview == "my favrit game is…"
    assert len(preview) <= 21


# Test search by student ID and transcription, ignoring case and spaces
def test_matches_search():
    submission = MockClient().get_submission("900005_WIAT")

    assert matches_search(submission, "")
    assert matches_search(submission, "90000")
    assert matches_search(submission, "  SNOMAN ")
    assert not matches_search(submission, "beaver")


# Test that samples without AI output can still be found by student ID
def test_matches_search_without_transcription():
    submission = MockClient().get_submission("900003_WIAT")

    assert matches_search(submission, "900003")
    assert not matches_search(submission, "snoman")


# Test that thumbnails are small PNG data URIs
def test_thumbnail_data_uri():
    image = MockClient().get_page_image("900001_BEAVER", 1)
    uri = thumbnail_data_uri(image)

    assert uri.startswith("data:image/png;base64,")
    assert len(uri) < len(image)


def test_additional_instruments_are_supported():
    from core.schemas import Instrument, Submission

    for instrument in ("ONEDAY", "PETS"):
        submission = Submission(
            record_id=f"synthetic_{instrument}",
            student_id="synthetic",
            instrument=instrument,
            num_pages=1,
            ai_status="pending",
        )

        assert submission.instrument == Instrument(instrument)
