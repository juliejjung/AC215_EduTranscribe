"""Private CSV -> audited training -> numeric export -> development acceptance gate."""

import argparse
import csv
import hashlib
import io
import json
import re
import subprocess
import tempfile
from pathlib import Path

import numpy as np

import train_priority as trainer
import training_selection
from serving_export import FEATURES, evaluate_gate, export_model, verify_export

ROOT = Path(__file__).resolve().parent


def sha256(raw):
    return hashlib.sha256(raw).hexdigest()


def run(data, contract_path, output, data_sha, contract_sha, policy_path=None, *, bootstrap_repetitions=1000):
    # Both expected hashes are external inputs; a changed dataset cannot silently
    # replace an approved version. No private input or per-record result is logged.
    if not all(re.fullmatch(r"[0-9a-f]{64}", h) for h in (data_sha, contract_sha)):
        raise ValueError("Expected two SHA-256 hex digests")
    raw = trainer.read_bytes(str(data))
    contract_raw = trainer.read_bytes(str(contract_path))
    if sha256(raw) != data_sha or sha256(contract_raw) != contract_sha:
        raise ValueError("Private input hash differs from expected version")
    rows = list(csv.DictReader(io.StringIO(raw.decode("utf-8-sig"))))
    contract = json.loads(contract_raw)
    policy = json.loads(Path(policy_path or ROOT / "development_gate.json").read_text())
    output = Path(output)
    if output.exists() and any(output.iterdir()):
        raise ValueError("Use a new empty output directory to avoid stale gate receipts")
    output.mkdir(parents=True, exist_ok=True)
    values = np.array([[float(row[k]) for k in FEATURES] for row in rows])
    captured = {}
    trainer.validate_rows(rows, contract)
    selection = training_selection.select(rows, policy)

    def estimator_factory(recipe):
        if recipe == 'new_nine_feature_logistic':
            chosen = selection['chosen']
            return training_selection.make_logistic(chosen['C'], chosen['class_weight'])
        return trainer.estimator(recipe)

    def capture(recipe, model, names):
        if recipe == "new_nine_feature_logistic":
            bundle = export_model(model, names)
            verification = verify_export(model, bundle, values, policy["max_export_probability_error"])
            captured.update(bundle=bundle, verification=verification)

    # Original trainer writes per-record outputs here only; delete them on exit.
    with tempfile.TemporaryDirectory(prefix="priority-training-") as work:
        metrics = trainer.fit_compare(rows, work, contract=contract, model_callback=capture,
                                      bootstrap_repetitions=bootstrap_repetitions,
                                      estimator_factory=estimator_factory)
        model_path = Path(work) / "new_nine_feature_logistic.joblib"
        captured["bundle"]["source_model_sha256"] = sha256(model_path.read_bytes())
    metrics['training_selection'] = selection
    decision = evaluate_gate(metrics, policy, captured["verification"])
    try:
        commit = subprocess.check_output(
            ["git", "-C", str(ROOT), "rev-parse", "HEAD"], text=True,
            stderr=subprocess.DEVNULL,
        ).strip()
    except subprocess.CalledProcessError:
        commit = "unversioned-local-copy"
    source_hashes = {name: sha256((ROOT / name).read_bytes()) for name in (
        'pipeline.py', 'serving_export.py', 'training_selection.py',
        'train_priority.py', 'feature_schema.json',
    )}
    bundle = captured["bundle"]
    bundle["verification"] = captured["verification"]
    provenance = {"data_sha256": data_sha, "contract_sha256": contract_sha,
                  "code_commit": commit, "source_sha256": source_hashes,
                  "policy_sha256": sha256(json.dumps(policy, sort_keys=True).encode())}
    # Documentation-only commits must not change otherwise identical model
    # bytes and invalidate saved priority receipts. Track commit in gate proof.
    bundle["training_provenance"] = {k: v for k, v in provenance.items() if k != 'code_commit'}
    model_raw = (json.dumps(bundle, indent=2, allow_nan=False) + "\n").encode()
    (output / "candidate-model.json").write_bytes(model_raw)
    receipt = {**decision, "model_sha256": sha256(model_raw), "provenance": provenance,
               "policy": policy, "verification": captured["verification"]}
    for name, document in (("metrics.json", metrics), ("gate.json", receipt)):
        (output / name).write_text(json.dumps(document, indent=2, allow_nan=False) + "\n")
    return receipt


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--data", required=True)
    parser.add_argument("--contract", required=True)
    parser.add_argument("--data-sha256", required=True)
    parser.add_argument("--contract-sha256", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--policy")
    args = parser.parse_args()
    receipt = run(args.data, args.contract, args.output, args.data_sha256, args.contract_sha256, args.policy)
    print(json.dumps({"accepted": receipt["accepted"], "failed_checks": receipt["failed_checks"],
                      "model_sha256": receipt["model_sha256"], "production_approved": False}))
    # Rejected candidates remain inspectable; callers must handle exit 2 as rejection.
    raise SystemExit(0 if receipt["accepted"] else 2)


if __name__ == "__main__":
    main()
