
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


def test_ignore_case_preserves_spelling_and_punctuation_errors():
    assert evaluate_transcription("Dog", "dog")["cer"] > 0
    assert evaluate_transcription("Dog", "dog", ignore_case=True)["cer"] == 0
    assert evaluate_transcription("I lik", "i like", ignore_case=True)["cer"] > 0
    assert evaluate_transcription("Dog.", "dog", ignore_case=True)["cer"] > 0


@pytest.mark.parametrize("reference,prediction", [
    ("Hello, WORLD!", "hello world"),
    ("“Don’t.”", "dont"),
    ("!!!", "…"),
])
def test_ignore_case_and_unicode_punctuation(reference, prediction):
    assert evaluate_transcription(
        reference, prediction, ignore_case=True, ignore_punctuation=True,
    ) == {"cer": 0, "wer": 0}


def test_normalization_retains_spelling_and_word_boundary_errors():
    settings = {"ignore_case": True, "ignore_punctuation": True}
    assert evaluate_transcription("I lik.", "i like", **settings)["cer"] > 0
    assert evaluate_transcription("I went.", "iwent", **settings)["wer"] > 0
