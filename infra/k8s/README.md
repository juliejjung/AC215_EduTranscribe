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

Do not expose the GKE frontend without appropriate
application-level access controls.
