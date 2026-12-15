# EduTranscribe — Cloud Run Deployment

## Production application

Google Cloud project: sturdy-sentry-513821-e4
Region: us-east1

Public URL:
https://ac215-frontend-ckp7xgvqsa-ue.a.run.app

Frontend service: ac215-frontend
Backend service: ac215-backend

## Frontend

Verified frontend revision: ac215-frontend-00021-voq

Container image:
us-east1-docker.pkg.dev/sturdy-sentry-513821-e4/cloud-run-source-deploy/ac215-frontend@sha256:71de1fa85871561bb3bb9418be42b7886294c61ba94b5202108f636bd9c6d794

Container port: 8501

Environment variables:
API_BASE_URL=https://ms4-backend-test---ac215-backend-ckp7xgvqsa-ue.a.run.app
API_AUTH_MODE=google
API_AUTH_AUDIENCE=https://ac215-backend-ckp7xgvqsa-ue.a.run.app
ENABLE_OCR_ACTION=true

Service account:
ac215-frontend-sa@sturdy-sentry-513821-e4.iam.gserviceaccount.com

Traffic: 100% to ac215-frontend-00021-voq

## Backend

Verified Cloud Run revision: ac215-backend-00012-qan

Container image:
us-east1-docker.pkg.dev/sturdy-sentry-513821-e4/cloud-run-source-deploy/ac215-backend@sha256:f4db7192c8df6e4334ae03f58190c8f0fb9633695c25986cc5441f4b159ac19d

Service account:
ac215-backend-sa@sturdy-sentry-513821-e4.iam.gserviceaccount.com

The frontend invokes the backend using Google service-account authentication.

## Public access

The frontend currently has:
- IAP disabled
- Cloud Run Invoker IAM check disabled
- HTTPS public endpoint enabled

IMPORTANT: Public visitors may be able to access student records.
Before distributing the application broadly, verify authorization
to publish the dataset and protect data-modifying operations.

## Verification

1. Open the public URL in an incognito browser window.
2. Confirm the landing page loads without Google sign-in.
3. Open the Writing Workspace.
4. Check that submissions and transcription functionality load.
5. Test the review workflow only using authorized test records.

## Deployment notes

This file records the observed working deployment as of
December 13, 2026. It does not contain secret values,
the complete Cloud Run service configuration, or the
backend's database/storage provisioning instructions.

Do not commit credentials, tokens, or private student data.
