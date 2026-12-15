#!/usr/bin/env bash
# Evidence capture for an operator-selected cluster and deployment.
set -euo pipefail

if [[ $# -ne 5 ]]; then
  echo "Usage: $0 CONTEXT NAMESPACE DEPLOYMENT PEAK_REPLICAS OUTPUT_DIR" >&2
  exit 2
fi
context="$1"
namespace="$2"
deployment="$3"
peak="$4"
output="$5"
[[ "$peak" =~ ^[1-9][0-9]*$ ]] || { echo "PEAK_REPLICAS must be positive" >&2; exit 2; }
command -v kubectl >/dev/null
k=(kubectl --context="$context" --namespace="$namespace")
original="$("${k[@]}" get deployment "$deployment" -o jsonpath='{.spec.replicas}')"
[[ "$original" =~ ^[1-9][0-9]*$ && "$peak" -gt "$original" ]] || {
  echo "Select a running deployment and a peak greater than its current replica count." >&2
  exit 2
}
# An HPA can override manual counts, so the evidence would be ambiguous.
hpa="$("${k[@]}" get hpa -o jsonpath='{range .items[*]}{.spec.scaleTargetRef.name}{"\n"}{end}')"
if grep -Fxq "$deployment" <<< "$hpa"; then
  echo "This deployment has an HPA; arrange a controlled manual-scaling test first." >&2
  exit 2
fi
mkdir -p "$output"
exec > >(tee "$output/scaling.log") 2>&1
printf 'UTC: %s\nContext: %s\nNamespace: %s\nDeployment: %s\nOriginal replicas: %s\n' \
  "$(date -u +%FT%TZ)" "$context" "$namespace" "$deployment" "$original"
"${k[@]}" get deployment "$deployment" \
  -o custom-columns=NAME:.metadata.name,DESIRED:.spec.replicas,READY:.status.readyReplicas,AVAILABLE:.status.availableReplicas
restore() {
  status=$?
  trap - EXIT
  if [[ "$status" -ne 0 ]]; then
    echo "Test interrupted; restoring the original replica count."
    "${k[@]}" scale deployment "$deployment" --replicas="$original" || true
    "${k[@]}" rollout status deployment "$deployment" --timeout=180s || true
  fi
  exit "$status"
}
trap restore EXIT
printf '\nSCALE UP: kubectl --context=%q -n %q scale deployment %q --replicas=%q\n' \
  "$context" "$namespace" "$deployment" "$peak"
"${k[@]}" scale deployment "$deployment" --replicas="$peak"
"${k[@]}" rollout status deployment "$deployment" --timeout=180s
"${k[@]}" get deployment "$deployment" \
  -o custom-columns=NAME:.metadata.name,DESIRED:.spec.replicas,READY:.status.readyReplicas,AVAILABLE:.status.availableReplicas
printf '\nSCALE DOWN: kubectl --context=%q -n %q scale deployment %q --replicas=%q\n' \
  "$context" "$namespace" "$deployment" "$original"
"${k[@]}" scale deployment "$deployment" --replicas="$original"
"${k[@]}" rollout status deployment "$deployment" --timeout=180s
"${k[@]}" get deployment "$deployment" \
  -o custom-columns=NAME:.metadata.name,DESIRED:.spec.replicas,READY:.status.readyReplicas,AVAILABLE:.status.availableReplicas
echo "Finished; original replica count restored. Review scaling.log before committing it."
