# Generated with Claude (Anthropic) and reviewed by N.W. Hirusha Chamod.
"""What-if analysis for the web app: change one input, keep the rest, rescore.

For one stop we build four small grids (passenger load, dwell time, hour of
day, station), score every row, and return the curves the web app draws.
These calls are exploratory, so they are NOT written to the prediction log
(otherwise they would distort the drift monitoring).
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from tnr.simulation import LOAD_COLUMNS

from .schemas import StopRecord
from .service import ModelService, records_to_frame

# East Coast Main Line order (London to Edinburgh), then the Leeds branch
STATIONS = ["KGX", "PBO", "GRA", "NNG", "RET", "DON", "WKF", "LDS", "YRK", "DAR", "DHM", "NCL", "BWK", "EDB"]


def part_of_day(hour: int) -> str:
    """Same hour bands as the raw data's location_part_of_day column."""
    for start, name in [(20, "Night"), (16, "Evening"), (12, "Noon"), (8, "Morning"), (4, "Early Morning")]:
        if hour >= start:
            return name
    return "Late Night"


def _repeat(base: pd.DataFrame, n: int) -> pd.DataFrame:
    """n copies of the one-row base stop, ready to have one column varied."""
    return pd.concat([base] * n, ignore_index=True)


def what_if(service: ModelService, record: StopRecord) -> dict:
    base = records_to_frame([record])
    current = service.score(base)[0]

    # 1) Passenger load: scale all four booking/forecast columns together
    factors = np.round(np.linspace(0.2, 3.0, 29), 2)
    load = _repeat(base, len(factors))
    for col in LOAD_COLUMNS:
        load[col] = (base[col].iloc[0] * factors).round(2)
    base_load = float(base["on_train_forecast"].iloc[0] + base["off_train_forecast"].iloc[0])

    # 2) Dwell time in minutes
    dwell_values = np.round(np.arange(0.5, 15.01, 0.5), 1)
    dwell = _repeat(base, len(dwell_values))
    dwell["dwell_time"] = dwell_values

    # 3) Hour of day (part of day follows the hour, as in the raw data)
    hours = np.arange(24)
    hour = _repeat(base, 24)
    hour["location_hour"] = hours
    hour["location_part_of_day"] = [part_of_day(int(h)) for h in hours]

    # 4) The same stop at every station
    station = _repeat(base, len(STATIONS))
    station["location"] = STATIONS

    p_load, p_dwell, p_hour, p_station = ([round(p, 4) for p in service.score(grid)]
                                          for grid in (load, dwell, hour, station))
    return {
        "probability": round(current, 4),
        "threshold": service.threshold,
        "load": [{"x": round(base_load * f, 1), "factor": float(f), "p": p} for f, p in zip(factors, p_load)],
        "dwell": [{"x": float(v), "p": p} for v, p in zip(dwell_values, p_dwell)],
        "hour": [{"x": int(h), "p": p} for h, p in zip(hours, p_hour)],
        "station": [{"x": s, "p": p} for s, p in zip(STATIONS, p_station)],
        "current": {"load": round(base_load, 1), "dwell": record.dwell_time,
                    "hour": record.location_hour, "station": record.location},
    }
