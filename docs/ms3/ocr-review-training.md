# OCR review-priority training

This experiment trains a balanced logistic regression classifier to flag OCR transcriptions for priority human review. It uses page count, OCR character count, uncertain span count, and the OCR service's existing review flag. The positive label denotes a character error rate of at least 15% against the manifest reference. The reference transcript is used to derive the label and is excluded from the model inputs. The classifier was evaluated offline.

## Completed run

- Vertex AI Custom Job `7983233224073543680` completed successfully in `us-central1`.
- The 200 compositions were split into 140 for training and 60 for validation with seed 216. The 40 pilot samples were eligible for training only. Validation contained nine positive examples.
- The baseline uses the OCR service's existing review flag as its prediction. Both approaches were evaluated on the same 60 compositions.

| Approach | Precision | Recall | F1 | Flagged | Positive examples found |
| --- | ---: | ---: | ---: | ---: | ---: |
| OCR review flag | 0.153 | 1.000 | 0.265 | 59 | 9 of 9 |
| Review-priority classifier | 0.250 | 0.667 | 0.364 | 24 | 6 of 9 |

The classifier flagged 35 fewer compositions and missed three positive examples on this validation set.

[W&B run feasible-field-2](https://forge.coreweave.com/wandb/yluo122-brown-university/ac215-ocr-review/runs/xpqypwkm)

![Finished W&B run showing the training configuration and validation metrics](wandb-ocr-review-200.png)

## Reproduce on Vertex AI

In Cloud Shell, open the repository root. Use an account with access to the project's Cloud Storage, Cloud Build, Artifact Registry, and Vertex AI. The Vertex AI job identity needs access to read its input and write its output in the project bucket.

```bash
work_dir="$(mktemp -d)"
input_uri="gs://sturdy-sentry-513821-e4-handwriting-processed/ms3-training/review-priority/200-20261112-042629/input.csv"
gcloud storage cp "$input_uri" "$work_dir/input.csv" &&
  (cd "$work_dir" && printf '%s  input.csv\n' \
    'a694b096feef0ca27b63cc2c3d61ed51c65078233f88441295b52107deb5b1af' | sha256sum --check) &&
  bash src/ocr-agent/training/submit_review_training_200.sh "$work_dir/input.csv"
```

The script builds the training image, copies the input CSV to a new run prefix, and submits the Vertex AI job. Copy the job resource name and the `Run artifacts` path printed by the script. Use `gcloud ai custom-jobs describe` with the job resource name and `--region=us-central1` to check its state. After the job succeeds, its `output/` prefix contains `metrics.json`, `model.joblib`, and `wandb-offline.tar.gz`.

To sync the reproduction run, use an authenticated W&B CLI (the training image uses `wandb==0.31.0`). Replace the example value with the newly printed `Run artifacts` path.

```bash
run_path='gs://YOUR-RUN-ARTIFACTS-PATH'
sync_dir="$(mktemp -d)"
gcloud storage cp "$run_path/output/wandb-offline.tar.gz" "$sync_dir/" &&
  tar -xzf "$sync_dir/wandb-offline.tar.gz" -C "$sync_dir" &&
  wandb sync "$sync_dir"/offline-run-*
```
