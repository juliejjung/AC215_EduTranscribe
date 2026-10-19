
import pytest

from app.evaluate import evaluate_transcription


def test_perfect_transcription():
    result = evaluate_transcription(
        "I lik my dog",
        "I lik my dog"
    )

    assert result["cer"] == 0.0
    assert result["wer"] == 0.0


def test_spelling_correction_counts_as_error():
    result = evaluate_transcription(
        "I lik my dog",
        "I like my dog"
    )

    assert result["cer"] == pytest.approx(0.0833)
    assert result["wer"] == pytest.approx(0.25)


def test_empty_ground_truth():
    with pytest.raises(ValueError):
        evaluate_transcription("", "hello")


def test_empty_prediction():
    result = evaluate_transcription(
        "hello",
        ""
    )

    assert result["cer"] == 1.0
    assert result["wer"] == 1.0
