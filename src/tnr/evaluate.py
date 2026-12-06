"""Evaluation metrics, business cost analysis and result plots (Task 5).

All plotting functions return the matplotlib Figure and also save a PNG to
reports/figures so the images can go straight into the PDF report.
"""

from __future__ import annotations

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.calibration import calibration_curve
from sklearn.inspection import permutation_importance
from sklearn.metrics import (
    ConfusionMatrixDisplay,
    accuracy_score,
    average_precision_score,
    brier_score_loss,
    confusion_matrix,
    f1_score,
    precision_recall_curve,
    precision_score,
    recall_score,
    roc_auc_score,
    roc_curve,
)
from sklearn.model_selection import StratifiedKFold, learning_curve

from . import config

PALETTE = {"logistic_regression": "#2a78b8", "random_forest": "#d9822b", "baseline": "#8a8a8a"}
LABELS = {"logistic_regression": "Logistic Regression", "random_forest": "Random Forest",
          "baseline": "Majority-class baseline"}


def _save(fig, name: str):
    config.FIGURES_DIR.mkdir(parents=True, exist_ok=True)
    fig.savefig(config.FIGURES_DIR / f"{name}.png", dpi=150, bbox_inches="tight")
    return fig


# ---------------------------------------------------------------------------
# Metrics
# ---------------------------------------------------------------------------
def classification_metrics(y_true, proba, threshold: float = 0.5) -> dict:
    """Threshold-independent (ROC AUC, PR AUC, Brier) and threshold-dependent metrics.

    Accuracy is reported but NOT used for decisions: with 85% negatives, a
    model that never predicts an incident already scores 85% accuracy.
    """
    pred = (np.asarray(proba) >= threshold).astype(int)
    return {
        "threshold": float(threshold),
        "accuracy": accuracy_score(y_true, pred),
        "precision": precision_score(y_true, pred, zero_division=0),
        "recall": recall_score(y_true, pred, zero_division=0),
        "f1": f1_score(y_true, pred, zero_division=0),
        "roc_auc": roc_auc_score(y_true, proba),
        "avg_precision": average_precision_score(y_true, proba),
        "brier": brier_score_loss(y_true, proba),
    }


# ---------------------------------------------------------------------------
# Business cost model
# ---------------------------------------------------------------------------
def incident_cost() -> float:
    """Cost of one unmitigated incident in £."""
    return config.AVG_DELAY_MINUTES_PER_INCIDENT * config.COST_PER_DELAY_MINUTE


def business_impact(y_true, proba, threshold: float) -> dict:
    """Net saving vs. doing nothing, under the documented assumptions in config.

    * TP (flagged and an incident happens): pay the mitigation cost, avoid
      MITIGATION_EFFECTIVENESS of the delay cost.
    * FP (flagged, nothing happens): mitigation cost is wasted.
    * FN (missed): same cost as having no model, so zero saving.
    * TN: nothing happens, zero cost.
    """
    y_true = np.asarray(y_true)
    pred = (np.asarray(proba) >= threshold).astype(int)
    tn, fp, fn, tp = confusion_matrix(y_true, pred, labels=[0, 1]).ravel()
    gain_per_tp = config.MITIGATION_EFFECTIVENESS * incident_cost() - config.MITIGATION_COST
    saving = tp * gain_per_tp - fp * config.MITIGATION_COST
    return {
        "threshold": float(threshold),
        "tp": int(tp), "fp": int(fp), "fn": int(fn), "tn": int(tn),
        "flag_rate": float(pred.mean()),
        "net_saving_gbp": float(saving),
        "saving_per_1000_stops_gbp": float(saving / len(y_true) * 1000),
        "share_of_incident_cost_saved": float(saving / (y_true.sum() * incident_cost())),
    }


def threshold_sweep(y_true, proba, thresholds=None) -> pd.DataFrame:
    thresholds = np.round(np.arange(0.05, 0.96, 0.01), 2) if thresholds is None else thresholds
    rows = []
    for t in thresholds:
        row = business_impact(y_true, proba, t)
        pred = (np.asarray(proba) >= t).astype(int)
        row["precision"] = precision_score(y_true, pred, zero_division=0)
        row["recall"] = recall_score(y_true, pred, zero_division=0)
        rows.append(row)
    return pd.DataFrame(rows)


