import random

import pytest
from jiwer import wer

from app.spacing_metrics import add_spacing_scores, evaluate_spacing, normalize


@pytest.mark.parametrize("reference,prediction", [
    ("I want a puppy", "Iwant apuppy"),
    ("ab c", "a bc"),
    ("a b c d", "abcd"),
    ("I\tWant a Puppy!", "iwant\na\u00a0puppy"),
])
def test_spacing_alone_is_free(reference, prediction):
    assert evaluate_spacing(reference, prediction) == {
        "cer_no_spaces": 0, "wer_boundary_tolerant": 0,
    }


@pytest.mark.parametrize("prediction", ["I want cat", "I want", "I really want dog", "dog want I", ""])
def test_content_errors_are_not_erased(prediction):
    scores = evaluate_spacing("I want dog", prediction)
    assert scores["cer_no_spaces"] > 0
    assert scores["wer_boundary_tolerant"] > 0


def test_mixed_spelling_spacing_limitation_is_explicit():
    assert evaluate_spacing("I want a dog", "Iwantacat")["wer_boundary_tolerant"] == 1
    assert evaluate_spacing("I want a dog", "I want a cat")["wer_boundary_tolerant"] == .25


def test_tolerant_word_score_never_exceeds_standard_score():
    rng = random.Random(216)
    for _ in range(150):
        reference = " ".join(rng.choices(["a", "b", "ab", "ba"], k=rng.randint(1, 6)))
        prediction = " ".join(rng.choices(["a", "b", "ab", "ba"], k=rng.randint(0, 6)))
        result = evaluate_spacing(reference, prediction)
        assert result["wer_boundary_tolerant"] <= round(wer(reference, prediction), 4)


def test_raw_strings_and_standard_metrics_preserved():
    row = dict(reference="A b!", prediction="ab", adult_reference="A b!",
               adult_readable="ab", cer=.5, wer=1)
    original = row.copy()
    add_spacing_scores([row])
    assert all(row[key] == value for key, value in original.items())
    assert row["adult_cer_no_spaces"] == 0


def test_empty_normalized_reference_rejected():
    with pytest.raises(ValueError):
        evaluate_spacing(" ! \t", "anything")
