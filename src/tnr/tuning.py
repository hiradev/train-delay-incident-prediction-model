# Generated with Claude (Anthropic) and reviewed by N.W. Hirusha Chamod.
"""Hyperparameter search and cross-validation (Tasks 4ii and 4iii).

Both steps use stratified folds, so every fold keeps the ~15% incident rate
and fold scores are comparable. Both score on average precision because the
positive class is rare and the business cares about how precise the alerts
are at useful recall levels.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.base import clone
from sklearn.model_selection import GridSearchCV, RandomizedSearchCV, StratifiedKFold

from . import config
from .metrics import CV_METRICS, classification_metrics


def tune(spec: dict, X, y, quick: bool = False):
    """GridSearchCV or RandomizedSearchCV, as the model spec in models.py asks for.

    refit=True means the returned search object also holds the best pipeline
    retrained on all of X (search.best_estimator_).
    """
    cv = StratifiedKFold(2 if quick else config.TUNING_CV_FOLDS, shuffle=True, random_state=config.RANDOM_STATE)
    if spec["search"] == "grid":
        search = GridSearchCV(spec["pipeline"], spec["space"], scoring="average_precision", cv=cv,
                              refit=True, n_jobs=1, return_train_score=True)
    else:
        search = RandomizedSearchCV(spec["pipeline"], spec["space"], n_iter=3 if quick else spec["n_iter"],
                                    random_state=config.RANDOM_STATE, scoring="average_precision", cv=cv,
                                    refit=True, n_jobs=1, return_train_score=True)
    search.fit(X, y)
    return search


def cross_validate_oof(pipeline, X, y, folds: int = config.CV_FOLDS):
    """Stratified k-fold CV returning per-fold metrics, their mean/std, and out-of-fold probabilities.

    Out-of-fold (OOF) probabilities: every training row is scored by the one
    model that did NOT see it. They are what the decision threshold is chosen
    on, so the test set is never used for any choice.
    """
    skf = StratifiedKFold(folds, shuffle=True, random_state=config.RANDOM_STATE)
    oof = np.zeros(len(y))
    fold_rows = []
    for fold, (tr, va) in enumerate(skf.split(X, y), start=1):
        model = clone(pipeline).fit(X.iloc[tr], y.iloc[tr])  # clone = fresh, untrained copy
        oof[va] = model.predict_proba(X.iloc[va])[:, 1]
        m = classification_metrics(y.iloc[va], oof[va], 0.5)
        m["fold"] = fold
        fold_rows.append(m)
    folds_df = pd.DataFrame(fold_rows)
    summary = {}
    for col in CV_METRICS:
        summary[f"{col}_mean"] = float(folds_df[col].mean())
        summary[f"{col}_std"] = float(folds_df[col].std())
    return folds_df, summary, oof