def best_threshold(y_true, proba) -> float:
    """Threshold that maximises net saving. Chosen on out-of-fold training
    predictions, never on the test set, so the test result stays unbiased."""
    sweep = threshold_sweep(y_true, proba)
    return float(sweep.loc[sweep["net_saving_gbp"].idxmax(), "threshold"])


# ---------------------------------------------------------------------------
# Plots (Task 5iii)
# ---------------------------------------------------------------------------
def plot_roc(curves: dict, name: str = "roc_curves"):
    """curves: {model_name: (y_true, proba)}"""
    fig, ax = plt.subplots(figsize=(6, 5))
    for model, (y, p) in curves.items():
        fpr, tpr, _ = roc_curve(y, p)
        ax.plot(fpr, tpr, color=PALETTE.get(model), lw=2,
                label=f"{LABELS.get(model, model)} (AUC = {roc_auc_score(y, p):.3f})")
    ax.plot([0, 1], [0, 1], ls="--", color="grey", lw=1, label="Random guess")
    ax.set(xlabel="False positive rate", ylabel="True positive rate (recall)",
           title="ROC curve on the hold-out test set")
    ax.legend(loc="lower right")
    ax.grid(alpha=0.3)
    return _save(fig, name)


def plot_precision_recall(curves: dict, name: str = "precision_recall_curves"):
    fig, ax = plt.subplots(figsize=(6, 5))
    prevalence = None
    for model, (y, p) in curves.items():
        prec, rec, _ = precision_recall_curve(y, p)
        prevalence = np.mean(y)
        ax.plot(rec, prec, color=PALETTE.get(model), lw=2,
                label=f"{LABELS.get(model, model)} (AP = {average_precision_score(y, p):.3f})")
    ax.axhline(prevalence, ls="--", color="grey", lw=1, label=f"No skill (prevalence = {prevalence:.3f})")
    ax.set(xlabel="Recall", ylabel="Precision", ylim=(0, 1),
           title="Precision-recall curve on the hold-out test set")
    ax.legend(loc="upper right")
    ax.grid(alpha=0.3)
    return _save(fig, name)


def plot_confusion(y_true, proba, threshold: float, model: str, name: str | None = None):
    pred = (np.asarray(proba) >= threshold).astype(int)
    fig, axes = plt.subplots(1, 2, figsize=(10, 4))
    for ax, norm, title in [(axes[0], None, "Counts"), (axes[1], "true", "Normalised by true class")]:
        ConfusionMatrixDisplay.from_predictions(
            y_true, pred, display_labels=["No incident", "Incident"], normalize=norm,
            values_format=".2f" if norm else "d", cmap="Blues", ax=ax, colorbar=False)
        ax.set_title(title)
    fig.suptitle(f"{LABELS.get(model, model)}: confusion matrix at threshold {threshold:.2f}")
    fig.tight_layout()
    return _save(fig, name or f"confusion_matrix_{model}")


def plot_calibration(curves: dict, name: str = "calibration_curves"):
    fig, ax = plt.subplots(figsize=(6, 5))
    for model, (y, p) in curves.items():
        frac_pos, mean_pred = calibration_curve(y, p, n_bins=10, strategy="quantile")
        ax.plot(mean_pred, frac_pos, marker="o", color=PALETTE.get(model), label=LABELS.get(model, model))
    ax.plot([0, 1], [0, 1], ls="--", color="grey", label="Perfectly calibrated")
    ax.set(xlabel="Mean predicted probability", ylabel="Observed incident rate",
           title="Calibration (reliability) curve")
    ax.legend(loc="upper left")
    ax.grid(alpha=0.3)
    return _save(fig, name)


