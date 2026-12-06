# Generated with Claude (Anthropic) and reviewed by N.W. Hirusha Chamod.
"""Fairness audit: performance by station (Task 6i, Week 11 "evaluate by subgroup").

There are no personal attributes in the data, so the question is whether every
station gets similar protection from the alerts.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score, precision_score, recall_score

from .metrics import flags


def subgroup_report(y_true, proba, threshold, groups) -> pd.DataFrame:
    """Per-group volume, base rate, flag rate, precision, recall and average precision.

    `threshold` can be one number (the deployed global threshold) or an array
    with one threshold per row (e.g. per-station thresholds).
    `ap_lift` = average precision / base rate: how much better than random the
    model ranks stops *within* that group (1.0 = no better than random).
    """
    y_true = np.asarray(y_true)
    proba = np.asarray(proba)
    df = pd.DataFrame({"group": np.asarray(groups), "y": y_true, "p": proba, "f": flags(proba, np.asarray(threshold))})
    rows = []
    for name, g in df.groupby("group"):
        has_both = 0 < g["y"].sum() < len(g)  # average precision needs both classes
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
        pos = oof_proba[(groups == g) & (y_train == 1)]  # scores of this group's real incidents
        chosen = cap
        for t in np.round(np.arange(0.95, 0.04, -0.01), 2):
            if len(pos) and (pos >= t).mean() >= floor:
                chosen = min(cap, float(t))
                break
        thresholds[g.item() if hasattr(g, "item") else g] = chosen
    return thresholds
