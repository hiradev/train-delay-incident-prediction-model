# Generated with Claude (Anthropic) and reviewed by N.W. Hirusha Chamod.
"""Data ingestion, validation, quality analysis and cleaning (Task 1).

Functions here operate on the *raw* data frame. Anything that learns from the
data (imputation medians, winsorising limits, encoders, scalers) is NOT done
here: it lives inside the scikit-learn pipeline so it is fitted on training
folds only and cannot leak information from the test set.
"""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Literal, cast, overload

import numpy as np
import pandas as pd

from . import config


# ---------------------------------------------------------------------------
# Ingestion
# ---------------------------------------------------------------------------
def file_md5(path: Path) -> str:
    """MD5 hash of a file. Stored with every model so we know which data trained it."""
    h = hashlib.md5()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def load_raw(path: Path | str = config.DATA_RAW) -> pd.DataFrame:
    """Load the raw TNR CSV exactly as delivered (no changes)."""
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(
            f"Data file not found at {path}. Place TNR_Data.csv in data/raw/."
        )
    return pd.read_csv(path)


# ---------------------------------------------------------------------------
# Schema validation (also used by the tests and the API)
# ---------------------------------------------------------------------------
_KIND = {"object": "O", "float": "f", "int": "i", "bool": "b"}


def validate_schema(df: pd.DataFrame, require_target: bool = True) -> None:
    """Raise ValueError if expected columns are missing or have the wrong type.

    Integers are accepted where floats are expected (pandas reads whole numbers
    as int), and string columns may be object or the newer string dtype.
    """
    expected = dict(config.RAW_SCHEMA)
    if not require_target:
        expected.pop(config.TARGET)

    missing = [c for c in expected if c not in df.columns]
    if missing:
        raise ValueError(f"Missing columns: {missing}")

    wrong = []
    for col, kind in expected.items():
        dtype = df[col].dtype
        if kind == "object":
            ok = pd.api.types.is_object_dtype(dtype) or pd.api.types.is_string_dtype(dtype)
        elif kind == "float":
            ok = pd.api.types.is_numeric_dtype(dtype) and not pd.api.types.is_bool_dtype(dtype)
        elif kind == "int":
            ok = pd.api.types.is_integer_dtype(dtype)
        else:  # bool
            ok = pd.api.types.is_bool_dtype(dtype)
        if not ok:
            wrong.append((col, str(dtype), kind))
    if wrong:
        raise ValueError(f"Columns with unexpected dtypes (col, found, expected): {wrong}")


# ---------------------------------------------------------------------------
# Data overview and quality analysis (Tasks 1iii and 1iv)
# ---------------------------------------------------------------------------
def overview(df: pd.DataFrame) -> pd.DataFrame:
    """One row per column: dtype, non-null count, unique values, example value."""
    return pd.DataFrame(
        {
            "dtype": df.dtypes.astype(str),
            "non_null": df.notna().sum(),
            "n_unique": df.nunique(),
            "example": df.iloc[0],
        }
    )


def missing_report(df: pd.DataFrame) -> pd.DataFrame:
    """Count and % of missing values per feature, sorted descending."""
    out = pd.DataFrame(
        {"missing_count": df.isna().sum(), "missing_pct": (df.isna().mean() * 100).round(2)}
    )
    return out.sort_values("missing_pct", ascending=False)


def inconsistency_report(df: pd.DataFrame) -> pd.DataFrame:
    """Row-wise and column-wise consistency checks. Returns one row per check."""
    checks = []

    def add(name, mask_or_count, detail):
        count = int(mask_or_count.sum()) if hasattr(mask_or_count, "sum") else int(mask_or_count)
        checks.append({"check": name, "rows_affected": count, "detail": detail})

    add("exact duplicate rows", df.drop(columns=[config.INDEX_COLUMN], errors="ignore").duplicated(),
        "Identical rows across all columns")
    add("temp outside [temp_min, temp_max]",
        (df["temp"] < df["temp_min"] - 0.01) | (df["temp"] > df["temp_max"] + 0.01),
        "Row-wise: the observed temperature should sit within its own min/max")
    add("temp > 45 C", df["temp"] > 45, "Physically implausible for the UK (record is 40.3 C)")
    add("station names not in 3 letter CRS format",
        df["origin"].isin(config.STATION_CODE_FIXES) | df["dest"].isin(config.STATION_CODE_FIXES),
        f"Column-wise: {list(config.STATION_CODE_FIXES)} used instead of codes")
    add("origin == dest", df["origin"] == df["dest"], "A journey cannot start and end at the same station")
    add("constant column train_class", int(df["train_class"].nunique() == 1),
        "1 means the column has a single value for every row")
    add("humidity outside [0, 100]", (df["humidity"] < 0) | (df["humidity"] > 100), "Percentage bounds")
    add("clouds_all outside [0, 100]", (df["clouds_all"] < 0) | (df["clouds_all"] > 100), "Percentage bounds")
    add("negative bookings / forecasts",
        (df[["on_train_bookings", "on_train_forecast", "off_train_bookings", "off_train_forecast"]] < 0).any(axis=1),
        "Passenger counts cannot be negative")
    return pd.DataFrame(checks)


