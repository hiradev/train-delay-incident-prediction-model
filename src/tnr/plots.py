# Generated with Claude (Anthropic) and reviewed by N.W. Hirusha Chamod.
"""Every chart in the report (Tasks 5iii and 6i), in one place.

Each function draws one matplotlib figure, saves it as a PNG in
reports/figures (so it can go straight into the report) and returns it.
The API never imports this module, so the deployed server does not need
matplotlib.
"""

from __future__ import annotations

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.calibration import calibration_curve
from sklearn.metrics import (
    ConfusionMatrixDisplay,
    average_precision_score,
    precision_recall_curve,
    roc_auc_score,
    roc_curve,
)
from sklearn.model_selection import StratifiedKFold, learning_curve

from . import config
from .business import threshold_sweep
from .metrics import flags

PALETTE = {"logistic_regression": "#2a78b8", "random_forest": "#d9822b", "baseline": "#8a8a8a"}
LABELS = {"logistic_regression": "Logistic Regression", "random_forest": "Random Forest",
          "baseline": "Majority-class baseline"}


def _save(fig, name: str):
    config.FIGURES_DIR.mkdir(parents=True, exist_ok=True)
    fig.savefig(config.FIGURES_DIR / f"{name}.png", dpi=150, bbox_inches="tight")
    return fig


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
    pred = flags(proba, threshold)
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


def plot_importance(table: pd.DataFrame, model: str, top: int = 15, name: str | None = None):
    t = table.head(top).iloc[::-1]
    fig, ax = plt.subplots(figsize=(7, 5))
    ax.barh(t["feature"], t["importance_mean"], xerr=t["importance_std"], color=PALETTE.get(model, "#555"))
    ax.set(xlabel="Drop in average precision when shuffled", title=f"Permutation importance: {LABELS.get(model, model)}")
    ax.grid(alpha=0.3, axis="x")
    return _save(fig, name or f"permutation_importance_{model}")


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


def plot_drift(report: pd.DataFrame, title: str = "Feature drift (PSI)", name: str = "monitoring_drift"):
    """Horizontal bars of PSI per input, coloured by status (used by scripts/simulate_traffic.py)."""
    colors = report["status"].map({"OK": "#2e8b57", "WARNING": "#e0a800", "ALERT": "#c0392b"})
    fig, ax = plt.subplots(figsize=(7, 5))
    ax.barh(report["feature"][::-1], report["psi"][::-1], color=colors[::-1])
    ax.axvline(config.PSI_WARNING, ls="--", color="#e0a800", label=f"Warning ({config.PSI_WARNING})")
    ax.axvline(config.PSI_ALERT, ls="--", color="#c0392b", label=f"Alert ({config.PSI_ALERT})")
    ax.set(xlabel="Population Stability Index", title=title)
    ax.legend(loc="lower right")
    ax.grid(alpha=0.3, axis="x")
    return _save(fig, name)
