
import json
import pytest

from app.manifest_adapter import CompositionSample
from app.schemas import OCRResult
from app.run_experiment import (
    run_experiment,
    save_experiment,
)


def test_run_experiment(tmp_path):

    # Synthetic samples, not real student data
    samples = [
        CompositionSample(
            record_id="demo_001",
            image_paths=[
                tmp_path / "page1.png"
            ],
            verbatim_text="I lik my dog",
            preprocessing_version="v1",
        ),
        CompositionSample(
            record_id="demo_002",
            image_paths=[
                tmp_path / "page2.png"
            ],
            verbatim_text="We went to the prak",
            preprocessing_version="v1",
        ),
    ]

    # Fake model for testing pipeline logic
    def mock_transcriber(image_paths):
        if image_paths[0].name == "page1.png":
            text = "I like my dog"
        else:
            text = "We went to the prak"

        return OCRResult(
            verbatim=text,
            adult_readable=text,
            description="Synthetic test",
            uncertain_spans=[],
            notes=[],
            needs_review=False,
        )

    results, summary = run_experiment(
        samples=samples,
        transcriber=mock_transcriber,
        model_version="mock",
        prompt_version="test_v1",
        dataset_version="synthetic_v1",
    )

    assert len(results) == 2
    assert results[0]["wer"] == 0.25
    assert results[1]["wer"] == 0.0
    assert summary["num_samples"] == 2
    assert summary["experiment_type"] == "offline_mock"

    # Test saving output files
    output_dir = tmp_path / "results"

    csv_path, json_path = save_experiment(
        results, summary, output_dir
    )

    assert csv_path.exists()
    assert json_path.exists()

    saved_summary = json.loads(
        json_path.read_text()
    )

    assert saved_summary["num_samples"] == 2


@pytest.mark.parametrize("ignore_punctuation", [False, True])
def test_separate_adult_reference_and_missing_reference_denominator(tmp_path, ignore_punctuation):
    samples = [
        CompositionSample("paired", [tmp_path / "one.png"], "I lik", "v1", "I like"),
        CompositionSample("old-data", [tmp_path / "two.png"], "I lik", "v1"),
    ]

    def transcriber(paths):
        return OCRResult(
            verbatim="i lik." if ignore_punctuation else "i lik",
            adult_readable="i like!" if ignore_punctuation else "i like",
            description="Synthetic",
            uncertain_spans=[], notes=[], needs_review=False,
        )

    results, summary = run_experiment(
        samples, transcriber, "mock", "v1", "synthetic", ignore_case=True,
        ignore_punctuation=ignore_punctuation,
    )
    assert results[0]["reference"] == "I lik"
    assert results[0]["cer"] == 0
    assert results[0]["adult_cer"] == 0
    assert results[0]["adult_reference"] == "I like"
    assert results[1]["adult_cer"] is None
    assert summary["num_adult_samples"] == 1
    assert summary["mean_adult_wer"] == 0
    assert summary["scoring"]["ignore_case"] is True
    assert summary["scoring"]["punctuation_preserved"] is not ignore_punctuation


def test_checkpoints_survive_failure_and_invalidate_changed_inputs(tmp_path):
    first_image = tmp_path / "first.png"
    second_image = tmp_path / "second.png"
    first_image.write_bytes(b"synthetic-first")
    second_image.write_bytes(b"synthetic-second")
    samples = [
        CompositionSample("first", [first_image], "Dog", "v1", "Dog"),
        CompositionSample("second", [second_image], "Dog", "v1", "Dog"),
    ]
    calls = []

    def transcriber(paths):
        calls.append(paths[0].name)
        if len(calls) == 2:
            raise RuntimeError("Synthetic timeout")
        return OCRResult(
            verbatim="Dog", adult_readable="Dog", description="Synthetic",
            uncertain_spans=[], notes=[], needs_review=False,
        )

    settings = dict(
        samples=samples, transcriber=transcriber, model_version="mock",
        prompt_version="v1", dataset_version="synthetic",
        checkpoint_dir=tmp_path / "checkpoints",
    )
    with pytest.raises(RuntimeError, match="Synthetic timeout"):
        run_experiment(**settings)
    results, summary = run_experiment(**settings)
    assert len(results) == 2
    assert calls == ["first.png", "second.png", "second.png"]
    assert summary["num_samples"] == 2

    first_image.write_bytes(b"changed-image")
    run_experiment(**settings)
    assert calls[-1] == "first.png"
    assert len(calls) == 4

    run_experiment(**settings, ignore_case=True)
    assert len(calls) == 4
    run_experiment(**settings, ignore_case=True, ignore_punctuation=True)
    assert len(calls) == 4
    _, expanded_summary = run_experiment(
        **{**settings, "dataset_version": "expanded-synthetic"},
        checkpoint_namespace="synthetic",
    )
    assert len(calls) == 4
    assert expanded_summary["dataset_version"] == "expanded-synthetic"
    assert expanded_summary["checkpoint_namespace"] == "synthetic"
    samples[0].adult_translation_text = "A dog"
    updated_results, _ = run_experiment(**settings)
    assert updated_results[0]["adult_cer"] > 0
    assert len(calls) == 4
    run_experiment(**{**settings, "prompt_version": "v2"})
    assert len(calls) == 6
