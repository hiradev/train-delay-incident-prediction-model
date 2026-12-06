"""FastAPI service for the deployed TNR incident model (Tasks 5vi and 5vii).

Start it from the project root:
    uvicorn api.app:app --reload
Then open http://127.0.0.1:8000/docs for the interactive Swagger UI.

Endpoints
    GET  /health                 liveness check and loaded model version
    GET  /model-info             metrics, threshold and assumptions of the live model
    POST /predict                score one or more station stops
    GET  /monitoring/summary     request volume, latency and score statistics
    GET  /monitoring/drift       PSI drift report of recent requests vs training data
    GET  /insights               precomputed chart data for the web app
    POST /what-if                how the score moves when one input changes (not logged)
    POST /demo/traffic           replay hold-out stops (normal or storm) through /predict
    POST /demo/reset             clear the prediction log

The web app in web/ is served at / (and the Swagger UI stays at /docs).

Every prediction is appended to logs/predictions.jsonl (inputs, score,
decision, latency, model version), which is what the monitoring endpoints and
scripts/simulate_traffic.py read.
"""

from __future__ import annotations

import json
import os
import sys
import time
import uuid
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal, Optional

import numpy as np
import pandas as pd
from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

# Make "src" importable when the package has not been pip installed
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from tnr import config, data, monitoring, registry  # noqa: E402

WEB_DIR = Path(__file__).resolve().parents[1] / "web"
INSIGHTS_FILE = config.ARTEFACTS_DIR / "insights.json"

MONTHS = Literal["January", "February", "March", "April", "May", "June", "July",
                 "August", "September", "October", "November", "December"]
