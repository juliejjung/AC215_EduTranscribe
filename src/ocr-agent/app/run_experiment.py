
import csv
import hashlib
import json
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from time import perf_counter

from app.evaluate import evaluate_transcription, summarize_metrics
from app.schemas import OCRResult


def run_experiment(
    samples,
    transcriber,
    model_version,
    prompt_version,
    dataset_version,
    experiment_type="offline_mock",
    ignore_case=False,
    checkpoint_dir=None,
    inference_endpoint=None,
    ignore_punctuation=False,
    checkpoint_namespace=None,
):
    """
    Evaluate multiple handwriting compositions.

    transcriber: a function accepting image paths
                 and returning an OCRResult.
    """

    if not samples:
        raise ValueError("No samples to evaluate")

    if checkpoint_dir is not None:
        checkpoint_dir = Path(checkpoint_dir)
        checkpoint_dir.mkdir(parents=True, exist_ok=True)

    results = []

    for index, sample in enumerate(samples, start=1):
        print(f"Processing {index}/{len(samples)}", flush=True)

        checkpoint_path = None
        if checkpoint_dir is not None:
            identity = {
                "record_id": sample.record_id,
                "model_version": model_version,
                "prompt_version": prompt_version,
                "dataset_version": checkpoint_namespace or dataset_version,
                "experiment_type": experiment_type,
                "inference_endpoint": inference_endpoint,
                "preprocessing_version": sample.preprocessing_version,
                "image_hashes": [
                    hashlib.sha256(Path(path).read_bytes()).hexdigest()
                    for path in sample.image_paths
                ],
            }
            fingerprint = hashlib.sha256(
                json.dumps(identity, sort_keys=True).encode("utf-8")
            ).hexdigest()
            checkpoint_path = checkpoint_dir / f"{fingerprint}.json"

        if checkpoint_path is not None and checkpoint_path.is_file():
            checkpoint = json.loads(checkpoint_path.read_text(encoding="utf-8"))
            prediction = OCRResult.model_validate(checkpoint["prediction"])
            latency = checkpoint["latency_seconds"]
        else:
            start = perf_counter()
            prediction = transcriber(sample.image_paths)
            latency = perf_counter() - start
            if checkpoint_path is not None:
                with tempfile.NamedTemporaryFile(
                    mode="w", encoding="utf-8", dir=checkpoint_dir,
                    suffix=".tmp", delete=False,
                ) as file:
                    temporary_path = Path(file.name)
                    json.dump({
                        "prediction": prediction.model_dump(),
                        "latency_seconds": latency,
                    }, file, ensure_ascii=False)
                temporary_path.replace(checkpoint_path)

        # Compare against human-provided ground truth
        metrics = evaluate_transcription(
            reference=sample.verbatim_text,
            prediction=prediction.verbatim,
            ignore_case=ignore_case,
            ignore_punctuation=ignore_punctuation,
        )

        adult_metrics = {"cer": None, "wer": None}
        if sample.adult_translation_text and sample.adult_translation_text.strip():
            adult_metrics = evaluate_transcription(
                reference=sample.adult_translation_text,
                prediction=prediction.adult_readable,
                ignore_case=ignore_case,
                ignore_punctuation=ignore_punctuation,
            )

        result = {
            "record_id": sample.record_id,
            "num_pages": len(sample.image_paths),
            "reference": sample.verbatim_text,
            "prediction": prediction.verbatim,
            "adult_readable": prediction.adult_readable,
            "adult_reference": sample.adult_translation_text,
            "needs_review": prediction.needs_review,
            "ocr_character_count": len(prediction.verbatim),
            "uncertain_span_count": len(prediction.uncertain_spans),
            "cer": metrics["cer"],
            "wer": metrics["wer"],
            "adult_cer": adult_metrics["cer"],
            "adult_wer": adult_metrics["wer"],
            "latency_seconds": round(latency, 3),
        }
        results.append(result)

    summary = {
        "experiment_type": experiment_type,
        "model_version": model_version,
        "prompt_version": prompt_version,
        "dataset_version": dataset_version,
        "checkpoint_namespace": checkpoint_namespace or dataset_version,
        "preprocessing_versions": sorted({
            sample.preprocessing_version
            for sample in samples
        }),
        "timestamp_utc": datetime.now(
            timezone.utc
        ).isoformat(),
    }
    summary.update(summarize_metrics(
        results, ignore_case=ignore_case, ignore_punctuation=ignore_punctuation,
    ))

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
