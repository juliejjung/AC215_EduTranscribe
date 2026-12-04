# Human-in-the-Loop AI-Assisted Assessment of Young Learners' Writing

EduTranscribe helps educators review scanned handwriting from students in grades 1–3. The OCR agent returns a verbatim transcription that preserves the student's writing and a separate adult-readable interpretation. Teachers compare both outputs with the original image, correct them, and save their review.

**Documentation:** [Application design](docs/ms4/application_design.md) (architecture, UI, data flow, API, code organization) · [Testing](docs/ms4/testing.md) (strategy, tests, CI) · [UI mock-ups](docs/mockups/README.md)

## Application Components

![EduTranscribe architecture: a preprocessing job and teacher uploads feed page images to the FastAPI backend, which calls the OCR agent, stores results in the database and serves the Streamlit frontend.](docs/ms4/ms4-system-architecture.png)

| Component | Directory | What it does |
| --- | --- | --- |
| Frontend | [src/frontend](src/frontend/) | Streamlit app for teachers: Class Dashboard, Processed Documents, Upload Scan and Writing Review. Talks only to the backend. |
| Backend | [src/backend](src/backend/) | FastAPI service. Checks and saves uploaded scans, sends page images to the OCR agent, scores review priority, and stores OCR runs, reviews, handwriting notes and chat history. |
| OCR agent | [src/ocr-agent](src/ocr-agent/) | FastAPI service that returns the verbatim and adult-readable transcriptions and answers document-chat questions. Uses the OpenAI API in `live` mode and canned output in `mock` mode. Also holds the evaluation and review-priority training code. |
| Data processor | [src/data-processor](src/data-processor/) | Batch job that groups scanned PDF pages by composition, renders them to PNG, matches student metadata, and writes page images and a manifest. |
| Database | | SQLite locally, Cloud SQL (PostgreSQL) in the cloud. Schema changes are Alembic migrations in [src/backend/alembic](src/backend/alembic/). |

## Setup

### Prerequisites