# ---------------------------------------------------------------------------
# Cleaning (Task 1v): consistency fixes and outlier handling on raw values
# ---------------------------------------------------------------------------
@overload
def clean(df: pd.DataFrame, return_log: Literal[False] = False, drop_duplicates: bool = True) -> pd.DataFrame: ...
@overload
def clean(df: pd.DataFrame, return_log: Literal[True], drop_duplicates: bool = True) -> tuple[pd.DataFrame, pd.DataFrame]: ...
def clean(df: pd.DataFrame, return_log: bool = False, drop_duplicates: bool = True):
    """Apply deterministic, row-level cleaning rules.

    These rules do not learn anything from the data, so applying them before the
    train/test split does not leak information. They are also applied by the API
    to incoming requests so training and serving see the same transformations.

    1. Drop the leftover index column.
    2. Standardise station names to 3 letter CRS codes (consistency fix).
    3. Replace corrupted temperatures (100 to 109 C, outside their own min/max)
       with the midpoint of temp_min and temp_max (outlier handling).
    4. Remove exact duplicate rows (none found, kept as a safeguard).
    5. Cast the target to int (0/1) for scikit-learn.

    The API calls this with drop_duplicates=False: when scoring, every request
    row must get its own prediction, even if two rows happen to be identical.
    """
    df = df.copy()
    log = []

    if config.INDEX_COLUMN in df.columns:
        df = df.drop(columns=[config.INDEX_COLUMN])
        log.append({"step": "drop index column", "rows_changed": 0, "detail": config.INDEX_COLUMN})

    for col in ["origin", "dest"]:
        if col in df.columns:
            mask = df[col].isin(config.STATION_CODE_FIXES)
            df[col] = df[col].replace(config.STATION_CODE_FIXES)
            log.append({"step": f"standardise station codes in {col}", "rows_changed": int(mask.to_numpy().sum()),
                        "detail": str(config.STATION_CODE_FIXES)})

    if {"temp", "temp_min", "temp_max"}.issubset(df.columns):
        bad = (df["temp"] < df["temp_min"] - 0.01) | (df["temp"] > df["temp_max"] + 0.01)
        df.loc[bad, "temp"] = ((df.loc[bad, "temp_min"] + df.loc[bad, "temp_max"]) / 2).round(2)
        log.append({"step": "fix corrupted temp", "rows_changed": int(bad.sum()),
                    "detail": "temp outside [temp_min, temp_max] set to their midpoint"})

    if drop_duplicates:
        n_before = len(df)
        df = df.drop_duplicates()
        log.append({"step": "drop duplicates", "rows_changed": n_before - len(df), "detail": "exact duplicates"})

    if config.TARGET in df.columns:
        df[config.TARGET] = df[config.TARGET].astype(int)

    df = df.reset_index(drop=True)
    return (df, pd.DataFrame(log)) if return_log else df


def split_xy(df: pd.DataFrame) -> tuple[pd.DataFrame, pd.Series]:
    """Separate features and target."""
    return df.drop(columns=[config.TARGET]), cast(pd.Series, df[config.TARGET])


def to_records(df: pd.DataFrame) -> list[dict]:
    """Rows as JSON-ready dicts (missing values become None), the format /predict expects."""
    cols = [c for c in config.INPUT_COLUMNS if c in df.columns]
    out = df[cols].astype(object)
    return [{k: (None if pd.isna(v) else v) for k, v in row.items()} for _, row in out.iterrows()]


def summary_statistics(df: pd.DataFrame):
    """Summary statistics for numeric and non-numeric features (Task 2i)."""
    numeric = df.select_dtypes(include=np.number).describe().T
    numeric["skew"] = df.select_dtypes(include=np.number).skew()
    categorical = df.select_dtypes(exclude=np.number).astype(str).describe().T
    return numeric, categorical
