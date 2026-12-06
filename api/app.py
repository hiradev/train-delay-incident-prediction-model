# Generated with Claude (Anthropic) and reviewed by N.W. Hirusha Chamod.
"""FastAPI service for the deployed TNR incident model (Tasks 5vi and 5vii).

Start it from the project root:
    python -m uvicorn api.app:app --reload
Then open http://127.0.0.1:8000/docs for the interactive Swagger UI,
or http://127.0.0.1:8000/ for the web app.

Endpoints (each group lives in api/routes/)
    GET  /health                 liveness check and loaded model version
    GET  /model-info             metrics, threshold and assumptions of the live model
    POST /predict                score one or more station stops
    GET  /monitoring/summary     request volume, latency and score statistics
    GET  /monitoring/drift       PSI drift report of recent requests vs training data
    GET  /insights               precomputed chart data for the web app
    POST /what-if                how the score moves when one input changes (not logged)
    POST /demo/traffic           replay hold-out stops (normal or storm) through /predict
    POST /demo/reset             clear the prediction log

Every prediction is appended to logs/predictions.jsonl (inputs, score,
decision, latency, model version), which is what the monitoring endpoints and
scripts/simulate_traffic.py read.
"""

from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from .routes import ROUTERS
from .routes.webapp import WEB_DIR
from .service import service


@asynccontextmanager
async def lifespan(app: FastAPI):
    service.load()  # read the production model once, when the server starts
    yield


def create_app() -> FastAPI:
    app = FastAPI(
        title="TNR Incident Risk API",
        description="Predicts the probability of an avoidable incident when a train calls at a station.",
        version="1.1.0",
        lifespan=lifespan,
    )
    for router in ROUTERS:
        app.include_router(router)
    # Static assets for the web app (CSS, JS). Mounted last so API routes win.
    if WEB_DIR.exists():
        app.mount("/static", StaticFiles(directory=WEB_DIR), name="static")
    return app


app = create_app()