- [Docker](https://docs.docker.com/get-docker/) with Docker Compose
- [uv](https://docs.astral.sh/uv/), only to run tests or services outside Docker

### Run locally

From the repository root:

```bash
docker compose up -d --build
```

This starts the frontend, backend and OCR agent. Local Compose uses mock OCR and SQLite, so no API keys are needed and nothing is sent to an outside model.

| Service | Local URL |
| --- | --- |
| Frontend | <http://127.0.0.1:8501> |
| Backend API docs | <http://127.0.0.1:8000/docs> |
| OCR agent | Internal only, reached by the backend at `http://ocr-agent:8001` |

Stop the app with `docker compose down`. Add `-v` to also delete the local database.

The OCR buttons in Processed Documents and Writing Review are off unless the frontend has `ENABLE_OCR_ACTION=true`. To turn them on locally, add a `docker-compose.override.yml` (not committed) next to `docker-compose.yml`:

```yaml
services:
  frontend:
    environment:
      ENABLE_OCR_ACTION: "true"
```

### Use processed student data (optional)

The app starts with no student data; you can add scans from the **Upload Scan** page. To browse documents prepared by the data processor, create a root `.env` with `PRIVATE_OUTPUT_DIR=/absolute/path/to/processed-output` before starting. That directory must contain `reports/agent_input_manifest.csv` and the page images it references.

To run preprocessing as a Cloud Run Job in the team project (it mounts the raw and processed Cloud Storage buckets):

```bash
bash src/data-processor/deploy_job.sh --execute
```

### Cloud deployment

Each service is deployed to Cloud Run from its own Dockerfile.

| Service | Dockerfile | Build context | Runtime settings |
| --- | --- | --- | --- |
| `ac215-frontend` | `src/frontend/Dockerfile` | `src/frontend` | Port `8501`. Set `API_BASE_URL` to the backend URL and `API_AUTH_MODE=google` for the private backend. |
| `ac215-backend` | `src/backend/Dockerfile` | `src/backend` | Uses Cloud Run's `PORT`. Set `DATA_OUTPUT_DIR` to the processed-data mount and configure `OCR_SERVICE_URL` and `OCR_AUTH_AUDIENCE`. Set `UPLOAD_DIR` to a writable mount of the processed bucket's `uploads/` folder (`mount-options="only-dir=uploads;implicit-dirs"`) to save scans uploaded from the app; the backend service account may write only under `uploads/`. For Cloud SQL, set `INSTANCE_UNIX_SOCKET`, `DB_USER`, and `DB_NAME`, and inject `DB_PASSWORD` from Secret Manager. |
| `ac215-ocr` | `src/ocr-agent/Dockerfile` | Repository root (`.`) | Port `8001`. Set `OCR_MODE=live` and `OCR_MODEL=gpt-6.1-terra`, and inject `OPENAI_API_KEY` from Secret Manager. |

To redeploy an existing service, run the following from the repository root with Docker and authenticated Artifact Registry access. Set `DOCKERFILE` and `BUILD_CONTEXT` for the service above, and use a new tag in `IMAGE_URI`. Verify the new revision before assigning it traffic in Cloud Run. [Cloud Run deployment guide](https://docs.cloud.google.com/run/docs/deploying)

```bash
docker buildx build --platform linux/amd64 --push \
  -f "$DOCKERFILE" -t "$IMAGE_URI" "$BUILD_CONTEXT"
gcloud run deploy "$SERVICE" --image "$IMAGE_URI" --no-traffic \
  --project "$PROJECT_ID" --region "$REGION"
```

#### Frontend authentication

The Streamlit frontend uses a dedicated Google Cloud service account to securely communicate with the private FastAPI backend.

- **Frontend Service Account:** `ac215-frontend-sa@sturdy-sentry-513821-e4.iam.gserviceaccount.com`
- **Authentication:** Google ID tokens
- **Backend Authorization:** The frontend service account is granted the `roles/run.invoker` role on the backend Cloud Run service.

This configuration allows the frontend to make authenticated requests to the backend without making the backend publicly accessible.

#### Logs, monitoring and alerting

In Google Cloud Console, open **Cloud Run → service → Logs**. Inspect HTTP status, latency, and container errors. For preprocessing, use the Cloud Run Job's **Executions** view. [Cloud Run logging guide](https://docs.cloud.google.com/run/docs/logging)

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

## Usage

### Reviewing student writing

1. **Upload a scan.** On **Upload Scan**, choose a PDF or image, enter the 6-digit student ID and the writing task, and submit. The app checks that the scan is readable, not blank, and that the printed student ID matches. If a check fails, fix the scan or save it anyway. A saved scan opens in Writing Review.
2. **Find work to review.** The **Class Dashboard** lists submissions with search, writing-task and review-status filters. Select a row to open it. Batch-processed documents can also be transcribed from **Processed Documents**.
3. **Run OCR.** In **Writing Review**, select **Run OCR** to get the verbatim transcription and adult-readable interpretation.
4. **Review and correct.** Edit both texts next to the handwriting. Switch to **Compare** to see your changes against the AI output word by word. Click the page image to pin a note to that spot.
5. **Save.** Select **Save review**, or **Save and Next** to move to the next submission. Teacher corrections are stored separately from the AI output.

Review priority and document chat appear when the backend and frontend are started with `ENABLE_REVIEW_PRIORITY`, `ENABLE_PRIORITY_REVIEW` and `ENABLE_CHAT_MEMORY` set to `true`.

### Using the API

The backend's interactive API docs are at <http://127.0.0.1:8000/docs>. The endpoints are summarized in the [API contract](docs/ms4/application_design.md#api-contract).

### Data privacy

Student PDFs, page images, manifests, databases, and credentials belong in authorized storage outside Git. Use synthetic inputs for shared demonstrations and obtain authorization before sending student data to an external model provider.

## MS4 OCR, Review Priority, and Memory

- **V5 OCR:** Produces separate verbatim transcriptions and adult-readable interpretations using the selected, frozen prompt.
- **Review priority:** Integrates the nine-feature classifier trained on Vertex AI into backend inference, with advisory scores available in the teacher interface.
- **Reviews and memory:** Preserves teacher corrections and adds persistent, document-scoped chat history. Cross-document feedback remains disabled by default for OCR.

See [implementation details and development results](docs/ms4/ocr-priority-memory.md) for evaluation results, configuration, and current verification limitations.
