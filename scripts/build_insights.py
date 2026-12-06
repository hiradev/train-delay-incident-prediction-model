"""Precompute the chart data the web app shows (artefacts/insights.json).

The web app must not retrain anything or read the 18 MB raw file on a small
free server, so everything it visualises is computed once here from the saved
artefacts and the cleaned data, then served by GET /insights.

Usage (from the project root, after python -m tnr.train):
    python scripts/build_insights.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from tnr import business, config, explain, fairness, registry  # noqa: E402
from tnr.train import load_and_split  # noqa: E402

OUT = config.ARTEFACTS_DIR / "insights.json"

STATION_NAMES = {
    "KGX": "London King's Cross", "PBO": "Peterborough", "GRA": "Grantham",
    "NNG": "Newark North Gate", "RET": "Retford", "DON": "Doncaster",
    "WKF": "Wakefield Westgate", "LDS": "Leeds", "YRK": "York",
    "DAR": "Darlington", "DHM": "Durham", "NCL": "Newcastle",
    "BWK": "Berwick-upon-Tweed", "EDB": "Edinburgh",
}
# Order along the East Coast Main Line; Wakefield and Leeds branch off at Doncaster
MAIN_LINE = ["KGX", "PBO", "GRA", "NNG", "RET", "DON", "YRK", "DAR", "DHM", "NCL", "BWK", "EDB"]
BRANCH = ["WKF", "LDS"]
MONTHS = ["January", "February", "March", "April", "May", "June", "July",
          "August", "September", "October", "November", "December"]


def r(x, n=4):
    return None if x is None or (isinstance(x, float) and np.isnan(x)) else round(float(x), n)


def records(df: pd.DataFrame) -> list[dict]:
    cols = config.INPUT_COLUMNS
    out = df[cols].astype(object).where(df[cols].notna(), None)
    return out.to_dict(orient="records")


def main():
    reg = registry.read_registry()["production"]
    pipeline, meta = registry.load_production_model()
    threshold = float(meta["decision_threshold"])
    run_id, model = reg["run_id"], reg["model_name"]

    X_train, X_test, y_train, y_test = load_and_split()
    full = pd.concat([X_train.assign(y=y_train), X_test.assign(y=y_test)])

    oof = pd.read_csv(config.EXPERIMENTS_DIR / f"{run_id}_oof_predictions.csv")
    test_pred = pd.read_csv(config.EXPERIMENTS_DIR / f"{run_id}_test_predictions.csv")
    assert len(oof) == len(y_train) and (oof["y"].to_numpy() == y_train.to_numpy()).all()
    assert len(test_pred) == len(y_test) and (test_pred["y_test"].to_numpy() == y_test.to_numpy()).all()
    p_test = test_pred[f"{model}_test"].to_numpy()

    # --- stations: base rate, volume and recall under both alerting policies
    floor_thr = fairness.recall_floor_thresholds(y_train, oof[model], X_train["location"],
                                                 floor=0.20, cap=threshold)
    deployed = fairness.subgroup_report(y_test, p_test, threshold, X_test["location"]).set_index("group")
    floored = fairness.subgroup_report(y_test, p_test, X_test["location"].map(floor_thr).to_numpy(),
                                       X_test["location"]).set_index("group")
    rates = full.groupby("location")["y"].agg(["size", "mean"])
    stations = []
    for code in MAIN_LINE + BRANCH:
        stations.append({
            "code": code, "name": STATION_NAMES[code], "branch": code in BRANCH,
            "n": int(rates.loc[code, "size"]), "incident_rate": r(rates.loc[code, "mean"]),
            "recall_deployed": r(deployed.loc[code, "recall"]),
            "recall_floor": r(floored.loc[code, "recall"]),
            "precision_deployed": r(deployed.loc[code, "precision"]),
            "ap_lift": r(deployed.loc[code, "ap_lift"], 2),
            "floor_threshold": r(floor_thr[code], 2),
        })

    hourly = full.groupby("location_hour")["y"].agg(["size", "mean"])
    monthly = full.groupby("month")["y"].agg(["size", "mean"]).reindex(MONTHS)

    # --- threshold curve on out-of-fold training predictions (how 0.59 was chosen)
    sweep = business.threshold_sweep(y_train, oof[model])
    curve = [{"t": r(t, 2), "saving_per_1000": r(s / len(y_train) * 1000, 1), "precision": r(p),
              "recall": r(rc), "flag_rate": r(f)}
             for t, s, p, rc, f in zip(sweep["threshold"], sweep["net_saving_gbp"], sweep["precision"],
                                       sweep["recall"], sweep["flag_rate"])]

    # --- permutation importance on raw columns (business language, not one-hot columns)
    imp = explain.permutation_importance_table(pipeline, X_test, y_test, n_repeats=3, sample=3000)
    imp = imp[imp["importance_mean"] > 0.0005]

    # --- both models, for the comparison strip
    models = []
    for v in registry.read_registry()["versions"]:
        if v["run_id"] != run_id:
            continue
        m = json.loads((config.MODELS_DIR / v["model_file"].replace(".joblib", ".json")).read_text())
        models.append({
            "name": v["model_name"], "cv_ap": r(m["cv_metrics"].get("avg_precision_mean")),
            "test_ap": r(m["test_metrics"]["avg_precision"]), "roc_auc": r(m["test_metrics"]["roc_auc"]),
            "precision": r(m["test_metrics"]["precision"]), "recall": r(m["test_metrics"]["recall"]),
            "threshold": m["decision_threshold"],
            "saving_per_1000": r(m["business_test"]["saving_per_1000_stops_gbp"], 0),
        })

    # --- example stops for the scorer: real hold-out rows in three risk bands
    held = X_test.assign(p=p_test, y=y_test.to_numpy())
    pick = {
        "quiet": held[(held["p"] < 0.15) & (held["location"] == "WKF") & held["dwell_time"].notna()],
        "midday": held[(held["p"].between(0.40, 0.55)) & (held["location"] == "YRK") & held["dwell_time"].notna()],
        "busy": held[(held["p"] > 0.80) & (held["location"] == "LDS") & held["dwell_time"].notna()],
    }
    examples = {k: records(v.sample(1, random_state=7))[0] for k, v in pick.items()}

    options = {
        "location": MAIN_LINE + BRANCH,
        "origin": full["origin"].value_counts().index.tolist(),
        "dest": full["dest"].value_counts().index.tolist(),
        "weather_main": full["weather_main"].value_counts().index.tolist(),
        "train_route_id": sorted(full["train_route_id"].unique().tolist()),
    }

    tb = meta["business_test"]
    out = {
        "model_version": meta["version"], "threshold": threshold,
        "base_rate": r(full["y"].mean()), "n_rows": int(len(full)),
        "stations": stations,
        "hourly": [{"hour": int(h), "n": int(row["size"]), "rate": r(row["mean"])} for h, row in hourly.iterrows()],
        "monthly": [{"month": m[:3], "n": int(row["size"]), "rate": r(row["mean"])} for m, row in monthly.iterrows()],
        "threshold_curve": curve,
        "importance": [{"feature": f, "value": r(v, 5), "std": r(s, 5)}
                       for f, v, s in zip(imp["feature"], imp["importance_mean"], imp["importance_std"])],
        "models": models,
        "confusion": {k: tb[k] for k in ("tp", "fp", "fn", "tn")},
        "business": {"flag_rate": r(tb["flag_rate"]), "saving_per_1000": r(tb["saving_per_1000_stops_gbp"], 0),
                     "precision": r(meta["test_metrics"]["precision"]), "recall": r(meta["test_metrics"]["recall"]),
                     "assumptions": meta["business_assumptions"]},
        "examples": examples,
        "options": options,
    }
    OUT.write_text(json.dumps(out, indent=1))
    print(f"Wrote {OUT} ({OUT.stat().st_size / 1024:.0f} KB)")


if __name__ == "__main__":
    main()
