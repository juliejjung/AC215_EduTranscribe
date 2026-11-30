"""Supplemental OCR metrics; preserve standard CER/WER for comparability.

CER removes all Unicode whitespace. Boundary-tolerant WER is a nonstandard
diagnostic: exact concatenations can match at zero cost, but spelling errors
inside joined words are still charged by token edits. It is not whitespace-free
WER, and its denominator remains the reference's word count.
"""
import unicodedata

from jiwer import cer


SCORING_POLICY = {
    "version": "spacing-v1",
    "ignore_case": True,
    "punctuation_normalization": "remove_unicode_punctuation",
    "cer_no_spaces": "remove_all_unicode_whitespace_then_character_edit_distance",
    "wer_boundary_tolerant": "nonstandard_token_edits_with_zero_cost_exact_concatenation_matches",
    "wer_denominator": "normalized_reference_word_count",
    "limitation": "Mixed spelling and spacing errors may still incur token edits; this is not standard WER.",
    "aggregation": "macro_average_per_composition",
}


def normalize(text):
    return "".join(c for c in text.lower() if not unicodedata.category(c).startswith("P"))


def _concatenation_end(reference, hypothesis, i, j):
    """Return the shortest exact span match, or None if prefixes diverge."""
    left, right = reference[i], hypothesis[j]
    end_i, end_j = i + 1, j + 1
    while left != right:
        if len(left) < len(right) and right.startswith(left) and end_i < len(reference):
            left += reference[end_i]
            end_i += 1
        elif len(right) < len(left) and left.startswith(right) and end_j < len(hypothesis):
            right += hypothesis[end_j]
            end_j += 1
        else:
            return None
    return end_i, end_j


def boundary_tolerant_word_errors(reference, hypothesis):
    """Minimum token edit count plus free exact split/join matches (no reordering)."""
    n, m = len(reference), len(hypothesis)
    costs = [[n + m + 1] * (m + 1) for _ in range(n + 1)]
    costs[0][0] = 0
    for i in range(n + 1):
        for j in range(m + 1):
            cost = costs[i][j]
            if i < n:
                costs[i + 1][j] = min(costs[i + 1][j], cost + 1)
            if j < m:
                costs[i][j + 1] = min(costs[i][j + 1], cost + 1)
            if i < n and j < m:
                costs[i + 1][j + 1] = min(
                    costs[i + 1][j + 1], cost + (reference[i] != hypothesis[j])
                )
                match = _concatenation_end(reference, hypothesis, i, j)
                if match:
                    a, b = match
                    costs[a][b] = min(costs[a][b], cost)
    return costs[n][m]


def evaluate_spacing(reference, prediction):
    reference, prediction = normalize(reference), normalize(prediction)
    ref_chars = "".join(c for c in reference if not c.isspace())
    pred_chars = "".join(c for c in prediction if not c.isspace())
    if not ref_chars:
        raise ValueError("Ground truth is empty after normalization")
    ref_words, pred_words = reference.split(), prediction.split()
    return {
        "cer_no_spaces": round(cer(ref_chars, pred_chars), 4),
        "wer_boundary_tolerant": round(
            boundary_tolerant_word_errors(ref_words, pred_words) / len(ref_words), 4
        ),
    }


def add_spacing_scores(rows):
    """Add scores without modifying raw reference or prediction strings."""
    for row in rows:
        row.update(evaluate_spacing(row["reference"], row["prediction"]))
        adult = {"cer_no_spaces": None, "wer_boundary_tolerant": None}
        if (row.get("adult_reference") or "").strip():
            adult = evaluate_spacing(row["adult_reference"], row["adult_readable"])
        row.update({"adult_" + key: value for key, value in adult.items()})
    return rows
