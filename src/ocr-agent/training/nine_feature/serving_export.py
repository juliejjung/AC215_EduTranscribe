"""Export an in-memory fitted logistic pipeline; never deserialize model uploads."""

import math

import numpy as np
from sklearn.feature_selection import VarianceThreshold
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import StandardScaler

FEATURES = (
    "page_count", "ocr_character_count", "uncertain_span_count", "ocr_needs_review",
    "ocr_word_count", "uncertainty_per_100_characters", "unclear_marker_count",
    "adult_character_count", "adult_to_verbatim_length_ratio",
)


def export_model(pipeline, names):
    if tuple(names) != FEATURES:
        raise ValueError("Exporter requires the serving nine-feature order")
    steps = list(pipeline.named_steps.values())
    if len(steps) != 3 or not all(isinstance(step, kind) for step, kind in zip(
        steps, (VarianceThreshold, StandardScaler, LogisticRegression)
    )):
        raise ValueError("Only the audited logistic pipeline can be exported")
    selector, scaler, model = steps
    if model.classes_.tolist() != [0, 1]:
        raise ValueError("Expected binary class order [0, 1]")
    mask = selector.get_support()
    if len(mask) != len(FEATURES):
        raise ValueError("Wrong input dimension")
    coefficients = model.coef_[0].astype(float)
    scales = scaler.scale_ if scaler.with_std else np.ones(len(coefficients))
    means = scaler.mean_ if scaler.with_mean else np.zeros(len(coefficients))
    transformed = coefficients / scales
    intercept = float(model.intercept_[0] - np.dot(transformed, means))
    original = np.zeros(len(FEATURES))
    original[mask] = transformed
    if not np.isfinite(original).all() or not math.isfinite(intercept):
        raise ValueError("Nonfinite export")
    return {
        "format": "affine-logistic-json-v1",
        "model_id": "ms5-v5-nine-feature-logistic-candidate",
        "features": list(FEATURES),
        "coefficients": original.tolist(),
        "intercept": intercept,
        "threshold": 0.5,
        "label_cutoff_cer_no_spaces": 0.15,
        "input_profile": {
            "prompt_version": "v5", "model": "gpt-6.1-terra",
            "system_prompt_sha256": "bdd78ef782ebf6a1b2d031726faa833f775beb887fa665a064cb3110b458f3d6",
            "cross_document_memory": False,
        },
        "status": "development_candidate",
        "export_method": "Exact affine composition of fitted variance selection, scaling and logistic regression",
    }


def probabilities(bundle, values):
    x = np.asarray(values, dtype=float)
    if x.ndim != 2 or x.shape[1] != len(FEATURES) or not np.isfinite(x).all():
        raise ValueError("Expected finite nine-feature rows")
    logits = x @ np.asarray(bundle["coefficients"]) + bundle["intercept"]
    result = np.empty(len(logits))
    positive = logits >= 0
    result[positive] = 1 / (1 + np.exp(-logits[positive]))
    exponential = np.exp(logits[~positive])
    result[~positive] = exponential / (1 + exponential)
    return result


def verify_export(pipeline, bundle, values, tolerance=1e-10):
    expected = pipeline.predict_proba(values)[:, 1]
    actual = probabilities(bundle, values)
    error = float(np.max(np.abs(expected - actual)))
    disagreements = int(np.sum((expected >= .5) != (actual >= .5)))
    if not math.isfinite(error) or error > tolerance or disagreements:
        raise ValueError("Export does not preserve probabilities and decisions")
    return {"rows_checked": len(expected), "max_probability_absolute_difference": error,
            "decision_disagreements_at_0_5": disagreements}


def evaluate_gate(metrics, policy, verification):
    """Fail closed on insufficient evidence, missing metrics, or export mismatch."""
    recall = float(policy["min_recall"])
    workload = float(policy["max_review_fraction"])
    groups = int(policy["min_positive_student_groups"])
    tolerance = float(policy["max_export_probability_error"])
    if (not 0 < recall <= 1 or not 0 < workload < 1 or groups < 1
            or not 0 < tolerance <= 1e-6 or policy["decision_threshold"] != .5
            or policy["recipe"] != "new_nine_feature_logistic"):
        raise ValueError("Invalid gate configuration")
    checks = {}
    try:
        checks["training_selection_compatible"] = metrics["selected_by_training_oof"] == policy["recipe"]
        observed = metrics["models"][policy["recipe"]]["policies"]["default_0_5"]
        checks["fixed_classification_threshold"] = observed["threshold"] == .5
        checks["recall"] = math.isfinite(float(observed["recall"])) and observed["recall"] >= recall
        checks["review_fraction"] = (
            math.isfinite(float(observed["review_fraction"]))
            and 0 <= observed["review_fraction"] <= workload
        )
        checks["positive_student_groups"] = metrics["dataset"]["validation"]["positive_student_groups"] >= groups
        checks["export_equivalence"] = (
            verification["rows_checked"] > 0
            and math.isfinite(verification["max_probability_absolute_difference"])
            and verification["max_probability_absolute_difference"] <= tolerance
            and verification["decision_disagreements_at_0_5"] == 0
        )
    except (KeyError, TypeError, ValueError):
        checks["complete_finite_evidence"] = False
    return {"accepted": bool(checks) and all(checks.values()), "checks": checks,
            "failed_checks": [name for name, passed in checks.items() if not passed],
            "scope": policy["scope"], "production_approved": False}
