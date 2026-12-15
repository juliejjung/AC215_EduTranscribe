#!/usr/bin/env bash
# One-time authorized setup. Changes scoped IAM/RBAC, uploads PRIVATE derived
# inputs, configures repository variables and starts the real ML workflow.
set -euo pipefail
if [ "${1:-}" != "--enable" ]; then
  echo 'Usage: bash scripts/configure-ml-cloudshell.sh --enable'
  echo 'Grants scoped deployer permissions, uploads private features/contract, enables and runs gated GKE promotion.'
  exit 1
fi
cd "$(dirname "$0")/.."
ml_repo='juliejjung/AC215_EduTranscribe'
ml_project='sturdy-sentry-513821-e4'
ml_bucket="gs://$ml_project-handwriting-processed"
ml_member="serviceAccount:ac215-gke-deployer@$ml_project.iam.gserviceaccount.com"
ml_data="$HOME/ms4-classifier-v5/results/classifier_dataset.csv"
ml_contract="$HOME/ms4-classifier-v5/vertex/dataset_contract.json"
test -f "$ml_data" && test -f "$ml_contract"
gh auth status >/dev/null
# Refuse setup until the reviewed workflow and exact main CI are in place.
gh api "repos/$ml_repo/contents/.github/workflows/ml-priority.yml?ref=main" >/dev/null
ml_main=$(git ls-remote origin refs/heads/main | cut -f1)
test "$(git rev-parse HEAD)" = "$ml_main"
test "$(gh run list -R "$ml_repo" --workflow ci.yml --commit "$ml_main" --event push --status success --json databaseId --jq length)" -gt 0
# Do not upload student-derived inputs to a publicly readable bucket/project.
gcloud storage buckets get-iam-policy "$ml_bucket" --format=json > /tmp/ms5-ml-bucket-iam.json
gcloud projects get-iam-policy "$ml_project" --format=json > /tmp/ms5-ml-project-iam.json
python3 - <<'PY'
import json
from pathlib import Path
for name in ('bucket', 'project'):
    policy = json.loads(Path(f'/tmp/ms5-ml-{name}-iam.json').read_text())
    if any(member in ('allUsers', 'allAuthenticatedUsers') for b in policy.get('bindings', []) for member in b.get('members', [])):
        raise SystemExit('Public IAM binding detected; deployment owner must inspect before private upload.')
PY
gcloud storage buckets add-iam-policy-binding "$ml_bucket" \
  --member="$ml_member" --role=roles/storage.objectViewer \
  --condition='expression=resource.name.startsWith("projects/_/buckets/sturdy-sentry-513821-e4-handwriting-processed/objects/ms5-ml/private/"),title=ms5-ml-private-inputs'
gcloud artifacts repositories add-iam-policy-binding cloud-run-source-deploy \
  --project="$ml_project" --location=us-east1 \
  --member="$ml_member" --role=roles/artifactregistry.writer
gcloud container clusters get-credentials ac215-ms5 --region=us-east1 --project="$ml_project"
kubectl apply -f infra/k8s/rbac/github-deployer.yaml
ml_data_sha=$(sha256sum "$ml_data" | cut -d' ' -f1)
ml_contract_sha=$(sha256sum "$ml_contract" | cut -d' ' -f1)
ml_prefix="$ml_bucket/ms5-ml/private/$ml_data_sha/$ml_contract_sha"
gcloud storage cp "$ml_data" "$ml_prefix/features.csv"
gcloud storage cp "$ml_contract" "$ml_prefix/contract.json"
gh variable set ML_DATA_URI -R "$ml_repo" -b "$ml_prefix/features.csv"
gh variable set ML_CONTRACT_URI -R "$ml_repo" -b "$ml_prefix/contract.json"
gh variable set ML_DATA_SHA256 -R "$ml_repo" -b "$ml_data_sha"
gh variable set ML_CONTRACT_SHA256 -R "$ml_repo" -b "$ml_contract_sha"
gh variable set ENABLE_ML_PIPELINE -R "$ml_repo" -b true
gh workflow run ml-priority.yml -R "$ml_repo" --ref main
echo 'Real workflow started. This message is NOT deployment success.'
echo 'Check Review priority ML; retain deployment.json only after runtime verification succeeds.'
