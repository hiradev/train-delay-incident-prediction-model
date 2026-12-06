"""Endpoints used by the web app in web/: the page itself, chart data, what-if and the demo buttons."""

from __future__ import annotations

from pathlib import Path
from typing import Literal

import numpy as np
from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import FileResponse

from tnr import config, prediction_log
from tnr.simulation import make_storm_traffic

from ..schemas import StopRecord, WhatIfRequest
from ..service import prediction_log_path, service
from ..whatif import what_if

WEB_DIR = Path(__file__).resolve().parents[2] / "web"

router = APIRouter(tags=["web app"])


@router.get("/", include_in_schema=False)
def root():
    """The web app if it is present, otherwise a pointer to the API docs."""
    index = WEB_DIR / "index.html"
    if index.exists():
        return FileResponse(index)
    return {"service": "TNR Incident Risk API", "docs": "/docs"}


@router.get("/api")
def api_root():
    return {"service": "TNR Incident Risk API", "docs": "/docs"}


@router.get("/insights")
def insights():
    """Chart data precomputed by scripts/build_insights.py (stations, trends, threshold curve...)."""
    if service.insights is None:
        raise HTTPException(status_code=404, detail="Run python scripts/build_insights.py first")
    return service.insights


@router.post("/what-if")
def what_if_curves(request: WhatIfRequest):
    """How the score moves when one input changes. Not logged, so it cannot distort monitoring."""
    return what_if(service, request.record)


@router.post("/demo/traffic")
def demo_traffic(scenario: Literal["normal", "storm"] = "normal", n: int = Query(300, ge=50, le=1000)):
    """Replay unseen hold-out stops (optionally as a storm) through the normal prediction path."""
    rows = service.holdout().sample(n)
    if scenario == "storm":
        rows = make_storm_traffic(rows)
    cols = config.INPUT_COLUMNS
    recs = rows[cols].astype(object).where(rows[cols].notna(), None).to_dict(orient="records")
    result = service.predict([StopRecord(**r) for r in recs])  # same path as POST /predict, so it is logged
    probs = [p.probability for p in result.predictions]
    return {"scenario": scenario, "n": n, "mean_score": round(float(np.mean(probs)), 4),
            "flag_rate": round(float(np.mean([p.prediction for p in result.predictions])), 4)}


@router.post("/demo/reset")
def demo_reset():
    """Clear the prediction log so the monitoring demo starts fresh."""
    prediction_log.clear(prediction_log_path())
    return {"status": "cleared"}
