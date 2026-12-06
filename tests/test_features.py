# Generated with Claude (Anthropic) and reviewed by N.W. Hirusha Chamod.
"""Preprocessing / feature engineering assertions (Task 4v)."""

import numpy as np

from tnr import config, data
from tnr.features import FeatureEngineer, Winsorizer, build_feature_pipeline


def test_feature_engineer_creates_expected_columns(clean_sample):
    X, _ = data.split_xy(clean_sample)
    out = FeatureEngineer().transform(X)
    expected = set(config.NUMERIC_FEATURES + config.CATEGORICAL_FEATURES)
    assert expected.issubset(out.columns)
    assert not set(config.DROP_FEATURES) & set(out.columns)


def test_cyclical_encoding_is_on_unit_circle(clean_sample):
    out = FeatureEngineer().transform(data.split_xy(clean_sample)[0])
    assert np.allclose(out["month_sin"] ** 2 + out["month_cos"] ** 2, 1)
    assert np.allclose(out["hour_sin"] ** 2 + out["hour_cos"] ** 2, 1)


def test_peak_only_on_weekdays(clean_sample):
    out = FeatureEngineer().transform(data.split_xy(clean_sample)[0])
    assert out.loc[out["is_weekend"] == 1, "is_peak"].sum() == 0


def test_winsorizer_caps_at_training_percentiles(clean_sample):
    X = FeatureEngineer().transform(data.split_xy(clean_sample)[0])
    w = Winsorizer().fit(X)
    capped = w.transform(X)
    lo, hi = w.limits_["on_train_bookings"]
    assert capped["on_train_bookings"].between(lo, hi).all()
    assert len(capped) == len(X)


def test_preprocessed_matrix_has_no_missing_values_and_same_rows(clean_sample):
    X, _ = data.split_xy(clean_sample)
    assert X["dwell_time"].isna().any()  # the sample really contains gaps to impute
    Z = build_feature_pipeline().fit_transform(X)
    assert Z.shape[0] == len(X)
    assert not np.isnan(Z).any()
