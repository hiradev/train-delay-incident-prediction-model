# TNR Train Delay Incident Prediction

7DATA001W Machine Learning in Practice, Coursework 1, **Case Study 2: TransNational Railways (TNR)**.

This is an end-to-end, reproducible ML pipeline. It predicts whether a train calling at a station will have an avoidable incident (`is_incident`). It covers data ingestion and cleaning, EDA, feature engineering, two tuned models (Logistic Regression and Random Forest), evaluation with a business cost model, a FastAPI deployment, and drift monitoring.

## Project structure

```
tnr-msc/
├── data/raw/TNR_Data.csv          raw dataset (unchanged)
├── src/tnr/                       reusable pipeline code (importable package)
│   ├── config.py                  paths, seed, feature lists, business assumptions
│   ├── data.py                    load, schema check, quality report, cleaning
│   ├── features.py                FeatureEngineer, Winsorizer, preprocessing
│   ├── models.py                  candidate pipelines + search spaces
│   ├── train.py                   tuning, CV, threshold, artefacts, experiment log
│   ├── evaluate.py                metrics, business impact, plots
│   ├── monitoring.py              PSI drift, prediction log analysis
│   └── registry.py                versioned model saving / loading
├── notebooks/TNR_pipeline.ipynb   narrative notebook, Tasks 1 to 5 in order
├── api/app.py                     FastAPI service (also serves the web app)
├── web/                           web app: index.html, styles.css, app.js, self-hosted Poppins and D3
├── scripts/simulate_traffic.py    monitoring demo (normal vs drifted traffic)
├── scripts/build_insights.py      precomputes the web app's chart data (artefacts/insights.json)
├── tests/                         pytest: schema, cleaning, features, model, API
├── artefacts/
│   ├── models/                    tnr_<model>_v<run_id>.joblib + .json, registry.json
│   └── experiments/               experiment_log.csv/.jsonl, search results, CV folds
├── reports/figures/               every plot, ready for the PDF report
├── reports/monitoring/            drift reports from the simulation
└── logs/predictions.jsonl         API prediction log (created at runtime)
```

## Setup (Windows, Python 3.11 or newer)

```bat
cd C:\Users\HP\Documents\GitHub\tnr-msc
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
pip install -e .
```

macOS/Linux: use `source .venv/bin/activate` instead of the activate line.

## Run the pipeline

| Step | Command | Time |
|---|---|---|
| Train, tune, evaluate, save artefacts | `python -m tnr.train` | ~10 to 25 min |
| Quick demo run (small search) | `python -m tnr.train --quick` | ~3 to 5 min |
| Tests | `pytest` | ~1 min |
| Notebook | `jupyter notebook notebooks/TNR_pipeline.ipynb` | few min (loads artefacts) |
| Start the API | `uvicorn api.app:app --reload` | |
| Monitoring demo | `python scripts/simulate_traffic.py` (add `--url http://127.0.0.1:8000` to hit the running server) | ~1 min |

The notebook has `RUN_TRAINING = False` by default so it loads the artefacts of the last `python -m tnr.train` run. Set it to `True` to retrain inside the notebook.

Artefacts from one full run are included. They were trained with the pinned versions in `requirements.txt`. If you change library versions, rerun `python -m tnr.train` before starting the API.

## API

After `uvicorn api.app:app --reload`, open http://127.0.0.1:8000/docs.

| Method | Path | Purpose |
|---|---|---|
| GET | `/health` | liveness + loaded model version |
| GET | `/model-info` | metrics, threshold, assumptions of the live model |
| POST | `/predict` | score 1 to 5,000 stops |
| GET | `/monitoring/summary` | volume, latency, score and flag rate vs training |
| GET | `/monitoring/drift?last_n=1000` | PSI drift report for recent requests |
| GET | `/insights` | chart data for the web app (built by `scripts/build_insights.py`) |
| POST | `/what-if` | score one stop while one input varies; not logged |
| POST | `/demo/traffic?scenario=normal\|storm&n=300` | replay hold-out stops through `/predict` |
| POST | `/demo/reset` | clear the prediction log |

Example request body: see the pre-filled example in Swagger, or

```bash
curl -X POST http://127.0.0.1:8000/predict -H "Content-Type: application/json" -d @api/example_request.json
```

## Web app

The same server serves a web app at http://127.0.0.1:8000/ (the Swagger UI stays at `/docs`). It has three parts:

* **Score a stop:** pick an example stop or a station on the line map, change any input, and see the probability, risk band and four what-if charts (passenger load, dwell time, hour, station).
* **How the model behaves:** incident rate by hour, the threshold that maximises net saving, permutation importance, station fairness with and without the 20% recall floor, and the two-model comparison.
* **Live monitoring:** send normal or storm traffic and watch the drift report change.

The charts read `artefacts/insights.json`. Rebuild it after retraining:

```bat
python scripts/build_insights.py
```

The web app's scores come from `/what-if`, which is not written to the prediction log, so exploring in the browser does not distort the drift monitoring.

## Deploy for free (Render)

Render's free web service runs this app as is. The catch: it sleeps after 15 minutes without traffic, takes about a minute to wake, and forgets the prediction log on restart. Memory use is about 350 MB, inside the free 512 MB.

1. Push the repository to GitHub, including `artefacts/` (models, `insights.json`, `holdout_test_set.csv`) and `web/`.
2. Sign in at https://render.com with GitHub and choose **New > Blueprint**. Pick this repository; Render reads `render.yaml`.
3. Approve the plan (Free) and wait for the build (about 3 to 5 minutes).
4. Open the `onrender.com` URL Render gives you. Visit it a minute before a demo so the server is awake.

Without the Blueprint: **New > Web Service**, runtime Python, build command `pip install -r requirements-deploy.txt`, start command `uvicorn api.app:app --host 0.0.0.0 --port $PORT`, instance type Free. `.python-version` pins Python 3.13.

## Viva cheat sheet: making a requested change

| Examiner asks... | Change |
|---|---|
| "Use a different threshold / cost" | edit the business assumptions at the bottom of `src/tnr/config.py`, rerun `python -m tnr.train --quick` |
| "Drop / add a feature" | edit `DROP_FEATURES`, `NUMERIC_FEATURES` or `CATEGORICAL_FEATURES` in `config.py` (add derived features in `FeatureEngineer.transform`) |
| "Change the search space" | edit `get_candidates()` in `src/tnr/models.py` |
| "Use 10 folds" | `CV_FOLDS = 10` in `config.py` |
| "Add a model" | add an entry to `get_candidates()`, e.g. `HistGradientBoostingClassifier` |
| "Promote the other model" | edit `"production"` in `artefacts/models/registry.json`, restart the API |

## Business assumptions

The brief only gives £250 per minute of delay. The cost model also assumes 4 delay minutes per incident, £150 per intervention and 50% of the delay avoided when an incident is flagged. All four values live in `config.py` and are recorded with each saved model.
