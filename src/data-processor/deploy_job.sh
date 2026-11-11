#!/usr/bin/env bash
# Build the data-processor image with Cloud Build and create/update the
# Cloud Run job that runs the GCS preprocessing pipeline.
#
# Usage (from anywhere in the repo):
#   src/data-processor/deploy_job.sh            # build + deploy
#   src/data-processor/deploy_job.sh --execute  # build + deploy + run
#
# Override any setting with environment variables, e.g.
#   PROJECT_ID=my-project REGION=us-east1 src/data-processor/deploy_job.sh
set -euo pipefail

PROJECT_ID="${PROJECT_ID:-$(gcloud config get-value project 2>/dev/null)}"
REGION="${REGION:-us-central1}"
REPO="${REPO:-ac215-images}"
JOB_NAME="${JOB_NAME:-data-processor}"
IMAGE="${REGION}-docker.pkg.dev/${PROJECT_ID}/${REPO}/data-processor:latest"

GCS_INPUT_URI="${GCS_INPUT_URI:-gs://${PROJECT_ID}-handwriting-raw/}"
GCS_METADATA_URI="${GCS_METADATA_URI:-gs://${PROJECT_ID}-handwriting-raw/combined_data.xlsx}"
GCS_OUTPUT_URI="${GCS_OUTPUT_URI:-gs://${PROJECT_ID}-handwriting-processed/}"

# Cloud Run job disk is in-memory: the pipeline downloads all raw PDFs
# (~5 GB) into a temp dir and writes all outputs there before uploading,
# so memory must exceed raw data + outputs.
MEMORY="${MEMORY:-32Gi}"
CPU="${CPU:-8}"
TASK_TIMEOUT="${TASK_TIMEOUT:-120m}"

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"

# Stage a minimal build context so data/, .env and .venv are never uploaded.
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
  --memory="${MEMORY}" \
  --cpu="${CPU}" \
  --task-timeout="${TASK_TIMEOUT}" \
  --max-retries=0 \
  --set-env-vars="^@^GCS_INPUT_URI=${GCS_INPUT_URI}@GCS_METADATA_URI=${GCS_METADATA_URI}@GCS_OUTPUT_URI=${GCS_OUTPUT_URI}"

if [[ "${1:-}" == "--execute" ]]; then
  gcloud run jobs execute "${JOB_NAME}" --project="${PROJECT_ID}" --region="${REGION}" --wait
fi
