# Generated with Claude (Anthropic) and reviewed by N.W. Hirusha Chamod.
"""End-to-end training pipeline (Task 4).

Run from the project root:
    python -m tnr.train            full run (~10 to 20 min on a laptop), promotes the winner
    python -m tnr.train --quick    smaller search for a fast demo; does NOT replace the
                                   production model unless you add --promote

The run is a sequence of small steps, each a function below:

    1. prepare_data       load, fingerprint, validate, clean, stratified 80/20 split
    2. train_candidate    for each model: tune, cross-validate, pick threshold, test once
    3. select_model       winner = highest mean CV average precision (never the test score)
    4. save_run           versioned artefacts, registry, experiment log, monitoring profile

The building blocks live in their own modules:
    data.py (step 1), tuning.py (search + CV), business.py (threshold),
    metrics.py (scores), registry.py and experiment_log.py (step 4),
    drift.py (monitoring reference profile).
"""

from __future__ import annotations

import argparse
import json
import platform
import time
from datetime import datetime
from typing import cast

import pandas as pd
import sklearn
from sklearn.model_selection import train_test_split

from . import business, config, data, drift, experiment_log, registry
from .metrics import classification_metrics
from .models import get_baseline, get_candidates
from .tuning import cross_validate_oof, tune

# Older names kept so existing notebooks and scripts still work
_space_to_text = experiment_log.space_to_text
append_experiment_log = experiment_log.append


def make_run_id() -> str:
    """Timestamp used to version every artefact of one run, e.g. 20261113_214534."""
    return datetime.now().strftime("%Y%m%d_%H%M%S")


# ---------------------------------------------------------------------------
# Step 1: data
# ---------------------------------------------------------------------------
def load_and_split() -> tuple[pd.DataFrame, pd.DataFrame, pd.Series, pd.Series]:
    """Load, validate, clean and split. Also used by the notebook, tests and scripts.

    The split is stratified (same incident rate in train and test) and seeded,
    so every run gets exactly the same 20% hold-out test set.
    """
    raw = data.load_raw()
    data.validate_schema(raw)
    df = data.clean(raw)
    X, y = data.split_xy(df)
    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=config.TEST_SIZE, stratify=y, random_state=config.RANDOM_STATE)
    return (cast(pd.DataFrame, X_train), cast(pd.DataFrame, X_test),
            cast(pd.Series, y_train), cast(pd.Series, y_test))


def prepare_data():
    """Step 1: returns X_train, X_test, y_train, y_test and the data file's MD5 fingerprint."""
    data_hash = data.file_md5(config.DATA_RAW)
    X_train, X_test, y_train, y_test = load_and_split()
    config.EXPERIMENTS_DIR.mkdir(parents=True, exist_ok=True)
    # saved so the monitoring demo can replay unseen stops
    X_test.assign(**{config.TARGET: y_test}).to_csv(config.EXPERIMENTS_DIR / "holdout_test_set.csv", index=False)
    return X_train, X_test, y_train, y_test, data_hash


# ---------------------------------------------------------------------------
# Step 2: one candidate model
# ---------------------------------------------------------------------------
def train_candidate(name: str, spec: dict, split, run_id: str, quick: bool, say=print) -> dict:
    """Tune, cross-validate, choose the alert threshold and test one model."""
    X_train, X_test, y_train, y_test = split
    t0 = time.time()

    say(f"\n[{name}] {spec['search']} search ...")
    search = tune(spec, X_train, y_train, quick=quick)
    pd.DataFrame(search.cv_results_).to_csv(config.EXPERIMENTS_DIR / f"{run_id}_{name}_search_results.csv",
                                            index=False)
    say(f"  best tuning AP {search.best_score_:.4f} with {search.best_params_}")

    folds = 3 if quick else config.CV_FOLDS
    say(f"  {folds}-fold stratified CV ...")
    folds_df, cv_summary, oof = cross_validate_oof(search.best_estimator_, X_train, y_train, folds=folds)
    folds_df.to_csv(config.EXPERIMENTS_DIR / f"{run_id}_{name}_cv_folds.csv", index=False)

    # Alert threshold from out-of-fold predictions: the test set is not used for any choice
    threshold = business.best_threshold(y_train, oof)

    # The one and only look at the test set
    best = search.best_estimator_  # refit=True: already trained on the full training set
    proba_test = best.predict_proba(X_test)[:, 1]
    result = {
        "pipeline": best, "search": search, "cv_summary": cv_summary, "cv_folds": folds_df,
        "threshold": threshold,
        "test_default": classification_metrics(y_test, proba_test, 0.5),
        "test_tuned": classification_metrics(y_test, proba_test, threshold),
        "business": business.business_impact(y_test, proba_test, threshold),
        "oof": oof, "proba_test": proba_test,
        "search_results": pd.DataFrame(search.cv_results_), "best_params": search.best_params_,
        "duration_s": round(time.time() - t0, 1),
    }
    say(f"  CV AP {cv_summary['avg_precision_mean']:.4f} +/- {cv_summary['avg_precision_std']:.4f} | "
        f"test AP {result['test_tuned']['avg_precision']:.4f} | threshold {threshold:.2f} | "
        f"saving/1000 stops £{result['business']['saving_per_1000_stops_gbp']:.0f}")
    return result


