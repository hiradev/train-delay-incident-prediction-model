# Generated with Claude (Anthropic) and reviewed by N.W. Hirusha Chamod.
"""Very small model registry: versioned artefacts plus a JSON pointer (Task 4vi).

Every training run writes, per model:
    artefacts/models/tnr_<model>_v<run_id>.joblib   the fitted pipeline
    artefacts/models/tnr_<model>_v<run_id>.json     metadata (metrics, params, data hash, ...)

registry.json records every version and which one is in "production". The
API loads whatever registry.json marks as production, so promoting or rolling
back a model is one command (then restart the API):

    python -m tnr.registry list
    python -m tnr.registry promote random_forest_v20261113_214534
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import joblib

from . import config


def model_paths(model_name: str, run_id: str) -> tuple[Path, Path]:
    """Where a model version's pipeline (.joblib) and metadata (.json) live."""
    stem = f"tnr_{model_name}_v{run_id}"
    return config.MODELS_DIR / f"{stem}.joblib", config.MODELS_DIR / f"{stem}.json"


def save_model(pipeline, metadata: dict) -> Path:
    """Write the fitted pipeline and its metadata side by side."""
    config.MODELS_DIR.mkdir(parents=True, exist_ok=True)
    model_file, meta_file = model_paths(metadata["model_name"], metadata["run_id"])
    joblib.dump(pipeline, model_file, compress=3)
    meta_file.write_text(json.dumps(metadata, indent=2, default=str))
    return model_file


def read_registry() -> dict:
    if config.REGISTRY_FILE.exists():
        return json.loads(config.REGISTRY_FILE.read_text())
    return {"production": None, "versions": []}


def _write_registry(registry: dict):
    config.MODELS_DIR.mkdir(parents=True, exist_ok=True)
    config.REGISTRY_FILE.write_text(json.dumps(registry, indent=2))


def register(metadata: dict, promote: bool) -> dict:
    """Add a saved model to the version list, and optionally make it the production model."""
    registry = read_registry()
    entry = {k: metadata[k] for k in ("version", "model_name", "run_id", "created_at")}
    entry["model_file"] = model_paths(metadata["model_name"], metadata["run_id"])[0].name
    entry["cv_avg_precision"] = metadata["cv_metrics"]["avg_precision_mean"]
    registry["versions"].append(entry)
    if promote:
        registry["production"] = entry
    _write_registry(registry)
    return registry


def promote(version: str) -> dict:
    """Point production at an existing version (used for promotion and rollback)."""
    registry = read_registry()
    match = [v for v in registry["versions"] if v["version"] == version]
    if not match:
        known = ", ".join(v["version"] for v in registry["versions"]) or "none"
        raise ValueError(f"Unknown version {version!r}. Known versions: {known}")
    model_file, _ = model_paths(match[-1]["model_name"], match[-1]["run_id"])
    if not model_file.exists():
        raise FileNotFoundError(f"{model_file.name} is listed in the registry but missing on disk")
    registry["production"] = match[-1]
    _write_registry(registry)
    return registry


def load_production_model():
    """Return (pipeline, metadata) for the model marked as production."""
    registry = read_registry()
    if not registry.get("production"):
        raise FileNotFoundError("No production model registered. Run: python -m tnr.train")
    prod = registry["production"]
    model_file, meta_file = model_paths(prod["model_name"], prod["run_id"])
    return joblib.load(model_file), json.loads(meta_file.read_text())


def main():
    parser = argparse.ArgumentParser(description="List model versions or change the production model")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("list", help="show every registered version")
    p = sub.add_parser("promote", help="make a version the production model (also used to roll back)")
    p.add_argument("version", help="e.g. random_forest_v20261113_214534")
    args = parser.parse_args()

    if args.command == "promote":
        try:
            promote(args.version)
        except (ValueError, FileNotFoundError) as exc:
            parser.error(str(exc))
        print(f"Production model is now {args.version}. Restart the API to load it.")
    registry = read_registry()
    prod = (registry.get("production") or {}).get("version")
    seen = set()
    for v in registry["versions"]:
        if v["version"] in seen:
            continue
        seen.add(v["version"])
        mark = "*" if v["version"] == prod else " "
        print(f"{mark} {v['version']:<45} CV average precision {v['cv_avg_precision']:.4f}")
    print("* = production")


if __name__ == "__main__":
    main()
