"""Deploy a gate-accepted numeric model; capture runtime proof or restore revisions."""

import argparse
import hashlib
import json
import subprocess
from pathlib import Path

import serving_export


def command(*args):
    return subprocess.check_output(list(args), text=True)


def verified_candidate(folder):
    raw = (folder / "candidate-model.json").read_bytes()
    receipt = json.loads((folder / "gate.json").read_text())
    metrics = json.loads((folder / "metrics.json").read_text())
    policy = json.loads((Path(__file__).parent / "development_gate.json").read_text())
    digest = hashlib.sha256(raw).hexdigest()
    decision = serving_export.evaluate_gate(metrics, policy, receipt["verification"])
    if (not decision["accepted"] or not receipt["accepted"]
            or receipt["policy"] != policy or receipt["model_sha256"] != digest):
        raise ValueError("Candidate rejected, receipt changed, or gate policy differs")
    return digest, json.loads(raw), receipt


def patch_spec(component, image, digest, configmap):
    # A digest image, digest-named immutable ConfigMap and explicit expected SHA
    # bind runtime code and the exact accepted model bytes together.
    if "@sha256:" not in image:
        raise ValueError("Deployment requires immutable image digest")
    return {"spec": {"template": {"metadata": {"annotations": {
        "edutranscribe/model-sha256": digest,
    }}, "spec": {
        "containers": [{"name": component, "image": image, "env": [
            {"name": "REVIEW_PRIORITY_MODEL_SHA256", "value": digest},
        ], "volumeMounts": [{"name": "priority-model", "subPath": "model.json", "readOnly": True,
            "mountPath": "/app/" + ("app" if component == "backend" else "core") + "/priority_data/model.json"}]}],
        "volumes": [{"name": "priority-model", "configMap": {"name": configmap}}],
    }}}}


def deploy(folder, namespace, backend_image, frontend_image):
    digest, bundle, receipt = verified_candidate(folder)
    k = ["kubectl", "-n", namespace]
    expected = {"backend": backend_image, "frontend": frontend_image}
    previous = {}
    # Check both existing deployments before changing either of them.
    for component in expected:
        resource = json.loads(command(*k, "get", "deployment", "ac215-" + component, "-o", "json"))
        previous[component] = resource["metadata"]["annotations"]["deployment.kubernetes.io/revision"]
    name = "priority-model-" + digest[:20]
    config = json.loads(command(*k, "create", "configmap", name,
        "--from-file=model.json=" + str(folder / "candidate-model.json"), "--dry-run=client", "-o", "json"))
    config["immutable"] = True
    subprocess.run([*k, "apply", "-f", "-"], input=json.dumps(config), text=True, check=True)
    changed = []
    proof = {"success": False, "model_sha256": digest, "images": expected,
             "code_commit": receipt["provenance"]["code_commit"], "namespace": namespace,
             "runtime": {}, "rollback": {}, "scope": "GKE app runtime, not Cloud Run"}
    try:
        for component, image in expected.items():
            changed.append(component)
            command(*k, "patch", "deployment", "ac215-" + component, "--type=strategic",
                    "-p", json.dumps(patch_spec(component, image, digest, name)))
        for component in expected:
            command(*k, "rollout", "status", "deployment/ac215-" + component, "--timeout=300s")
        # Verify each running application loads the mounted artifact and scores
        # the same synthetic feature vector; readiness alone is insufficient.
        vector = [1., 20., 0., 0., 5., 0., 0., 24., 1.2]
        score = float(serving_export.probabilities(bundle, [vector])[0])
        for component in expected:
            module = "app.review_priority" if component == "backend" else "core.review_priority"
            load = "p.load_model()" if component == "backend" else "p.load_bundle()[0]"
            scoring = "p.score_features(features)" if component == "backend" else "p.score_features(features,m)"
            script = (f"import json,hashlib;import {module} as p;m={load};"
                f"features=dict(zip(p.FEATURES,{vector!r}));"
                f"print(json.dumps({{'model_sha256':hashlib.sha256((p.DATA/'model.json').read_bytes()).hexdigest(),"
                f"'model_id':m['model_id'],'score':{scoring}}}))")
            actual = json.loads(command(*k, "exec", "deployment/ac215-" + component, "-c", component,
                                        "--", "/app/.venv/bin/python", "-c", script))
            if actual["model_sha256"] != digest or abs(actual["score"] - score) > 1e-10:
                raise ValueError("Runtime model verification failed")
            proof["runtime"][component] = actual
        proof["success"] = True
    except Exception:
        for component in reversed(changed):
            try:
                command(*k, "rollout", "undo", "deployment/ac215-" + component,
                        "--to-revision=" + previous[component])
                command(*k, "rollout", "status", "deployment/ac215-" + component, "--timeout=300s")
                proof["rollback"][component] = "restored"
            except subprocess.CalledProcessError:
                proof["rollback"][component] = "failed; deployment owner must inspect"
        raise
    finally:
        (folder / "deployment.json").write_text(json.dumps(proof, indent=2) + "\n")
    return proof


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--namespace", default="edutranscribe")
    parser.add_argument("--backend-image", required=True)
    parser.add_argument("--frontend-image", required=True)
    args = parser.parse_args()
    result = deploy(args.output, args.namespace, args.backend_image, args.frontend_image)
    print(json.dumps({"success": result["success"], "model_sha256": result["model_sha256"]}))
