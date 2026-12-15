# ML execution evidence

See the [pipeline runbook](../../ms5/ml-pipeline-runbook.md) for the development
policy, post-validation 30% to 40% workload decision, private input setup,
automatic triggers, rollout and rollback behavior.

## Successful real GKE model promotion

[Actions run 49629417998](https://github.com/juliejjung/AC215_EduTranscribe/actions/runs/49629417998)
succeeded on December 15, 2026, at 19:40 UTC. This was a `workflow_dispatch`
execution of the complete pipeline on main commit
`7eb73eea0f98aaacfa94b60c854c99ec82fc51a2`.

The job read hash-verified private inputs, retrained on CPU, passed the agreed
development gate, built fresh immutable frontend/backend images, rolled out
the accepted model to GKE namespace `edutranscribe`, then verified the actual
loaded model hashes and synthetic scores in both running containers.

- [Real deployment proof](run-49629417998/deployment.json): `success=true`;
  both runtime hashes match the exported model and both scores equal
  `0.01592450518545877`. No rollback was needed.
- [Accepted gate and provenance](run-49629417998/gate.json),
  [aggregate metrics](run-49629417998/metrics.json),
  [numeric model](run-49629417998/candidate-model.json),
  [run metadata](run-49629417998/run-summary.json).
- [Backend image digest](run-49629417998/backend-image.txt) and
  [frontend image digest](run-49629417998/frontend-image.txt).
- Model SHA: `9dfa2d7f0decb62772b480701faa08b162dc70596d626560cac61aa0cc4f3b84`.

Recall was 11/12=91.67%; 38/105=36.19% of validation compositions were flagged,
with 11 positive validation students. The fixed 0.5 classification cutoff and
export parity checks passed. The 40% workload policy was chosen after observing
development results; this remains a demo/development acceptance decision,
not independent final-test or classroom-impact evidence. The original 30%
rejection example is retained below.

The repository now retains the downloaded artifact so evidence survives Actions
artifact expiration. It contains aggregate/model data only, no student-level
inputs. Cloud Run was not modified and no new paid OCR request was made.
The code-trigger and feature-ready dispatch hooks are configured; this archived
run proves real execution/promotion initiated by manual workflow dispatch.

## Code-update trigger verified

After PR #30 merged at `54ca0f2`, main CI
[49642940517](https://github.com/juliejjung/AC215_EduTranscribe/actions/runs/49642940517)
succeeded and automatically launched ML
[49643141618](https://github.com/juliejjung/AC215_EduTranscribe/actions/runs/49643141618)
via `workflow_run`. That run completed the real private training, acceptance,
image build, GKE rollout and both-container model verification.
See [deployment.json](run-49643141618/deployment.json),
[gate.json](run-49643141618/gate.json) and
[run metadata](run-49643141618/run-summary.json). This is actual automatic
codebase-update execution, beyond the earlier manually initiated run.

## Executed local development validation

The code at `08e82fd` was run on the previously supplied private feature table
(data SHA `69174b887e5efdbbc016459c5c5ac753f48902a72f8ff3f080681de98f4f1c53`).
It passed the owner-confirmed 40% demo gate: recall 11/12=91.67%, review
38/105=36.19%, 11 positive validation students. JSON export preserved all
455-row decisions; maximum probability difference was 3.33e-16.

- [Aggregate metrics](local-metrics.json)
- [Accepted development gate](local-acceptance.json)
- [Numeric candidate, not the active deployed model](local-candidate-model.json)
- [Initial 30% rejection example](rejection-example.json)
- [Local verification scope](local-verification.json)

The 40% policy was chosen after viewing development results. These files
are not an independent final-test result or proof of real GKE promotion.
No new inference request or cloud deployment was made for this local run.
