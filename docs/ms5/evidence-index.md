# MS5 delivery evidence and handoff

Source: [MS5 requirements](https://harvard-iacs.github.io/2026-AC215/milestone5/)
and prior repository grading feedback. Written commands are not proof of cloud
execution. The release candidate now consolidates the requested milestone4 base
and subsequent updates; remote main still requires a reviewed release merge.

## Release identity and source coverage

- Requested baseline: **milestone4**, `755f962cf30a2d39a7839724640589b1d52e3651`,
  also the head of `integration/full-pipeline` at preparation time.
- Integration candidate: `release/ms5-main-integration`.
- All **22 PR head commits and 28 remote branch heads** recorded in
  [the complete source audit](integration-audit.md) are included by ancestry.
- Cloud Run/GKE deployment settings, the latest landing/branding, visible
  comments and tools, workspace improvements, chat/reply selection/touch zoom,
  and PR #22 documentation/CI checks are preserved. Chat/gestures are now in
  canonical frontend source, not only in the image overlay.
- Remote main observed before publication: `2a0e05c5d92ff748a7e2f274dcafbf3f8acf8625`.
  Preparing or pushing the candidate is not a merge into main. Use a normal
  merge commit to retain source history and the CI source-inclusion proof.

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
The integrated release's **own** remote CI and the final merged-main push run
must still be verified. Local host-process E2E is not a claim of a fresh
container build, Cloud SQL migration, GKE deployment, or paid-model validation.

## Requirement status and remaining owners

| Requirement | Prepared/present | Still requires completion |
| --- | --- | --- |
| Public GCP/AWS app + QR | Public URL in README returned HTTP 200 without credentials; [direct QR](assets/app-qr.png), public synthetic homepage screenshot | Confirm the demonstration workflow with authorized/synthetic samples |
| Final source in main | Consolidated candidate and exhaustive PR/branch audit | Publish release PR, green CI, merge into main, retain exact main SHA/run |
| Unit tests per container | Four locked unit jobs, JUnit artifacts, existing preprocessing suite | Successful release/main runs |
| API integration on PR | Isolated backend + mock OCR HTTP job; existing full E2E job restored from milestone4 | Successful release/main runs |
| >=70% API/backend coverage | 85.55% local; CI floor 70%; missed lines/functions listed | Preserve final-commit coverage artifact |
| Kubernetes deployment | Owner-reported private GKE settings and validation in `infra/k8s/README.md` | Complete reviewed manifests and image/commit/infrastructure mapping |
| Manual scaling | `capture-scaling.sh` and runbook ready | Execute scale up/down on selected cluster; attach reviewed logs/screenshots |
| Main-to-Kubernetes deployment | No configured deployment job | Deployment owner implements authenticated test-dependent rollout and saves successful run |
| Real Cloud SQL migration | PostgreSQL integration tests and [Cloud SQL runbook](cloud-sql-validation.md) ready | Execute against dedicated Cloud SQL test database and save evidence |
| Automated ML workflow | Preprocessing, OCR evaluation, offline classifier trainer, historical Vertex/W&B evidence; [model-version audit](ml-workflow.md) | Compatible training/export, data/code trigger, agreed performance gate and successful promotion/rejection evidence |
| Video | Required: 6 minutes, MP4 >=720p; problem/solution, architecture, demo, challenges/solutions | Record/export, public link for blog, MP4 for course portal |
| Blog | Team's [course-site PR #33](https://github.com/Harvard-IACS/AC215-Projects/pull/33) opened | Final authors/content/video, staff merge and published URL |
| Self/peer review and submission | Requirements recorded | Complete forms and submit repository, MP4 and published blog link via course portal |

## Previous grading findings

- **CI badge:** real Actions badge/link added; a PR badge does not substitute for
  the exact final-main push result.
- **Inconsistent counts:** current results live in one testing report. Historical
  PR #21/#22 counts remain clearly labeled, not presented as current. The old
  53-backend/47-frontend figures were removed from active release instructions.
- **Frozen-lock run:** prior successful runs were retrieved and fresh locked
  backend/frontend runs completed. Check the new candidate and main separately.
- **Cloud SQL:** local PostgreSQL adds meaningful dialect/schema checks but
  does not close the required real Cloud SQL validation.

## Finish the release

1. Fetch remote heads again and check for advances since the recorded audit.
2. Push `release/ms5-main-integration`, open its PR into **main**, and wait for
   all checks, including source inclusion and containerized end-to-end tests.
3. Merge with **Create a merge commit**. Confirm remote main contains the source
   SHAs and that its exact push CI run succeeds. Old PRs into historical bases
   may remain open despite their commits being included; reconcile them with
   the team rather than merging old versions over the release.
4. Record real cluster/Cloud SQL/ML evidence with the relevant owners. Updating
   source on GitHub does not itself deploy the public Cloud Run application.
5. Finish video/blog/forms and course portal submission by **December 15,
   10 PM ET**. The blog must be merged by that deadline under the staff notice.

No cloud service or cloud database was changed during this integration, and no
paid model request was made. Local tests use synthetic data. The task lacks GCP
credentials, gcloud and kubectl; real cloud items above remain explicit gaps.
