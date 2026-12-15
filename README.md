# EduTranscribe — Helping Little Hands Write

[![AC215 CI](https://github.com/juliejjung/AC215_EduTranscribe/actions/workflows/ci.yml/badge.svg?branch=main&event=push)](https://github.com/juliejjung/AC215_EduTranscribe/actions/workflows/ci.yml)

EduTranscribe helps educators review young children's scanned handwriting. It
pairs a **verbatim transcription** preserving the child's wording and spelling
with an **adult-readable interpretation**. Teachers compare both with the scan,
edit the text, and save their own review.

**Public application:** https://ac215-frontend-ckp7xgvqsa-ue.a.run.app/

![EduTranscribe homepage showing two transcription versions of a synthetic sentence](docs/ms5/assets/homepage.jpg)

Scan this direct-link QR code to open the application:

<img src="docs/ms5/assets/app-qr.png" alt="QR code linking directly to the public EduTranscribe application" width="180">

## Project guide

- [Documentation index](docs/README.md) — current guides and milestone history

- [MS5 requirements, evidence, and outstanding work](docs/ms5/evidence-index.md)
- [Tests, coverage, and functions with missed lines](docs/ms5/testing.md)
- [Every PR and branch checked for release inclusion](docs/ms5/integration-audit.md)
- [Kubernetes settings and scaling evidence commands](infra/k8s/README.md)
- [Cloud Run configuration snapshot and deployment notes](infra/cloud-run/README.md)
- [ML workflow and model-version boundaries](docs/ms5/ml-workflow.md)
- [PostgreSQL and real Cloud SQL migration validation](docs/ms5/cloud-sql-validation.md)

The application release at `7eb73ee` passed
[main push CI](https://github.com/juliejjung/AC215_EduTranscribe/actions/runs/49627950575)
and [real ML training-to-GKE promotion](https://github.com/juliejjung/AC215_EduTranscribe/actions/runs/49629417998).
The badge follows `main`; the evidence index distinguishes application release
proof from later documentation commits and independent-evaluation limitations.

## Use the application

1. Open the public URL; the public entry point does not require Google sign-in.
2. Choose **Get Started**, open the Writing Workspace, and select a sample.
3. Compare the handwriting with the verbatim and adult-readable text.
4. Correct text and add teacher notes. Save the review and reopen it to check
   persistence. Use synthetic or authorized test records for demonstrations.

The deployed MS5 interface also offers page navigation, image/PDF viewing,
anchored comments, drawing/boxes/stickers, and an essay-scoped chatbox with
follow-up questions and selective adoption into teacher notes. These features are included in the standard frontend source and Docker build.
The branch/PR audit records their source revisions. Chat requires
`ENABLE_CHAT_MEMORY=true` in frontend, backend, and OCR. Cross-document OCR
retrieval is a separate, default-disabled feature.

## Repository layout

| Directory | Contents |
| --- | --- |
| `src/` | Frontend, backend, OCR, preprocessing and shared image utilities |
| `tests/` | Cross-service, browser and PostgreSQL integration tests |
| `infra/` | Cloud Run configuration and Kubernetes runbooks |
| `scripts/` | Release source audit and HTTP integration runner |
| `docs/` | Current guides, validation evidence and milestone history |
| `data/` | DVC pointers; private datasets are excluded from Git |

## Architecture

![Cloud Storage feeds preprocessing; FastAPI calls OCR and persists runs and reviews in Cloud SQL; Streamlit connects teachers; Vertex AI runs separate review-priority training](docs/ms3/ms3-system-architecture.png)

| Component | Source | Role |
| --- | --- | --- |
| Preprocessing | `src/data-processor` | Render pages, match metadata, produce manifest and quality checks |
| OCR service | `src/ocr-agent` | Two text versions and uncertainty signals from a pretrained model |
| Backend | `src/backend` | HTTP API, uploads, run history, reviews, annotations, priority, chat storage |
| Frontend | `src/frontend` | Streamlit workspace and teacher review interface |
| Priority training | `src/ocr-agent/training` | Offline classifier experiments, distinct from training the OCR foundation model |

Cloud Storage holds assets; Cloud SQL stores durable application state. The
public demo runs on Cloud Run. The GKE deployment uses private ClusterIP services;
[manifests](infra/k8s/README.md), [scaling logs](docs/final-evidence/kubernetes/scale-up.txt)
and [CI deployment evidence](docs/final-evidence/cicd/README.md) are retained.
Cloud Run deployment does not replace the MS5 Kubernetes requirements.

## Prerequisites and local setup

Use Git, `uv`, Docker with Compose v2 supporting `!override`, and Tesseract for
host-side backend tests. Backend/frontend use Python 3.12 in CI; the OCR and
preprocessing workspace requires Python 3.13 through the root project. Keep
committed lockfiles and use `--frozen` rather than regenerating dependencies.

For a synthetic frontend-only preview, leave `API_BASE_URL` unset:

```bash
cd src/frontend
uv run --frozen --group dev streamlit run app.py
```

Open http://localhost:8501. The mock client uses synthetic data and no paid model
requests. This preview reflects the checked-out frontend version.

For the local multi-service app, from the repository root:

```bash
touch .env
docker compose up -d --build frontend backend ocr-agent
```

Open http://localhost:8501 or backend documentation at http://localhost:8000/docs.
Compose uses mock OCR and a local SQLite volume. It starts without a private
manifest; upload a synthetic scan to exercise the workflow. For authorized
existing data, set `PRIVATE_OUTPUT_DIR` to a directory containing
`reports/agent_input_manifest.csv` and referenced page images. Preprocessing also
requires the private PDF and student metadata mounts defined in Compose.

## Testing and CI

[The testing report](docs/ms5/testing.md) is the single source for test counts,
run/commit provenance, coverage, skipped tests, and gaps. Historical MS3/MS4
counts must not be presented as results for a newer release.

```bash
# From src/backend:
uv run --frozen --group dev python -m pytest \
  --cov=app --cov-report=term-missing --cov-fail-under=70 -q
```

`.github/workflows/ci.yml` runs backend/frontend/OCR/preprocessing unit suites,
lint, Compose validation, synthetic HTTP API integration, PostgreSQL
migration integration, browser regressions, full end-to-end tests and the
release source-inclusion audit. It uploads JUnit and coverage artifacts and enforces
70% backend line coverage. It runs on PRs and pushes to `main`,
`integration/full-pipeline`, and `final-integration`.

HTTP tests use a throwaway database/upload volume and mock OCR. PostgreSQL tests
use disposable schemas on a dedicated test database. Neither needs cloud
credentials. The separate [ML pipeline](docs/ms5/ml-pipeline-runbook.md) adds opt-in
retraining, acceptance checks and GKE model promotion. Its [successful real GKE run and runtime proof](docs/final-evidence/ml/README.md)
are recorded separately from unit-test success.

## Deployment and migrations

The Cloud Run YAML files pin an observed December 13 baseline, not a fresh
export of later chat-enabled revisions. Review image digests, URLs, feature
flags, mounts, and secret references before applying them; deployment scripts
can change cloud traffic. The frontend uses its Google service identity to call
the private backend, which authenticates to OCR.

For versioned DB upgrades, from `src/backend` with the intended runtime settings:

```bash
uv run --frozen --group dev alembic current
uv run --frozen --group dev alembic upgrade head
```

Back up and confirm the target/schema before an application DB upgrade.
Fresh/historical SQLite and local PostgreSQL tests are distinct from
[the recorded dedicated Cloud SQL check](docs/final-evidence/database/README.md).
Runtime table creation and a working UI do not establish migration success.

## Known limitations and data handling

- OCR can misread faint, ambiguous, or complex writing. Teachers must compare
  the readable interpretation and verbatim output with the original scan.
- Review priority flags transcription difficulty, not student ability or a
  grade. Missing saved OCR features can produce **Not assessed**. Do not invent
  features to backfill historical rows.
- Classroom time savings and learning outcomes have not been measured.
- Cloud SQL migration, GKE scaling/deployment and ML promotion evidence are
  linked in the [evidence index](docs/ms5/evidence-index.md). ML acceptance uses
  development data and a workload policy chosen after reviewing those results.
- Keep student scans, transcripts, private manifests, credentials, database
  exports, and individual evaluation data outside Git. README figures contain
  only a synthetic sentence and a direct-link QR code. Demonstrate with approved
  or synthetic records.

For cloud troubleshooting, inspect Cloud Logging for container failures and
HTTP errors, then verify the exact service revision and configuration. Earlier
MS3 training/monitoring records are historical evidence, not fresh validation
of the current deployment.
