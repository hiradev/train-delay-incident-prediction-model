"""Very small model registry: versioned artefacts plus a JSON pointer (Task 4vi).

Every training run writes, per model:
    artefacts/models/tnr_<model>_v<run_id>.joblib   the fitted pipeline
    artefacts/models/tnr_<model>_v<run_id>.json     metadata (metrics, params, data hash, ...)

registry.json records every version and which one is in "production". The
API loads whatever registry.json marks as production, so promoting or rolling
back a model is a one-line change.
"""

from __future__ import annotations

import json
from pathlib import Path

import joblib

from . import config


def model_paths(model_name: str, run_id: str) -> tuple[Path, Path]:
    stem = f"tnr_{model_name}_v{run_id}"
    return config.MODELS_DIR / f"{stem}.joblib", config.MODELS_DIR / f"{stem}.json"


def save_model(pipeline, metadata: dict) -> Path:
    config.MODELS_DIR.mkdir(parents=True, exist_ok=True)
    model_file, meta_file = model_paths(metadata["model_name"], metadata["run_id"])
    joblib.dump(pipeline, model_file, compress=3)
    meta_file.write_text(json.dumps(metadata, indent=2, default=str))
    return model_file


def read_registry() -> dict:
    if config.REGISTRY_FILE.exists():
        return json.loads(config.REGISTRY_FILE.read_text())
    return {"production": None, "versions": []}


def register(metadata: dict, promote: bool) -> dict:
    registry = read_registry()
    entry = {k: metadata[k] for k in ("version", "model_name", "run_id", "created_at")}
    entry["model_file"] = model_paths(metadata["model_name"], metadata["run_id"])[0].name
    entry["cv_avg_precision"] = metadata["cv_metrics"]["avg_precision_mean"]
    registry["versions"].append(entry)
    if promote:
        registry["production"] = entry
    config.REGISTRY_FILE.write_text(json.dumps(registry, indent=2))
    return registry


def load_production_model():
    """Return (pipeline, metadata) for the model marked as production."""
    registry = read_registry()
    if not registry.get("production"):
        raise FileNotFoundError("No production model registered. Run: python -m tnr.train")
    prod = registry["production"]
    model_file, meta_file = model_paths(prod["model_name"], prod["run_id"])
    return joblib.load(model_file), json.loads(meta_file.read_text())
