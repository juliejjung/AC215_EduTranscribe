#!/usr/bin/env bash
set -euo pipefail
umask 077

project="sturdy-sentry-513821-e4"
region="us-central1"
data_file="${1:?Pass the path to the 200-sample feature CSV}"
script_dir="$(cd -- "$(dirname -- "$0")" && pwd)"
run_id="200-$(date -u +%Y%m%d-%H%M%S)"
image="$region-docker.pkg.dev/$project/ac215-images/ocr-review-trainer:$run_id"
run_path="gs://$project-handwriting-processed/ms3-training/review-priority/$run_id"

python3 - "$data_file" <<'PY'
import csv
import sys
from collections import Counter

with open(sys.argv[1], newline="", encoding="utf-8-sig") as file:
    rows = list(csv.DictReader(file))
if sorted(int(row["sample"]) for row in rows) != list(range(1, 201)):
    sys.exit("Expected one row for each sample number from 1 through 200.")
eligible = Counter(int(row["priority_review_label"]) for row in rows if int(row["sample"]) > 40)
if set(eligible) != {0, 1} or min(eligible.values()) < 2:
    sys.exit("The new samples must contain both labels for stratified validation.")
print("Verified training input: 200 samples.")
PY

build_dir="$(mktemp -d)"
trap 'rm -rf -- "$build_dir"' EXIT
cp "$script_dir/Dockerfile" "$script_dir/train_review_priority.py" "$build_dir/"

build_id="$(gcloud builds submit "$build_dir" \
  --project="$project" --region="$region" --tag="$image" \
  --async --format='value(id)')"
test -n "$build_id"
printf 'Build ID: %s\n' "$build_id"
while true; do
  status="$(gcloud builds describe "$build_id" \
    --project="$project" --region="$region" --format='value(status)')"
  printf 'Build status: %s\n' "$status"
  case "$status" in
    SUCCESS) break ;;
    PENDING|QUEUED|WORKING) sleep 10 ;;
    *) exit 1 ;;
  esac
done

gcloud storage cp "$data_file" "$run_path/input.csv"
printf 'Run artifacts: %s\n' "$run_path"

gcloud ai custom-jobs create \
  --project="$project" --region="$region" \
  --display-name="ocr-review-priority-$run_id" \
  --worker-pool-spec="machine-type=n1-standard-4,replica-count=1,container-image-uri=$image" \
  --args="--data,$run_path/input.csv,--output,$run_path/output,--seed,216,--validation-fraction,0.30,--train-only-through,40,--wandb-project,ac215-ocr-review"