def plot_learning_curve(pipeline, X, y, model: str, cv_folds: int = 3, name: str | None = None):
    """Train vs validation PR AUC as the training set grows (bias/variance check)."""
    sizes, train_scores, val_scores = learning_curve(
        pipeline, X, y,
        train_sizes=np.linspace(0.1, 1.0, 5),
        cv=StratifiedKFold(cv_folds, shuffle=True, random_state=config.RANDOM_STATE),
        scoring="average_precision", n_jobs=1, shuffle=True, random_state=config.RANDOM_STATE)
    fig, ax = plt.subplots(figsize=(6, 5))
    for scores, label, color in [(train_scores, "Training", "#d9822b"), (val_scores, "Validation", "#2a78b8")]:
        mean, std = scores.mean(axis=1), scores.std(axis=1)
        ax.plot(sizes, mean, marker="o", color=color, label=label)
        ax.fill_between(sizes, mean - std, mean + std, color=color, alpha=0.15)
    ax.set(xlabel="Training examples", ylabel="Average precision (PR AUC)",
           title=f"Learning curve: {LABELS.get(model, model)}")
    ax.legend()
    ax.grid(alpha=0.3)
    return _save(fig, name or f"learning_curve_{model}")


def plot_threshold_savings(y_true, proba, chosen: float, model: str, name: str | None = None):
    sweep = threshold_sweep(y_true, proba)
    fig, ax1 = plt.subplots(figsize=(7, 4.5))
    ax1.plot(sweep["threshold"], sweep["saving_per_1000_stops_gbp"], color="#2e8b57", lw=2,
             label="Net saving per 1,000 stops (£)")
    ax1.axvline(chosen, ls="--", color="black", lw=1, label=f"Chosen threshold = {chosen:.2f}")
    ax1.axhline(0, color="grey", lw=0.8)
    ax1.set(xlabel="Decision threshold", ylabel="£ saved per 1,000 stops")
    ax2 = ax1.twinx()
    ax2.plot(sweep["threshold"], sweep["precision"], color="#2a78b8", alpha=0.7, label="Precision")
    ax2.plot(sweep["threshold"], sweep["recall"], color="#d9822b", alpha=0.7, label="Recall")
    ax2.set_ylabel("Precision / recall")
    lines = ax1.get_legend_handles_labels()[0] + ax2.get_legend_handles_labels()[0]
    labels = ax1.get_legend_handles_labels()[1] + ax2.get_legend_handles_labels()[1]
    ax1.legend(lines, labels, loc="upper right", fontsize=8)
    ax1.set_title(f"Business value vs threshold: {LABELS.get(model, model)}")
    ax1.grid(alpha=0.3)
    return _save(fig, name or f"threshold_savings_{model}")


def permutation_importance_table(pipeline, X, y, n_repeats: int = 5, sample: int = 5000) -> pd.DataFrame:
    """Permutation importance on the *raw* input columns (drop in PR AUC when a column is shuffled).

    Working on raw columns keeps the explanation in business language
    ("location", "dwell_time") instead of 186 one-hot columns.
    """
    Xs, ys = X, y
    if len(X) > sample:
        idx = X.sample(sample, random_state=config.RANDOM_STATE).index
        Xs, ys = X.loc[idx], y.loc[idx]
    result = permutation_importance(pipeline, Xs, ys, scoring="average_precision",
                                    n_repeats=n_repeats, random_state=config.RANDOM_STATE, n_jobs=1)
    return (pd.DataFrame({"feature": Xs.columns, "importance_mean": result.importances_mean,
                          "importance_std": result.importances_std})
            .sort_values("importance_mean", ascending=False).reset_index(drop=True))


def plot_importance(table: pd.DataFrame, model: str, top: int = 15, name: str | None = None):
    t = table.head(top).iloc[::-1]
    fig, ax = plt.subplots(figsize=(7, 5))
    ax.barh(t["feature"], t["importance_mean"], xerr=t["importance_std"], color=PALETTE.get(model, "#555"))
    ax.set(xlabel="Drop in average precision when shuffled", title=f"Permutation importance: {LABELS.get(model, model)}")
    ax.grid(alpha=0.3, axis="x")
    return _save(fig, name or f"permutation_importance_{model}")


