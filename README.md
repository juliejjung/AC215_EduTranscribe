# Human-in-the-Loop AI-Assisted Assessment of Young Learners' Writing

## Project Overview

This project develops a human-in-the-loop application to assist educators with reviewing handwritten writing samples from young learners in grades 1–3.

The system processes scanned student writing, generates an AI-assisted verbatim transcription and a separate adult-readable interpretation, and provides an interface for teachers to inspect, correct, and approve the results.

The purpose is to reduce repetitive manual transcription work while keeping educators responsible for final review. The original spelling and language of student responses are preserved in the verbatim output rather than automatically corrected.

## System Architecture

The application consists of four main components:

| Component | Role |
|---|---|
| Data processor | Preprocesses source documents, generates page images, and creates a manifest of writing samples |
| OCR agent | Provides handwriting transcription and adult-readable interpretation; supports mock mode for integration testing |
| FastAPI backend | Manages API requests, document retrieval, OCR orchestration, and review persistence |
| Streamlit frontend | Allows educators to browse writing samples, inspect transcriptions, and submit corrections |

SQLite stores generated predictions and teacher-reviewed content separately.

## Milestone 2 Implementation

The current implementation includes:

- A preprocessed dataset manifest and associated page images.
- Backend endpoints for retrieving submissions, document images, and OCR results.
- OCR integration supporting individual images and multipage compositions.
- A Streamlit dashboard for browsing student writing submissions.
- A document browser for initiating transcription.
- A writing review interface for inspecting and correcting predictions.
- SQLite storage for AI-generated output and teacher corrections.
- Docker Compose orchestration of the frontend, backend, and OCR agent.
- Automated tests for the backend, OCR agent, and frontend.

The Dockerized application currently uses **mock OCR mode** for end-to-end integration testing. Mock results are synthetic placeholders and do not represent actual transcription accuracy.

## Running the Application Locally

### Prerequisites

- Docker Desktop with Docker Compose
- Access to the authorized preprocessed dataset
- A local `.env` configuration file containing the dataset path

### Configuration

Create a `.env` file in the repository root:

```dotenv
PRIVATE_OUTPUT_DIR=/absolute/path/to/AC215_preprocessed_output
```

The preprocessed output directory should contain:

```text
AC215_preprocessed_output/
├── reports/
│   └── agent_input_manifest.csv
└── processed/
    └── images/
        └── ...
```

The dataset is mounted into the backend container as read-only storage. Private student files and credentials must not be committed to the Git repository.

### Launch

From the repository root, run:

```bash
docker compose up -d --build
```

Open the application at:

- Streamlit: http://127.0.0.1:8501
- Backend health: http://127.0.0.1:8000/health
- FastAPI documentation: http://127.0.0.1:8000/docs

To stop the application:

```bash
docker compose down
```

Do not use `docker compose down -v` if you need to preserve the application's SQLite data volume.

### Running Automated Tests

**Backend**

```bash
cd src/backend
uv run pytest -q
```

**OCR agent**

```bash
cd src/ocr-agent
uv run pytest -q
```

**Frontend**

```bash
cd src/frontend
uv run pytest -q
```
## System Architecture

```mermaid
flowchart TD
    A["Student Writing Assessments<br/>(PDFs + Student Metadata)"]
    B["Data Processor<br/>PDF Preprocessing + Image Extraction"]
    C[("Preprocessed Dataset<br/>Page Images + Manifest CSV")]

    D["FastAPI Backend<br/>Port 8000"]
    E["OCR Agent<br/>Port 8001"]
    F[("SQLite Database<br/>AI Predictions + Teacher Reviews")]
    G["Streamlit Frontend<br/>Port 8501"]
    H["Teacher<br/>Reviews and Corrects Transcriptions"]

    A --> B
    B --> C
    C -->|"Read-only data mount"| D

    G <-->|"REST API"| D
    D <-->|"Transcription requests and results"| E
    D <-->|"Save and retrieve records"| F
    H <-->|"Human-in-the-loop review"| G

    classDef input fill:#E8F1FF,stroke:#477DB3,color:#172B4D
    classDef processing fill:#E9F5EC,stroke:#45865A,color:#173C27
    classDef storage fill:#FFF1D9,stroke:#C28A29,color:#553B10
    classDef ui fill:#F1EAFE,stroke:#9065BF,color:#382257

    class A input
    class B,D,E processing
    class C,F storage
    class G,H ui
```

## Demonstration Workflow

1. Open the Streamlit Class Dashboard to browse available writing samples.
2. Select a submission and inspect its source handwriting image.
3. Open Processed Documents, select a matched record, and initiate transcription.
4. Review the resulting synthetic mock output.
5. Return to Writing Review, edit the transcription or interpretation, and save the teacher review.
6. Reopen the submission to verify that the teacher's corrections are retained separately from the AI output.

## Application Mock-up

Low-fidelity wireframes of the three implemented Streamlit pages and the teacher
review workflow are in [docs/mockups/](docs/mockups/README.md).

| Page | Purpose |
| --- | --- |
| [Class Dashboard](docs/mockups/wireframes/class-dashboard.svg) | Browse, search, and filter writing samples; open one for review |
| [Processed Documents](docs/mockups/wireframes/processed-documents.svg) | Inspect processed page images and start AI transcription |
| [Writing Review](docs/mockups/wireframes/writing-review.svg) | Compare handwriting with AI output, correct it, and save the review |

The same folder includes screenshots of the Class Dashboard and Writing Review, taken
with synthetic mock data only.

## Current Limitations and Next Steps

- **Real OCR evaluation:** Run approved real-model experiments and quantify transcription performance using Character Error Rate (CER) and Word Error Rate (WER).
- **Uncertainty estimation:** Evaluate whether automatically flagged predictions correspond to genuinely difficult or incorrect transcriptions.
- **Teacher workflow evaluation:** Measure review burden, correction frequency, and usability.
- **Generalizability:** Evaluate performance across different handwriting styles, grade levels, assessment instruments, and student populations.
- **Privacy and deployment:** The current implementation is intended for authorized local development and testing. Broader deployment requires appropriate access controls and review of data-handling procedures.

## Data Privacy

The application processes student writing samples, which may contain sensitive educational information. Input documents, image outputs, linked student metadata, local SQLite databases, and credentials must remain outside version control.

External model processing of student data must be explicitly authorized before enabling real OCR requests.
