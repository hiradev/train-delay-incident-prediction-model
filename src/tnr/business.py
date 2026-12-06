# Generated with Claude (Anthropic) and reviewed by N.W. Hirusha Chamod.
"""Business cost model and decision threshold (Task 5v).

The brief gives one number, £250 per minute of delay. The other three are
documented assumptions in config.py:
    AVG_DELAY_MINUTES_PER_INCIDENT   minutes lost per incident
    MITIGATION_COST                  £ spent each time a stop is flagged
    MITIGATION_EFFECTIVENESS         share of the delay avoided by acting

For each decision threshold we count true and false alerts and turn them
into a net saving compared with doing nothing. The threshold with the
highest saving on out-of-fold training predictions becomes the alert level.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.metrics import confusion_matrix, precision_score, recall_score

from . import config
from .metrics import flags


def incident_cost() -> float:
    """Cost of one unmitigated incident in £ (minutes of delay x £ per minute)."""
    return config.AVG_DELAY_MINUTES_PER_INCIDENT * config.COST_PER_DELAY_MINUTE


def business_impact(y_true, proba, threshold: float) -> dict:
    """Net saving vs. doing nothing at one threshold.

    * TP (flagged and an incident happens): pay the mitigation cost, avoid
      MITIGATION_EFFECTIVENESS of the delay cost.
    * FP (flagged, nothing happens): the mitigation cost is wasted.
    * FN (missed): same cost as having no model, so zero saving.
    * TN: nothing happens, zero cost.
    """
    y_true = np.asarray(y_true)
    pred = flags(proba, threshold)
    tn, fp, fn, tp = confusion_matrix(y_true, pred, labels=[0, 1]).ravel()
    gain_per_tp = config.MITIGATION_EFFECTIVENESS * incident_cost() - config.MITIGATION_COST
    saving = tp * gain_per_tp - fp * config.MITIGATION_COST
    total_incident_cost = y_true.sum() * incident_cost()
    return {
        "threshold": float(threshold),
        "tp": int(tp), "fp": int(fp), "fn": int(fn), "tn": int(tn),
        "flag_rate": float(pred.mean()),
        "net_saving_gbp": float(saving),
        "saving_per_1000_stops_gbp": float(saving / len(y_true) * 1000),
        # guarded so a sample without incidents gives 0 instead of a division error
        "share_of_incident_cost_saved": float(saving / total_incident_cost) if total_incident_cost else 0.0,
    }


def threshold_sweep(y_true, proba, thresholds=None) -> pd.DataFrame:
    """Business impact, precision and recall for every threshold from 0.05 to 0.95."""
    thresholds = np.round(np.arange(0.05, 0.96, 0.01), 2) if thresholds is None else thresholds
    rows = []
    for t in thresholds:
        row = business_impact(y_true, proba, t)
        pred = flags(proba, t)
        row["precision"] = precision_score(y_true, pred, zero_division=0)
        row["recall"] = recall_score(y_true, pred, zero_division=0)
        rows.append(row)
    return pd.DataFrame(rows)


def best_threshold(y_true, proba) -> float:
    """Threshold that maximises net saving.

    Chosen on out-of-fold training predictions, never on the test set, so the
    test result stays an unbiased final check.
    """
    sweep = threshold_sweep(y_true, proba)
    return float(sweep.loc[sweep["net_saving_gbp"].idxmax(), "threshold"])
