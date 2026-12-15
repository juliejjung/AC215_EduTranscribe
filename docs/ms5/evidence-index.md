# MS5 delivery evidence and handoff

Source: [MS5 requirements](https://harvard-iacs.github.io/2026-AC215/milestone5/)
and prior repository grading feedback. Written commands are not proof of cloud
execution. PR [#23](https://github.com/juliejjung/AC215_EduTranscribe/pull/23)
merged the milestone4 baseline and subsequent updates into `main` at
`aeba17f49498f4891b24df8c3e8d310103b7f9ba`. Its
[push run 49588533999](https://github.com/juliejjung/AC215_EduTranscribe/actions/runs/49588533999)
passed all 11 jobs. [Recorded run metadata](evidence/main-ci-summary.json)
retains the exact commit and job conclusions.

Subsequent application release `7eb73ee` passed
[main CI 49627950575](https://github.com/juliejjung/AC215_EduTranscribe/actions/runs/49627950575)
and [real ML rollout 49629417998](https://github.com/juliejjung/AC215_EduTranscribe/actions/runs/49629417998).
The original source audit below remains a historical snapshot; the archived
[ML proof](../final-evidence/ml/README.md) records the newer deployed version.

See the [final submission audit](final-submission-audit.md) for the latest
main CI counts, code-triggered ML proof, remaining source reconciliation and
submission checklist.

## Release identity and source coverage

- Requested baseline: **milestone4**, `755f962cf30a2d39a7839724640589b1d52e3651`,
  also the head of `integration/full-pipeline` at preparation time.
- Integrated release: `release/ms5-main-integration`, merged through PR #23.
- All **22 PR head commits and 28 remote branch heads** recorded in
  [the complete source audit](integration-audit.md) are included by ancestry.
- Cloud Run/GKE deployment settings, the latest landing/branding, visible
  comments and tools, workspace improvements, chat/reply selection/touch zoom,
  and PR #22 documentation/CI checks are preserved. Chat/gestures are now in
  canonical frontend source, not only in the image overlay.
- Verified merged main: `aeba17f49498f4891b24df8c3e8d310103b7f9ba`.
  The merge retained source ancestry; the source-inclusion job passed.

## Executed local and historical checks

| Check | Result | Scope |
| --- | --- | --- |
| Backend locked unit suite | 104 passed; line coverage 85.55% | Current integrated source; missed functions/lines documented |
| Frontend locked unit suite | 139 passed | Current canonical frontend, including compact chat behavior |
| HTTP + browser end-to-end | 12 passed | Host backend/OCR/frontend processes; mock OCR and synthetic uploads |
| Component/browser regressions | 3 passed | Workspace, visible marks, desktop/mobile navigation and retry |
| PostgreSQL migration integration | 3 passed | Local PostgreSQL 16 container, not Cloud SQL |
| PR #22 remote CI | All eight jobs succeeded | [Run 49459176410](https://github.com/juliejjung/AC215_EduTranscribe/actions/runs/49459176410), older docs candidate |
| OCR/preprocessing frozen CI | 58 passed / 150 passed + 17 skipped | Historical run, unchanged source/tests in this integration |

See [the current testing report](testing.md) and its machine-readable evidence.
The final merged-main push run passed, including containerized end-to-end tests.
The local results above remain separately scoped; CI success does not establish
a Cloud SQL migration, GKE deployment, or paid-model validation.

## Requirement status and remaining owners

| Requirement | Prepared/present | Still requires completion |
| --- | --- | --- |
| Public GCP/AWS app + QR | Public URL in README returned HTTP 200 without credentials; [direct QR](assets/app-qr.png), public synthetic homepage screenshot | Confirm the demonstration workflow with authorized/synthetic samples |
| Final source in main | PR #23 merged at `aeba17f`; all 11 push CI jobs passed; source audit retained | Recheck CI after subsequent changes |
| Unit tests per container | Four locked unit jobs, JUnit artifacts, existing preprocessing suite | Merged-main run succeeded; retain that result when updating code |
| API integration on PR | Isolated backend + mock OCR HTTP job; existing full E2E job restored from milestone4 | Merged-main run succeeded; retain that result when updating code |
| >=70% API/backend coverage | 85.55% local; CI floor 70%; missed lines/functions listed | Preserve final-commit coverage artifact |
| Kubernetes deployment | [Manifests/runbook](../../infra/k8s/README.md), [baseline](../final-evidence/kubernetes/baseline.txt), [ML rollout and image mapping](../final-evidence/ml/README.md) | Keep deployment mappings current after later changes |
| Manual scaling | Owner-recorded [1 to 3 replicas](../final-evidence/kubernetes/scale-up.txt) and [3 to 1](../final-evidence/kubernetes/scale-down.txt) logs, December 15 | Completed for recorded frontend deployment |
| Main-to-Kubernetes deployment | `deploy-gke` job and [successful main push CI 49627950575](https://github.com/juliejjung/AC215_EduTranscribe/actions/runs/49627950575); accepted-model pipeline separately verifies fresh images/runtime | Recheck exact submitted-main CI after later commits |
| Real Cloud SQL migration | Owner-recorded [dedicated Cloud SQL test DB](../final-evidence/database/README.md), [3 passing tests](../final-evidence/database/cloud-sql-migrations.log) and XML report | Completed for the recorded schemas; no production migration is inferred |
| Automated ML workflow | Nine-feature training/export, demo gate, configured code/data hooks and successful real GKE promotion: [run 49629417998](https://github.com/juliejjung/AC215_EduTranscribe/actions/runs/49629417998); [archived evidence](../final-evidence/ml/README.md) | Independent final holdout and classroom validation remain outside this development result |
| Video | Public [MP4 demo link](https://drive.google.com/file/d/14b7iZApUHcDQbNIbUDHPmAjMo5m_fL8d/view) included in the published blog | Submit video link as requested by the Canvas assignment; retain original MP4 |
| Blog | [PR #33](https://github.com/Harvard-IACS/AC215-Projects/pull/33) merged; [published article](https://harvard-iacs.github.io/AC215-Projects/projects/ac215-fall-2026/edutranscribe/) returned HTTP 200 with the video link | Submit the published article URL |
| Self/peer review and submission | Requirements recorded | Each member completes the forms; submit main commit hash, video link and published blog URL per Canvas |

## Previous grading findings

- **CI badge:** follows `main` push runs; the exact successful merged-main run
  is linked above.
- **Inconsistent counts:** current results live in one testing report. Historical
  PR #21/#22 counts remain clearly labeled, not presented as current. The old
  53-backend/47-frontend figures were removed from active release instructions.
- **Frozen-lock run:** prior successful runs were retrieved and fresh locked
  backend/frontend runs completed. Merged-main run 49588533999 also succeeded.
- **Cloud SQL:** the owner subsequently recorded three passing migration tests
  on dedicated Cloud SQL database `ac215_migration_test`; see the linked
  database evidence. This is distinct from the earlier local PostgreSQL result.

## Finish the release

1. Completed: PR #23 merged into main, preserving the recorded source history.
2. Completed: all 11 jobs passed for the merged-main commit `aeba17f`.
3. For later changes, open a new PR and verify its merged-main push run. Old PRs
   targeting historical branches can remain open despite their commits being
   included; reconcile them with the team before closing or merging them.
4. Record real cluster/Cloud SQL/ML evidence with the relevant owners. Updating
   source on GitHub does not itself deploy the public Cloud Run application.
5. Video and published blog links are available. Complete remaining forms and
   submit the final main commit hash, video link and published blog URL on
   Canvas by **December 15, 10 PM ET**.

The initial source integration made no cloud changes. Subsequently, the owner
configured scoped permissions and private feature inputs in Cloud Shell, and
real ML run 49629417998 successfully promoted the model to GKE. That run made
no paid OCR request and did not change Cloud Run or migrate a database. Its
archived evidence is scoped separately from local synthetic tests.
