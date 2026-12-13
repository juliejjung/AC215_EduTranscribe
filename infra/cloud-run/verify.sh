#!/usr/bin/env bash
set -euo pipefail

PROJECT="sturdy-sentry-513821-e4"
REGION="us-east1"
DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

python3 - "$DIR" <<'PY'
import pathlib
import re
import sys
import yaml

directory = pathlib.Path(sys.argv[1])
sensitive = re.compile(
    r"PASSWORD|TOKEN|SECRET|API_KEY|PRIVATE_KEY|CREDENTIAL",
    re.IGNORECASE,
)

for name in ("frontend", "backend"):
    path = directory / f"{name}.yaml"
    config = yaml.safe_load(path.read_text())

    assert config["apiVersion"] == "serving.knative.dev/v1"
    assert config["kind"] == "Service"
    assert config["metadata"]["name"] == f"ac215-{name}"

    spec = config["spec"]["template"]["spec"]
    assert spec.get("serviceAccountName")

    for container in spec["containers"]:
        assert "@sha256:" in container["image"]

        for env in container.get("env", []):
            if sensitive.search(env["name"]) and "value" in env:
                raise ValueError(
                    f"{path.name}: sensitive variable stored directly: {env['name']}"
                )

    if name == "backend":
        envs = {
            e["name"]: e
            for c in spec["containers"]
            for e in c.get("env", [])
        }
        assert "valueFrom" in envs["DB_PASSWORD"]
        assert spec.get("volumes"), "Backend volumes missing"

    print(f"PASS: {path.name}")

print("Manifest preflight checks passed.")
PY

echo
echo "Current Cloud Run traffic:"

for service in ac215-frontend ac215-backend; do
  echo "=== $service ==="

  gcloud run services describe "$service" \
    --project="$PROJECT" \
    --region="$REGION" \
    --format=json |
  python3 -c '
import json, sys
data = json.load(sys.stdin)

for item in data.get("status", {}).get("traffic", []):
    revision = item.get("revisionName", "unknown")
    percent = item.get("percent", 0)
    tag = item.get("tag", "")
    print(f"  {percent:3}%  {revision}  {tag}")
'
done

echo
echo "Frontend public-access status:"
gcloud run services describe ac215-frontend \
  --project="$PROJECT" \
  --region="$REGION" \
  --format=json |
python3 -c '
import json,sys
a=json.load(sys.stdin).get("metadata",{}).get("annotations",{})
print("Ingress:",a.get("run.googleapis.com/ingress"))
print("Invoker IAM disabled:",a.get("run.googleapis.com/invoker-iam-disabled"))
print("IAP enabled:",a.get("run.googleapis.com/iap-enabled"))
'
