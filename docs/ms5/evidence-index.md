# MS5 delivery evidence and handoff

This index separates source/configuration, executed checks, and work still
requiring a deployment/model owner. A command in a document is not evidence
that the command ran. Sources: [MS5 requirements](https://harvard-iacs.github.io/2026-AC215/milestone5/)
and the team's previous repository grading feedback.

## Release identity

- Audited integration base: `final-integration` at
  `30a3e06a148dee9ac6107babd34f4a61d21e90f3`.
- Observed remote `main`: `2a0e05c5d92ff748a7e2f274dcafbf3f8acf8625`, an older
  November snapshot without `.github/workflows/ci.yml`.
- Public app: https://ac215-frontend-ckp7xgvqsa-ue.a.run.app/ — returned HTTP 200
  without a credential in this audit. This only verifies the public entry point,
  not a new end-to-end test of real student records or its active revision.
- [Direct app QR](assets/app-qr.png) generated from that exact public URL.
- [Homepage screenshot](assets/homepage.jpg) uses only the public synthetic
  sentence; it is an earlier UI capture, not a fresh production-data test.

## Requirements and status

| Requirement | Evidence available | Still needed |
| --- | --- | --- |
| Public GCP/AWS app and QR | Public URL, HTTP 200 check, direct QR, usage instructions in README | Confirm booth/demo workflow with authorized or synthetic samples |
| Kubernetes deployment | `infra/k8s/README.md` records owner-reported private service settings and prior checks | Complete reviewed manifests and cluster/image/commit mapping |
| Scale replicas up and down | `infra/k8s/capture-scaling.sh` and runbook prepared; shell syntax checked | Operator must execute it on the intended cluster and attach logs/screenshots |
| GitHub Actions unit tests for containers | Four unit jobs; verified frozen-lock CI [run 49162450398](https://github.com/juliejjung/AC215_EduTranscribe/actions/runs/49162450398) | Recheck all suites after final integration |
| API integration on every PR | New HTTP integration job calls backend + mock OCR containers; nine HTTP tests passed locally with running host processes | Confirm the new Docker-based job succeeds on this PR |
| >=70% API/backend line coverage | Backend 84.35%; threshold now enforced in CI; missed functions/lines documented | Preserve report for the exact submitted commit |
| Deploy to Kubernetes on merge to main | No deployment job in the audited workflow | Deployment owner must implement/configure it and capture successful authenticated deployment |
| Preprocessing, training, evaluation | Existing preprocessing, OCR evaluation, offline classifier trainer, Vertex AI/W&B historical evidence | Compatible unified pipeline and current-version evidence |
| Automatic retraining and gated deployment | [ML audit](ml-workflow.md) distinguishes four-feature training from nine-feature serving | Agree metrics/acceptance thresholds; implement trigger, compatible export, gate, and promotion; show an accepted/rejected run |
| Repository structure and README | Current app URL/QR, setup, architecture, usage, limitations, evidence links, real CI badge | Final code/documentation must be merged into `main` |
| Six-minute presentation | Required content is problem/solution, architecture, live demo, challenges/solutions; MP4 >=720p | Record/export, provide public blog video link, submit MP4 through course portal |
| Blog | Course-site [PR #33](https://github.com/Harvard-IACS/AC215-Projects/pull/33) created by the team | Confirm final authors/content, add video, finish review, obtain merge and published URL |
| Self/peer review | Requirement documented | Each member should check and complete the actual course forms |
| Course submission | GitHub repo link, MP4, blog link, self/peer forms | Submit via course portal by December 15, 10 PM ET; opening a GitHub PR alone does not submit these |

## Close the previous grading findings

1. **CI badge:** added a real Actions badge/link, scoped to PR runs. It is not a
   decorative static passing badge and does not imply final-main success.
2. **53 vs 95 tests:** historical counts were replaced by a link to
   [one current testing report](testing.md), with run/commit provenance and
   passed/skipped distinctions. Preprocessing is **150 passed + 17 skipped**,
   not 167 passed. README no longer presents the old 47-frontend result.
3. **Frozen-lock CI:** retrieved an actual successful `--frozen` CI run for
   `7246f63`, and repeated locked backend/frontend tests locally. The final
   merged-main push run remains a separate open release check.
4. **Real Cloud SQL migration:** three PostgreSQL integration checks were added
   and passed on a local PostgreSQL 16 container. [A dedicated Cloud SQL runbook](cloud-sql-validation.md)
   is ready, but real Cloud SQL execution is **not yet verified**.

## Final integration order for the team

1. Publish this documentation/CI branch, then review and merge its PR into `final-integration`.
2. Reconcile deployed frontend source: `feature/ms5-landing-page` contains the
   landing/branding/document-viewer work; `fix/ms5-chatbox-memory` adds an overlay
   build context and the chat/touch changes. PR #21 is still open in the audit.
   An overlay image being deployed does not mean the canonical `src/frontend`
   tree contains those features. Preserve deployment changes during integration.
3. Get fresh green CI for the integrated source. Complete the cluster, Cloud SQL,
   and ML evidence gaps above; obtain TF guidance for project-specific deviations.
4. Merge the reviewed final source into **main**, then capture the successful
   **push** workflow for that exact main SHA and, once configured, its GKE rollout.
   Do not use an older green PR run as this final proof.
5. Verify the release from documented setup instructions. Finalize README links,
   video/blog/forms and course portal submission. Keep one course-site blog PR.

No cloud service was changed, no cloud database migration was executed, and no
paid OCR/model request was made during this audit. GCP credentials, `gcloud`, and
`kubectl` were unavailable in the task environment. The local Docker image build
hit the workspace disk quota; local HTTP service verification was used instead,
while Docker integration remains an explicit CI job to verify on GitHub.
