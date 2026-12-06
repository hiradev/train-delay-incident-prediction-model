# Generated with Claude (Anthropic) and reviewed by N.W. Hirusha Chamod.
"""Drift detection with the Population Stability Index (Task 5vii).

At training time we save a reference profile: how each monitored input and
the model score were distributed in the training data. Live traffic is then
compared with that profile:

    PSI = sum over bins of (actual% - expected%) * ln(actual% / expected%)

Rule of thumb used in credit risk and widely in MLOps:
    PSI < 0.10      stable
    0.10 to 0.25    warning (investigate)
    > 0.25          alert (significant shift, consider retraining)

PSI ignores missing values, so a separate check raises an alert when a
feature's missing rate rises by more than MISSING_RATE_ALERT (a broken feed).
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

from . import config

MONITORED_NUMERIC = [
    "dwell_time", "on_train_bookings", "on_train_forecast", "off_train_bookings",
    "off_train_forecast", "temp", "humidity", "wind_speed", "rain_1h", "location_hour",
]
MONITORED_CATEGORICAL = ["location", "weather_main", "train_route_id", "day"]
EPS = 1e-4  # avoids log(0) for empty bins


# ---------------------------------------------------------------------------
# Reference profile (built once at training time)
# ---------------------------------------------------------------------------
def build_reference_profile(X: pd.DataFrame, proba: np.ndarray, threshold: float, bins: int = 10) -> dict:
    """Bin edges and proportions per monitored input, plus the score distribution, from training data."""
    profile = {"numeric": {}, "categorical": {}, "threshold": threshold,
               "n_reference_rows": int(len(X))}
    for col in MONITORED_NUMERIC:
        values = X[col].dropna()
        # inner bin edges only (the outer edges are -inf / +inf, added by _edges)
        inner = np.unique(np.quantile(values, np.linspace(0, 1, bins + 1)))[1:-1]
        counts = np.histogram(values, bins=_edges(inner))[0]
        profile["numeric"][col] = {"inner_edges": [float(e) for e in inner],
                                   "props": (counts / counts.sum()).tolist(),
                                   "missing_rate": float(X[col].isna().mean())}
    for col in MONITORED_CATEGORICAL:
        profile["categorical"][col] = X[col].astype(str).value_counts(normalize=True).to_dict()
    inner = np.linspace(0, 1, bins + 1)[1:-1]
    counts = np.histogram(proba, bins=_edges(inner))[0]
    profile["prediction"] = {"inner_edges": [float(e) for e in inner], "props": (counts / counts.sum()).tolist(),
                             "mean_score": float(np.mean(proba)),
                             "flag_rate": float(np.mean(np.asarray(proba) >= threshold))}
    return profile


def _edges(inner) -> np.ndarray:
    """Open-ended bin edges so values outside the training range still get counted."""
    return np.concatenate([[-np.inf], np.asarray(inner, dtype=float), [np.inf]])


def save_profile(profile: dict, path: Path):
    path.parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(json.dumps(profile, indent=2))


def load_profile(path: Path) -> dict:
    return json.loads(Path(path).read_text())


# ---------------------------------------------------------------------------
# PSI
# ---------------------------------------------------------------------------
def psi(expected, actual) -> float:
    """Population Stability Index between two lists of bin proportions."""
    expected = np.clip(np.asarray(expected, dtype=float), EPS, None)
    actual = np.clip(np.asarray(actual, dtype=float), EPS, None)
    return float(np.sum((actual - expected) * np.log(actual / expected)))


def _status(value: float) -> str:
    if value >= config.PSI_ALERT:
        return "ALERT"
    if value >= config.PSI_WARNING:
        return "WARNING"
    return "OK"


def drift_report(profile: dict, X_current: pd.DataFrame, proba_current) -> pd.DataFrame:
    """PSI per monitored feature plus the prediction score distribution."""
    rows = []
    for col, ref in profile["numeric"].items():
        values = X_current[col].dropna()
        counts = np.histogram(values, bins=_edges(ref["inner_edges"]))[0]
        actual = counts / max(counts.sum(), 1)
        rows.append({"feature": col, "type": "numeric", "psi": psi(ref["props"], actual),
                     "ref_missing_rate": ref["missing_rate"],
                     "current_missing_rate": float(X_current[col].isna().mean())})
    for col, ref in profile["categorical"].items():
        current = X_current[col].astype(str).value_counts(normalize=True)
        cats = sorted(set(ref) | set(current.index))
        rows.append({"feature": col, "type": "categorical",
                     "psi": psi([ref.get(c, 0) for c in cats], [current.get(c, 0) for c in cats])})
    pred_ref = profile["prediction"]
    counts = np.histogram(np.asarray(proba_current), bins=_edges(pred_ref["inner_edges"]))[0]
    rows.append({"feature": "prediction_score", "type": "model_output",
                 "psi": psi(pred_ref["props"], counts / max(counts.sum(), 1))})
    report = pd.DataFrame(rows)
    report["status"] = report["psi"].apply(_status)
    report["reason"] = np.where(report["status"] == "OK", "", "distribution shift (PSI)")
    # PSI only looks at non-missing values, so check missingness separately:
    # a sudden jump in missing values usually means a broken upstream feed.
    jump = (report["current_missing_rate"] - report["ref_missing_rate"]).fillna(0) > config.MISSING_RATE_ALERT
    report.loc[jump, "status"] = "ALERT"
    report.loc[jump, "reason"] = "missing-rate jump"
    order = report["status"].map({"ALERT": 0, "WARNING": 1, "OK": 2})
    return (report.assign(_o=order).sort_values(["_o", "psi"], ascending=[True, False])
            .drop(columns="_o").reset_index(drop=True))



def overall_status(report: pd.DataFrame) -> str:
    """Worst status in a drift report: ALERT beats WARNING beats OK."""
    if (report["status"] == "ALERT").any():
        return "ALERT"
    if (report["status"] == "WARNING").any():
        return "WARNING"
    return "OK"
