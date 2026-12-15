# Application Design

## User interface

Screenshots of the current app, taken with synthetic scans, made-up student IDs and mock OCR. The Milestone 2 wireframes are in [docs/mockups](../mockups/README.md).

**Main user flow**

1. **Upload Scan:** the teacher uploads a scan with the student ID and writing task. The backend checks it and shows a pass/fail checklist.

   <img src="screenshots/upload-scan.png" alt="Upload Scan page with a passing checklist" width="700">

2. **Class Dashboard:** the teacher searches and filters submissions and opens one.

   <img src="screenshots/class-dashboard.png" alt="Class Dashboard listing three submissions" width="700">

3. **Writing Review:** the teacher runs OCR and corrects the transcription and interpretation next to the handwriting. Clicking the page adds a note.

   <img src="screenshots/writing-review.png" alt="Writing Review with the handwriting next to the AI output" width="700">

4. **Compare and save:** **Compare** shows the teacher's changes against the AI output, then the teacher saves the review.

   <img src="screenshots/writing-review-compare.png" alt="Writing Review in Compare mode" width="700">

## Solution architecture

![EduTranscribe architecture](ms4-system-architecture.png)

- **Data processor** turns scanned PDFs into page images and a manifest.
- **OCR agent** transcribes page images into a verbatim and an adult-readable version.
- **Backend** checks uploads, calls the OCR agent, scores review priority and saves everything to the database.
- **Frontend** is the teachers' app. It only talks to the backend.

## Technical architecture

| Part | Technologies |
| --- | --- |
| Frontend | Streamlit |
| Backend | FastAPI, SQLAlchemy, Alembic, Tesseract |
| OCR agent | FastAPI, OpenAI API |
| Data processor | PyMuPDF, Pillow, pandas |
| Storage | SQLite (local), Cloud SQL and Cloud Storage (cloud) |
| Deployment | Docker Compose (local), Cloud Run (cloud) |

Design choices:

- The frontend reaches data only through the backend API.
- Each service runs in its own container.
- OCR runs in `mock` mode locally and `live` mode in the cloud, so the same code runs in both.

## Data flow

```mermaid
flowchart LR
    A["Scanned PDFs"] --> B["Data processor"]
    U["Teacher upload"] --> C["Backend scan checks"]
    B --> D["Page images"]
    C --> D
    D --> E["OCR agent"]
    E --> F["Backend<br/>review priority"]
    F --> G[("Database")]
    G --> H["Frontend"]
    H -->|"teacher review"| G
```

## Sequence diagram

```mermaid
sequenceDiagram
    actor Teacher
    participant FE as Frontend
    participant BE as Backend
    participant OCR as OCR agent
    participant DB as Database

    Teacher->>FE: Upload scan
    FE->>BE: POST /uploads
    BE->>DB: Save scan
    BE-->>FE: record_id

    Teacher->>FE: Run OCR
    FE->>BE: POST /documents/{record_id}/transcribe
    BE->>OCR: POST /transcribe-composition
    OCR-->>BE: Transcription
    BE->>DB: Save OCR result
    BE-->>FE: Transcription

    Teacher->>FE: Save review
    FE->>BE: POST /submissions/{record_id}/review
    BE->>DB: Save review
```

## API contract

Full details: <http://127.0.0.1:8000/docs> when the app is running.

| Endpoint | Purpose |
| --- | --- |
| `POST /uploads` | Upload and check a scan |
| `GET /submissions` | List submissions |
| `GET /submissions/{record_id}` | One submission |
| `GET /submissions/{record_id}/pages/{page}` | Page image |
| `POST /documents/{record_id}/transcribe` | Run OCR |
| `GET /submissions/{record_id}/runs` | OCR history |
| `POST /submissions/{record_id}/review` | Save a teacher review |
| `GET`, `POST /submissions/{record_id}/annotations` | List or add notes on a page |
| `POST /transcribe-composition` (OCR agent) | Transcribe page images |

## Code organization

```text
src/
├── frontend/         # Streamlit app
├── backend/          # FastAPI API and database
├── ocr-agent/        # OCR service and model training
└── data-processor/   # PDF preprocessing
tests/e2e/            # end-to-end tests
docs/                 # design, testing, mock-ups
```
