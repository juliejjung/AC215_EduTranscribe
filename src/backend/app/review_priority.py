"""Review-priority classifier inference."""

from functools import lru_cache

import joblib

FEATURES = (
    "page_count",
    "ocr_character_count",
    "uncertain_span_count",
    "ocr_needs_review",
)


@lru_cache(maxsize=1)
def load_classifier(model_path: str):
    """Load the trusted trained classifier once."""
    artifact = joblib.load(model_path)

    if tuple(artifact["feature_names"]) != FEATURES:
        raise ValueError("Classifier feature schema mismatch")

    return artifact["model"]


def predict_review_priority(
    *,
    model_path: str,
    page_count: int,
    ocr_result: dict,
) -> dict:
    """Predict advisory review priority from OCR output."""

    model = load_classifier(model_path)

    features = [[
        page_count,
        len(ocr_result["verbatim"]),
        len(ocr_result.get("uncertain_spans") or []),
        int(ocr_result.get("needs_review", False)),
    ]]

    score = float(model.predict_proba(features)[0][1])
    flag = bool(model.predict(features)[0])

    return {
        "priority_score": score,
        "priority_flag": flag,
        "priority_model_version": "review-priority-200-20261112",
    }
