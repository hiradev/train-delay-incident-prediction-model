# Generated with Claude (Anthropic) and reviewed by N.W. Hirusha Chamod.
"""Model output shape and value checks (Task 4v)."""

import numpy as np
import pytest
from sklearn.linear_model import LogisticRegression

from tnr import data, registry
from tnr.models import build_pipeline


def test_untrained_pipeline_predicts_correct_shape(clean_sample):
    X, y = data.split_xy(clean_sample)
    model = build_pipeline(LogisticRegression(class_weight="balanced", solver="liblinear", max_iter=500))
    model.fit(X.iloc[:1500], y.iloc[:1500])
    proba = model.predict_proba(X.iloc[1500:])
    assert proba.shape == (500, 2)
    assert np.allclose(proba.sum(axis=1), 1)
    assert set(np.unique(model.predict(X.iloc[1500:]))).issubset({0, 1})


def test_production_model_predicts_correct_shape(clean_sample):
    try:
        model, meta = registry.load_production_model()
    except FileNotFoundError:
        pytest.skip("No trained model yet: run python -m tnr.train")
    X, _ = data.split_xy(clean_sample)
    proba = model.predict_proba(X.head(100))
    assert proba.shape == (100, 2)
    assert ((proba >= 0) & (proba <= 1)).all()
    assert 0 < meta["decision_threshold"] < 1


def test_unseen_category_does_not_crash(clean_sample):
    try:
        model, _ = registry.load_production_model()
    except FileNotFoundError:
        pytest.skip("No trained model yet: run python -m tnr.train")
    X, _ = data.split_xy(clean_sample)
    row = X.head(1).copy()
    row["location"] = "NEW_STATION"
    assert model.predict_proba(row).shape == (1, 2)
