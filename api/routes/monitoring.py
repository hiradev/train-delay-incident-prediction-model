# Generated with Claude (Anthropic) and reviewed by N.W. Hirusha Chamod.
"""Monitoring endpoints (Task 5vii): operational health and data drift."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query

from tnr import drift, prediction_log

from ..service import prediction_log_path, service

router = APIRouter(prefix="/monitoring", tags=["monitoring"])

MIN_WINDOW = 50  # PSI on fewer rows is too noisy to mean anything


@router.get("/summary")
def summary():
    """Request volume, latency and score statistics compared with training."""
    log = prediction_log.read(prediction_log_path())
    return prediction_log.operational_summary(log, service.reference_profile)


@router.get("/drift")
def drift_report(last_n: int = Query(1000, ge=MIN_WINDOW, le=100000)):
    """PSI of the most recent requests against the training data, per input and for the score."""
    log = prediction_log.read(prediction_log_path())
    if len(log) < MIN_WINDOW:
        raise HTTPException(status_code=400, detail=f"Need at least {MIN_WINDOW} logged predictions to measure drift")
    recent = log.tail(last_n)
    report = drift.drift_report(service.reference_profile, recent, recent["probability"])
    return {
        "window_size": int(len(recent)),
        "overall_status": drift.overall_status(report),
        # missing-rate columns only apply to numeric features: send None instead of NaN (not valid JSON)
        "features": report.round(4).astype(object).where(report.notna(), None).to_dict(orient="records"),
    }