# ---------------------------------------------------------------------------
# Step 3: model selection
# ---------------------------------------------------------------------------
def select_model(results: dict) -> str:
    """Pick the model with the best mean cross-validated average precision.

    Selecting on CV rather than on the test score keeps the test set an
    unbiased final check.
    """
    return max(results, key=lambda n: results[n]["cv_summary"]["avg_precision_mean"])


# ---------------------------------------------------------------------------
# Step 4: saving
# ---------------------------------------------------------------------------
def build_metadata(name: str, r: dict, run_id: str, chosen: str, data_hash: str, split) -> dict:
    """Everything needed to reproduce, audit or explain one saved model."""
    X_train, X_test, _, _ = split
    spec = get_candidates()[name]
    return {
        "version": f"{name}_v{run_id}", "model_name": name, "run_id": run_id,
        "created_at": datetime.now().isoformat(timespec="seconds"),
        "is_production": name == chosen,
        "data_file": config.DATA_RAW.name, "data_md5": data_hash,
        "n_train": int(len(X_train)), "n_test": int(len(X_test)),
        "random_state": config.RANDOM_STATE,
        "python": platform.python_version(), "sklearn": sklearn.__version__,
        "search_type": spec["search"], "search_space": experiment_log.space_to_text(spec["space"]),
        "best_params": r["search"].best_params_,
        "tuning_best_avg_precision": float(r["search"].best_score_),
        "cv_metrics": r["cv_summary"], "decision_threshold": r["threshold"],
        "test_metrics": r["test_tuned"], "test_metrics_at_0.5": r["test_default"],
        "business_test": r["business"],
        "business_assumptions": {
            "cost_per_delay_minute": config.COST_PER_DELAY_MINUTE,
            "avg_delay_minutes_per_incident": config.AVG_DELAY_MINUTES_PER_INCIDENT,
            "mitigation_cost": config.MITIGATION_COST,
            "mitigation_effectiveness": config.MITIGATION_EFFECTIVENESS},
        "input_columns": config.INPUT_COLUMNS,
    }


def save_run(results: dict, chosen: str, run_id: str, data_hash: str, split, quick: bool, promote: bool):
    """Save every model, register it, log the experiment and (if promoted) the monitoring profile."""
    X_train, _, y_train, y_test = split
    for name, r in results.items():
        metadata = build_metadata(name, r, run_id, chosen, data_hash, split)
        if not promote:
            metadata["is_production"] = False
        registry.save_model(r["pipeline"], metadata)
        registry.register(metadata, promote=promote and name == chosen)
        experiment_log.append({
            "run_id": run_id, "timestamp": metadata["created_at"], "model": name, "quick": quick,
            "search_type": metadata["search_type"], "search_space": metadata["search_space"],
            "n_candidates": len(r["search"].cv_results_["params"]),
            "best_params": metadata["best_params"], "tuning_best_avg_precision": metadata["tuning_best_avg_precision"],
            "cv_metrics": r["cv_summary"], "decision_threshold": r["threshold"], "test_metrics": r["test_tuned"],
            "saving_per_1000_stops_gbp": r["business"]["saving_per_1000_stops_gbp"],
            "selected": name == chosen, "duration_s": r["duration_s"], "data_md5": data_hash,
            "sklearn": sklearn.__version__,
        })

    # The monitoring reference describes the production model, so it only changes on promotion
    if promote:
        profile = drift.build_reference_profile(X_train, results[chosen]["oof"], results[chosen]["threshold"])
        drift.save_profile(profile, config.MODELS_DIR / "reference_profile.json")

    pd.DataFrame({"y_test": y_test.to_numpy(), **{f"{n}_test": r["proba_test"] for n, r in results.items()}}).to_csv(
        config.EXPERIMENTS_DIR / f"{run_id}_test_predictions.csv", index=False)
    pd.DataFrame({"y": y_train.to_numpy(), **{n: r["oof"] for n, r in results.items()}}).to_csv(
        config.EXPERIMENTS_DIR / f"{run_id}_oof_predictions.csv", index=False)


