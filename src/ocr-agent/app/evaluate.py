
import argparse
import json
import unicodedata
from jiwer import cer, wer


def evaluate_transcription(
    reference: str,
    prediction: str,
    *,
    ignore_case: bool = False,
    ignore_punctuation: bool = False,
) -> dict:
    """
    Compare OCR prediction against ground truth.

    reference: human-provided verbatim transcription
    prediction: model-generated verbatim transcription
    """

    if not reference.strip():
        raise ValueError("Ground truth cannot be empty")

    if ignore_case:
        reference = reference.lower()
        prediction = prediction.lower()

    if ignore_punctuation:
        reference = "".join(
            char for char in reference if not unicodedata.category(char).startswith("P")
        )
        prediction = "".join(
            char for char in prediction if not unicodedata.category(char).startswith("P")
        )

    results = {
        "cer": round(cer(reference, prediction), 4),
        "wer": round(wer(reference, prediction), 4)
    }

    return results


def summarize_metrics(results, *, ignore_case=False, ignore_punctuation=False):
    """Summarize per-composition scores, including older CSV rows."""
    if not results:
        raise ValueError("No results to summarize")
    adult_results = [row for row in results if row.get("adult_cer") not in (None, "")]
    return {
        "num_samples": len(results),
        "num_adult_samples": len(adult_results),
        "scoring": {
            "ignore_case": ignore_case,
            "punctuation_preserved": not ignore_punctuation,
            "punctuation_normalization": "remove_unicode_punctuation" if ignore_punctuation else "preserve",
            "aggregation": "macro_average_per_composition",
        },
        "mean_cer": round(sum(float(row["cer"]) for row in results) / len(results), 4),
        "mean_wer": round(sum(float(row["wer"]) for row in results) / len(results), 4),
        "mean_adult_cer": (
            round(sum(float(row["adult_cer"]) for row in adult_results) / len(adult_results), 4)
            if adult_results else None
        ),
        "mean_adult_wer": (
            round(sum(float(row["adult_wer"]) for row in adult_results) / len(adult_results), 4)
            if adult_results else None
        ),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Evaluate OCR transcription accuracy"
    )

    parser.add_argument("--reference", required=True)
    parser.add_argument("--prediction", required=True)
    parser.add_argument("--ignore-case", action="store_true")
    parser.add_argument("--ignore-punctuation", action="store_true")

    args = parser.parse_args()

    metrics = evaluate_transcription(
        reference=args.reference,
        prediction=args.prediction,
        ignore_case=args.ignore_case,
        ignore_punctuation=args.ignore_punctuation,
    )

    print(json.dumps(metrics, indent=2))
