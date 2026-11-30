"""Recalculate scores from an experiment's saved reference and prediction text."""

import argparse
import csv
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

from app.evaluate import evaluate_transcription, summarize_metrics
from app.run_experiment import save_experiment


def rescore_experiment(results_dir, *, ignore_case=False, ignore_punctuation=False):
    directory = Path(results_dir)
    csv_path = directory / "experiment_results.csv"
    summary_path = directory / "experiment_summary.json"
    with csv_path.open(encoding="utf-8-sig", newline="") as file:
        reader = csv.DictReader(file)
        if not {"reference", "prediction"}.issubset(reader.fieldnames or []):
            raise ValueError("Results must contain reference and prediction columns")
        rows = list(reader)
    summary = json.loads(summary_path.read_text(encoding="utf-8"))
    for row in rows:
        metrics = evaluate_transcription(
            row["reference"], row["prediction"],
            ignore_case=ignore_case, ignore_punctuation=ignore_punctuation,
        )
        row.update(metrics)
        adult_metrics = {"cer": None, "wer": None}
        if row.get("adult_reference", "").strip():
            adult_metrics = evaluate_transcription(
                row["adult_reference"], row["adult_readable"],
                ignore_case=ignore_case, ignore_punctuation=ignore_punctuation,
            )
        row["adult_cer"] = adult_metrics["cer"]
        row["adult_wer"] = adult_metrics["wer"]

    summary["previous_scoring"] = summary.get("scoring")
    summary.update(summarize_metrics(
        rows, ignore_case=ignore_case, ignore_punctuation=ignore_punctuation,
    ))
    summary["rescored_at_utc"] = datetime.now(timezone.utc).isoformat()
    summary["source_results_sha256"] = hashlib.sha256(csv_path.read_bytes()).hexdigest()
    summary["source_summary_sha256"] = hashlib.sha256(summary_path.read_bytes()).hexdigest()
    summary["scoring_code_sha256"] = hashlib.sha256(
        Path(__file__).with_name("evaluate.py").read_bytes()
    ).hexdigest()
    paths = save_experiment(rows, summary, directory / "normalized")
    return paths, summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--results-dir", required=True)
    parser.add_argument("--ignore-case", action="store_true")
    parser.add_argument("--ignore-punctuation", action="store_true")
    args = parser.parse_args()
    paths, summary = rescore_experiment(
        args.results_dir, ignore_case=args.ignore_case,
        ignore_punctuation=args.ignore_punctuation,
    )
    print(json.dumps(summary, indent=2))
    for path in paths:
        print(f"Saved: {path}")
