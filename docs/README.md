# Documentation

Start with the [project README](../README.md) for the public app, setup and usage.

## Current MS5 guides

| Topic | Guide |
| --- | --- |
| Delivery status and remaining requirements | [Evidence index](ms5/evidence-index.md) |
| Tests, coverage and reproducible commands | [Testing report](ms5/testing.md) |
| Release source inclusion | [PR and branch audit](ms5/integration-audit.md) |
| Kubernetes configuration and scaling | [Kubernetes runbook](../infra/k8s/README.md) |
| Cloud Run configuration | [Deployment guide](../infra/cloud-run/README.md) |
| Database migrations | [Cloud SQL validation](ms5/cloud-sql-validation.md) |
| ML training and model boundaries | [ML workflow](ms5/ml-workflow.md) |

## Frontend implementation notes

These notes explain individual changes; use the project README for the current
user workflow. Earlier screenshots or terminology may reflect the change's date.

- [Classroom UI](ms5/classroom-ui.md), [workspace layout](ms5/workspace-layout-fix.md),
  [review layout](ms5/review-layout-fix.md), [navigation feedback](ms5/navigation-feedback-fix.md)
- [Document viewer](ms5/document-viewer.md), [handwriting tools](ms5/handwriting-tools.md),
  [visible comments](ms5/visible-comments.md)
- [Chatbox integration](ms5/chatbox-integration.md), [loading performance](ms5/loading-performance.md)

The [chatbox overlay](../infra/cloud-run/chatbox-update/README.md) records the
original deployed-image update procedure. The same features are now in canonical
`src/frontend`; the overlay assets remain for deployment provenance.

## Historical milestones

Retained for course traceability; these are snapshots, not current setup guides
or current test totals.

| Milestone | Reference |
| --- | --- |
| MS2 | [Wireframes and synthetic screenshots](mockups/README.md) |
| MS3 | [OCR and review-priority training](ms3/ocr-review-training.md) |
| MS4 | [Application design](ms4/application_design.md), [release notes](ms4/release_notes.txt), [testing index](ms4/testing.md) |
| MS4 evidence | [OCR/priority/memory notes](ms4/ocr-priority-memory-evidence.md), [OCR/priority screenshot](ms4/screenshots/ocr-priority-success.png) |

Machine-readable test/source snapshots are under `ms5/evidence/`. The current
release run is [49588533999](https://github.com/juliejjung/AC215_EduTranscribe/actions/runs/49588533999),
for merged commit `aeba17f`; subsequent changes require their own green CI run.
