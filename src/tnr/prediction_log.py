# Generated with Claude (Anthropic) and reviewed by N.W. Hirusha Chamod.
"""The prediction log: every live prediction, one JSON object per line (Task 5vii).

The API appends to logs/predictions.jsonl; the monitoring endpoints and
scripts/simulate_traffic.py read it back. Because true labels (did an
incident happen?) arrive later, request_id lets them be joined back for
performance monitoring.
"""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from . import config


def append(path: Path, entries: list[dict]):
    """Append log entries (dicts with request_id, timestamp, probability, input, ...)."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a") as f:
        for entry in entries:
            f.write(json.dumps(entry) + "\n")


def read(path: Path = config.PREDICTION_LOG) -> pd.DataFrame:
    """Flatten the log into one row per prediction (inputs as columns).

    A half-written last line (e.g. the server stopped mid-write) is skipped
    instead of breaking the monitoring endpoints.
    """
    path = Path(path)
    if not path.exists():
        return pd.DataFrame()
    rows = []
    with open(path) as f:
        for line in f:
            try:
                rec = json.loads(line)
            except json.JSONDecodeError:
                continue
            row = dict(rec["input"])
            row.update({k: v for k, v in rec.items() if k != "input"})
            rows.append(row)
    return pd.DataFrame(rows)


def clear(path: Path):
    """Delete the log (used by the monitoring demo's reset button)."""
    path = Path(path)
    if path.exists():
        path.unlink()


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
