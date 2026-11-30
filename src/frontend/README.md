# Frontend (Streamlit)

Teacher-facing app for reviewing AI-generated transcriptions and
interpretations of early elementary students' handwritten writing.

MS2 includes two pages:

- **Class Dashboard**: lists each writing sample with a handwriting thumbnail,
  student ID, writing task (Beaver, TEWL, WIAT), a short transcription
  preview, AI processing status, and teacher review status. Teachers can
  search by student ID or transcription text and filter by task and review
  status. Selecting a row opens its Writing Review.
- **Writing Review** (opened from the dashboard, not shown in the sidebar):
  shows the handwriting page(s) next to the AI
  transcription and interpretation. Teachers can edit them, add notes, flag
  the sample, and save their review. Previous / Next and "Save and Next"
  move through the dashboard's current (filtered) list. If there are unsaved
  edits, the app asks whether to save, discard, or stay before leaving.

## Data privacy

The app currently runs in **mock mode** with **synthetic data only**
(`mock_data/submissions.json`, fictional student IDs `900001`–`900005`).
Handwriting images are generated placeholders. Do not add real student data to
this folder.

## Run locally

Requires [uv](https://docs.astral.sh/uv/). From the repository root:

```bash
cd src/frontend
uv sync                         # creates src/frontend/.venv (separate from the root workspace)
uv run streamlit run app.py
```

Then open http://localhost:8501.

In mock mode, reviews are stored only in the browser session and reset when
the session restarts. With `API_BASE_URL` configured, reviews are saved by
the backend and reloaded from its database when the page or session opens.
Persistence across backend restarts requires a persistent SQLite volume
or PostgreSQL/Cloud SQL; a Cloud Run container's local filesystem is temporary.

## Run with Docker

The image installs the exact dependency versions from `uv.lock` and runs
Streamlit on port 8501 (listening on `0.0.0.0` inside the container), in mock
mode by default. From the repository root:

```bash
docker build -t ac215-frontend src/frontend
docker run --rm -p 8501:8501 ac215-frontend
```

Then open http://localhost:8501. Stop it with `Ctrl+C`.

- If port 8501 is already in use (for example by a local `streamlit run`),
  map another host port: `-p 8502:8501`, then open http://localhost:8502.
- To keep the app reachable only from your own machine, use
  `-p 127.0.0.1:8501:8501`.
- To connect to a backend instead of mock data, pass its URL:
  `docker run --rm -p 8501:8501 -e API_BASE_URL=http://host.docker.internal:8000 ac215-frontend`
- `docker ps` shows the container as `healthy` once Streamlit is ready.

Tests are not included in the image; run them locally as described below.

## Run tests

```bash
cd src/frontend
uv run pytest
```

## Structure

```
src/frontend/
├── Dockerfile                # container image (mock mode by default)
├── .dockerignore             # keeps .venv, caches, and tests out of the image
├── app.py                    # entry point: page config, navigation, client setup
├── pages/
│   ├── class_dashboard.py    # Class Dashboard page
│   └── writing_review.py     # Writing Review page
├── core/
│   ├── schemas.py            # data models shared with the backend API
│   ├── api_client.py         # ReviewClient interface, HttpClient, get_client()
│   ├── mock_client.py        # synthetic in-memory client for MS2
│   ├── display.py            # UI labels, text previews, search, thumbnails
│   └── navigation.py         # page paths used for navigation
├── mock_data/submissions.json
└── tests/
    ├── test_mock_client.py   # data client tests
    ├── test_display.py       # preview, search, and thumbnail helper tests
    └── test_pages.py         # page navigation and review tests (Streamlit AppTest)
```

## Connecting to the backend

Pages only use the `ReviewClient` interface in `core/api_client.py`. When the
backend is ready, set `API_BASE_URL` and the app switches from `MockClient`
to `HttpClient` with no page changes:

```bash
API_BASE_URL=http://localhost:8000 uv run streamlit run app.py
```

Proposed endpoints (to be confirmed with the backend team):

| Method | Path | Returns |
| --- | --- | --- |
| GET | `/submissions` | list of `Submission` |
| GET | `/submissions/{record_id}` | `Submission` |
| GET | `/submissions/{record_id}/pages/{page}` | PNG bytes (page is 1-indexed) |
| POST | `/submissions/{record_id}/review` | body `TeacherReview`, returns updated `Submission` |

`record_id` uses the data processor format `{student_id}_{instrument}`
(e.g. `900001_BEAVER`), matching `agent_input_manifest.csv`.

MS4 review priority and chat
--------------------------
Set ENABLE_PRIORITY_REVIEW=true to show backend priority assessments. Scores
are bound to original OCR run/text hashes; teacher edits do not change them.
Missing or incompatible features show Not scored. Optional private pilot caches
are ignored by Git and are not required for newly backend-scored records.
ENABLE_CHAT_MEMORY controls per-document conversations independently of
ENABLE_OCR_RETRIEVAL (cross-document OCR feedback, off by default).
