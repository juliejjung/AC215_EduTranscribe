
import copy
import json
import hashlib
from pathlib import Path
from types import SimpleNamespace

import pytest

from core.review_priority import (
    assess,
    load_bundle,
    score_features,
    prioritize,
    HIGH,
    STANDARD,
    UNSCORED,
)


def submission(index=0, status='not_reviewed'):
    model, records = load_bundle()
    records = {
        'synthetic-known': {
            'features': json.loads(
                (Path(__file__).parent / 'priority_synthetic_vectors.json')
                .read_text()
            )[index]['features']
        }
    }

    key = list(records)[0]
    entry = records[key]

    s = SimpleNamespace(
        record_id=key,
        num_pages=entry['features']['page_count'],
        ai_status='completed',
        review_status=status,
        ai_transcription='fixture literal',
        ai_interpretation='fixture readable',
        teacher_transcription=None,
        teacher_notes=None,
    )

    records = copy.deepcopy(records)
    records[key]['verbatim_sha256'] = hashlib.sha256(
        s.ai_transcription.encode()
    ).hexdigest()
    records[key]['adult_readable_sha256'] = hashlib.sha256(
        s.ai_interpretation.encode()
    ).hexdigest()

    entry = records[key]

    s.priority_assessment = {
        'status': 'scored',
        'run_id': 'synthetic-run',
        'model_sha256': model_sha(),
        'threshold': .5,
        'features': entry['features'],
        'score': score_features(entry['features'], model),
        'page_count': s.num_pages,
        'verbatim_sha256': entry['verbatim_sha256'],
        'adult_readable_sha256': entry['adult_readable_sha256'],
    }

    return s, (model, records)


def test_numeric_export_matches_synthetic_vectors():
    model, _ = load_bundle()
    fixtures = json.loads(
        (Path(__file__).parent / 'priority_synthetic_vectors.json').read_text()
    )

    assert len(fixtures) == 6

    for item in fixtures:
        actual = score_features(item['features'], model)
        assert abs(actual - item['expected_score']) < 1e-10
        assert (actual >= .5) == (item['expected_score'] >= .5)


def test_teacher_changes_do_not_change_priority(monkeypatch):
    from core import review_priority as p

    s, bundle = submission()
    monkeypatch.setattr(p, 'load_bundle', lambda: bundle)

    before = assess(s)
    assert before.score is not None

    s.teacher_transcription = 'Teacher correction'
    s.teacher_notes = 'Please review'

    assert assess(s) == before

    s.ai_transcription = 'A changed OCR result'
    assert assess(s).label == UNSCORED


def test_missing_features_and_pending_ocr_are_not_scored(monkeypatch):
    from core import review_priority as p

    s, bundle = submission()
    monkeypatch.setattr(p, 'load_bundle', lambda: bundle)

    s.priority_assessment = None
    assert assess(s).label == UNSCORED

    s.ai_status = 'pending'
    assert assess(s).label == UNSCORED

    features = dict(next(iter(bundle[1].values()))['features'])
    features.pop('uncertain_span_count')

    with pytest.raises(ValueError):
        score_features(features, bundle[0])


def test_changed_page_count_or_adult_output_is_not_scored(monkeypatch):
    from core import review_priority as p

    s, bundle = submission()
    monkeypatch.setattr(p, 'load_bundle', lambda: bundle)

    s.num_pages += 1
    assert assess(s).label == UNSCORED

    s.num_pages -= 1
    s.ai_interpretation += ' changed'
    assert assess(s).label == UNSCORED


def test_review_order_and_status_are_separate(monkeypatch):
    from core import review_priority as p

    items = [
        SimpleNamespace(record_id=k, review_status=status)
        for k, status in [
            ('reviewed', 'approved'),
            ('standard', 'not_reviewed'),
            ('high', 'not_reviewed'),
            ('flagged', 'flagged'),
        ]
    ]

    values = {
        'reviewed': .99,
        'standard': .1,
        'high': .8,
        'flagged': .2,
    }

    monkeypatch.setattr(
        p,
        'assess',
        lambda s: p.Assessment(
            values[s.record_id],
            HIGH if values[s.record_id] >= .5 else STANDARD,
        ),
    )

    assert [s.record_id for s in prioritize(items)] == [
        'flagged', 'high', 'standard', 'reviewed'
    ]
    assert items[0].review_status == 'approved'


