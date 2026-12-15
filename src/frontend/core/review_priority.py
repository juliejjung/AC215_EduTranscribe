"""Numeric-only inference for the audited V5 review queue; no reference text or model pickle."""
from dataclasses import dataclass
from functools import lru_cache
import hashlib
import json
import math
import os
from pathlib import Path

FEATURES = ('page_count', 'ocr_character_count', 'uncertain_span_count', 'ocr_needs_review',
            'ocr_word_count', 'uncertainty_per_100_characters', 'unclear_marker_count',
            'adult_character_count', 'adult_to_verbatim_length_ratio')
DATA = Path(__file__).parent/'priority_data'
MODEL_SHA = os.getenv('REVIEW_PRIORITY_MODEL_SHA256', 'd61fb30ba67f7462104efb591cd3eff07c9b260a1cbc69ccdf0ac981489f76f9')
FEATURES_SHA = '2302e20ff5b96830462469e5c1491843c90592954b45ee184231749c4513b648'
HIGH = 'High priority'
STANDARD = 'Standard priority'
UNSCORED = 'Not scored'
LABELS = {HIGH: 'High', STANDARD: 'Standard', UNSCORED: 'Not assessed'}

def display_priority(submission):
    return LABELS[assess(submission).label]

@dataclass(frozen=True)
class Assessment:
    score: float | None
    label: str
    reason: str = ''

@lru_cache(maxsize=1)
def load_bundle():
    raw = (DATA/'model.json').read_bytes()
    if hashlib.sha256(raw).hexdigest() != MODEL_SHA:
        raise ValueError('Priority model integrity check failed')
    model = json.loads(raw)
    if tuple(model['features']) != FEATURES or len(model['coefficients']) != len(FEATURES):
        raise ValueError('Priority feature schema differs')
    if model['threshold'] != .5:
        raise ValueError('Priority threshold differs')
    return model, {}


def score_features(features, model):
    if set(features) != set(FEATURES):
        raise ValueError('All nine actual OCR features are required')
    values=[float(features[key]) for key in FEATURES]
    if not all(math.isfinite(v) and v >= 0 for v in values):
        raise ValueError('Priority features must be finite and non-negative')
    if values[0] < 1 or values[3] not in (0., 1.):
        raise ValueError('Invalid page count or review indicator')
    coefficients=[float(v) for v in model['coefficients']]
    intercept=float(model['intercept'])
    if len(coefficients)!=9 or not all(math.isfinite(v) for v in coefficients+[intercept]):
        raise ValueError('Invalid priority model')
    logit=intercept+sum(v*c for v,c in zip(values, coefficients))
    if logit>=0:return 1/(1+math.exp(-logit))
    exp=math.exp(logit);return exp/(1+exp)


def assess(submission):
    if submission.ai_status != 'completed':
        return Assessment(None, UNSCORED, 'OCR is not complete')
    fields = getattr(submission, 'model_fields_set', None)
    has_backend = ('priority_assessment' in fields if fields is not None
                   else hasattr(submission, 'priority_assessment'))
    if has_backend:
        payload = submission.priority_assessment
        if not isinstance(payload, dict) or payload.get('status') != 'scored':
            return Assessment(None, UNSCORED, payload.get('reason', 'Backend score is unavailable')
                              if isinstance(payload, dict) else 'Backend score is unavailable')
        try:
            model, _ = load_bundle()
            features = payload['features']
            literal, adult = submission.ai_transcription, submission.ai_interpretation
            if (payload.get('model_sha256') != MODEL_SHA or payload.get('threshold') != .5
                or payload.get('page_count') != submission.num_pages or not payload.get('run_id')
                or payload.get('verbatim_sha256') != hashlib.sha256(literal.encode()).hexdigest()
                or payload.get('adult_readable_sha256') != hashlib.sha256(adult.encode()).hexdigest()):
                return Assessment(None, UNSCORED, 'Backend score does not match current OCR')
            value = score_features(features, model)
            if not math.isclose(value, float(payload['score']), abs_tol=1e-10):
                return Assessment(None, UNSCORED, 'Backend score verification failed')
            return Assessment(value, HIGH if value >= model['threshold'] else STANDARD)
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            return Assessment(None, UNSCORED, 'Backend score verification failed')
    return Assessment(None, UNSCORED, 'Backend score is unavailable')


def prioritize(submissions):
    """Keep follow-ups and unreviewed writing first; never change review status."""
    assessed={s.record_id:assess(s) for s in submissions}
    def key(s):
        status=s.review_status
        group=0 if status=='flagged' else 1 if status=='not_reviewed' else 2
        a=assessed[s.record_id]
        rank = {HIGH: 0, UNSCORED: 1, STANDARD: 2}[a.label]
        return group, rank, -(a.score if a.score is not None else 0)
    return sorted(submissions,key=key)
