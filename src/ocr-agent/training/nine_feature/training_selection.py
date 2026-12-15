"""Predefined logistic candidates chosen using training students only."""

import numpy as np
from sklearn.feature_selection import VarianceThreshold
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score
from sklearn.model_selection import StratifiedGroupKFold
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

import train_priority as trainer
from serving_export import FEATURES

# Fixed search space; validation rows and labels are excluded from this function.
SEARCH = [(c, weight) for c in (0.1, 1.0, 10.0) for weight in (None, 'balanced')]


def make_logistic(c, weight):
    return make_pipeline(VarianceThreshold(), StandardScaler(), LogisticRegression(
        C=c, class_weight=weight, solver='liblinear', random_state=216,
    ))


def select(rows, policy):
    training = [row for row in rows if row['split'] == 'train']
    x = np.array([[float(row[k]) for k in FEATURES] for row in training])
    y = np.array([int(row['priority_review_label']) for row in training])
    groups = np.array([row['student_id'] for row in training])
    splits = None
    for count in range(min(5, len(set(groups))), 1, -1):
        proposed = list(StratifiedGroupKFold(n_splits=count, shuffle=True, random_state=216).split(x, y, groups))
        if all(len(set(y[a])) == len(set(y[b])) == 2 for a, b in proposed):
            splits = proposed
            break
    if splits is None:
        raise ValueError('Cannot create grouped training folds')
    candidates = []
    for c, weight in SEARCH:
        oof = np.full(len(training), np.nan)
        for a, b in splits:
            fitted = make_logistic(c, weight).fit(x[a], y[a])
            oof[b] = fitted.predict_proba(x[b])[:, 1]
        if not np.isfinite(oof).all():
            raise ValueError('Incomplete training OOF predictions')
        metric = trainer.count_metrics(y, oof >= .5)
        feasible = (metric['recall'] is not None and metric['recall'] >= policy['min_recall']
                    and metric['review_fraction'] <= policy['max_review_fraction'])
        candidates.append({'C': c, 'class_weight': weight, 'training_oof': metric,
            'training_oof_average_precision': float(average_precision_score(y, oof)),
            'training_budget_feasible': feasible})
    chosen = max(candidates, key=lambda row: (row['training_budget_feasible'],
        row['training_oof_average_precision'], -row['training_oof']['review_fraction']))
    return {'selection_scope': 'training students only; fixed grid; threshold remains 0.5',
            'candidates': candidates, 'chosen': chosen}
