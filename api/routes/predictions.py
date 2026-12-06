# Generated with Claude (Anthropic) and reviewed by N.W. Hirusha Chamod.
"""The core service: health check, model details and predictions."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException

from ..schemas import PredictRequest, PredictResponse
from ..service import service

router = APIRouter(tags=["predictions"])


@router.get("/health")
def health():
    """Liveness check and the version of the loaded model."""
    return {"status": "ok", "model_version": service.version}


@router.get("/model-info")
def model_info():
    """Metrics, threshold and business assumptions of the live model."""
    m = service.metadata
    return {k: m[k] for k in ("version", "model_name", "created_at", "best_params", "decision_threshold",
                              "cv_metrics", "test_metrics", "business_test", "business_assumptions",
                              "data_md5", "sklearn")}


@router.post("/predict", response_model=PredictResponse)
def predict(request: PredictRequest):
    """Score one or more station stops. Every prediction is logged for monitoring."""
    try:
        return service.predict(request.records)
    except Exception as exc:  # surface pipeline errors as a clean HTTP error
        raise HTTPException(status_code=400, detail=f"Could not score request: {exc}") from exc
