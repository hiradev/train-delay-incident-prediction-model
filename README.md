# TNR Train Delay Incident Prediction

7DATA001W Machine Learning in Practice, Coursework 1, **Case Study 2: TransNational Railways (TNR)**.

This is an end-to-end, reproducible ML pipeline. It predicts whether a train calling at a station will have an avoidable incident (`is_incident`). It covers data ingestion and cleaning, EDA, feature engineering, two tuned models (Logistic Regression and Random Forest), evaluation with a business cost model, a FastAPI deployment, and drift monitoring.

## Project structure

```
tnr-msc/
├── data/raw/TNR_Data.csv          raw dataset (unchanged)
├── src/tnr/                       the ML pipeline (importable package), one job per file
│   ├── config.py                  paths, seed, feature lists, business assumptions, monitoring limits
│   ├── data.py                    Task 1: load, fingerprint, schema check, quality report, cleaning
│   ├── features.py                Task 3: FeatureEngineer, Winsorizer, imputation/encoding/scaling
│   ├── models.py                  Task 4: the two candidate pipelines and their search spaces
│   ├── tuning.py                  Task 4: hyperparameter search and stratified cross-validation
│   ├── train.py                   Task 4: the training run, step by step (python -m tnr.train)
│   ├── registry.py                Task 4: versioned models, production pointer, promote/rollback
│   ├── experiment_log.py          Task 4: experiment log (csv + jsonl)
│   ├── metrics.py                 Task 5: classification metrics
│   ├── business.py                Task 5: £ cost model and the alert threshold
│   ├── explain.py                 Task 5: permutation importance
│   ├── fairness.py                Task 6: performance by station, recall floor
│   ├── plots.py                   every chart in the report
│   ├── evaluate.py                one import point for metrics/business/fairness/explain/plots
│   ├── drift.py                   Task 5: reference profile, PSI, drift report
│   ├── prediction_log.py          Task 5: read/write logs/predictions.jsonl, operational summary
│   ├── simulation.py              storm traffic for the monitoring demo
│   └── monitoring.py              one import point for drift/prediction_log/simulation
├── api/                           FastAPI service (also serves the web app)
│   ├── app.py                     creates the app and plugs in the routes
│   ├── schemas.py                 request/response shapes = the serving-time input check
│   ├── service.py                 the loaded model: prepare inputs, score, log
│   ├── whatif.py                  the what-if curves for the web app
│   └── routes/                    predictions.py, monitoring.py, webapp.py
├── web/                           web app: index.html, styles.css, app.js (entry) + js/ modules
├── notebooks/TNR_pipeline.ipynb   narrative notebook, Tasks 1 to 5 in order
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

## How the pieces fit together

```
TNR_Data.csv
   │  data.py        load, check the 32 columns, clean (station codes, broken temperatures)
   ▼
train/test split (80/20, stratified, seeded)                          train.py step 1
   │
   ├─ for each model in models.py:                                    train.py step 2
   │     tuning.tune                 grid or random search, scored on average precision
   │     tuning.cross_validate_oof   5-fold CV, out-of-fold probabilities
   │     business.best_threshold     alert level with the highest £ saving (on OOF, not test)
   │     one look at the test set    metrics.py, business.py
   │
   ├─ select_model: best mean CV average precision                    train.py step 3
   └─ save_run: registry.py, experiment_log.py, drift reference       train.py step 4
                    │
                    ▼
api/service.py loads the production model ──► POST /predict ──► prediction_log.py
                                                                      │
                               GET /monitoring/drift ◄── drift.py ◄───┘
```

Every model is one scikit-learn Pipeline (features.feature_steps + the classifier),
so the API runs exactly the steps that were cross-validated.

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
| Quick demo run (small search, production model unchanged) | `python -m tnr.train --quick` | ~3 to 5 min |
| Quick run that also replaces the production model | `python -m tnr.train --quick --promote` | ~3 to 5 min |
| List model versions | `python -m tnr.registry list` | seconds |
| Promote or roll back a version | `python -m tnr.registry promote random_forest_v20261113_214534` | seconds |
| Tests | `pytest` | ~1 min |
| Notebook | `jupyter notebook notebooks/TNR_pipeline.ipynb` | few min (loads artefacts) |
| Start the API | `python -m uvicorn api.app:app --reload` | |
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
| "Use a different threshold / cost" | edit the business assumptions at the bottom of `src/tnr/config.py`, rerun `python -m tnr.train --quick --promote`, restart the API |
| "Drop / add a feature" | edit `DROP_FEATURES`, `NUMERIC_FEATURES` or `CATEGORICAL_FEATURES` in `config.py` (add derived features in `FeatureEngineer.transform`) |
| "Change the search space" | edit `get_candidates()` in `src/tnr/models.py` |
| "Use 10 folds" | `CV_FOLDS = 10` in `config.py` |
| "Add a model" | add an entry to `get_candidates()`, e.g. `HistGradientBoostingClassifier` |
| "Promote the other model" / "Roll back" | `python -m tnr.registry list`, then `python -m tnr.registry promote <version>`, restart the API |
| "Where is the threshold chosen?" | `business.best_threshold`, called in `train.train_candidate` on out-of-fold predictions |
| "How does the API check inputs?" | `api/schemas.py` (Pydantic ranges and allowed values), then `data.clean` as in training |

## Business assumptions

The brief only gives £250 per minute of delay. The cost model also assumes 4 delay minutes per incident, £150 per intervention and 50% of the delay avoided when an incident is flagged. All four values live in `config.py` and are recorded with each saved model.
