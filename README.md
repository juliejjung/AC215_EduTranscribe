# Human-in-the-Loop AI-Assisted Assessment of Young Learners' Writing

## Project Overview

EduTranscribe helps educators review scanned handwriting from students in grades 1–3. The OCR agent returns a verbatim transcription that preserves the student's writing and a separate adult-readable interpretation. Teachers can compare both outputs with the original image, edit them, and save their review.

## System Architecture

![Cloud Storage feeds a preprocessing job. FastAPI loads the processed pages, calls the OCR agent, and stores OCR runs and teacher reviews in Cloud SQL. Streamlit connects teachers to FastAPI. A separate Vertex AI job trains the review-priority classifier and logs metrics to W&B.](docs/ms3/ms3-system-architecture.png)

## What Changed Since Milestone 2

| Component | Milestone 3 update |
| --- | --- |
| [Data processor](src/data-processor/deploy_job.sh) | Runs on Cloud Run Jobs, processes writing samples in parallel, and writes page images and a manifest to Cloud Storage. The Docker build uses the repository-root lockfile. |
| [OCR agent](src/ocr-agent/app/api.py) | Runs live transcription on Cloud Run. The prompt preserves visible spelling, spacing, and punctuation and omits clearly erased or crossed-out text. |
| [FastAPI backend](src/backend/app/main.py) | Supports Cloud SQL for persistent OCR run history and teacher reviews. It sends an ID token when calling the private OCR service. |
| [Streamlit frontend](src/frontend/pages/writing_review.py) | Supports browsing across five writing instruments, running OCR from Writing Review, and saving corrections. |
| [Training](src/ocr-agent/training/train_review_priority.py) | Runs an offline classifier for prioritizing teacher review on Vertex AI and tracks its validation metrics in W&B. |

Saved corrections can be retrieved as context for a later OCR request. This path was tested with synthetic examples and is disabled by default. Enable it with `ENABLE_OCR_RETRIEVAL=true` in an approved test environment.

## Running the Application Locally

With Docker Compose installed, create a root `.env` with `PRIVATE_OUTPUT_DIR=/absolute/path/to/processed-output`. The directory must contain `reports/agent_input_manifest.csv` and the page images referenced by the manifest.

```bash
docker compose up -d --build
```

