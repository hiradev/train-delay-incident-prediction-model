# Generated with Claude (Anthropic) and reviewed by N.W. Hirusha Chamod.
"""Classification metrics used everywhere in the project (Task 5).

Accuracy is reported but NOT used for decisions: with 85% negatives, a model
that never predicts an incident already scores 85% accuracy. Average precision
(the area under the precision-recall curve) is the headline measure.
"""

from __future__ import annotations

import numpy as np
from sklearn.metrics import (
    accuracy_score,
    average_precision_score,
    brier_score_loss,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
)

# Metrics averaged over cross-validation folds (see tuning.cross_validate_oof)
CV_METRICS = ["accuracy", "precision", "recall", "f1", "roc_auc", "avg_precision", "brier"]


def flags(proba, threshold) -> np.ndarray:
    """Turn probabilities into 0/1 alerts: 1 when the score reaches the threshold.

    threshold is one number, or one number per row (per-station thresholds).
    """
    return (np.asarray(proba) >= threshold).astype(int)


def classification_metrics(y_true, proba, threshold: float = 0.5) -> dict:
    """Threshold-independent (ROC AUC, average precision, Brier) and threshold-dependent metrics."""
    pred = flags(proba, threshold)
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
