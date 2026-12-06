"""Model monitoring (Task 5vii).

The deployed API logs every request and prediction to logs/predictions.jsonl.
This module compares those live inputs and scores against a reference profile
saved at training time, using the Population Stability Index (PSI):

    PSI = sum over bins of (actual% - expected%) * ln(actual% / expected%)

Rule of thumb used in credit risk and widely in MLOps:
    PSI < 0.10  stable
    0.10 to 0.25  warning (investigate)
    > 0.25  alert (significant shift, consider retraining)

A separate check raises an alert when a feature's missing rate rises by more
than MISSING_RATE_ALERT, because PSI ignores missing values.

Because true labels (did an incident happen?) arrive later, the module also
supports performance monitoring once labels are joined back to predictions.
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
def psi(expected: np.ndarray, actual: np.ndarray) -> float:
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


# ---------------------------------------------------------------------------
# Prediction log helpers
# ---------------------------------------------------------------------------
def read_prediction_log(path: Path = config.PREDICTION_LOG) -> pd.DataFrame:
    """Flatten the JSON lines log into one row per prediction."""
    path = Path(path)
    if not path.exists():
        return pd.DataFrame()
    rows = []
    with open(path) as f:
        for line in f:
            rec = json.loads(line)
            row = dict(rec["input"])
            row.update({k: v for k, v in rec.items() if k != "input"})
            rows.append(row)
    return pd.DataFrame(rows)


def operational_summary(log: pd.DataFrame, profile: dict) -> dict:
    """Volume, latency and score statistics compared with training time."""
    if log.empty:
        return {"n_predictions": 0}
    return {
        "n_predictions": int(len(log)),
        "first_request": str(log["timestamp"].min()),
        "last_request": str(log["timestamp"].max()),
        "latency_ms_p50": float(log["latency_ms"].quantile(0.5)),
        "latency_ms_p95": float(log["latency_ms"].quantile(0.95)),
        "mean_score": float(log["probability"].mean()),
        "reference_mean_score": profile["prediction"]["mean_score"],
        "flag_rate": float(log["prediction"].mean()),
        "reference_flag_rate": profile["prediction"]["flag_rate"],
        "model_versions": sorted(log["model_version"].unique().tolist()),
    }


def plot_drift(report: pd.DataFrame, title: str = "Feature drift (PSI)", name: str = "monitoring_drift"):
    import matplotlib.pyplot as plt  # imported here so the API server does not load matplotlib (saves memory)

    colors = report["status"].map({"OK": "#2e8b57", "WARNING": "#e0a800", "ALERT": "#c0392b"})
    fig, ax = plt.subplots(figsize=(7, 5))
    ax.barh(report["feature"][::-1], report["psi"][::-1], color=colors[::-1])
    ax.axvline(config.PSI_WARNING, ls="--", color="#e0a800", label=f"Warning ({config.PSI_WARNING})")
    ax.axvline(config.PSI_ALERT, ls="--", color="#c0392b", label=f"Alert ({config.PSI_ALERT})")
    ax.set(xlabel="Population Stability Index", title=title)
    ax.legend(loc="lower right")
    ax.grid(alpha=0.3, axis="x")
    config.FIGURES_DIR.mkdir(parents=True, exist_ok=True)
    fig.savefig(config.FIGURES_DIR / f"{name}.png", dpi=150, bbox_inches="tight")
    return fig


def make_storm_traffic(df: pd.DataFrame, seed: int | None = config.RANDOM_STATE) -> pd.DataFrame:
    """Mimic a storm on a busy event day: passenger numbers +80%, heavy rain and
    wind on most stops, and a broken dwell-time feed (30% of values missing).
    Used by scripts/simulate_traffic.py and the web app's monitoring demo."""
    rng = np.random.default_rng(seed)
    d = df.copy()
    for col in ["on_train_bookings", "on_train_forecast", "off_train_bookings", "off_train_forecast"]:
        d[col] = (d[col] * 1.8).round(2)
    storm = rng.random(len(d)) < 0.6
    d.loc[storm, "weather_main"] = rng.choice(["Rain", "Thunderstorm"], storm.sum())
    d.loc[storm, "rain_1h"] = d.loc[storm, "rain_1h"] + rng.uniform(2, 8, storm.sum()).round(2)
    d["wind_speed"] = (d["wind_speed"] + 6).round(2)
    d.loc[rng.random(len(d)) < 0.3, "dwell_time"] = np.nan
    return d
