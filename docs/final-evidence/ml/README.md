# ML execution evidence

See the [pipeline runbook](../../ms5/ml-pipeline-runbook.md) for the development
policy, post-validation 30% to 40% workload decision, private input setup,
automatic triggers, rollout and rollback behavior.

No successful real GKE model promotion is claimed yet. Add the exact successful
`Review priority ML` Actions run URL, source commit, numeric model SHA and
`deployment.json` here after it completes. A skipped workflow or synthetic test
result must not be described as a real deployment. Never add student-level data.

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
