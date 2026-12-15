"""Synthetic pipeline and rollout tests; these are not real-data model evidence."""

import csv
import hashlib
import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[2]
TRAINING = ROOT / 'src/ocr-agent/training/nine_feature'
sys.path.insert(0, str(TRAINING))
import deploy_gke
import pipeline
import serving_export as export
import train_priority as trainer
import training_selection


def rows_and_contract():
    rng = np.random.default_rng(216)
    rows = []
    for split, count, positives in [('train', 50, 25), ('validation', 50, 10)]:
        for index in range(count):
            label = int(index < positives)
            features = dict(zip(export.FEATURES, rng.uniform(1, 5, 9)))
            features['ocr_needs_review'] = 0
            features['unclear_marker_count'] = 50 * label
            rows.append({**features, 'record_id': f'synthetic-{split}-{index}',
                'student_id': f'synthetic-{split}-{index}', 'split': split,
                'reference_cer_no_spaces': .25 if label else .01,
                'priority_review_label': label, 'prompt_version': 'v5',
                'model_version': 'gpt-6.1-terra', 'memory_retrieval_enabled': 0})
    contract = {'records': {r['record_id']: {k: str(r[k]) for k in ('student_id', 'split')} for r in rows},
                'forbidden_final_test_students': ['synthetic-final-only']}
    return rows, contract


@pytest.fixture(scope='module')
def accepted(tmp_path_factory):
    path = tmp_path_factory.mktemp('ml-synthetic')
    rows, contract = rows_and_contract()
    with (path / 'input.csv').open('w', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    (path / 'contract.json').write_text(json.dumps(contract))
    data_sha = hashlib.sha256((path / 'input.csv').read_bytes()).hexdigest()
    contract_sha = hashlib.sha256((path / 'contract.json').read_bytes()).hexdigest()
    receipt = pipeline.run(path / 'input.csv', path / 'contract.json', path / 'output',
                           data_sha, contract_sha, bootstrap_repetitions=5)
    assert receipt['accepted'], receipt
    return path, data_sha, contract_sha


def test_training_export_and_gate_without_publishing_private_rows(accepted):
    path, _, _ = accepted
    files = sorted(p.name for p in (path / 'output').iterdir())
    assert files == ['candidate-model.json', 'gate.json', 'metrics.json']
    for name in files:
        assert 'synthetic-train-' not in (path / 'output' / name).read_text()
        assert 'synthetic-validation-' not in (path / 'output' / name).read_text()
    digest, bundle, _ = deploy_gke.verified_candidate(path / 'output')
    assert len(digest) == 64 and tuple(bundle['features']) == export.FEATURES


def test_documentation_only_commit_does_not_change_model_hash(accepted, tmp_path, monkeypatch):
    path, data_sha, contract_sha = accepted
    monkeypatch.setattr(pipeline.subprocess, 'check_output', lambda *a, **kw: 'another-doc-only-commit\n')
    second = pipeline.run(path / 'input.csv', path / 'contract.json', tmp_path / 'output',
                          data_sha, contract_sha, bootstrap_repetitions=5)
    first = json.loads((path / 'output/gate.json').read_text())
    assert second['model_sha256'] == first['model_sha256']
    assert second['provenance']['code_commit'] != first['provenance']['code_commit']


def test_input_hash_and_student_overlap_guards(accepted, tmp_path):
    path, data_sha, contract_sha = accepted
    with pytest.raises(ValueError, match='hash differs'):
        pipeline.run(path / 'input.csv', path / 'contract.json', tmp_path / 'out',
                     '0' * 64, contract_sha)
    rows, contract = rows_and_contract()
    rows[-1]['student_id'] = rows[0]['student_id']
    with pytest.raises(ValueError, match='Student overlap'):
        trainer.validate_rows(rows)
    rows, _ = rows_and_contract()
    contract['forbidden_final_test_students'].append(rows[0]['student_id'])
    with pytest.raises(ValueError, match='Final test'):
        trainer.validate_rows(rows, contract)


def test_parameter_selection_never_uses_validation_labels_or_features():
    rows, _ = rows_and_contract()
    policy = json.loads((TRAINING / 'development_gate.json').read_text())
    first = training_selection.select(rows, policy)
    for row in rows:
        if row['split'] == 'validation':
            row['priority_review_label'] = 1 - row['priority_review_label']
            for feature in export.FEATURES:
                row[feature] = 999999
    assert training_selection.select(rows, policy) == first


def test_dropped_constant_feature_and_export_parity():
    rng = np.random.default_rng(9)
    x = rng.uniform(0, 10, (100, 9))
    x[:, 3] = 0
    y = (x[:, 4] > 5).astype(int)
    fitted = trainer.estimator('new_nine_feature_logistic').fit(x, y)
    bundle = export.export_model(fitted, export.FEATURES)
    assert bundle['coefficients'][3] == 0
    assert export.verify_export(fitted, bundle, x)['decision_disagreements_at_0_5'] == 0
    extreme = export.probabilities(bundle, [[1e6] * 9, [0] * 9])
    assert np.isfinite(extreme).all()
    bundle['intercept'] += 10
    with pytest.raises(ValueError, match='preserve'):
        export.verify_export(fitted, bundle, x)
    with pytest.raises(ValueError, match='order'):
        export.export_model(fitted, list(reversed(export.FEATURES)))


@pytest.mark.parametrize('component', ['backend', 'frontend'])
def test_actual_serving_module_loads_export_with_configured_hash(accepted, tmp_path, monkeypatch, component):
    path, _, _ = accepted
    raw = (path / 'output/candidate-model.json').read_bytes()
    (tmp_path / 'model.json').write_bytes(raw)
    monkeypatch.setenv('REVIEW_PRIORITY_MODEL_SHA256', hashlib.sha256(raw).hexdigest())
    module_path = ROOT / ('src/backend/app' if component == 'backend' else 'src/frontend/core') / 'review_priority.py'
    spec = importlib.util.spec_from_file_location('priority_runtime_' + component, module_path)
    module = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, spec.name, module)
    spec.loader.exec_module(module)
    module.DATA = tmp_path
    features = dict(zip(export.FEATURES, [1, 20, 0, 0, 5, 0, 0, 24, 1.2]))
    bundle = json.loads(raw)
    expected = export.probabilities(bundle, [list(features.values())])[0]
    actual = module.score_features(features) if component == 'backend' else module.score_features(features, module.load_bundle()[0])
    assert abs(actual - expected) <= 1e-10
    module.MODEL_SHA = '0' * 64
    if component == 'backend':
        module.load_model.cache_clear()
        with pytest.raises(ValueError, match='changed'):
            module.load_model()
    else:
        module.load_bundle.cache_clear()
        with pytest.raises(ValueError, match='integrity'):
            module.load_bundle()


