"""End-to-end training pipeline (Task 4).

Run from the project root:
    python -m tnr.train            full run (~10 to 20 min on a laptop)
    python -m tnr.train --quick    smaller search, for a fast demo or smoke test

Steps
1. Load raw data, record its MD5 hash, validate the schema, clean it.
2. Stratified 80/20 train/test split (test set is locked away until the end).
3. Hyperparameter search for each candidate model on the training set.
4. Stratified 5-fold cross-validation of each tuned model on the training set,
   collecting out-of-fold (OOF) probabilities.
5. Pick the business-optimal decision threshold from the OOF probabilities.
6. Evaluate once on the hold-out test set.
7. Select the production model by mean CV average precision (not by test score,
   so the test set stays an unbiased final check).
8. Save versioned artefacts, the monitoring reference profile, and append
   everything to the experiment log.
"""

from __future__ import annotations

import argparse
import json
import platform
import time
from datetime import datetime

import numpy as np
import pandas as pd
import sklearn
from sklearn.base import clone
from sklearn.model_selection import GridSearchCV, RandomizedSearchCV, StratifiedKFold, train_test_split

from . import config, data, evaluate, monitoring, registry
from .models import get_baseline, get_candidates


def make_run_id() -> str:
    return datetime.now().strftime("%Y%m%d_%H%M%S")


def load_and_split():
    """Load, validate, clean and split. Also used by the notebook and tests."""
    raw = data.load_raw()
    data.validate_schema(raw)
    df = data.clean(raw)
    X, y = data.split_xy(df)
    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=config.TEST_SIZE, stratify=y, random_state=config.RANDOM_STATE)
    return X_train, X_test, y_train, y_test


def tune(spec: dict, X, y, quick: bool = False):
    """GridSearchCV or RandomizedSearchCV, scored on average precision (PR AUC).

    Average precision is used instead of accuracy or ROC AUC because the
    positive class is rare (~15%) and the business cares about how precise the
    alerts are at useful recall levels.
    """
    cv = StratifiedKFold(2 if quick else config.TUNING_CV_FOLDS, shuffle=True, random_state=config.RANDOM_STATE)
    common = dict(scoring="average_precision", cv=cv, refit=True, n_jobs=1, return_train_score=True)
    if spec["search"] == "grid":
        search = GridSearchCV(spec["pipeline"], spec["space"], **common)
    else:
        search = RandomizedSearchCV(spec["pipeline"], spec["space"], n_iter=3 if quick else spec["n_iter"],
                                    random_state=config.RANDOM_STATE, **common)
    search.fit(X, y)
    return search


def cross_validate_oof(pipeline, X, y, folds: int = config.CV_FOLDS):
    """Stratified k-fold CV returning per-fold metrics and out-of-fold probabilities.

    Stratification keeps the ~15% incident rate identical in every fold, so fold
    scores are comparable and no fold is left with too few incidents.
    """
    skf = StratifiedKFold(folds, shuffle=True, random_state=config.RANDOM_STATE)
    oof = np.zeros(len(y))
    fold_rows = []
    for fold, (tr, va) in enumerate(skf.split(X, y), start=1):
        model = clone(pipeline).fit(X.iloc[tr], y.iloc[tr])
        oof[va] = model.predict_proba(X.iloc[va])[:, 1]
        m = evaluate.classification_metrics(y.iloc[va], oof[va], 0.5)
        m["fold"] = fold
        fold_rows.append(m)
    folds_df = pd.DataFrame(fold_rows)
    summary = {}
    for col in ["accuracy", "precision", "recall", "f1", "roc_auc", "avg_precision", "brier"]:
        summary[f"{col}_mean"] = float(folds_df[col].mean())
        summary[f"{col}_std"] = float(folds_df[col].std())
    return folds_df, summary, oof


def _space_to_text(space: dict) -> dict:
    """Make the search space JSON serialisable (scipy distributions -> text)."""
    out = {}
    for k, v in space.items():
        if hasattr(v, "dist"):
            out[k] = f"{v.dist.name}{tuple(v.args)}"
        else:
            out[k] = [str(x) if x is None else x for x in v]
    return out


def append_experiment_log(record: dict):
    config.EXPERIMENTS_DIR.mkdir(parents=True, exist_ok=True)
    with open(config.EXPERIMENTS_DIR / "experiment_log.jsonl", "a") as f:
        f.write(json.dumps(record, default=str) + "\n")
    flat = {k: v for k, v in record.items() if not isinstance(v, (dict, list))}
    flat.update({f"cv_{k}": v for k, v in record["cv_metrics"].items()})
    flat.update({f"test_{k}": v for k, v in record["test_metrics"].items()})
    flat["best_params"] = json.dumps(record["best_params"], default=str)
    csv_path = config.EXPERIMENTS_DIR / "experiment_log.csv"
    pd.DataFrame([flat]).to_csv(csv_path, mode="a", header=not csv_path.exists(), index=False)