# ---------------------------------------------------------------------------
# Fairness audit: performance by subgroup (Task 6i, Week 11 "evaluate by subgroup")
# ---------------------------------------------------------------------------
def subgroup_report(y_true, proba, threshold, groups) -> pd.DataFrame:
    """Per-group volume, base rate, flag rate, precision, recall and average precision.

    `threshold` can be one number (the deployed global threshold) or an array
    with one threshold per row (e.g. per-station thresholds).
    `ap_lift` = average precision / base rate: how much better than random the
    model ranks stops *within* that group (1.0 = no better than random).
    """
    y_true = np.asarray(y_true)
    proba = np.asarray(proba)
    flags = (proba >= np.asarray(threshold)).astype(int)
    df = pd.DataFrame({"group": np.asarray(groups), "y": y_true, "p": proba, "f": flags})
    rows = []
    for name, g in df.groupby("group"):
        has_both = 0 < g["y"].sum() < len(g)
        ap = average_precision_score(g["y"], g["p"]) if has_both else np.nan
        rows.append({
            "group": name, "n": len(g), "incidents": int(g["y"].sum()),
            "incident_rate": g["y"].mean(), "flag_rate": g["f"].mean(),
            "precision": precision_score(g["y"], g["f"], zero_division=0),
            "recall": recall_score(g["y"], g["f"], zero_division=0),
            "avg_precision": ap, "ap_lift": ap / g["y"].mean() if has_both else np.nan,
        })
    return pd.DataFrame(rows).sort_values("incident_rate", ascending=False).reset_index(drop=True)


def recall_floor_thresholds(y_train, oof_proba, groups, floor: float = 0.20, cap: float = 0.5) -> dict:
    """Per-group thresholds that guarantee a minimum recall, chosen on out-of-fold training predictions.

    For each group, take the highest threshold that still gives at least `floor`
    recall on that group's OOF predictions, but never go above the global
    threshold `cap` (groups already above the floor keep the global setting).
    Using OOF predictions keeps the test set untouched, as for the global threshold.
    """
    y_train, oof_proba, groups = np.asarray(y_train), np.asarray(oof_proba), np.asarray(groups)
    thresholds = {}
    for g in np.unique(groups):
        pos = oof_proba[(groups == g) & (y_train == 1)]
        chosen = cap
        for t in np.round(np.arange(0.95, 0.04, -0.01), 2):
            if len(pos) and (pos >= t).mean() >= floor:
                chosen = min(cap, float(t))
                break
        thresholds[g.item() if hasattr(g, "item") else g] = chosen
    return thresholds


def plot_subgroup_recall(before: pd.DataFrame, after: pd.DataFrame | None = None,
                         title: str = "Recall by station", labels=("Global threshold", "With recall floor"),
                         name: str = "fairness_station_recall"):
    """Dumbbell chart of recall per group, ordered by incident rate (highest risk at the top)."""
    b = before.sort_values("incident_rate")
    fig, ax = plt.subplots(figsize=(8, 0.42 * len(b) + 1.4))
    y = np.arange(len(b))
    if after is not None:
        a = after.set_index("group").loc[b["group"]]
        for yi, r0, r1 in zip(y, b["recall"], a["recall"]):
            ax.plot([r0, r1], [yi, yi], color="#b8c4d0", lw=3, zorder=1)
        ax.scatter(a["recall"], y, color="#2e8b57", s=55, zorder=3, label=labels[1])
    ax.scatter(b["recall"], y, color="#c0392b", s=55, zorder=3, label=labels[0])
    ax.set_yticks(y)
    ax.set_yticklabels([f"{g}  ({r:.0%} incidents, n={n:,})" for g, r, n in zip(b["group"], b["incident_rate"], b["n"])])
    ax.set(xlabel="Recall (share of the station's incidents flagged)", xlim=(0, 1), title=title)
    ax.axvline(0.20, ls=":", color="grey", lw=1)
    ax.legend(loc="lower right")
    ax.grid(alpha=0.3, axis="x")
    return _save(fig, name)
