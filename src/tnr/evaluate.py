# Generated with Claude (Anthropic) and reviewed by N.W. Hirusha Chamod.
"""One import point for everything evaluation related (Task 5).

The code itself lives in small, focused modules:

    metrics.py   classification metrics (precision, recall, average precision, ...)
    business.py  £ cost model and the business-optimal decision threshold
    fairness.py  performance by station and the per-station recall floor
    explain.py   permutation importance
    plots.py     every chart in the report

`from tnr import evaluate` keeps working (the notebook uses it), so
`evaluate.best_threshold(...)` and `business.best_threshold(...)` are the
same function.
"""

from .business import best_threshold, business_impact, incident_cost, threshold_sweep
from .explain import permutation_importance_table
from .fairness import recall_floor_thresholds, subgroup_report
from .metrics import classification_metrics
from .plots import (
    LABELS,
    PALETTE,
    plot_calibration,
    plot_confusion,
    plot_drift,
    plot_importance,
    plot_learning_curve,
    plot_precision_recall,
    plot_roc,
    plot_subgroup_recall,
    plot_threshold_savings,
)

__all__ = [
    "LABELS", "PALETTE", "best_threshold", "business_impact", "classification_metrics", "incident_cost",
    "permutation_importance_table", "plot_calibration", "plot_confusion", "plot_drift", "plot_importance",
    "plot_learning_curve", "plot_precision_recall", "plot_roc", "plot_subgroup_recall",
    "plot_threshold_savings", "recall_floor_thresholds", "subgroup_report", "threshold_sweep",
]
