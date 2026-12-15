# EduTranscribe — GKE Deployment

Cluster: `ac215-ms5` (GKE Autopilot, `us-east1`), namespace `edutranscribe`.

## Manifests

| Service | Deployment | Service (ClusterIP) | Service account |
| --- | --- | --- | --- |
| Frontend (Streamlit) | [ac215-frontend-deployment.yaml](ac215-frontend-deployment.yaml) | [port 8501](ac215-frontend-service.yaml) | [ac215-frontend](ac215-frontend-serviceaccount.yaml) |
| Backend (FastAPI + Cloud SQL Proxy + GCS Fuse) | [ac215-backend-deployment.yaml](ac215-backend-deployment.yaml) | [port 8080](ac215-backend-service.yaml) | [ac215-backend](ac215-backend-serviceaccount.yaml) |
| OCR service | [ac215-ocr-deployment.yaml](ac215-ocr-deployment.yaml) | [port 8001](ac215-ocr-service.yaml) | [ac215-ocr](ac215-ocr-serviceaccount.yaml) |

Each Deployment pins its image by digest and sets readiness probes and CPU and
memory requests and limits. The backend runs a
`cloud-sql-proxy:2.28.2` sidecar (Unix socket at `/cloudsql`) and uses the
GKE GCS Fuse CSI driver for bucket access; the pod annotation
`gke-gcsfuse/volumes: 'true'` is required for the Fuse sidecar to be injected.
Secrets are referenced by name only; no secret values are stored here.

The frontend talks to the backend at `http://ac215-backend:8080`. All three
Services are private ClusterIP services; do not expose the GKE frontend without
application-level access controls.

[rbac/github-deployer.yaml](rbac/github-deployer.yaml) grants the CI deployer
identity namespace-scoped rights to update Deployments and Services and to read
ReplicaSets and Pods. ML promotion additionally uses ConfigMaps and pod exec
for loaded-model checks; the role has no Secrets API permission.

## Automatic deployment from `main`

The `Deploy to GKE` job in [.github/workflows/ci.yml](../../.github/workflows/ci.yml)
runs only on pushes to `main`, after the lint, backend, frontend, OCR agent,
data processor and Docker Compose jobs pass. It:

1. authenticates to Google Cloud with Workload Identity Federation as
   `ac215-gke-deployer` (no stored keys);
2. gets cluster credentials for `ac215-ms5`;
3. validates every manifest with `kubectl apply --dry-run=server`;
4. applies the manifests, preserving ML-managed backend/frontend image/model
   pairs after a model promotion;
5. waits up to 5 minutes for each rollout and lists the resulting pods and services.

A concurrency group (`ac215-gke-production`) prevents overlapping rollouts.

Successful run: [49609660690](https://github.com/juliejjung/AC215_EduTranscribe/actions/runs/49609660690)
(merge of PR #26, commit `91482a1`; all 10 jobs passed, and all three
Deployments reported `successfully rolled out`).

The first run, [49606887236](https://github.com/juliejjung/AC215_EduTranscribe/actions/runs/49606887236)
(PR #25), applied the manifests, but the backend rollout timed out because the
manifest was missing the GCS Fuse annotation. The old pod kept serving, and PR
#26 restored the annotation.

The original manifest-only path uses pinned image digests. After ML pipeline
enablement, successful main CI triggers the separate
[ML workflow](../../.github/workflows/ml-priority.yml), which builds fresh
backend/frontend images and deploys them only after the development model gate
passes. A failed gate keeps the existing code/model pair. The base CI job
preserves that ML-managed pair instead of restoring older pinned images.

[Run 49643141618](https://github.com/juliejjung/AC215_EduTranscribe/actions/runs/49643141618)
proved the automatic main-CI trigger and real GKE promotion at source `54ca0f2`.
[Archived runtime proof](../../docs/final-evidence/ml/run-49643141618/deployment.json)
records the exact images/model hashes. No raw student data is included.

## Manual scaling evidence

Captured on 2026-12-15 (UTC), frontend scaled from 1 to 3 replicas and back:

- [baseline.txt](../../docs/final-evidence/kubernetes/baseline.txt): all three
  Deployments at 1/1
- [scale-up.txt](../../docs/final-evidence/kubernetes/scale-up.txt): 17:16:26,
  `ac215-frontend` 3/3 ready, two new pods running
- [scale-down.txt](../../docs/final-evidence/kubernetes/scale-down.txt): 17:16:51,
  back to 1/1 with the original pod

To repeat the test, select the cluster context and run
[capture-scaling.sh](capture-scaling.sh), which refuses HPA-managed targets,
waits for readiness and restores the original replica count:

```bash
gcloud container clusters get-credentials ac215-ms5 --region us-east1 \
  --project sturdy-sentry-513821-e4
kubectl -n edutranscribe get deployments,services

bash infra/k8s/capture-scaling.sh \
  "$(kubectl config current-context)" edutranscribe ac215-frontend 3 \
  artifacts/gke-scaling
```

Review `artifacts/gke-scaling/scaling.log` before committing it.

## Validated behavior

The deployment owner validated FastAPI health and submission retrieval,
handwriting image retrieval, OCR transcription, review-priority scoring and
teacher review persistence on GKE.

Database migrations were validated separately on the real Cloud SQL instance
([evidence](../../docs/final-evidence/database/README.md)).
