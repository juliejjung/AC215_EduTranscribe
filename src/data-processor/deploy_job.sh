#!/usr/bin/env bash
# Build the data-processor image with Cloud Build and create/update the
# Cloud Run job that runs the preprocessing pipeline on FUSE-mounted buckets.
#
# Usage (from anywhere in the repo):
#   src/data-processor/deploy_job.sh            # build + deploy
#   src/data-processor/deploy_job.sh --execute  # build + deploy + run
#
# Rerun only some cohorts (others are kept from the existing manifest):
#   COHORTS="G2_cohort_Grade_3" src/data-processor/deploy_job.sh --execute
#
# Override any setting with environment variables, e.g.
#   PROJECT_ID=my-project REGION=us-east1 src/data-processor/deploy_job.sh
set -euo pipefail

PROJECT_ID="${PROJECT_ID:-$(gcloud config get-value project 2>/dev/null)}"
REGION="${REGION:-us-central1}"
REPO="${REPO:-ac215-images}"
JOB_NAME="${JOB_NAME:-data-processor}"
IMAGE="${REGION}-docker.pkg.dev/${PROJECT_ID}/${REPO}/data-processor:latest"

RAW_BUCKET="${RAW_BUCKET:-${PROJECT_ID}-handwriting-raw}"
PROCESSED_BUCKET="${PROCESSED_BUCKET:-${PROJECT_ID}-handwriting-processed}"
METADATA_FILE="${METADATA_FILE:-combined_data.xlsx}"
# optional manual page corrections in the raw bucket; a missing file is skipped
PAGE_OVERRIDES_FILE="${PAGE_OVERRIDES_FILE:-page_overrides.csv}"

# Identity the job runs as. It needs read access to the raw bucket and
# write access to the processed bucket.
SERVICE_ACCOUNT="${SERVICE_ACCOUNT:-ac215-handwriting-preprocessor@${PROJECT_ID}.iam.gserviceaccount.com}"

# Both buckets are mounted with Cloud Storage FUSE, so PDFs are read on
# demand and outputs are written straight to the processed bucket as each
# file is closed. Memory only needs to cover rendering, not the dataset.
MEMORY="${MEMORY:-8Gi}"
CPU="${CPU:-8}"
TASK_TIMEOUT="${TASK_TIMEOUT:-240m}"

# Space-separated cohort names for --execute; empty runs every cohort.
COHORTS="${COHORTS:-}"

JOB_ARGS="--input=/mnt/raw,--output=/mnt/processed,--student-data=/mnt/raw/${METADATA_FILE},--page-overrides=/mnt/raw/${PAGE_OVERRIDES_FILE},--input-uri=gs://${RAW_BUCKET}/,--output-uri=gs://${PROCESSED_BUCKET}/,--workers=${CPU}"

# PRUNE_RUNS=false keeps earlier runs/ output (e.g. to keep a previous
# version's images that a saved manifest still points to)
if [[ "${PRUNE_RUNS:-true}" == "true" ]]; then
  JOB_ARGS="${JOB_ARGS},--prune-runs"
fi

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"

# stage a minimal build context so data/, .env and .venv are never uploaded
CONTEXT="$(mktemp -d)"
trap 'rm -rf "${CONTEXT}"' EXIT

mkdir -p "${CONTEXT}/src/data-processor"
cp "${REPO_ROOT}"/{pyproject.toml,uv.lock,README.md} "${CONTEXT}/"
cp "${REPO_ROOT}"/src/data-processor/{pyproject.toml,Dockerfile,cloudbuild.yaml} \
   "${CONTEXT}/src/data-processor/"
rsync -a --exclude .venv --exclude __pycache__ \
  "${REPO_ROOT}/src/data-processor/processor" "${CONTEXT}/src/data-processor/"
rsync -a --exclude __pycache__ "${REPO_ROOT}/src/shared" "${CONTEXT}/src/"

echo "Building ${IMAGE} ..."
BUILD_ID="$(gcloud builds submit "${CONTEXT}" \
  --project="${PROJECT_ID}" \
  --config="${CONTEXT}/src/data-processor/cloudbuild.yaml" \
  --substitutions="_REGION=${REGION},_REPO=${REPO}" \
  --async --format='value(id)')"

# Poll instead of streaming logs (streaming requires project Viewer role).
while :; do
  STATUS="$(gcloud builds describe "${BUILD_ID}" --project="${PROJECT_ID}" --format='value(status)')"
  case "${STATUS}" in
    QUEUED|WORKING) sleep 10 ;;
    SUCCESS) echo "Build succeeded."; break ;;
    *) echo "Build ${BUILD_ID} finished with status ${STATUS}" >&2; exit 1 ;;
  esac
done

echo "Deploying Cloud Run job ${JOB_NAME} in ${REGION} ..."
gcloud run jobs deploy "${JOB_NAME}" \
  --project="${PROJECT_ID}" \
  --region="${REGION}" \
  --image="${IMAGE}" \
  --service-account="${SERVICE_ACCOUNT}" \
  --memory="${MEMORY}" \
  --cpu="${CPU}" \
  --task-timeout="${TASK_TIMEOUT}" \
  --max-retries=0 \
  --clear-env-vars \
  --clear-volumes \
  --clear-volume-mounts \
  --add-volume="name=raw,type=cloud-storage,bucket=${RAW_BUCKET},readonly=true,mount-options=implicit-dirs" \
  --add-volume-mount="volume=raw,mount-path=/mnt/raw" \
  --add-volume="name=processed,type=cloud-storage,bucket=${PROCESSED_BUCKET},mount-options=implicit-dirs" \
  --add-volume-mount="volume=processed,mount-path=/mnt/processed" \
  --args="${JOB_ARGS}"

if [[ "${1:-}" == "--execute" ]]; then
  EXECUTE_ARGS=()

  # Override args for this execution only; the job keeps running everything.
  if [[ -n "${COHORTS}" ]]; then
    ARGS="${JOB_ARGS}"
    for cohort in ${COHORTS}; do
      ARGS="${ARGS},--cohort=${cohort}"
    done
    EXECUTE_ARGS+=(--args="${ARGS}")
    echo "Running only: ${COHORTS}"
  fi

  gcloud run jobs execute "${JOB_NAME}" --project="${PROJECT_ID}" --region="${REGION}" \
    ${EXECUTE_ARGS[@]+"${EXECUTE_ARGS[@]}"} --wait
fi
