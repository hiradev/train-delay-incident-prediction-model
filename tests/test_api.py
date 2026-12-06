# Generated with Claude (Anthropic) and reviewed by N.W. Hirusha Chamod.
"""API contract tests using FastAPI's in-process TestClient."""

import pytest
from fastapi.testclient import TestClient

from tnr import config, registry

if registry.read_registry().get("production") is None:
    pytest.skip("No trained model yet: run python -m tnr.train", allow_module_level=True)

from api.app import app  # noqa: E402


@pytest.fixture(scope="module")
def client(tmp_path_factory):
    import os
    os.environ["TNR_PREDICTION_LOG"] = str(tmp_path_factory.mktemp("logs") / "predictions.jsonl")
    with TestClient(app) as c:
        yield c


@pytest.fixture
def records(clean_sample):
    X = clean_sample[config.INPUT_COLUMNS].head(60)
    return X.astype(object).where(X.notna(), None).to_dict(orient="records")


def test_health(client):
    r = client.get("/health")
    assert r.status_code == 200 and r.json()["status"] == "ok"


def test_predict_returns_one_result_per_record(client, records):
    # the last record repeats the first: identical rows must still get one answer each
    batch = records[:5] + [records[0]]
    r = client.post("/predict", json={"records": batch})
    assert r.status_code == 200
    preds = r.json()["predictions"]
    assert len(preds) == 6
    assert all(0 <= p["probability"] <= 1 and p["prediction"] in (0, 1) for p in preds)
    assert preds[0]["probability"] == preds[5]["probability"]


def test_missing_dwell_time_is_accepted(client, records):
    rec = dict(records[0], dwell_time=None)
    assert client.post("/predict", json={"records": [rec]}).status_code == 200


def test_invalid_input_rejected(client, records):
    bad = dict(records[0], humidity=150)
    assert client.post("/predict", json={"records": [bad]}).status_code == 422
    bad = dict(records[0], month="Smarch")
    assert client.post("/predict", json={"records": [bad]}).status_code == 422


def test_monitoring_endpoints(client, records):
    client.post("/predict", json={"records": records})
    assert client.get("/monitoring/summary").json()["n_predictions"] >= 60
    drift = client.get("/monitoring/drift?last_n=60").json()
    assert drift["overall_status"] in {"OK", "WARNING", "ALERT"}


def test_web_app_is_served(client):
    r = client.get("/")
    assert r.status_code == 200 and "text/html" in r.headers["content-type"]
    assert client.get("/static/app.js").status_code == 200


def test_insights_has_chart_data(client):
    ins = client.get("/insights").json()
    assert len(ins["stations"]) == 14 and len(ins["hourly"]) == 24
    assert set(ins["examples"]) == {"quiet", "midday", "busy"}


def test_what_if_curves_are_not_logged(client, records):
    before = client.get("/monitoring/summary").json().get("n_predictions", 0)
    r = client.post("/what-if", json={"record": records[0]})
    assert r.status_code == 200
    body = r.json()
    assert 0 <= body["probability"] <= 1
    assert len(body["hour"]) == 24 and len(body["station"]) == 14
    assert client.get("/monitoring/summary").json().get("n_predictions", 0) == before


def test_demo_storm_traffic_raises_drift_alert(client):
    client.post("/demo/reset")
    assert client.post("/demo/traffic?scenario=storm&n=300").status_code == 200
    assert client.get("/monitoring/drift?last_n=300").json()["overall_status"] == "ALERT"
