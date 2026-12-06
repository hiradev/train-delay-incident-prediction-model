# Generated with Claude (Anthropic) and reviewed by N.W. Hirusha Chamod.
"""The loaded production model and everything the routes need from it.

One ModelService object (`service`, at the bottom) is created when the
module is imported and filled in by `service.load()` when the API starts.
The routes only talk to this object, so the scoring logic is in one place:

    records_to_frame  validated JSON records -> the raw-data table, cleaned like in training
    score             cleaned table -> incident probabilities
    predict           score + risk band + write to the prediction log (used by /predict)
"""

from __future__ import annotations

import json
import os
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from tnr import config, data, drift, prediction_log, registry

from .schemas import Prediction, PredictResponse, StopRecord

INSIGHTS_FILE = config.ARTEFACTS_DIR / "insights.json"
PROFILE_FILE = config.MODELS_DIR / "reference_profile.json"


def prediction_log_path() -> Path:
    """Where predictions are logged. Overridable so the tests write to a temporary file."""
    return Path(os.environ.get("TNR_PREDICTION_LOG", config.PREDICTION_LOG))


def risk_band(p: float, threshold: float) -> tuple[str, str]:
    """Turn a probability into a band and an action for station control."""
    if p >= threshold:
        return "HIGH", "Flag to station control: add platform staff / manage boarding for this stop"
    if p >= 0.6 * threshold:
        return "MEDIUM", "Monitor: no extra resource, review if conditions worsen"
    return "LOW", "No action"


def records_to_frame(records: list[StopRecord] | list[dict]) -> pd.DataFrame:
    """Convert records to the raw-data format and apply the training-time cleaning rules.

    drop_duplicates=False: every request row must get its own prediction, even
    if two rows are identical (dropping one would shift every later answer).
    """
    rows = [r.model_dump() if isinstance(r, StopRecord) else dict(r) for r in records]
    df = pd.DataFrame(rows)
    for col, kind in config.RAW_SCHEMA.items():
        if col in df and kind == "float":
            df[col] = df[col].astype(float)  # None (e.g. a missing dwell time) becomes NaN
    data.validate_schema(df, require_target=False)
    return data.clean(df, drop_duplicates=False)


class ModelService:
    def __init__(self):
        self.pipeline = None
        self.metadata: dict = {}
        self.threshold: float = 0.5
        self.profile: dict | None = None
        self.insights: dict | None = None
        self._holdout: pd.DataFrame | None = None

    # ------------------------------------------------------------------ loading
    def load(self):
        """Load the production model, its monitoring profile and the web app's chart data."""
        self.pipeline, self.metadata = registry.load_production_model()
        self.threshold = float(self.metadata["decision_threshold"])
        self.profile = drift.load_profile(PROFILE_FILE)
        self.insights = json.loads(INSIGHTS_FILE.read_text()) if INSIGHTS_FILE.exists() else None

    @property
    def model(self):
        """The fitted pipeline. Fails clearly if used before load() (i.e. outside the running API)."""
        if self.pipeline is None:
            raise RuntimeError("Model not loaded: start the API with uvicorn api.app:app")
        return self.pipeline

    @property
    def reference_profile(self) -> dict:
        """Training-time distributions the drift checks compare against."""
        if self.profile is None:
            raise RuntimeError("Reference profile not loaded: start the API with uvicorn api.app:app")
        return self.profile

    @property
    def version(self) -> str:
        return self.metadata["version"]

    def holdout(self) -> pd.DataFrame:
        """Unseen test stops, read once, used to replay demo traffic."""
        if self._holdout is None:
            self._holdout = pd.read_csv(config.EXPERIMENTS_DIR / "holdout_test_set.csv")
        return self._holdout

    # ------------------------------------------------------------------ scoring
    def score(self, frame: pd.DataFrame) -> list[float]:
        """Incident probabilities for an already prepared (cleaned) table."""
        return [float(p) for p in self.model.predict_proba(frame)[:, 1]]

    def predict(self, records: list[StopRecord]) -> PredictResponse:
        """Score records, attach risk band and action, and log every prediction for monitoring."""
        start = time.perf_counter()
        probabilities = self.score(records_to_frame(records))
        latency_ms = (time.perf_counter() - start) * 1000 / len(probabilities)

        now = datetime.now(timezone.utc).isoformat(timespec="seconds")
        predictions, log_entries = [], []
        for record, p in zip(records, probabilities, strict=True):
            band, action = risk_band(p, self.threshold)
            # the decision uses the exact score; only the reported number is rounded
            pred = Prediction(request_id=uuid.uuid4().hex[:12], probability=round(p, 4),
                              prediction=int(p >= self.threshold), risk_band=band, recommended_action=action)
            predictions.append(pred)
            log_entries.append({
                "request_id": pred.request_id, "timestamp": now, "model_version": self.version,
                "probability": pred.probability, "prediction": pred.prediction,
                "latency_ms": round(latency_ms, 3), "input": record.model_dump(),
            })
        prediction_log.append(prediction_log_path(), log_entries)
        return PredictResponse(model_version=self.version, decision_threshold=self.threshold,
                               predictions=predictions)


service = ModelService()
