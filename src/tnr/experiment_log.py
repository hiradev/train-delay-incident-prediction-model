# Generated with Claude (Anthropic) and reviewed by N.W. Hirusha Chamod.
"""Experiment tracking (Task 4vi).

Every training run appends one record per model to two files in
artefacts/experiments/:
    experiment_log.jsonl   the full record, one JSON object per line
    experiment_log.csv     the same record flattened into columns, for Excel
"""

from __future__ import annotations

import json

import pandas as pd

from . import config

JSONL_FILE = "experiment_log.jsonl"
CSV_FILE = "experiment_log.csv"


def space_to_text(space: dict) -> dict:
    """Make a search space JSON serialisable (scipy distributions become text)."""
    out = {}
    for k, v in space.items():
        if hasattr(v, "dist"):
            out[k] = f"{v.dist.name}{tuple(v.args)}"
        else:
            out[k] = [str(x) if x is None else x for x in v]
    return out


def append(record: dict):
    """Add one model's results to both log files."""
    config.EXPERIMENTS_DIR.mkdir(parents=True, exist_ok=True)
    with open(config.EXPERIMENTS_DIR / JSONL_FILE, "a") as f:
        f.write(json.dumps(record, default=str) + "\n")

    flat = {k: v for k, v in record.items() if not isinstance(v, (dict, list))}
    flat.update({f"cv_{k}": v for k, v in record["cv_metrics"].items()})
    flat.update({f"test_{k}": v for k, v in record["test_metrics"].items()})
    flat["best_params"] = json.dumps(record["best_params"], default=str)
    csv_path = config.EXPERIMENTS_DIR / CSV_FILE
    pd.DataFrame([flat]).to_csv(csv_path, mode="a", header=not csv_path.exists(), index=False)


def read() -> pd.DataFrame:
    """The experiment log as a table (empty if nothing has been trained yet)."""
    path = config.EXPERIMENTS_DIR / CSV_FILE
    return pd.read_csv(path) if path.exists() else pd.DataFrame()
