import csv

from app.rescore_experiment import rescore_experiment
from app.run_experiment import save_experiment


def test_rescore_saved_predictions_preserves_source_and_metadata(tmp_path):
    results = [
        {
            "record_id": "synthetic-paired",
            "reference": "I lik, my dog.", "prediction": "i lik my dog",
            "adult_reference": "I like my dog.", "adult_readable": "i like my dog!",
            "cer": 0.5, "wer": 0.5, "adult_cer": 0.5, "adult_wer": 0.5,
        },
        {
            "record_id": "synthetic-unpaired",
            "reference": "Dog.", "prediction": "dog",
            "adult_reference": None, "adult_readable": "dog",
            "cer": 0.5, "wer": 0.5, "adult_cer": None, "adult_wer": None,
        },
    ]
    summary = {"model_version": "synthetic-model", "scoring": {"ignore_case": False}}
    csv_path, summary_path = save_experiment(results, summary, tmp_path)
    original_csv = csv_path.read_bytes()
    original_summary = summary_path.read_bytes()
    paths, normalized = rescore_experiment(
        tmp_path, ignore_case=True, ignore_punctuation=True,
    )
    assert csv_path.read_bytes() == original_csv
    assert summary_path.read_bytes() == original_summary
    assert normalized["model_version"] == "synthetic-model"
    assert normalized["num_samples"] == 2
    assert normalized["num_adult_samples"] == 1
    assert normalized["mean_cer"] == 0
    assert normalized["mean_adult_cer"] == 0
    assert normalized["scoring"]["punctuation_preserved"] is False
    assert normalized["previous_scoring"] == summary["scoring"]
    with paths[0].open(newline="") as file:
        rescored = list(csv.DictReader(file))
    assert rescored[0]["reference"] == "I lik, my dog."
    assert rescored[0]["prediction"] == "i lik my dog"
    assert rescored[1]["adult_cer"] == ""
