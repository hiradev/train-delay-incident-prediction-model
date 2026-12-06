# Generated with Claude (Anthropic) and reviewed by N.W. Hirusha Chamod.
"""Candidate models and their hyperparameter search spaces (Tasks 4ii and 4iv).

Two model families are compared:

* Logistic Regression: a linear, well-calibrated, highly interpretable
  baseline. Coefficients can be explained to operations staff. Tuned with an
  exhaustive GridSearchCV because the search space is small.

* Random Forest: a bagged ensemble of decision trees that captures non-linear
  effects and interactions (e.g. a busy station *and* a short dwell *and*
  bad weather) without manual feature crossing. Tuned with RandomizedSearchCV
  because its search space is too large to try every combination.

Both use class weighting because only ~15% of stops have an incident.
"""

from __future__ import annotations

from scipy.stats import randint
from sklearn.dummy import DummyClassifier
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline

from . import config
from .features import feature_steps


def build_pipeline(model) -> Pipeline:
    """Full end-to-end pipeline: raw (cleaned) rows in, probabilities out.

    The shared preprocessing steps come first, the classifier is the last
    step, called "model" (hence the "model__" prefix in the search spaces).
    """
    return Pipeline(feature_steps() + [("model", model)])


def get_candidates() -> dict:
    """Return {name: spec} for every candidate model.

    Each spec holds the pipeline, the search strategy and the search space.
    Parameter names are prefixed with "model__" because the estimator is the
    "model" step of the pipeline.
    """
    return {
        "logistic_regression": {
            "pipeline": build_pipeline(
                LogisticRegression(
                    class_weight="balanced",
                    solver="liblinear",  # supports both L1 (lasso) and L2 (ridge) penalties
                    max_iter=2000,
                    random_state=config.RANDOM_STATE,
                )
            ),
            "search": "grid",
            "space": {
                "model__C": [0.01, 0.1, 1.0, 10.0],  # inverse regularisation strength
                # 0.0 = pure L2 (ridge), 1.0 = pure L1 (lasso, can zero out weak features).
                # scikit-learn 1.8+ replaced the old "penalty" argument with l1_ratio.
                "model__l1_ratio": [0.0, 1.0],
            },
        },
        "random_forest": {
            "pipeline": build_pipeline(
                RandomForestClassifier(
                    class_weight="balanced_subsample",
                    n_jobs=-1,
                    random_state=config.RANDOM_STATE,
                )
            ),
            "search": "random",
            "n_iter": 10,
            # Search space v2. Run 1 (see the experiment log) allowed fully grown trees
            # (max_depth=None, min_samples_leaf down to 1): it won by only ~0.005 AP, scored
            # 0.95 AP on training folds vs 0.38 on validation (heavy over-fitting) and produced
            # a 107 MB artefact, too big for GitHub (100 MB limit) and slow to load in the API.
            # Capping depth and leaf size keeps the model under ~60 MB with almost no loss.
            "space": {
                "model__n_estimators": randint(150, 301),
                "model__max_depth": [12, 16, 20, 24],
                "model__min_samples_leaf": [5, 10, 20],
                "model__max_features": ["sqrt", 0.2, 0.35],
                "model__max_samples": [0.5, 0.7, None],  # bootstrap sample size, also speeds training
            },
        },
    }


def get_baseline() -> Pipeline:
    """Majority-class baseline: the floor any real model has to beat."""
    return build_pipeline(DummyClassifier(strategy="prior"))
