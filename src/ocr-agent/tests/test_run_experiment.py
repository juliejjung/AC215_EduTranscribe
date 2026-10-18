
import json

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
