# Final MS5 submission audit

Audited application/main snapshot: `54ca0f2966276474a58daa405c872d482d20dc57`.
The final documentation review branch integrates the remaining PR #27 notes,
retains the canonical Cloud SQL report and refreshes current CI/coverage evidence.
It changes no application, workflow, deployment manifest, dependency or model.

## Requirements and direct evidence

| Requirement | Verified evidence | Scope / limit |
| --- | --- | --- |
| Kubernetes deployment | Committed deployments/services/service accounts; real GKE runtime verified | Private ClusterIP deployment; public demo is Cloud Run |
| Manual scaling | `docs/final-evidence/kubernetes/` baseline, 1→3→1 logs | Frontend scaling evidence recorded by deployment owner |
| Unit tests per container | Main CI 49642940517: backend104, frontend139, OCR58, preprocessing150 passed/17 skipped | Historical browser E2E results remain separately labeled |
| API integration on PR | Current CI triggers on PR; exposed HTTP suite9 passed in isolated real service containers | Mock OCR; no paid model calls |
| Main-to-Kubernetes deployment | Main CI49642940517 deploy job succeeded; automatic ML run49643141618 built/deployed fresh app images | Base manifest-only path is documented separately |
| Backend/API line coverage >=70% | 996/1164=85.57%, 168 missed; current JSON archived | Backend unit coverage, not combined integration coverage |
| Untested functions/modules documented | `docs/ms5/testing.md` function table and missed lines in JSON | Real service identities and external-provider failure paths retain limits |
| ML training/export/evaluation | Real private feature data, grouped training-only parameter selection, numeric JSON parity and gate proof | Validation is development-only, Grade1; final holdout untouched |
| Automatic retraining and promotion | Main CI success automatically triggered ML49643141618; accepted artifact deployed and verified in both containers | Feature-ready dispatch is configured; arbitrary new raw-scan upload does not itself trigger end-to-end OCR/label preparation |
| Deployment acceptance thresholds | Recall>=80%, review<=40%, >=10 positive students, export equivalence; rejection example retained | 40% policy was accepted after viewing development results; not independent validation |
| README and structure | Setup, prerequisites, usage, deployment, limitations and documentation index | Immutable image/runtime evidence linked |
| Public app and QR | Public app HTTP200; README QR and homepage image | Existing authorized/synthetic-demo workflow; no new paid live OCR test in this audit |
| Blog | PR33 merged; published page HTTP200, public video link; prose613 words,688 including headings/captions | Cover1200x675,114803 bytes; general-audience problem/solution/technical approach/impact/limits present |
| Video | Public MP4 link is present in blog; owner confirmed anonymous playback and >=720p | Duration/content not independently replayed in this repository audit; final6-minute check remains with team |
| Self/peer forms and Canvas | Owner has been preparing forms; exact Canvas requirements recorded | Each member confirms completion; team submits final main SHA, video link and published blog URL |

## Earlier grading deductions

- CI badge follows actual main push runs.
- Current test counts are tied to a single named run. Backend104/frontend139
  differ from historical95/96 because they are different source versions.
- Final audited main CI passed with frozen lockfile unit-suite commands.
- Dedicated Cloud SQL test DB validation is recorded separately:3 passed,
 0 skipped via Auth Proxy, preserving historical reviews/chat across upgrades.

## Remaining source reconciliation

Remote branch `docs/ms5-gke-readme` (PR27) contained unmerged documentation.
The review branch merges it while preserving newer ML/README evidence and
updating Kubernetes notes for the current model-managed rollout.
`fix/gcsfuse-sidecar` had semantically identical Cloud SQL test XML (same3 cases,
results and timestamps) plus already represented changes; its ancestry is
retained without replacing the canonical report.

[Final source snapshot](evidence/final-source-audit.json) verifies all35 remote
branch heads and all30 PR heads are ancestors of this review branch. This is
an audit-time statement, not a guarantee about later pushes. Earlier PRs targeting
historical integration branches can remain open although their source is already
included; closing them is housekeeping, not a missing code requirement.

## Final actions

1. Merge the documentation reconciliation PR using a merge commit; wait for
   the exact merged-main CI and its automatically triggered ML run.
2. Submit that final main commit hash on Canvas, together with the video and
   published blog URLs. Keep the original MP4. Each member completes forms.
3. Submit by December15,10PM ET. Blog PR33 is already merged and published.

A fully autonomous raw-scan ingestion→OCR→reference labeling→new feature dataset
pipeline has not been demonstrated here. The executed ML path starts from
approved, frozen feature tables and proves code-update-triggered retraining and
promotion. Explain this project-specific boundary if asked; do not claim new
raw scans automatically generate reference labels or trigger paid OCR.
