
import csv
import json
from datetime import datetime, timezone
from pathlib import Path
from time import perf_counter

from app.evaluate import evaluate_transcription


def run_experiment(
    samples,
    transcriber,
    model_version,
    prompt_version,
    dataset_version,
    experiment_type="offline_mock",
):
    """
    Evaluate multiple handwriting compositions.

    transcriber: a function accepting image paths
                 and returning an OCRResult.
    """

    if not samples:
        raise ValueError("No samples to evaluate")

    results = []

    for index, sample in enumerate(samples, start=1):
        print(f"Processing {index}/{len(samples)}")

        start = perf_counter()

        # Run OCR on all pages of one composition
        prediction = transcriber(sample.image_paths)

        latency = perf_counter() - start

        # Compare against human-provided ground truth
        metrics = evaluate_transcription(
            reference=sample.verbatim_text,
            prediction=prediction.verbatim,
        )

        results.append({
            "record_id": sample.record_id,
            "num_pages": len(sample.image_paths),
            "reference": sample.verbatim_text,
            "prediction": prediction.verbatim,
            "adult_readable": prediction.adult_readable,
            "needs_review": prediction.needs_review,
            "cer": metrics["cer"],
            "wer": metrics["wer"],
            "latency_seconds": round(latency, 3),
        })

    summary = {
        "experiment_type": experiment_type,
        "model_version": model_version,
        "prompt_version": prompt_version,
        "dataset_version": dataset_version,
        "preprocessing_versions": sorted({
            sample.preprocessing_version
            for sample in samples
        }),
        "timestamp_utc": datetime.now(
            timezone.utc
        ).isoformat(),
        "num_samples": len(results),

        # Macro-average across compositions
        "mean_cer": round(
            sum(r["cer"] for r in results) / len(results), 4
        ),
        "mean_wer": round(
            sum(r["wer"] for r in results) / len(results), 4
        ),
    }

    return results, summary


def save_experiment(results, summary, output_dir):
    """Save experiment artifacts to an approved location."""

    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    csv_path = output_dir / "experiment_results.csv"
    json_path = output_dir / "experiment_summary.json"

    with csv_path.open(
        "w", newline="", encoding="utf-8"
    ) as file:
        writer = csv.DictWriter(
            file,
            fieldnames=results[0].keys()
        )
        writer.writeheader()
        writer.writerows(results)

    with json_path.open(
        "w", encoding="utf-8"
    ) as file:
        json.dump(summary, file, indent=2)

    return csv_path, json_path
