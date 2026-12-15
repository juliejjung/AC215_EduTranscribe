#!/usr/bin/env bash
# CPU-only reuse of existing private features. No model API, cloud deployment,
# new labels or student data upload. A rejected candidate intentionally exits 2.
set -euo pipefail
cd "$(dirname "$0")/.."
data_path="${1:-$HOME/ms4-classifier-v5/results/classifier_dataset.csv}"
contract_path="${2:-$HOME/ms4-classifier-v5/vertex/dataset_contract.json}"
output_path="${3:-$HOME/ms5-ml-validation-$(date -u +%Y%m%dT%H%M%SZ)}"
test -f "$data_path" && test -f "$contract_path"
ml_python="${ML_PYTHON:-python3}"
data_sha=$(sha256sum "$data_path" | cut -d' ' -f1)
contract_sha=$(sha256sum "$contract_path" | cut -d' ' -f1)
"$ml_python" src/ocr-agent/training/nine_feature/pipeline.py \
  --data "$data_path" --contract "$contract_path" \
  --data-sha256 "$data_sha" --contract-sha256 "$contract_sha" \
  --output "$output_path"
