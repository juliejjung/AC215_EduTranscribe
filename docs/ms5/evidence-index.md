# MS5 delivery evidence and handoff

Source: [MS5 requirements](https://harvard-iacs.github.io/2026-AC215/milestone5/)
and prior repository grading feedback. Written commands are not proof of cloud
execution. PR [#23](https://github.com/juliejjung/AC215_EduTranscribe/pull/23)
merged the milestone4 baseline and subsequent updates into `main` at
`aeba17f49498f4891b24df8c3e8d310103b7f9ba`. Its
[push run 49588533999](https://github.com/juliejjung/AC215_EduTranscribe/actions/runs/49588533999)
passed all 11 jobs. [Recorded run metadata](evidence/main-ci-summary.json)
retains the exact commit and job conclusions.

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
| Kubernetes deployment | Deployment, Service, service-account and deployer RBAC manifests in [`infra/k8s`](../../infra/k8s/README.md), images pinned by digest | Done |
| Manual scaling | Frontend 1→3→1 replicas on 2026-12-15, [logs](../final-evidence/kubernetes/); `capture-scaling.sh` to repeat | Done |
| Main-to-Kubernetes deployment | `Deploy to GKE` job (Workload Identity, after tests pass, main pushes only); [successful run 49609660690](https://github.com/juliejjung/AC215_EduTranscribe/actions/runs/49609660690) | Done |
| Real Cloud SQL migration | 3 passed, 0 skipped on `ac215-postgres` / `ac215_migration_test` via Cloud SQL Auth Proxy, [log and JUnit](../final-evidence/database/README.md) | Done |
| Automated ML workflow | Preprocessing, OCR evaluation, historical Vertex/W&B evidence; nine-feature training code for the served model in [`src/ocr-agent/training/nine_feature`](../../src/ocr-agent/training/nine_feature/README.md) (PR #28) | In progress (owner: Judy): data/code trigger, agreed performance gate, promotion/rejection evidence |
| Video | Required: 6 minutes, MP4 >=720p; problem/solution, architecture, demo, challenges/solutions | Record/export, public link for blog, MP4 for course portal |
| Blog | Team's [course-site PR #33](https://github.com/Harvard-IACS/AC215-Projects/pull/33) opened | Final authors/content/video, staff merge and published URL |
| Self/peer review and submission | Requirements recorded | Complete forms and submit repository, MP4 and published blog link via course portal |

## Previous grading findings

- **CI badge:** follows `main` push runs; the exact successful merged-main run
  is linked above.
- **Inconsistent counts:** current results live in one testing report. Historical
  PR #21/#22 counts remain clearly labeled, not presented as current. The old
  53-backend/47-frontend figures were removed from active release instructions.
- **Frozen-lock run:** prior successful runs were retrieved and fresh locked
  backend/frontend runs completed. Merged-main run 49588533999 also succeeded.
- **Cloud SQL:** closed. The migration tests passed against a dedicated
  database on the real Cloud SQL instance ([evidence](../final-evidence/database/README.md)).

## Finish the release

1. Completed: PR #23 merged into main, preserving the recorded source history.
2. Completed: all 11 jobs passed for the merged-main commit `aeba17f`.
3. For later changes, open a new PR and verify its merged-main push run. Old PRs
   targeting historical branches can remain open despite their commits being
   included; reconcile them with the team before closing or merging them.
4. Record real cluster/Cloud SQL/ML evidence with the relevant owners. Updating
   source on GitHub does not itself deploy the public Cloud Run application.
5. Finish video/blog/forms and course portal submission by **December 15,
   10 PM ET**. The blog must be merged by that deadline under the staff notice.

No cloud service or cloud database was changed during this integration, and no
paid model request was made. Local tests use synthetic data. The task lacks GCP
credentials, gcloud and kubectl; real cloud items above remain explicit gaps.
