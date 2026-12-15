# EduTranscribe — GKE Deployment

Namespace: edutranscribe

Services:
- ac215-frontend: ClusterIP, port 8501
- ac215-backend: ClusterIP, port 8080
- ac215-ocr: ClusterIP, port 8001

Frontend image:
us-east1-docker.pkg.dev/sturdy-sentry-513821-e4/cloud-run-source-deploy/ac215-frontend@sha256:71de1fa85871561bb3bb9418be42b7886294c61ba94b5202108f636bd9c6d794

Cloud SQL Proxy image:
gcr.io/cloud-sql-connectors/cloud-sql-proxy:2.28.2

Frontend environment:
API_BASE_URL=http://ac215-backend:8080
API_AUTH_MODE=none
ENABLE_OCR_ACTION=true

The GKE services are private ClusterIP services.

The GKE deployment was validated with:
- FastAPI health and submission retrieval
- Handwriting image retrieval
- OCR transcription
- Review-priority scoring
- Teacher review persistence

This document records verified settings.
Complete Kubernetes manifests and external infrastructure
dependencies still need to be captured and reviewed.

## Capture manual scaling (operator action)

The validation above was reported by the deployment owner. This snapshot does
not include complete manifests or an executed scaling log. These commands are
a runbook, not evidence of a completed run. Select a test deployment/context:

```bash
kubectl config get-contexts
kubectl --context="$GKE_CONTEXT" -n edutranscribe get deployments
kubectl --context="$GKE_CONTEXT" -n edutranscribe get services

# For an existing one-replica frontend, scale to two and restore one:
bash infra/k8s/capture-scaling.sh \
  "$GKE_CONTEXT" edutranscribe ac215-frontend 2 \
  artifacts/gke-scaling
```

The script checks current replicas, refuses an HPA-managed target, records the
context and commands, waits for readiness, and restores the original count.
Choose a peak larger than the starting count. It does not create a cluster or
expose a service. Review and attach `artifacts/gke-scaling/scaling.log` after
execution; add screenshots if useful.

## Items for the deployment owner

- Capture/review Deployment and Service manifests, namespace, service identities,
  storage mounts, Cloud SQL Proxy configuration, probes, resource requests/limits,
  and external dependencies. Store secret references, never plaintext values or
  exported Secrets.
- Attach scale-up/scale-down logs and deployed image/commit mapping.
- Configure authenticated GitHub Actions deployment after a merge to `main`,
  dependent on successful tests, and retain its run link. No GKE deployment
  workflow exists in this audited branch.
- Provide [dedicated Cloud SQL test-database migration evidence](../../docs/ms5/cloud-sql-validation.md).

Do not expose the GKE frontend without appropriate
application-level access controls.
