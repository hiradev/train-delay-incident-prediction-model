# Generated with Claude (Anthropic) and reviewed by N.W. Hirusha Chamod.
"""One import point for model monitoring (Task 5vii).

The code lives in three focused modules:

    drift.py           reference profile, PSI and the drift report
    prediction_log.py  reading and writing logs/predictions.jsonl, operational summary
    simulation.py      synthetic storm traffic for the demo

`from tnr import monitoring` keeps working. Nothing here imports matplotlib,
so the deployed API stays small; plot_drift loads the plotting module only
when it is called.
"""

from .drift import (
    EPS,
    MONITORED_CATEGORICAL,
    MONITORED_NUMERIC,
    build_reference_profile,
    drift_report,
    load_profile,
    overall_status,
    psi,
    save_profile,
)
from .prediction_log import operational_summary
from .prediction_log import read as read_prediction_log
from .simulation import make_storm_traffic


def plot_drift(report, title: str = "Feature drift (PSI)", name: str = "monitoring_drift"):
    from .plots import plot_drift as _plot  # imported here so the API server never loads matplotlib

    return _plot(report, title=title, name=name)


__all__ = [
    "EPS", "MONITORED_CATEGORICAL", "MONITORED_NUMERIC", "build_reference_profile", "drift_report",
    "load_profile", "make_storm_traffic", "operational_summary", "overall_status", "plot_drift", "psi",
    "read_prediction_log", "save_profile",
]
