#!/usr/bin/env bash
set -euo pipefail

PROJECT="sturdy-sentry-513821-e4"
REGION="us-east1"
DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

SERVICE="${1:-}"
MODE="${2:-}"

if [[ "$SERVICE" != "frontend" && "$SERVICE" != "backend" ]]; then
  echo "Usage: $0 frontend|backend --apply"
  exit 1
fi

FILE="$DIR/$SERVICE.yaml"

echo "Selected service: ac215-$SERVICE"
echo "Manifest: $FILE"

if [[ "$MODE" != "--apply" ]]; then
  echo "No changes made. Add --apply to deploy."
  exit 0
fi

echo
echo "WARNING: This may create a Cloud Run revision,"
echo "change live service configuration, and affect traffic."
echo "IAM permissions and all external dependencies must be checked separately."
echo

read -r -p "Type DEPLOY to continue: " confirmation

if [[ "$confirmation" != "DEPLOY" ]]; then
  echo "Deployment cancelled."
  exit 1
fi

gcloud run services replace "$FILE" \
  --project="$PROJECT" \
  --region="$REGION"

echo "Cloud Run replace completed."
echo "Verify traffic, authentication, logs, and application behavior."
