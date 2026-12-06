# Generated with Claude (Anthropic) and reviewed by N.W. Hirusha Chamod.
"""Synthetic "storm" traffic for the monitoring demo (Task 5vii).

Used by scripts/simulate_traffic.py and the web app's "Send storm stops"
button to show that the drift checks fire when the world changes.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from . import config

LOAD_COLUMNS = ["on_train_bookings", "on_train_forecast", "off_train_bookings", "off_train_forecast"]


def make_storm_traffic(df: pd.DataFrame, seed: int | None = config.RANDOM_STATE) -> pd.DataFrame:
    """Mimic a storm on a busy event day.

    * passenger numbers +80% (covariate shift in the load inputs)
    * heavy rain or thunderstorms on 60% of stops, and stronger wind
    * a broken dwell-time feed: 30% of values missing (a data quality fault)
    """
    rng = np.random.default_rng(seed)
    d = df.copy()
    for col in LOAD_COLUMNS:
        d[col] = (d[col] * 1.8).round(2)
    storm = rng.random(len(d)) < 0.6
    d.loc[storm, "weather_main"] = rng.choice(["Rain", "Thunderstorm"], storm.sum())
    d.loc[storm, "rain_1h"] = d.loc[storm, "rain_1h"] + rng.uniform(2, 8, storm.sum()).round(2)
    d["wind_speed"] = (d["wind_speed"] + 6).round(2)
    d.loc[rng.random(len(d)) < 0.3, "dwell_time"] = np.nan
    return d
