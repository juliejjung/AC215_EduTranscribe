# EduTranscribe: Application Design

This document describes the architecture, user interface and code organization of EduTranscribe. For setup and usage, see the [README](../../README.md). For tests and CI, see [Testing](testing.md).

**Contents:** [User interface](#1-user-interface) · [Solution architecture](#2-solution-architecture) · [Technical architecture](#3-technical-architecture) · [Data flow](#4-data-flow) · [Sequence diagram](#5-sequence-diagram) · [API contract](#6-api-contract) · [Code organization](#7-code-organization) · [Model training and evaluation](#8-model-training-and-evaluation)

## 1. User interface

### Mock-ups and wireframes (Milestone 2)

The Milestone 2 wireframes are in [docs/mockups](../mockups/README.md), with notes for each page. The screenshots use synthetic data only.

| Class Dashboard | Writing Review |
| --- | --- |
| ![Class Dashboard wireframe](../mockups/wireframes/class-dashboard.svg) | ![Writing Review wireframe](../mockups/wireframes/writing-review.svg) |

[Processed Documents wireframe](../mockups/wireframes/processed-documents.svg) · [Class Dashboard screenshot](../mockups/screenshots/class-dashboard.png) · [Writing Review screenshot](../mockups/screenshots/writing-review.png)

### Pages

| Page | Purpose | Source |
| --- | --- | --- |
| Class Dashboard | Summary counts, search, writing-task and review-status filters, and a paged table of submissions with a page thumbnail, transcription preview, AI status, review status and (when enabled) review priority. Selecting a row opens Writing Review. | [class_dashboard.py](../../src/frontend/pages/class_dashboard.py) |
| Processed Documents | Lists documents prepared by the data processor, shows their page images, and starts transcription. | [processed_documents.py](../../src/frontend/pages/processed_documents.py) |
| Upload Scan | Upload a PDF or image for a student and writing task. The backend checks the scan and shows a pass/fail checklist; a scan that passes opens in Writing Review. | [upload_scan.py](../../src/frontend/pages/upload_scan.py) |
| Writing Review | Handwriting pages beside the editable verbatim transcription and adult-readable interpretation. Teachers run OCR, edit, compare their edits with the AI output word by word, pin notes to points on the page image, chat about the document, and save the review. | [writing_review.py](../../src/frontend/pages/writing_review.py) |

Long-running calls (scan checks, OCR) show a spinner, and API errors and empty results show a message on the page instead of failing silently.

### Primary user flows

```mermaid
flowchart LR
    U["Upload Scan<br/>file, student ID, writing task"]
    C{"Scan checks<br/>pass?"}
    F["Failed checklist<br/>fix or upload anyway"]
    D["Class Dashboard<br/>browse, search, filter"]
    P["Processed Documents<br/>view pages, transcribe"]
    R["Writing Review<br/>run OCR, edit, compare,<br/>notes, chat, save"]

    U --> C
    C -- no --> F --> U
    C -- yes --> R
    D -- "select a row" --> R
    D -- sidebar --> P
    P -- "transcribe" --> D
    R -- "Save and Next" --> R
    R -- "Back to Dashboard" --> D
```

1. **Add new work.** On **Upload Scan**, choose a file, enter the 6-digit student ID and the writing task, and submit. The backend checks that the scan is readable, not blank, and that the printed student ID label matches. A failed check shows which check failed; the teacher can fix the scan or save it anyway.
2. **Find work to review.** On the **Class Dashboard**, search and filter submissions and open one in **Writing Review**. Batch-processed documents can also be transcribed from **Processed Documents**.
3. **Review.** In **Writing Review**, run OCR, read the handwriting next to the AI transcription and interpretation, correct them, use **Compare** to see the changes against the AI output, pin notes to the page, and save. **Save and Next** moves to the next submission.

## 2. Solution architecture

![EduTranscribe system architecture: preprocessing, OCR agent, FastAPI backend, database and Streamlit frontend, plus offline training](ms4-system-architecture.png)

| Component | Responsibility |
| --- | --- |
| **Data processor** | Batch job (Cloud Run Jobs). Groups scanned PDF pages by composition, renders them to PNG, checks page quality, matches students to their metadata, and writes the page images and `reports/agent_input_manifest.csv` to the processed bucket. Runs in parallel across writing samples. |
| **OCR agent** | Stateless FastAPI service. Sends page images to the LLM and returns a verbatim transcription (preserving spelling, spacing and punctuation, omitting clearly erased text) and an adult-readable interpretation, with uncertain spans and a needs-review flag. Also answers document-chat questions. Runs in `mock` mode locally and `live` mode in the cloud. |
| **Backend** | FastAPI service and the only entry point for the frontend. Reads processed pages, checks and saves uploads, calls the OCR agent, scores review priority, and stores OCR runs, reviews, notes and chat history. Calls the private OCR service with a Google ID token in the cloud. |
| **Frontend** | Streamlit multi-page app for teachers. Talks only to the backend. |
| **Database** | SQLite locally, Cloud SQL (PostgreSQL) in the cloud. Holds submissions from uploads, OCR run history, teacher reviews (kept separate from the AI output), review priority, handwriting notes and chat history. |
| **Offline training** | Vertex AI job that trains the review-priority classifier and logs validation metrics to Weights & Biases (see [section 8](#8-model-training-and-evaluation)). |

## 3. Technical architecture

| Layer | Technologies |
| --- | --- |
| Frontend | Streamlit (multi-page), `streamlit-image-coordinates` for pinning notes, `requests`, pandas, Pillow, `google-auth` for calling the private backend |
| Backend | FastAPI, Uvicorn, SQLAlchemy Core, Alembic migrations, httpx (async calls to the OCR agent), PyMuPDF and Pillow (PDF and image handling), Tesseract (student ID label check), psycopg (PostgreSQL) |
| OCR agent | FastAPI, OpenAI API, Pydantic response models, jiwer (CER/WER evaluation) |
| Data processor | PyMuPDF, Pillow, pytesseract, pandas and openpyxl (student data), Google Cloud Storage |
| Storage | SQLite (local), Cloud SQL for PostgreSQL, Cloud Storage buckets (raw PDFs, processed pages, uploads) |
| Packaging and runtime | Docker, Docker Compose (local), Cloud Run services and Cloud Run Jobs, Artifact Registry, Secret Manager, Identity-Aware Proxy (frontend access) |
| Training and tracking | Vertex AI, Weights & Biases |
| Tooling | uv (dependencies and lockfiles per service), pytest, Playwright, ruff, pre-commit, GitHub Actions |

### Design patterns

- **Backend as the single gateway.** The frontend never calls the OCR agent or the database directly. All reads and writes go through the backend API, which keeps validation, privacy rules and persistence in one place.
- **Separate services with one job each.** Preprocessing, OCR and the application backend are separate containers, so the OCR agent can be scaled, secured and swapped (mock or live) without touching the rest.
- **Swappable clients.** The frontend chooses its API client at startup: an HTTP client when `API_BASE_URL` is set, otherwise an in-process mock client with synthetic data ([api_client.py](../../src/frontend/core/api_client.py), [mock_client.py](../../src/frontend/core/mock_client.py)). The OCR agent similarly switches between mock and live inference with `OCR_MODE`.
- **Configuration through environment variables and feature flags.** The same images run locally and on Cloud Run. Optional features are off unless enabled: `ENABLE_OCR_ACTION` (OCR buttons), `ENABLE_REVIEW_PRIORITY` and `ENABLE_PRIORITY_REVIEW` (priority scoring and display), `ENABLE_CHAT_MEMORY` (document chat), and `ENABLE_OCR_RETRIEVAL` (reuse saved teacher corrections as OCR context; tested only on synthetic examples).
- **Append-only history.** Every OCR attempt is a new run (`pending`, then completed or failed), and teacher reviews are stored separately from the AI output, so the original prediction is never overwritten. A failed run is recorded without storing student text.
- **Versioned schema.** Database changes are Alembic migrations ([src/backend/alembic/versions](../../src/backend/alembic/versions)).

## 4. Data flow

Student writing reaches the app in two ways: the data processor prepares scanned PDFs in bulk, and teachers upload single scans from the app. Both end as page images that the backend sends to the OCR agent. OCR results, review priority and teacher reviews are stored in the database.

```mermaid
flowchart LR
    subgraph Ingestion
        PDF["Scanned PDFs<br/>(raw Cloud Storage bucket)"]
        XLSX["Student data<br/>(spreadsheet)"]
        UP["Teacher upload<br/>(Upload Scan page)"]
    end

    subgraph Preprocessing
        DP["Data processor<br/>group pages, render PNGs,<br/>match student IDs"]
        OUT["Page images +<br/>agent_input_manifest.csv<br/>(processed bucket)"]
        CHK["Backend scan checks<br/>readable, not blank,<br/>student ID label (Tesseract)"]
        UPD["Saved upload pages<br/>(UPLOAD_DIR)"]
    end

    subgraph Inference
        OCR["OCR agent<br/>verbatim + adult-readable<br/>transcription"]
        LLM["LLM provider<br/>(live mode; mock locally)"]
        PRI["Review-priority model<br/>(9 features)"]
    end

    subgraph Storage
        DB[("Database<br/>submissions, ocr_runs,<br/>teacher_reviews, annotations")]
    end

    FE["Streamlit frontend<br/>Class Dashboard, Writing Review"]

    PDF --> DP
    XLSX --> DP
    DP --> OUT
    UP --> CHK --> UPD
    OUT -->|page images| OCR
    UPD -->|page images| OCR
    OCR <--> LLM
    OCR -->|OCR result| PRI
    PRI --> DB
    DB -->|"submissions, runs, priority"| FE
    FE -->|"teacher review, notes"| DB
```

The backend sits between every step after preprocessing: it reads the page images, calls the OCR agent, scores review priority, writes to the database, and serves everything to the frontend through its API.

## 5. Sequence diagram

Upload, transcribe and review a scan:

```mermaid
sequenceDiagram
    actor Teacher
    participant FE as Streamlit frontend
    participant BE as FastAPI backend
    participant OCR as OCR agent
    participant DB as Database

    Teacher->>FE: Choose a scan and student ID (Upload Scan)
    FE->>BE: POST /uploads (file, student_id, instrument)
    BE->>BE: Check scan (readable, not blank, ID label matches)
    alt checks fail and force is not set
        BE-->>FE: 422 with check results
        FE-->>Teacher: Show failed checklist
    else checks pass
        BE->>DB: Save uploaded document
        BE-->>FE: 201 record_id and check results
        FE-->>Teacher: Open the scan in Writing Review
    end

    Teacher->>FE: Run OCR
    FE->>BE: POST /documents/{record_id}/transcribe
    BE->>DB: Create OCR run (pending)
    BE->>OCR: POST /transcribe-composition (page images)
    OCR-->>BE: verbatim, adult_readable, uncertain_spans, needs_review
    BE->>BE: Score review priority
    BE->>DB: Save OCR result and priority
    BE-->>FE: run_id, OCR output, priority
    FE-->>Teacher: Show image, transcription and interpretation

    Teacher->>FE: Edit, compare and save review
    FE->>BE: POST /submissions/{record_id}/review
    BE->>DB: Save teacher review
    BE-->>FE: Updated submission
    FE-->>Teacher: Review saved
```

If the OCR call fails, the backend marks the run as failed without storing any student text, and the frontend shows "OCR transcription failed" with the reason.

## 6. API contract

The full request and response schemas are in the OpenAPI docs at <http://127.0.0.1:8000/docs> when the app is running.

### Backend (FastAPI, port 8000)

| Endpoint | Input and output |
| --- | --- |
| `GET /health`, `GET /models/info` | Service status, and whether OCR is `remote` (OCR agent) or `mock`. |
| `POST /uploads` | Multipart `file` (PDF, PNG, JPEG or WEBP), `student_id` (6 digits), `instrument`, and optional `force`. Runs the scan checks, saves each page as a PNG under `UPLOAD_DIR/<record_id>/`, and returns the new `record_id` with the check results. Failed checks return 422 unless `force=true`. The scan is recorded in the database and then appears in `/submissions` and `/documents` after the manifest records, with status `uploaded`. |
| `POST /transcribe` | Multipart `file`, optional `expected_student_id` and `force`. Checks and transcribes a single scan without saving it. |
| `GET /submissions`, `GET /submissions/{record_id}` | Submissions with student, instrument, OCR status, review status and review priority. |
| `GET /submissions/{record_id}/pages/{page}` | Page image (PNG). |
| `GET /documents`, `GET /documents/{record_id}/pages/{page}` | Processed documents and their page images. |
| `POST /documents/{record_id}/transcribe` | Reads the record's pages, runs OCR, saves the result, and returns the run ID and OCR output. |
| `GET /submissions/{record_id}/runs` | OCR run history for the submission. |
| `POST /runs/{run_id}/reviews`, `GET /runs/{run_id}/reviews` | Save or list teacher reviews of a run. JSON with `transcription`, `interpretation`, and optional `notes` and `flagged`. Returns 201 on save. |
| `POST /submissions/{record_id}/review` | Saves a teacher review for the submission (same JSON) and returns the updated submission. Returns 409 if the student metadata is not verified. |
| `GET /submissions/{record_id}/annotations?page_number=` | Handwriting notes on a page. |
| `POST /submissions/{record_id}/annotations` | JSON with `page_number`, `x`, `y` and `note`. Returns 201 with the new note. |
| `PATCH /annotations/{annotation_id}`, `DELETE /annotations/{annotation_id}` | Edit a note's text (JSON `note`) or delete it. |
| `GET /submissions/{record_id}/chat/conversations`, `POST` the same path | List or start chats about a submission. Available when `ENABLE_CHAT_MEMORY=true`. |
| `GET /submissions/{record_id}/chat/conversations/{id}`, `POST .../{id}/turns` | Read a chat's history, or ask a question (JSON `message`). |
| `GET /responses`, `GET /responses/{record_id}`, `GET /responses/{record_id}/pages/{page_number}/image` | Raw manifest records and page images from the data processor. |

### OCR agent (port 8001, internal)

| Endpoint | Input and output |
| --- | --- |
| `POST /transcribe-composition` | Multipart `files` in page order, up to 10 images. Returns JSON with `verbatim`, `adult_readable`, `description`, `uncertain_spans`, `notes`, and `needs_review`. |
| `POST /transcribe` | One image; same response. |
| `POST /document-chat` | Answers a teacher's question about a transcription. Called by the backend. |
| `GET /health` | Service status, including OCR mode (`mock` or `live`). |

Example for an authorized Cloud Run caller using a synthetic PNG:

```bash
OCR_URL="https://ac215-ocr-1066449046945.us-east1.run.app"
curl -sS -i --max-time 90 \
  -H "Authorization: Bearer $(gcloud auth print-identity-token)" \
  -F 'files=@synthetic.png;type=image/png' \
  "$OCR_URL/transcribe-composition"
```

[Cloud Run OCR smoke test showing HTTP 200](../ms3/ocr-cloud-run-smoke.png)

## 7. Code organization

Frontend, backend and data science code live in separate services under `src/`, each with its own Dockerfile, `pyproject.toml`, lockfile and tests.

```text
.
├── docker-compose.yml          # local stack: frontend, backend, OCR agent (+ data processor profile)
├── .github/workflows/ci.yml    # CI: lint, tests, coverage, Compose check, end-to-end tests
├── src/
│   ├── frontend/               # Streamlit app (UI)
│   │   ├── app.py              #   entry point and page navigation
│   │   ├── pages/              #   Class Dashboard, Processed Documents, Upload Scan, Writing Review
│   │   ├── core/               #   API client, mock client, schemas, display and comparison helpers
│   │   ├── mock_data/          #   synthetic submissions for mock mode
│   │   └── tests/
│   ├── backend/                # FastAPI application backend (API)
│   │   ├── app/                #   routes, upload checks, database access, review priority, chat
│   │   ├── alembic/            #   database migrations
│   │   └── tests/
│   ├── ocr-agent/              # OCR service and model work (data science)
│   │   ├── app/                #   FastAPI service, prompts, OCR pipeline, evaluation
│   │   ├── training/           #   review-priority classifier training (Vertex AI)
│   │   ├── scripts/            #   experiment and data-download scripts
│   │   └── tests/
│   ├── data-processor/         # preprocessing job (data science)
│   │   ├── processor/          #   PDF grouping, rendering, page quality, student matching
│   │   └── tests/
│   └── shared/                 # image preprocessing shared by services
├── tests/e2e/                  # end-to-end API and browser tests against the Docker stack
└── docs/                       # design, testing, mock-ups and milestone evidence
```

## 8. Model training and evaluation

OCR transcription quality is measured against human references using character and word error rates (CER and WER). In a paired comparison of five compositions, the revised prompt reduced mean CER from 19.22% to 5.45% and mean WER from 34.05% to 22.37%. Removing erased text in one sample accounted for most of the improvement.

The separate review-priority classifier trained on 140 compositions in Vertex AI and was evaluated on 60. It flagged 24 compositions and found six of the nine priority cases. The existing OCR flag marked 59 and found all nine. The classifier was evaluated offline.

[Reproduce the Vertex AI run and sync W&B](../ms3/ocr-review-training.md) · [W&B training evidence](../ms3/wandb-ocr-review-200.png)