@pytest.mark.parametrize('change', ['recall', 'workload', 'groups', 'nonfinite', 'recipe'])
def test_gate_rejects_bad_candidates(accepted, change):
    path, _, _ = accepted
    metrics = json.loads((path / 'output/metrics.json').read_text())
    receipt = json.loads((path / 'output/gate.json').read_text())
    score = metrics['models']['new_nine_feature_logistic']['policies']['default_0_5']
    if change == 'recall':
        score['recall'] = .79
    elif change == 'workload':
        score['review_fraction'] = receipt['policy']['max_review_fraction'] + .01
    elif change == 'groups':
        metrics['dataset']['validation']['positive_student_groups'] = 9
    elif change == 'nonfinite':
        score['recall'] = float('nan')
    else:
        metrics['selected_by_training_oof'] = 'new_random_forest'
    assert not export.evaluate_gate(metrics, receipt['policy'], receipt['verification'])['accepted']


def test_rejected_or_tampered_candidate_never_calls_kubectl(accepted, tmp_path, monkeypatch):
    path, _, _ = accepted
    output = tmp_path / 'output'
    output.mkdir()
    for f in (path / 'output').iterdir():
        (output / f.name).write_bytes(f.read_bytes())
    (output / 'candidate-model.json').write_text('{}')
    monkeypatch.setattr(deploy_gke, 'command', lambda *a: pytest.fail('Rejected candidate invoked kubectl'))
    with pytest.raises(ValueError, match='rejected'):
        deploy_gke.deploy(output, 'test', 'x@sha256:abc', 'y@sha256:def')


@pytest.mark.parametrize('fail_rollout', [False, True])
def test_runtime_verification_and_rollback(accepted, monkeypatch, fail_rollout):
    path, _, _ = accepted
    output = path / 'output'
    digest, bundle, _ = deploy_gke.verified_candidate(output)
    calls = []
    def fake(*args):
        calls.append(args)
        if 'get' in args:
            return json.dumps({'metadata': {'annotations': {'deployment.kubernetes.io/revision': '4'}}})
        if 'configmap' in args:
            return json.dumps({'apiVersion': 'v1', 'kind': 'ConfigMap', 'metadata': {}})
        if 'status' in args and fail_rollout and not any('undo' in c for c in calls):
            raise subprocess.CalledProcessError(1, args)
        if 'exec' in args:
            return json.dumps({'model_sha256': digest, 'model_id': bundle['model_id'],
                'score': float(export.probabilities(bundle, [[1, 20, 0, 0, 5, 0, 0, 24, 1.2]])[0])})
        return ''
    monkeypatch.setattr(deploy_gke, 'command', fake)
    monkeypatch.setattr(deploy_gke.subprocess, 'run', lambda *a, **kw: None)
    if fail_rollout:
        with pytest.raises(subprocess.CalledProcessError):
            deploy_gke.deploy(output, 'test', 'x@sha256:abc', 'y@sha256:def')
        proof = json.loads((output / 'deployment.json').read_text())
        assert proof['rollback'] == {'backend': 'restored', 'frontend': 'restored'}
        assert not proof['success']
    else:
        assert deploy_gke.deploy(output, 'test', 'x@sha256:abc', 'y@sha256:def')['success']
        patches = [c[c.index('-p') + 1] for c in calls if 'patch' in c]
        assert len(patches) == 2 and all(digest in p for p in patches)
    (output / 'deployment.json').unlink()
