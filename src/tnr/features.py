# Generated with Claude (Anthropic) and reviewed by N.W. Hirusha Chamod.
"""Feature engineering and preprocessing (Task 3).

Everything here is a scikit-learn transformer, so it can be placed inside a
Pipeline. That guarantees the same steps run in training, cross-validation,
and the deployed API, and that anything learnt from data (medians, winsorising
limits, encoder categories, scaling means) is fitted on training data only.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.base import BaseEstimator, TransformerMixin
from sklearn.compose import ColumnTransformer
from sklearn.impute import SimpleImputer
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from . import config

MONTH_MAP = {m: i for i, m in enumerate(
    ["January", "February", "March", "April", "May", "June", "July",
     "August", "September", "October", "November", "December"], start=1)}
DAY_MAP = {d: i for i, d in enumerate(
    ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"])}
ADVERSE_WEATHER = {"Rain", "Drizzle", "Snow", "Fog", "Mist", "Thunderstorm", "Tornado"}
PEAK_HOURS = set(range(7, 10)) | set(range(16, 20))  # 07:00 to 09:59 and 16:00 to 19:59


class FeatureEngineer(BaseEstimator, TransformerMixin):
    """Create domain-driven features, then drop the columns we decided not to use.

    Derived features (feature crossing, Task 3iii):
    * month_sin / month_cos, hour_sin / hour_cos: cyclical encodings so that
      December sits next to January and 23:00 next to 00:00.
    * day_num, is_weekend: day of week as an ordinal plus a weekend flag.
    * is_peak: weekday commuter peak (hour x day crossing). Peaks mean crowded
      platforms and tight dwell times.
    * adverse_weather: rain, snow, fog, mist or storm (weather_main grouped).
    * total_forecast_load: passengers forecast to board + alight at the stop.
    * booking_gap: on_train_forecast - on_train_bookings, i.e. expected walk-up
      passengers without a reservation, a proxy for unplanned crowding.
    * load_per_dwell_min: total_forecast_load / dwell_time. The key crossing:
      many passengers squeezed into a short dwell window is exactly the
      situation in which avoidable platform incidents happen.

    The transformer is stateless (fit does nothing), so it cannot leak data.
    """

    def __init__(self, drop_features=None):
        self.drop_features = drop_features

    def fit(self, X, y=None):
        return self

    def transform(self, X: pd.DataFrame) -> pd.DataFrame:
        X = X.copy()
        month = X["month"].map(MONTH_MAP).astype(float)
        hour = X["location_hour"].astype(float)
        X["month_sin"] = np.sin(2 * np.pi * month / 12)
        X["month_cos"] = np.cos(2 * np.pi * month / 12)
        X["hour_sin"] = np.sin(2 * np.pi * hour / 24)
        X["hour_cos"] = np.cos(2 * np.pi * hour / 24)
        X["day_num"] = X["day"].map(DAY_MAP).astype(float)
        X["is_weekend"] = (X["day_num"] >= 5).astype(int)
        X["is_peak"] = (X["location_hour"].isin(PEAK_HOURS) & (X["is_weekend"] == 0)).astype(int)
        X["adverse_weather"] = X["weather_main"].isin(ADVERSE_WEATHER).astype(int)
        X["total_forecast_load"] = X["on_train_forecast"] + X["off_train_forecast"]
        X["booking_gap"] = X["on_train_forecast"] - X["on_train_bookings"]
        # dwell_time can be missing: the ratio is then NaN and imputed later in the pipeline
        X["load_per_dwell_min"] = X["total_forecast_load"] / X["dwell_time"]
        # train_service is a service number (an identifier), so treat it as a category
        X["train_service"] = X["train_service"].astype(str)

        drop = self.drop_features if self.drop_features is not None else config.DROP_FEATURES
        return X.drop(columns=[c for c in drop if c in X.columns])

    def get_feature_names_out(self, input_features=None):
        return np.array(config.NUMERIC_FEATURES + config.CATEGORICAL_FEATURES)


class Winsorizer(BaseEstimator, TransformerMixin):
    """Cap selected columns at percentiles learnt on the training data (outlier handling).

    Clipping at the 1st and 99th percentiles keeps every row (no data loss) but
    stops a few extreme bookings (up to 902 passengers) from dominating the
    scaled values that Logistic Regression sees.
    """

    def __init__(self, columns=None, lower=0.01, upper=0.99):
        self.columns = columns
        self.lower = lower
        self.upper = upper

    def fit(self, X: pd.DataFrame, y=None):
        cols = self.columns if self.columns is not None else config.WINSORISE_FEATURES
        self.limits_ = {c: (X[c].quantile(self.lower), X[c].quantile(self.upper)) for c in cols if c in X}
        return self

    def transform(self, X: pd.DataFrame) -> pd.DataFrame:
        X = X.copy()
        for c, (lo, hi) in self.limits_.items():
            X[c] = X[c].clip(lo, hi)
        return X

    def get_feature_names_out(self, input_features=None):
        return np.asarray(input_features)


def build_preprocessor() -> ColumnTransformer:
    """Imputation, encoding and scaling (Tasks 3i and 3ii).

    Numeric: median imputation with a missing-indicator column (dwell_time is
    ~8% missing; the median is robust to its skew and the indicator keeps the
    fact that it was missing), then standard scaling (needed by Logistic
    Regression, harmless for Random Forest).

    Categorical: most-frequent imputation (safety net for API requests), then
    one-hot encoding. Rare levels (< 30 rows) are grouped into an
    "infrequent" bucket and unseen levels at prediction time are ignored
    rather than crashing the API. Output is a dense array (186 columns), which
    fits easily in memory and makes Random Forest much faster than sparse input.
    """
    numeric = Pipeline([
        ("impute", SimpleImputer(strategy="median", add_indicator=True)),
        ("scale", StandardScaler()),
    ])
    categorical = Pipeline([
        ("impute", SimpleImputer(strategy="most_frequent")),
        ("onehot", OneHotEncoder(handle_unknown="infrequent_if_exist", min_frequency=30,
                                  sparse_output=False)),
    ])
    return ColumnTransformer(
        [
            ("num", numeric, config.NUMERIC_FEATURES),
            ("cat", categorical, config.CATEGORICAL_FEATURES),
        ],
        remainder="drop",
        sparse_threshold=0,  # dense output: Random Forest trains ~6x faster on dense arrays
        verbose_feature_names_out=False,
    )


def feature_steps() -> list:
    """The three preprocessing steps every model shares, in order.

    engineer   -> new features, drop unused columns (stateless)
    winsorise  -> cap outliers at training percentiles
    preprocess -> impute, scale, one-hot encode
    """
    return [
        ("engineer", FeatureEngineer()),
        ("winsorise", Winsorizer()),
        ("preprocess", build_preprocessor()),
    ]


def build_feature_pipeline() -> Pipeline:
    """Feature engineering + outlier capping + preprocessing, without a model."""
    return Pipeline(feature_steps())
