# ML workflow and evidence boundaries

## Components that are present

1. `src/data-processor/processor/main.py` and its supporting modules turn the
   supplied PDFs and metadata into page images and an OCR manifest.
   `src/data-processor/deploy_job.sh` submits this preprocessing job.
2. `src/ocr-agent/app/ocr_agent.py` calls a pretrained vision-language model;
   prompt changes are not foundation-model training.
3. `src/ocr-agent/app/evaluate.py` computes OCR error against references.
4. `src/ocr-agent/training/train_review_priority.py` trains and evaluates an
   offline **four-feature** logistic-regression review-priority classifier.
   Its CLI accepts local/GCS feature CSV input, a seed, a validation fraction,
   and an output destination. It writes `model.joblib` and `metrics.json`,
   including a data hash, feature order, split sizes, precision, recall, F1,
   confusion matrix, and an OCR-flag baseline. Optional W&B output is offline.
5. `src/ocr-agent/training/submit_review_training_200.sh` submits training to
   Vertex AI. [The MS3 report](../ms3/ocr-review-training.md) records the
   140-training/60-validation experiment and links its W&B evidence.
6. The current backend instead loads a pinned **nine-feature** numeric model
   through `src/backend/app/review_priority.py`. The score cutoff is `0.5`;
   the high-error training label in the older experiment is CER >= 15%.

These are distinct model versions. The older four-feature training artifact
must not be promoted into the nine-feature serving path without compatible
training/export and evaluation. A classification cutoff of 0.5 is also **not**
a deployment acceptance threshold.

## Not yet demonstrated in this branch

- An automated new-data or code-change trigger joining preprocessing,
  compatible training, and evaluation into one pipeline.
- A documented, enforced deployment gate with agreed metrics and thresholds.
- A successful run that deploys an accepted model to the serving path.

The ML owner should supply the compatible training/export entry point, the
approved evaluation dataset/version, and acceptance thresholds before adding
automated promotion. This audit does not invent thresholds, relabel historical
experiments, or retrain using restricted data. If the project-specific use of
a pretrained OCR model changes the intended MS5 workflow, discuss that scope
with the TF and document the agreed interpretation.

## Evidence to attach before marking complete

Record the input-data hash, code commit, training job/run URL, aggregate metrics,
acceptance decision, exported model hash/feature order, and deployed version.
Include an example rejected candidate to demonstrate the gate. Keep individual
student records, references, and credentials outside the public repository.
