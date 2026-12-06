"""Simulate live traffic against the API and produce a monitoring report (Task 5vii).

Two phases are sent to the deployed model:
  1. "normal"  : unseen hold-out rows, so inputs look like the training data.
  2. "drifted" : the same kind of rows modified to mimic a storm on an event day
                 (passenger numbers +80%, heavy rain and wind, and a broken
                 dwell-time feed with 30% missing values).

For each phase the script computes the PSI drift report, operational stats,
and (because the hold-out rows carry true labels) live performance, then saves
figures and a JSON summary to reports/monitoring/.

Usage (from the project root):
    python scripts/simulate_traffic.py                 in-process, no server needed
    python scripts/simulate_traffic.py --url http://127.0.0.1:8000   against a running server
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")  # no display needed when run as a script
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT))

from tnr import config, evaluate, monitoring  # noqa: E402

REPORT_DIR = ROOT / "reports" / "monitoring"


def make_drifted(df: pd.DataFrame, seed: int = config.RANDOM_STATE) -> pd.DataFrame:
    """Storm scenario; the generator lives in tnr.monitoring so the web app can reuse it."""
    return monitoring.make_storm_traffic(df, seed)


def to_records(df: pd.DataFrame) -> list[dict]:
    cols = config.INPUT_COLUMNS
    out = df[cols].astype(object).where(df[cols].notna(), None)
    return out.to_dict(orient="records")


def send(client, df: pd.DataFrame, batch: int = 200) -> pd.DataFrame:
    """POST rows in batches and return the responses aligned with the input rows."""
    rows = []
    for start in range(0, len(df), batch):
        chunk = df.iloc[start:start + batch]
        r = client.post("/predict", json={"records": to_records(chunk)})
        r.raise_for_status()
        rows.extend(r.json()["predictions"])
    return pd.DataFrame(rows, index=df.index)


def phase_report(name: str, df: pd.DataFrame, preds: pd.DataFrame, profile: dict, threshold: float) -> dict:
    report = monitoring.drift_report(profile, df, preds["probability"])
    report.to_csv(REPORT_DIR / f"drift_{name}.csv", index=False)
    monitoring.plot_drift(report, title=f"Feature drift (PSI): {name} traffic", name=f"monitoring_drift_{name}")
    y = df[config.TARGET]
    perf = evaluate.classification_metrics(y, preds["probability"], threshold)
    return {
        "phase": name,
        "n_requests": int(len(df)),
        "overall_status": ("ALERT" if (report["status"] == "ALERT").any()
                           else "WARNING" if (report["status"] == "WARNING").any() else "OK"),
        "features_alert": report.loc[report["status"] == "ALERT", "feature"].tolist(),
        "features_warning": report.loc[report["status"] == "WARNING", "feature"].tolist(),
        "mean_score": float(preds["probability"].mean()),
        "reference_mean_score": profile["prediction"]["mean_score"],
        "flag_rate": float(preds["prediction"].mean()),
        "reference_flag_rate": profile["prediction"]["flag_rate"],
        "live_avg_precision": perf["avg_precision"],
        "live_recall": perf["recall"],
        "live_precision": perf["precision"],
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", help="base URL of a running API (default: in-process TestClient)")
    parser.add_argument("--n", type=int, default=1000, help="requests per phase")
    parser.add_argument("--keep-log", action="store_true", help="append to the existing prediction log")
    args = parser.parse_args()

    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    if not args.keep_log and config.PREDICTION_LOG.exists():
        config.PREDICTION_LOG.unlink()  # start a fresh log for a clean demo

    holdout = pd.read_csv(config.EXPERIMENTS_DIR / "holdout_test_set.csv")
    normal = holdout.sample(args.n, random_state=1)
    drifted = make_drifted(holdout.drop(normal.index).sample(args.n, random_state=2))

    if args.url:
        import requests

        class _Client:  # tiny adapter so requests and TestClient share one interface
            def __init__(self, base):
                self.base = base.rstrip("/")

            def post(self, path, json):
                return requests.post(self.base + path, json=json, timeout=60)

            def get(self, path):
                return requests.get(self.base + path, timeout=60)

        client_cm = None
        client = _Client(args.url)
    else:
        from fastapi.testclient import TestClient

        from api.app import app

        client_cm = TestClient(app)
        client = client_cm.__enter__()

    try:
        info = client.get("/model-info").json()
        threshold = info["decision_threshold"]
        profile = monitoring.load_profile(config.MODELS_DIR / "reference_profile.json")
        print(f"Model {info['version']}  threshold {threshold}")

        summaries = []
        for name, df in [("normal", normal), ("drifted", drifted)]:
            preds = send(client, df)
            s = phase_report(name, df, preds, profile, threshold)
            summaries.append(s)
            print(f"\n[{name}] status={s['overall_status']}  flag rate {s['flag_rate']:.3f} "
                  f"(training {s['reference_flag_rate']:.3f})  mean score {s['mean_score']:.3f}")
            print(f"  ALERT: {s['features_alert']}")
            print(f"  WARNING: {s['features_warning']}")

        api_drift = client.get("/monitoring/drift?last_n=" + str(args.n)).json()
        api_summary = client.get("/monitoring/summary").json()
    finally:
        if client_cm is not None:
            client_cm.__exit__(None, None, None)

    out = {"phases": summaries, "api_drift_last_window": api_drift["overall_status"], "api_summary": api_summary}
    (REPORT_DIR / "monitoring_summary.json").write_text(json.dumps(out, indent=2))
    print(f"\nLatency p50 {api_summary['latency_ms_p50']:.2f} ms, p95 {api_summary['latency_ms_p95']:.2f} ms per record")
    print(f"Reports written to {REPORT_DIR} and {config.FIGURES_DIR}")


if __name__ == "__main__":
    main()
