# Nine-feature ML pipeline: setup, execution and evidence

## Acceptance policy and its limits

The team member responsible for ML accepted a **development/demo** gate on
December 15, 2026: recall >=80%, review fraction <=40%, at least 10 positive
validation student groups, and exported probability error <=1e-10 with zero
classification disagreements. Classification remains at score >=0.5.

An initial 30% workload cap rejected the existing candidate (38/105 =36.19%
reviewed, recall 11/12 =91.67%). The owner subsequently accepted a 40% demo
workload cap. This decision was made **after inspecting development validation**;
it is not a preregistered threshold or an independent final-test result.
Keep the earlier rejection report. Do not tune or relabel validation examples
to pass this gate. The reserved final holdout is not used.

`training_selection.py` compares a fixed grid using training-student grouped
OOF predictions only. It never sees validation rows during parameter selection.
The original four-feature, nine-feature logistic and RF comparison remains;
only a nine-feature logistic selected by training OOF can be promoted. RF and
four-feature artifacts are incompatible with the serving JSON and are rejected.

## Local / Cloud Shell validation without cloud deployment

Clone the pipeline branch or merged main. Use a fresh Python 3.12 environment:

```bash
python3 -m venv "$HOME/ms5-ml-env"
"$HOME/ms5-ml-env/bin/pip" install -r src/ocr-agent/training/nine_feature/requirements.txt
ML_PYTHON="$HOME/ms5-ml-env/bin/python" bash scripts/run-ml-validation.sh
```

Defaults reuse `~/ms4-classifier-v5/results/classifier_dataset.csv` and the
original private `~/ms4-classifier-v5/vertex/dataset_contract.json`. Optional
arguments override dataset, contract and output directory. No OCR provider,
Vertex job, paid inference, data upload, or deployment is invoked by this command.
CPU training is performed on the existing derived feature table.

Exit 0 means development gate accepted; exit 2 means rejected. Other nonzero
values indicate an error. All three output files are safe aggregate evidence:
`candidate-model.json`, `metrics.json`, `gate.json`. They exclude individual
records, references, student IDs and per-record predictions. The original
trainer's detailed files/joblib artifacts exist only in a temporary directory.

## One-time cloud setup (deployment owner)

Before enabling the workflow, verify the existing GitHub OIDC binding is scoped
to this repository's main workflow. Use the existing GKE deployer identity:
`ac215-gke-deployer@sturdy-sentry-513821-e4.iam.gserviceaccount.com`.

It needs read access to the approved **private feature/contract objects**, writer
access to Artifact Registry repository `cloud-run-source-deploy` in `us-east1`,
and the namespace-scoped role in `infra/k8s/rbac/github-deployer.yaml`.
That role adds ConfigMap creation/patching and pod exec solely for artifact
mounts and loaded-model verification. Have the deployment owner apply it:

```bash
kubectl apply -f infra/k8s/rbac/github-deployer.yaml
```

After merging the reviewed code and verifying main CI, the authorized cloud
owner can execute the complete setup with:

```bash
bash scripts/configure-ml-cloudshell.sh --enable
```

This explicitly grants the scoped permissions described above, checks for
public bucket/project bindings, uploads private derived inputs to hash-named
object paths, sets GitHub variables and dispatches the workflow. It does not
claim success until the Actions deployment evidence exists. Stop on any error;
never paste credentials into chat or commit them. Storage/registry and running
GKE workloads can incur normal cloud charges; no paid OCR request is made.

The workflow does not grant itself IAM or RBAC. Artifact Registry permissions
and object-read permissions must be configured by the cloud owner before use.
Prefer an IAM condition limiting reads to `ms5-ml/private/`. Do not grant bucket
public access or place private inputs in Git or Actions artifacts.

To publish the existing feature-table version from Cloud Shell (after verifying
the processed bucket has no public `allUsers`/`allAuthenticatedUsers` binding):