DAYS = Literal["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
PARTS_OF_DAY = Literal["Early Morning", "Morning", "Noon", "Evening", "Night", "Late Night"]


class StopRecord(BaseModel):
    """One train calling at one station: the same columns as the raw CSV (minus the target).

    Field constraints act as the input schema check at serving time: an
    out-of-range humidity or an unknown month is rejected with HTTP 422
    instead of silently producing a nonsense prediction.
    """

    origin: str = Field(..., min_length=2, examples=["KGX"])
    dest: str = Field(..., min_length=2, examples=["EDB"])
    location: str = Field(..., min_length=2, examples=["YRK"])
    dwell_time: Optional[float] = Field(None, ge=0, le=120, description="Minutes; may be missing")
    on_train_bookings: float = Field(..., ge=0)
    on_train_forecast: float = Field(..., ge=0)
    off_train_bookings: float = Field(..., ge=0)
    off_train_forecast: float = Field(..., ge=0)
    temp: float = Field(..., ge=-40, le=120)
    feels_like: float = Field(..., ge=-50, le=60)
    temp_min: float = Field(..., ge=-40, le=60)
    temp_max: float = Field(..., ge=-40, le=60)
    pressure: float = Field(..., ge=900, le=1100)
    humidity: float = Field(..., ge=0, le=100)
    wind_speed: float = Field(..., ge=0, le=80)
    rain_1h: float = Field(0.0, ge=0)
    snow_1h: float = Field(0.0, ge=0)
    clouds_all: float = Field(..., ge=0, le=100)
    weather_main: str = Field(..., examples=["Rain"])
    year: int = Field(..., ge=2000, le=2100)
    month: MONTHS
    day: DAYS
    location_hour: int = Field(..., ge=0, le=23)
    location_part_of_day: PARTS_OF_DAY
    origin_part_of_day: PARTS_OF_DAY
    dest_part_of_day: PARTS_OF_DAY
    train_route_id: str = Field(..., examples=["E"])
    train_service: int = Field(..., ge=0)
    train_class: str = "Azuma"
    train_amplitude_record: float = 0.0

    model_config = {
        "json_schema_extra": {
            "examples": [{
                "origin": "KGX", "dest": "EDB", "location": "YRK", "dwell_time": 2.0,
                "on_train_bookings": 120.0, "on_train_forecast": 165.0,
                "off_train_bookings": 40.0, "off_train_forecast": 52.0,
                "temp": 6.5, "feels_like": 3.1, "temp_min": 5.9, "temp_max": 7.2,
                "pressure": 1002.0, "humidity": 91.0, "wind_speed": 7.4, "rain_1h": 1.2,
                "snow_1h": 0.0, "clouds_all": 100.0, "weather_main": "Rain", "year": 2024,
                "month": "November", "day": "Friday", "location_hour": 17,
                "location_part_of_day": "Evening", "origin_part_of_day": "Noon",
                "dest_part_of_day": "Night", "train_route_id": "E", "train_service": 23,
                "train_class": "Azuma", "train_amplitude_record": 0.0,
            }]
        }
    }


class PredictRequest(BaseModel):
    records: list[StopRecord] = Field(..., min_length=1, max_length=5000)


class Prediction(BaseModel):
    request_id: str
    probability: float
    prediction: int
    risk_band: str
    recommended_action: str


class PredictResponse(BaseModel):
    model_version: str
    decision_threshold: float
    predictions: list[Prediction]


STATE: dict = {}


def prediction_log_path() -> Path:
    # Overridable so the tests write to a temporary file instead of the real log
    return Path(os.environ.get("TNR_PREDICTION_LOG", config.PREDICTION_LOG))


def load_model():
    pipeline, metadata = registry.load_production_model()
    STATE.update(
        pipeline=pipeline,
        metadata=metadata,
        threshold=float(metadata["decision_threshold"]),
        profile=monitoring.load_profile(config.MODELS_DIR / "reference_profile.json"),
        insights=json.loads(INSIGHTS_FILE.read_text()) if INSIGHTS_FILE.exists() else None,
    )


@asynccontextmanager
async def lifespan(app: FastAPI):
    load_model()
    yield


app = FastAPI(
    title="TNR Incident Risk API",
    description="Predicts the probability of an avoidable incident when a train calls at a station.",
    version="1.0.0",
    lifespan=lifespan,
)


def records_to_frame(records: list[StopRecord]) -> pd.DataFrame:
    """Convert validated records to the raw-data format and apply the training-time cleaning rules."""
    df = pd.DataFrame([r.model_dump() for r in records])
    for col, kind in config.RAW_SCHEMA.items():
        if col in df and kind == "float":
            df[col] = pd.to_numeric(df[col], errors="coerce").astype(float)
    data.validate_schema(df, require_target=False)
    return data.clean(df)


def risk_band(p: float, threshold: float) -> tuple[str, str]:
    if p >= threshold:
        return "HIGH", "Flag to station control: add platform staff / manage boarding for this stop"
    if p >= 0.6 * threshold:
        return "MEDIUM", "Monitor: no extra resource, review if conditions worsen"
    return "LOW", "No action"


@app.get("/", include_in_schema=False)
def root():
    """The web app if it is present, otherwise a pointer to the API docs."""
    index = WEB_DIR / "index.html"
    if index.exists():
        return FileResponse(index)
    return {"service": "TNR Incident Risk API", "docs": "/docs"}


@app.get("/api")
def api_root():
    return {"service": "TNR Incident Risk API", "docs": "/docs"}


@app.get("/health")
def health():
    return {"status": "ok", "model_version": STATE["metadata"]["version"]}


@app.get("/model-info")
def model_info():
    m = STATE["metadata"]
    return {k: m[k] for k in ("version", "model_name", "created_at", "best_params", "decision_threshold",
                              "cv_metrics", "test_metrics", "business_test", "business_assumptions",
                              "data_md5", "sklearn")}


@app.get("/insights")
def insights():
    """Chart data precomputed by scripts/build_insights.py (stations, trends, threshold curve...)."""
    if STATE.get("insights") is None:
        raise HTTPException(status_code=404, detail="Run python scripts/build_insights.py first")
    return STATE["insights"]


@app.post("/predict", response_model=PredictResponse)
def predict(request: PredictRequest):
    start = time.perf_counter()
    try:
        X = records_to_frame(request.records)
        proba = STATE["pipeline"].predict_proba(X)[:, 1]
    except Exception as exc:  # surface pipeline errors as a clean HTTP error
        raise HTTPException(status_code=400, detail=f"Could not score request: {exc}") from exc
    latency_ms = (time.perf_counter() - start) * 1000 / len(proba)

    threshold = STATE["threshold"]
    version = STATE["metadata"]["version"]
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    out = []
    log_path = prediction_log_path()
    log_path.parent.mkdir(parents=True, exist_ok=True)
    with open(log_path, "a") as log:
        for record, p in zip(request.records, proba):
            band, action = risk_band(float(p), threshold)
            pred = Prediction(request_id=uuid.uuid4().hex[:12], probability=round(float(p), 4),
                              prediction=int(p >= threshold), risk_band=band, recommended_action=action)
            out.append(pred)
            log.write(json.dumps({
                "request_id": pred.request_id, "timestamp": now, "model_version": version,
                "probability": pred.probability, "prediction": pred.prediction,
                "latency_ms": round(latency_ms, 3), "input": record.model_dump(),
            }) + "\n")
    return PredictResponse(model_version=version, decision_threshold=threshold, predictions=out)


@app.get("/monitoring/summary")
def monitoring_summary():
    log = monitoring.read_prediction_log(prediction_log_path())
    return monitoring.operational_summary(log, STATE["profile"])


@app.get("/monitoring/drift")
def monitoring_drift(last_n: int = Query(1000, ge=50, le=100000)):
    log = monitoring.read_prediction_log(prediction_log_path())
    if len(log) < 50:
        raise HTTPException(status_code=400, detail="Need at least 50 logged predictions to measure drift")
    recent = log.tail(last_n)
    report = monitoring.drift_report(STATE["profile"], recent, recent["probability"])
    return {
        "window_size": int(len(recent)),
        "overall_status": ("ALERT" if (report["status"] == "ALERT").any()
                           else "WARNING" if (report["status"] == "WARNING").any() else "OK"),
        # missing-rate columns only apply to numeric features: send None instead of NaN (not valid JSON)
        "features": report.round(4).astype(object).where(report.notna(), None).to_dict(orient="records"),
    }


# ---------------------------------------------------------------------------
# What-if analysis for the web app: vary one input, keep the rest, rescore.
# These calls are exploratory, so they are NOT written to the prediction log
# (otherwise they would distort the drift monitoring).
# ---------------------------------------------------------------------------
STATIONS = ["KGX", "PBO", "GRA", "NNG", "RET", "DON", "WKF", "LDS", "YRK", "DAR", "DHM", "NCL", "BWK", "EDB"]
LOAD_COLS = ["on_train_bookings", "on_train_forecast", "off_train_bookings", "off_train_forecast"]


def part_of_day(hour: int) -> str:
    for start, name in [(20, "Night"), (16, "Evening"), (12, "Noon"), (8, "Morning"), (4, "Early Morning")]:
        if hour >= start:
            return name
    return "Late Night"


class WhatIfRequest(BaseModel):
    record: StopRecord


def _score(df: pd.DataFrame) -> list[float]:
    return [round(float(p), 4) for p in STATE["pipeline"].predict_proba(data.clean(df))[:, 1]]


@app.post("/what-if")
def what_if(request: WhatIfRequest):
    base = request.record.model_dump()
    frame = pd.DataFrame([base])
    for col, kind in config.RAW_SCHEMA.items():
        if col in frame and kind == "float":
            frame[col] = pd.to_numeric(frame[col], errors="coerce").astype(float)
    current = _score(frame)[0]

    # 1) Passenger load: scale all four booking/forecast columns together
    factors = np.round(np.linspace(0.2, 3.0, 29), 2)
    load = pd.concat([frame] * len(factors), ignore_index=True)
    for col in LOAD_COLS:
        load[col] = (frame[col].iloc[0] * factors).round(2)
    base_load = float(frame["on_train_forecast"].iloc[0] + frame["off_train_forecast"].iloc[0])

    # 2) Dwell time in minutes
    dwell_values = np.round(np.arange(0.5, 15.01, 0.5), 1)
    dwell = pd.concat([frame] * len(dwell_values), ignore_index=True)
    dwell["dwell_time"] = dwell_values

    # 3) Hour of day (part of day follows the hour, as in the raw data)
    hours = np.arange(24)
    hour = pd.concat([frame] * 24, ignore_index=True)
    hour["location_hour"] = hours
    hour["location_part_of_day"] = [part_of_day(h) for h in hours]

    # 4) Same stop at every station
    station = pd.concat([frame] * len(STATIONS), ignore_index=True)
    station["location"] = STATIONS

    p_load, p_dwell, p_hour, p_station = (_score(d) for d in (load, dwell, hour, station))
    return {
        "probability": current,
        "threshold": STATE["threshold"],
        "load": [{"x": round(base_load * f, 1), "factor": float(f), "p": p} for f, p in zip(factors, p_load)],
        "dwell": [{"x": float(v), "p": p} for v, p in zip(dwell_values, p_dwell)],
        "hour": [{"x": int(h), "p": p} for h, p in zip(hours, p_hour)],
        "station": [{"x": s, "p": p} for s, p in zip(STATIONS, p_station)],
        "current": {"load": round(base_load, 1), "dwell": base["dwell_time"],
                    "hour": base["location_hour"], "station": base["location"]},
    }


# ---------------------------------------------------------------------------
# Demo traffic: replays unseen hold-out stops through /predict so the
# monitoring panel has something to show on a fresh deployment.
# ---------------------------------------------------------------------------
@app.post("/demo/traffic")
def demo_traffic(scenario: Literal["normal", "storm"] = "normal", n: int = Query(300, ge=50, le=1000)):
    if "holdout" not in STATE:
        STATE["holdout"] = pd.read_csv(config.EXPERIMENTS_DIR / "holdout_test_set.csv")
    rows = STATE["holdout"].sample(n)
    if scenario == "storm":
        rows = monitoring.make_storm_traffic(rows)
    recs = rows[config.INPUT_COLUMNS].astype(object).where(rows[config.INPUT_COLUMNS].notna(), None)
    result = predict(PredictRequest(records=[StopRecord(**r) for r in recs.to_dict(orient="records")]))
    probs = [p.probability for p in result.predictions]
    return {"scenario": scenario, "n": n, "mean_score": round(float(np.mean(probs)), 4),
            "flag_rate": round(float(np.mean([p.prediction for p in result.predictions])), 4)}


@app.post("/demo/reset")
def demo_reset():
    path = prediction_log_path()
    if path.exists():
        path.unlink()
    return {"status": "cleared"}


# Static assets for the web app (CSS, JS). Mounted last so API routes win.
if WEB_DIR.exists():
    app.mount("/static", StaticFiles(directory=WEB_DIR), name="static")