def run_training(quick: bool = False, verbose: bool = True) -> dict:
    run_id = make_run_id()
    say = print if verbose else (lambda *a, **k: None)
    say(f"Run {run_id}  quick={quick}")

    data_hash = data.file_md5(config.DATA_RAW)
    X_train, X_test, y_train, y_test = load_and_split()
    say(f"Train {X_train.shape}, test {X_test.shape}, incident rate {y_train.mean():.3f}")

    config.EXPERIMENTS_DIR.mkdir(parents=True, exist_ok=True)
    X_test.assign(**{config.TARGET: y_test}).to_csv(
        config.EXPERIMENTS_DIR / "holdout_test_set.csv", index=False)

    # Baseline for context: every real model must beat this
    _, baseline_cv, _ = cross_validate_oof(get_baseline(), X_train, y_train)
    say(f"Baseline CV average precision {baseline_cv['avg_precision_mean']:.3f}")

    results = {}
    predictions = {"y_test": y_test.to_numpy()}
    for name, spec in get_candidates().items():
        t0 = time.time()
        say(f"\n[{name}] {spec['search']} search ...")
        search = tune(spec, X_train, y_train, quick=quick)
        pd.DataFrame(search.cv_results_).to_csv(
            config.EXPERIMENTS_DIR / f"{run_id}_{name}_search_results.csv", index=False)
        say(f"  best tuning AP {search.best_score_:.4f} with {search.best_params_}")

        say(f"  {config.CV_FOLDS}-fold stratified CV ...")
        folds_df, cv_summary, oof = cross_validate_oof(search.best_estimator_, X_train, y_train,
                                                       folds=3 if quick else config.CV_FOLDS)
        folds_df.to_csv(config.EXPERIMENTS_DIR / f"{run_id}_{name}_cv_folds.csv", index=False)
        threshold = evaluate.best_threshold(y_train, oof)

        best = search.best_estimator_  # refit=True: already trained on the full training set
        proba_test = best.predict_proba(X_test)[:, 1]
        test_default = evaluate.classification_metrics(y_test, proba_test, 0.5)
        test_tuned = evaluate.classification_metrics(y_test, proba_test, threshold)
        business = evaluate.business_impact(y_test, proba_test, threshold)
        predictions[f"{name}_test"] = proba_test

        results[name] = {
            "pipeline": best, "search": search, "cv_summary": cv_summary, "cv_folds": folds_df,
            "threshold": threshold, "test_default": test_default, "test_tuned": test_tuned,
            "business": business, "oof": oof, "proba_test": proba_test,
            "search_results": pd.DataFrame(search.cv_results_), "best_params": search.best_params_,
            "duration_s": round(time.time() - t0, 1),
        }
        say(f"  CV AP {cv_summary['avg_precision_mean']:.4f} +/- {cv_summary['avg_precision_std']:.4f} | "
            f"test AP {test_tuned['avg_precision']:.4f} | threshold {threshold:.2f} | "
            f"saving/1000 stops £{business['saving_per_1000_stops_gbp']:.0f}")

    # Model selection on cross-validation, not on the test set
    chosen = max(results, key=lambda n: results[n]["cv_summary"]["avg_precision_mean"])
    say(f"\nSelected for deployment: {chosen}")

    # Save artefacts, log experiments, build monitoring reference
    for name, r in results.items():
        version = f"{name}_v{run_id}"
        metadata = {
            "version": version, "model_name": name, "run_id": run_id,
            "created_at": datetime.now().isoformat(timespec="seconds"),
            "is_production": name == chosen,
            "data_file": config.DATA_RAW.name, "data_md5": data_hash,
            "n_train": int(len(X_train)), "n_test": int(len(X_test)),
            "random_state": config.RANDOM_STATE,
            "python": platform.python_version(), "sklearn": sklearn.__version__,
            "search_type": get_candidates()[name]["search"],
            "search_space": _space_to_text(get_candidates()[name]["space"]),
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
        registry.save_model(r["pipeline"], metadata)
        registry.register(metadata, promote=(name == chosen))
        append_experiment_log({
            "run_id": run_id, "timestamp": metadata["created_at"], "model": name, "quick": quick,
            "search_type": metadata["search_type"], "search_space": metadata["search_space"],
            "n_candidates": len(r["search"].cv_results_["params"]),
            "best_params": metadata["best_params"], "tuning_best_avg_precision": metadata["tuning_best_avg_precision"],
            "cv_metrics": r["cv_summary"], "decision_threshold": r["threshold"], "test_metrics": r["test_tuned"],
            "saving_per_1000_stops_gbp": r["business"]["saving_per_1000_stops_gbp"],
            "selected": name == chosen, "duration_s": r["duration_s"], "data_md5": data_hash,
            "sklearn": sklearn.__version__,
        })

    profile = monitoring.build_reference_profile(X_train, results[chosen]["oof"], results[chosen]["threshold"])
    monitoring.save_profile(profile, config.MODELS_DIR / "reference_profile.json")
    pd.DataFrame(predictions).to_csv(config.EXPERIMENTS_DIR / f"{run_id}_test_predictions.csv", index=False)
    pd.DataFrame({"y": y_train.to_numpy(), **{n: r["oof"] for n, r in results.items()}}).to_csv(
        config.EXPERIMENTS_DIR / f"{run_id}_oof_predictions.csv", index=False)

    say(f"Artefacts saved to {config.MODELS_DIR}")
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
    _, baseline_cv, _ = cross_validate_oof(get_baseline(), X_train, y_train)
    return {"run_id": run_id, "chosen": chosen, "results": results, "baseline_cv": baseline_cv,
            "X_train": X_train, "X_test": X_test, "y_train": y_train, "y_test": y_test}


def main():
    parser = argparse.ArgumentParser(description="Train TNR incident prediction models")
    parser.add_argument("--quick", action="store_true", help="small search for a fast demo")
    args = parser.parse_args()
    run_training(quick=args.quick)


if __name__ == "__main__":
    main()