def test_invalid_feature_values_and_tampered_artifacts_fail_closed(
    tmp_path, monkeypatch
):
    from core import review_priority as p

    model, cache = load_bundle()

    features = dict(
        json.loads(
            (Path(__file__).parent / 'priority_synthetic_vectors.json')
            .read_text()
        )[0]['features']
    )

    features['page_count'] = float('nan')

    with pytest.raises(ValueError):
        score_features(features, model)

    s, _ = submission()

    p.load_bundle.cache_clear()
    monkeypatch.setattr(p, 'DATA', tmp_path)

    (tmp_path / 'model.json').write_text('{}')

    assert assess(s).label == UNSCORED

    p.load_bundle.cache_clear()


def test_dashboard_priority_filter_and_review_page(monkeypatch):
    from core import review_priority as p
    from test_pages import run_dashboard, dashboard_table

    monkeypatch.delenv('API_BASE_URL', raising=False)
    monkeypatch.setenv('ENABLE_PRIORITY_REVIEW', 'true')

    def fake(s):
        if s.ai_status != 'completed':
            return p.Assessment(None, UNSCORED)

        return (
            p.Assessment(.8, HIGH)
            if s.record_id == '900005_WIAT'
            else p.Assessment(.2, STANDARD)
        )

    monkeypatch.setattr(p, 'assess', fake)

    # Start on the Writing Workspace, not the Landing Page.
    at = run_dashboard(monkeypatch)

    assert not at.exception

    table = dashboard_table(at)
    assert len(table) == 9

    control = next(
        w for w in at.multiselect
        if w.label == 'Review priority'
    )

    control.set_value([HIGH]).run()

    assert len(dashboard_table(at)) == 1
    assert dashboard_table(at).iloc[0]['Student ID'] == '900005'

    at.session_state.selected_record_id = '900005_WIAT'
    at.switch_page('pages/writing_review.py').run()

    assert not at.exception
    assert any(
        'Priority: High' in c.value
        for c in at.markdown
    )


def test_new_record_uses_backend_assessment_without_cached_features():
    model, records = load_bundle()

    features = dict(
        json.loads(
            (Path(__file__).parent / 'priority_synthetic_vectors.json')
            .read_text()
        )[0]['features']
    )

    literal = 'new OCR literal'
    adult = 'new readable'

    payload = {
        'status': 'scored',
        'run_id': 'new-ocr-run',
        'model_sha256': model_sha(),
        'threshold': .5,
        'features': features,
        'score': score_features(features, model),
        'page_count': 1,
        'verbatim_sha256': hashlib.sha256(literal.encode()).hexdigest(),
        'adult_readable_sha256': hashlib.sha256(adult.encode()).hexdigest(),
    }

    from core.schemas import Submission

    s = Submission(
        record_id='never-cached',
        student_id='new',
        instrument='PETS',
        num_pages=1,
        ai_status='completed',
        ai_transcription=literal,
        ai_interpretation=adult,
        priority_assessment=payload,
    )

    assert assess(s).score == payload['score']

    changed = s.model_copy(
        update={
            'priority_assessment': {
                'status': 'not_scored',
                'score': None,
                'reason': 'missing metadata',
            }
        }
    )

    assert assess(changed).label == UNSCORED

    invalid = s.model_copy(
        update={
            'priority_assessment': {
                **payload,
                'score': 1 - payload['score'],
            }
        }
    )

    assert assess(invalid).label == UNSCORED


def model_sha():
    from core.review_priority import MODEL_SHA
    return MODEL_SHA
