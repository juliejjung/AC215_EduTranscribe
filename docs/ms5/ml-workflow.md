# ML workflow and evidence boundaries

## OCR and preprocessing

`src/data-processor/processor/main.py` prepares document pages and metadata;
`src/ocr-agent/app/ocr_agent.py` calls a pretrained vision-language model;
`app/evaluate.py` measures OCR error. Prompt updates are not foundation-model
training. New feature-table versions still require upstream authorized OCR and
reference-label preparation; the training pipeline does not spend inference
credits or create labels from teacher edits.

## Classifier versions

- The historical MS3 four-feature trainer remains in
  `src/ocr-agent/training/train_review_priority.py`, with its original Vertex
  submission script and [historical report](../ms3/ocr-review-training.md).
- PR #28 restored the original nine-feature comparison code in
  `src/ocr-agent/training/nine_feature/`. The app serves a nine-feature numeric
  logistic model; four-feature and random-forest artifacts are incompatible.
- The new `pipeline.py` uses private, hash-checked feature/contract inputs,
  training-only grouped OOF parameter selection, original model comparison,
  exact affine JSON export, and a configurable development gate. Per-record
  outputs remain temporary and are not uploaded as CI artifacts.

## Acceptance, triggers and promotion

[The runbook](ml-pipeline-runbook.md) documents the owner-confirmed demo gate:
recall >=80%, review fraction <=40%, at least 10 positive validation students,
and probability/decision parity. Classification remains at 0.5; this is distinct
from model acceptance. The initial 30% workload gate rejected the existing
model. The change to 40% was made after observing development results and must
not be represented as independent final-test validation.

`.github/workflows/ml-priority.yml` runs synthetic tests on ML PRs. Once cloud
permissions, private input versions and `ENABLE_ML_PIPELINE=true` are configured,
successful main CI and `priority-data-ready` events trigger retraining, gating,
and accepted-model GKE promotion. The upstream feature-data publication job
must issue the new-data event; bare GCS uploads are not automatically bridged.

Accepted models trigger fresh immutable frontend/backend image builds and a
model ConfigMap rollout. Running container model hashes and synthetic scores
are checked, and failed deployments attempt rollback. Rejected candidates
never deploy. Cloud Run is unaffected. The serving default is unchanged until
an accepted real promotion explicitly configures the new expected model SHA.

## Completion evidence

A real successful Actions run with `deployment.json.success=true`, source SHA,
model/input hashes, image digests and both runtime verification results is
required before marking automatic deployment complete. See
[ML evidence](../final-evidence/ml/README.md). Local tests, gate acceptance and
a workflow file are not cloud deployment evidence. The real setup and promotion succeeded in [run 49629417998](https://github.com/juliejjung/AC215_EduTranscribe/actions/runs/49629417998) on main `7eb73ee`; both container runtime hashes/scores were verified. The archived run was initiated by manual dispatch. New-data/code triggers are configured separately as documented.