Open [Streamlit](http://127.0.0.1:8501) or the [FastAPI documentation](http://127.0.0.1:8000/docs). Local Compose uses mock OCR and SQLite.

Run `uv run pytest -q` from `src/backend`, `src/frontend`, or `src/ocr-agent`. For preprocessing tests, run `PYTHONPATH=.. uv run pytest -q` from `src/data-processor`.

## Frontend Test Results

The frontend test suite was executed successfully.

**Test command:** `cd src/frontend && uv run pytest -q`

**Result:** 47 tests passed in 7.39 seconds.


## Cloud Deployment and Monitoring

**TF demo URL and access instructions**

**Demo:** https://ac215-frontend-1066449046945.us-east1.run.app

The EduTranscribe demo is deployed on Google Cloud Run and protected by Google Cloud Identity-Aware Proxy (IAP).

To access the demo:

1. Open the URL above in a browser.
2. Sign in using the Google account authorized for access to the application.
3. The **Class Dashboard** will display the available writing samples.
4. Select a completed submission to open **Writing Review**, inspect the handwriting and OCR transcription, and view the teacher-review interface.
5. For an authorized review, save the teacher's corrections and reopen the submission to verify that they persist.

If you receive a **"You don't have access"** error, verify you're using the Google account granted IAP access. Contact the project team if additional access is needed.

**Note:** The demo uses restricted student writing data. Access is limited to authorized project members and teaching staff. No local installation or Cloud SDK is required.

<!-- TODO(ms3): Confirm the deployed frontend service name, backend data mount, and active service revisions. -->

| Service | Dockerfile | Build context | Runtime settings |
| --- | --- | --- | --- |
| `ac215-frontend` | `src/frontend/Dockerfile` | `src/frontend` | Port `8501`. Set `API_BASE_URL` to the backend URL and `API_AUTH_MODE=google` for the private backend. |
| `ac215-backend` | `src/backend/Dockerfile` | `src/backend` | Uses Cloud Run's `PORT`. Set `DATA_OUTPUT_DIR` to the processed-data mount and configure `OCR_SERVICE_URL` and `OCR_AUTH_AUDIENCE`. Set `UPLOAD_DIR` to a writable mount of the processed bucket's `uploads/` folder (`mount-options="only-dir=uploads;implicit-dirs"`) to save scans uploaded from the app; the backend service account may write only under `uploads/`. For Cloud SQL, set `INSTANCE_UNIX_SOCKET`, `DB_USER`, and `DB_NAME`, and inject `DB_PASSWORD` from Secret Manager. |
| `ac215-ocr` | `src/ocr-agent/Dockerfile` | Repository root (`.`) | Port `8001`. Set `OCR_MODE=live` and `OCR_MODEL=gpt-6.1-terra`, and inject `OPENAI_API_KEY` from Secret Manager. |

## Frontend Authentication

The Streamlit frontend uses a dedicated Google Cloud service account to securely communicate with the private FastAPI backend.

- **Frontend Service Account:** `ac215-frontend-sa@sturdy-sentry-513821-e4.iam.gserviceaccount.com`
- **Authentication:** Google ID tokens
- **Backend Authorization:** The frontend service account is granted the `roles/run.invoker` role on the backend Cloud Run service.

This configuration allows the frontend to make authenticated requests to the backend without making the backend publicly accessible.

To redeploy an existing service, run the following from the repository root with Docker and authenticated Artifact Registry access. Set `DOCKERFILE` and `BUILD_CONTEXT` for the service above, and use a new tag in `IMAGE_URI`. Verify the new revision before assigning it traffic in Cloud Run. [Cloud Run deployment guide](https://docs.cloud.google.com/run/docs/deploying)

```bash
docker buildx build --platform linux/amd64 --push \
  -f "$DOCKERFILE" -t "$IMAGE_URI" "$BUILD_CONTEXT"
gcloud run deploy "$SERVICE" --image "$IMAGE_URI" --no-traffic \
  --project "$PROJECT_ID" --region "$REGION"
```

In Google Cloud Console, open **Cloud Run → service → Logs**. Inspect HTTP status, latency, and container errors. For preprocessing, use the Cloud Run Job's **Executions** view. [Cloud Run logging guide](https://docs.cloud.google.com/run/docs/logging)

## Error Monitoring and Alerting

Google Cloud Logging is used to inspect application logs and troubleshoot runtime errors. Google Cloud Monitoring is configured to detect backend server errors through a log-based alert policy.

**Alert policy configuration:**

| Setting | Configuration |
| --- | --- |
| Policy name | `ac215-backend-5xx-log-alert` |
| Monitored errors | HTTP 5xx errors, including 503 |
| Notification channel | Email |
| Notification frequency | Once per hour |
| Auto-close duration | 7 days |

The alert policy helps the team identify backend server errors and receive email notifications when matching errors occur.


## Preprocessing Workflow

The Cloud Run Job groups PDF pages by composition, renders them to PNG, matches student metadata, and writes the images and `reports/agent_input_manifest.csv` to the processed bucket. From the repository root, run the script below in the configured team project. The job uses the raw and processed Cloud Storage buckets as mounted volumes.

```bash
bash src/data-processor/deploy_job.sh --execute
```

## OCR API

| Endpoint | Input and output |
| --- | --- |
| OCR `POST /transcribe-composition` | Multipart `files` in page order, up to 10 images. Returns JSON with `verbatim`, `adult_readable`, `description`, `uncertain_spans`, `notes`, and `needs_review`. |
| Backend `POST /uploads` | Multipart `file` (PDF, PNG, JPEG or WEBP), `student_id` (6 digits), `instrument`, and optional `force`. Runs the scan checks, saves each page as a PNG under `UPLOAD_DIR/<record_id>/`, and returns the new `record_id` with the check results. Failed checks return 422 unless `force=true`. The scan is recorded in the database and then appears in `/submissions` and `/documents` after the manifest records, with status `uploaded`; transcribe it with `POST /documents/{record_id}/transcribe`. |
| Backend `POST /documents/{record_id}/transcribe` | Reads pages for a manifest record, runs OCR, saves the result, and returns the run ID and OCR output. |
| Backend `GET /submissions/{record_id}/runs` | Returns OCR run history for the submission. |
| Backend `POST /runs/{run_id}/reviews` | Saves a review using JSON with `transcription`, `interpretation`, and optional `notes` and `flagged`. |

Example for an authorized Cloud Run caller using a synthetic PNG:

```bash
OCR_URL="https://ac215-ocr-1066449046945.us-east1.run.app"
curl -sS -i --max-time 90 \
  -H "Authorization: Bearer $(gcloud auth print-identity-token)" \
  -F 'files=@synthetic.png;type=image/png' \
  "$OCR_URL/transcribe-composition"
```

[OCR API tests](src/ocr-agent/tests/test_api_mock.py) · [Backend API tests](src/backend/tests/test_api.py) · [Cloud Run OCR smoke test showing HTTP 200](docs/ms3/ocr-cloud-run-smoke.png)

## Training and Evaluation

OCR transcription quality is measured against human references using character and word error rates (CER and WER). In a paired comparison of five compositions, the revised prompt reduced mean CER from 19.22% to 5.45% and mean WER from 34.05% to 22.37%. Removing erased text in one sample accounted for most of the improvement.

The separate review-priority classifier trained on 140 compositions in Vertex AI and was evaluated on 60. It flagged 24 compositions and found six of the nine priority cases. The existing OCR flag marked 59 and found all nine. The classifier was evaluated offline.

[Reproduce the Vertex AI run and sync W&B](docs/ms3/ocr-review-training.md) · [W&B training evidence](docs/ms3/wandb-ocr-review-200.png)

## Data Privacy

Student PDFs, page images, manifests, databases, and credentials belong in authorized storage outside Git. Use synthetic inputs for shared demonstrations and obtain authorization before sending student data to an external model provider.