# ---------------------------------------------------------------------------
# The whole run
# ---------------------------------------------------------------------------
def run_training(quick: bool = False, verbose: bool = True, promote: bool | None = None) -> dict:
    """Run steps 1 to 4. `promote` defaults to True for a full run and False for --quick."""
    promote = (not quick) if promote is None else promote
    run_id = make_run_id()
    say = print if verbose else (lambda *a, **k: None)
    say(f"Run {run_id}  quick={quick}  promote={promote}")

    X_train, X_test, y_train, y_test, data_hash = prepare_data()
    split = (X_train, X_test, y_train, y_test)
    say(f"Train {X_train.shape}, test {X_test.shape}, incident rate {y_train.mean():.3f}")

    # Baseline for context: every real model must beat this
    _, baseline_cv, _ = cross_validate_oof(get_baseline(), X_train, y_train)
    say(f"Baseline CV average precision {baseline_cv['avg_precision_mean']:.3f}")

    results = {name: train_candidate(name, spec, split, run_id, quick, say)
               for name, spec in get_candidates().items()}

    chosen = select_model(results)
    say(f"\nSelected for deployment: {chosen}")
    save_run(results, chosen, run_id, data_hash, split, quick, promote)
    if promote:
        say(f"Artefacts saved to {config.MODELS_DIR}; production model is now {chosen}_v{run_id}")
    else:
        say(f"Artefacts saved to {config.MODELS_DIR}; production model unchanged "
            f"(promote with: python -m tnr.registry promote {chosen}_v{run_id})")
    return {"run_id": run_id, "chosen": chosen, "results": results, "baseline_cv": baseline_cv,
            "X_train": X_train, "X_test": X_test, "y_train": y_train, "y_test": y_test}


def load_latest_run(run_id: str | None = None) -> dict:
    """Reload a finished run from disk (models, CV folds, predictions) without retraining.

    Returns the same structure as run_training, so the notebook can either
    train from scratch or just load the artefacts of `python -m tnr.train`.
    """
    import joblib

    reg = registry.read_registry()
    if not reg.get("production"):
        raise FileNotFoundError("No trained run found. Run: python -m tnr.train")
    run_id = run_id or reg["production"]["run_id"]
    X_train, X_test, y_train, y_test = load_and_split()
    exp = config.EXPERIMENTS_DIR
    oof = pd.read_csv(exp / f"{run_id}_oof_predictions.csv")
    test = pd.read_csv(exp / f"{run_id}_test_predictions.csv")
    results, chosen = {}, None
    for name in get_candidates():
        model_file, meta_file = registry.model_paths(name, run_id)
        meta = json.loads(meta_file.read_text())
        if meta["is_production"]:
            chosen = name
        results[name] = {
            "pipeline": joblib.load(model_file), "metadata": meta,
            "cv_summary": meta["cv_metrics"], "threshold": meta["decision_threshold"],
            "cv_folds": pd.read_csv(exp / f"{run_id}_{name}_cv_folds.csv"),
            "search_results": pd.read_csv(exp / f"{run_id}_{name}_search_results.csv"),
            "best_params": meta["best_params"],
            "test_tuned": meta["test_metrics"], "test_default": meta["test_metrics_at_0.5"],
            "business": meta["business_test"],
            "oof": oof[name].to_numpy(), "proba_test": test[f"{name}_test"].to_numpy(),
        }
    if chosen is None:  # a run that was never promoted: fall back to the CV winner
        chosen = max(results, key=lambda n: results[n]["cv_summary"]["avg_precision_mean"])
    _, baseline_cv, _ = cross_validate_oof(get_baseline(), X_train, y_train)
    return {"run_id": run_id, "chosen": chosen, "results": results, "baseline_cv": baseline_cv,
            "X_train": X_train, "X_test": X_test, "y_train": y_train, "y_test": y_test}


def main():
    parser = argparse.ArgumentParser(description="Train TNR incident prediction models")
    parser.add_argument("--quick", action="store_true", help="small search for a fast demo")
    parser.add_argument("--promote", action="store_true",
                        help="with --quick: also make the winner the production model")
    args = parser.parse_args()
    run_training(quick=args.quick, promote=True if args.promote else None)


if __name__ == "__main__":
    main()
