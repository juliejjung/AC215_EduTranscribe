
import argparse
import json
from jiwer import cer, wer


def evaluate_transcription(
    reference: str,
    prediction: str
) -> dict:
    """
    Compare OCR prediction against ground truth.

    reference: human-provided verbatim transcription
    prediction: model-generated verbatim transcription
    """

    if not reference.strip():
        raise ValueError("Ground truth cannot be empty")

    results = {
        "cer": round(cer(reference, prediction), 4),
        "wer": round(wer(reference, prediction), 4)
    }

    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Evaluate OCR transcription accuracy"
    )

    parser.add_argument("--reference", required=True)
    parser.add_argument("--prediction", required=True)

    args = parser.parse_args()

    metrics = evaluate_transcription(
        reference=args.reference,
        prediction=args.prediction
    )

    print(json.dumps(metrics, indent=2))