```bash
ml_data="$HOME/ms4-classifier-v5/results/classifier_dataset.csv"
ml_contract="$HOME/ms4-classifier-v5/vertex/dataset_contract.json"
ml_data_sha=$(sha256sum "$ml_data" | cut -d' ' -f1)
ml_contract_sha=$(sha256sum "$ml_contract" | cut -d' ' -f1)
ml_prefix="gs://sturdy-sentry-513821-e4-handwriting-processed/ms5-ml/private/$ml_data_sha"
gcloud storage cp "$ml_data" "$ml_prefix/features.csv"
gcloud storage cp "$ml_contract" "$ml_prefix/contract.json"
gh variable set ML_DATA_URI -R juliejjung/AC215_EduTranscribe -b "$ml_prefix/features.csv"
gh variable set ML_CONTRACT_URI -R juliejjung/AC215_EduTranscribe -b "$ml_prefix/contract.json"
gh variable set ML_DATA_SHA256 -R juliejjung/AC215_EduTranscribe -b "$ml_data_sha"
gh variable set ML_CONTRACT_SHA256 -R juliejjung/AC215_EduTranscribe -b "$ml_contract_sha"
# Enable only after the cloud permissions and private object versions are ready:
gh variable set ENABLE_ML_PIPELINE -R juliejjung/AC215_EduTranscribe -b true
```

These are derived training inputs, not raw scans; preprocessing/OCR/reference
label preparation remains the upstream data owner's job. This workflow consumes
completed, frozen feature/label versions, not unlabeled new scans.

## Automatic triggers and deployment

- Every successful `AC215 CI` run on main triggers ML validation and, once
  enabled, private retraining/evaluation. Thus code updates trigger retraining.
- When the upstream data process finishes a new frozen feature version, it must
  update the four input URI/hash variables and issue `priority-data-ready`:

```bash
gh api repos/juliejjung/AC215_EduTranscribe/dispatches \
  --method POST -f event_type=priority-data-ready
```

Put that command at the end of the authorized feature-data publication job;
configuring a GCS event bridge is external to this repository. Merely uploading
an arbitrary object does not trigger GitHub. Manual dispatch is also supported:

```bash
gh workflow run ml-priority.yml -R juliejjung/AC215_EduTranscribe --ref main
```

PRs run synthetic regressions and cannot authenticate to cloud or deploy. Real
runs require a successful CI push run for the exact current main commit. Input
hash mismatches stop the pipeline. A rejected gate retains the existing model
and never reaches image building or kubectl deployment.

Accepted runs automatically build fresh frontend/backend images, resolve their
immutable digests, create an immutable numeric-model ConfigMap, patch both GKE
applications with the same expected artifact SHA, await rollouts, then execute
the actual scorer in both running containers on a synthetic vector. Mismatched
scores/hashes or failed rollouts trigger rollback to the prior revisions.
If rollback itself fails, the evidence records that failure and the deployment
owner must restore the service. Backend/frontend rolling updates are not atomic;
a temporary model-version mismatch is shown as Not assessed, not a guessed score.

The regular GKE workflow preserves ML-managed backend/frontend deployments
instead of reverting them to old pinned images. The ML workflow redeploys an
accepted code/model pair after the entire regular CI completes. Both share
`ac215-gke-production` concurrency. Older queued commits cannot overwrite newer
main. Cloud Run is not changed by this workflow.

## Evidence required to call deployment complete

Download Actions artifact `ml-pipeline-evidence`. It contains numeric export,
aggregate metrics, gate decision, image digests and (only after real rollout)
`deployment.json`. Success requires **both** runtime model hashes/scores verified
and `deployment.json.success=true`. Link the exact Actions run and code SHA in
`docs/final-evidence/ml/README.md`. Also retain a rejected gate example.

Local synthetic tests, a local accepted gate, an enabled workflow, or a skipped
job are not successful cloud deployment evidence. Do not mark this requirement
complete until the real run has succeeded.

Runtime stores old OCR scores with their original model hashes. Changing the
active model makes those historical payloads Not assessed until compatible
fresh OCR results are available; teacher text and saved review history remain
preserved. No historical OCR or paid inference is automatically rerun.
