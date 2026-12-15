# Nine-feature review-priority training

Original MS4 training code for comparing four-feature logistic regression,
nine-feature logistic regression, and nine-feature random forest.

Models and thresholds are selected using grouped out-of-fold training
predictions. Validation students are kept separate from training students.

## Files

- `train_priority.py`: training, comparison, and evaluation.
- `feature_schema.json`: feature definitions and exclusions.
- `requirements.txt`: original training dependencies.

## Private inputs

The CLI requires the original `dataset_contract.json` beside the script,
plus the authorized feature/label CSV supplied through `--data`.
These private inputs are intentionally excluded from Git.

The script exports model candidates and metrics. It does not automatically
deploy a model or replace the application's pinned serving model.

## Automated evaluation, export and promotion

`pipeline.py` adds training-only parameter selection, an exact numeric JSON
export and a development acceptance gate. `deploy_gke.py` promotes accepted
artifacts and verifies loaded models, with rollback on failure. The optional
callback/factory arguments in `train_priority.py` preserve its original default
behavior. See [the setup and evidence runbook](../../../../docs/ms5/ml-pipeline-runbook.md).
