# Generated with Claude (Anthropic) and reviewed by N.W. Hirusha Chamod.
"""Model explanation: which inputs matter (Task 5iv).

Permutation importance shuffles one raw input column at a time and measures
how much average precision drops. Working on the raw columns keeps the
explanation in business language ("location", "dwell_time") instead of 187
one-hot encoded columns.
"""

from __future__ import annotations

import pandas as pd
from sklearn.inspection import permutation_importance

from . import config


def permutation_importance_table(pipeline, X, y, n_repeats: int = 5, sample: int = 5000) -> pd.DataFrame:
    """Drop in average precision when each raw input column is shuffled, largest first."""
    Xs, ys = X, y
    if len(X) > sample:  # a random sample keeps this fast without changing the ranking much
        idx = X.sample(sample, random_state=config.RANDOM_STATE).index
        Xs, ys = X.loc[idx], y.loc[idx]
    result = permutation_importance(pipeline, Xs, ys, scoring="average_precision",
                                    n_repeats=n_repeats, random_state=config.RANDOM_STATE, n_jobs=1)
    return (pd.DataFrame({"feature": Xs.columns, "importance_mean": result.importances_mean,
                          "importance_std": result.importances_std})
            .sort_values("importance_mean", ascending=False).reset_index(drop=True))
