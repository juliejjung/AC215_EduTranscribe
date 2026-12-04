# Aggregate Evidence for the MS4 OCR, Priority, and Memory README

This summary contains aggregate development metrics and source-artifact hashes only. Source experiments are retained in authorized project storage; no student identifiers, writing, or reference text are included here. Error-rate means, precision, and recall are fractions unless explicitly named `mean_percent`. Counts are whole numbers; `change_percentage_points` reports percentage-point differences.

```json
{
  "documented_on": "2026-12-03",
  "scope": "Aggregate development evidence only; no student-level data or final-test claim.",
  "selected_profile": {
    "prompt_version": "v5",
    "model": "gpt-6.1-terra",
    "cross_document_ocr_retrieval": false,
    "priority_threshold": 0.5
  },
  "v5_paired_development_pilot": {
    "paired_compositions": 20,
    "lower_is_better": true,
    "ignore_case": true,
    "ignore_punctuation": true,
    "status": "development_comparison_not_final_holdout_evaluation",
    "metrics": {
      "cer": {
        "baseline_mean": 0.063975,
        "candidate_mean": 0.062455,
        "change_percentage_points": -0.15200000000000075,
        "improved_compositions": 7,
        "worsened_compositions": 7,
        "unchanged_compositions": 6
      },
      "wer": {
        "baseline_mean": 0.23354,
        "candidate_mean": 0.223725,
        "change_percentage_points": -0.981499999999999,
        "improved_compositions": 6,
        "worsened_compositions": 2,
        "unchanged_compositions": 12
      },
      "adult_cer": {
        "baseline_mean": 0.10198,
        "candidate_mean": 0.064775,
        "change_percentage_points": -3.7205000000000004,
        "improved_compositions": 11,
        "worsened_compositions": 4,
        "unchanged_compositions": 5
      },
      "adult_wer": {
        "baseline_mean": 0.14850000000000002,
        "candidate_mean": 0.12988,
        "change_percentage_points": -1.8620000000000025,
        "improved_compositions": 8,
        "worsened_compositions": 5,
        "unchanged_compositions": 7
      }
    }
  },
  "classifier_development_validation": {
    "dataset": {
      "train": {
        "compositions": 350,
        "students": 210,
        "positive": 27,
        "positive_student_groups": 27,
        "negative_student_groups": 191
      },
      "validation": {
        "compositions": 105,
        "students": 51,
        "positive": 12,
        "positive_student_groups": 11,
        "negative_student_groups": 48
      }
    },
    "validation_cohort": "Kindergarten_cohort_Grade_1",
    "model_selection": "maximum training OOF average precision; validation not used to select model or thresholds",
    "selected_model": "new_nine_feature_logistic",
    "validation_status": "development_validation_only_not_final_test",
    "label_definition": "CER >= 0.15 after lowercasing, removing Unicode punctuation and all Unicode whitespace.",
    "label_caveat": "Reference CER>=.15 is an error proxy, not a human priority decision; final holdout untouched.",
    "models": {
      "old_four_feature_logistic": {
        "training_oof_average_precision": 0.19505977905050026,
        "validation_average_precision": 0.2101804122772984,
        "default_0_5": {
          "threshold": 0.5,
          "tp": 12,
          "fp": 64,
          "fn": 0,
          "tn": 29,
          "precision": 0.15789473684210525,
          "recall": 1.0,
          "review_count": 76,
          "review_fraction": 0.7238095238095238,
          "f1": 0.2727272727272727
        },
        "top_32_of_105": {
          "tp": 5,
          "fp": 27,
          "fn": 7,
          "tn": 66,
          "precision": 0.15625,
          "recall": 0.4166666666666667,
          "review_count": 32,
          "review_fraction": 0.3047619047619048,
          "f1": 0.22727272727272727
        }
      },
      "new_nine_feature_logistic": {
        "training_oof_average_precision": 0.49379136083712005,
        "validation_average_precision": 0.6656850459482039,
        "default_0_5": {
          "threshold": 0.5,
          "tp": 11,
          "fp": 27,
          "fn": 1,
          "tn": 66,
          "precision": 0.2894736842105263,
          "recall": 0.9166666666666666,
          "review_count": 38,
          "review_fraction": 0.3619047619047619,
          "f1": 0.43999999999999995
        },
        "top_32_of_105": {
          "tp": 10,
          "fp": 22,
          "fn": 2,
          "tn": 71,
          "precision": 0.3125,
          "recall": 0.8333333333333334,
          "review_count": 32,
          "review_fraction": 0.3047619047619048,
          "f1": 0.45454545454545453
        }
      }
    }
  },
  "cross_document_feedback_pilot": {
    "compositions": 10,
    "predictions": 20,
    "mean_percent": {
      "without_memory_cer": 3.4126701088921423,
      "with_memory_cer": 3.560399741895652,
      "without_memory_wer": 14.394235565472405,
      "with_memory_wer": 16.567256227559362,
      "without_memory_adult_cer": 2.561044771726453,
      "with_memory_adult_cer": 2.069140801743142,
      "without_memory_adult_wer": 5.9551233080644845,
      "with_memory_adult_wer": 5.512896417308181
    },
    "recommendation": "Keep cross-document OCR retrieval disabled by default; preserve review storage and document chat.",
    "limitations": [
      "Ten development records with one inference per arm; no causal or general accuracy claim.",
      "Feedback includes six specific correction notes and generic approvals, as selected by existing app policy.",
      "This is exported-feedback conditioning, not a production deployment test."
    ]
  },
  "source_evidence": {
    "v5_pilot": {
      "artifact": "verified_summary.json",
      "sha256": "027e2893b4b73bde812aad7c5376ef6418925beca55a7317359a7cee216168b3"
    },
    "classifier": {
      "artifact": "metrics.json",
      "sha256": "f16545a12dae105dce62571c4a8dbd05b1f5f8e62f2064e6e6174688ffcf7ffb"
    },
    "feedback_pilot": {
      "artifact": "verified_result.json",
      "sha256": "ec88dbf0823cb3306b41a0d6e7d4e83a77f944222248707aa64e0aa8f147adb5"
    }
  },
  "live_test_deployment": {
    "status": "unresolved_ocr_request_error_reported_2026_12_03",
    "acceptance_pass_claimed": false
  }
}
```
