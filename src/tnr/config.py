# Generated with Claude (Anthropic) and reviewed by N.W. Hirusha Chamod.
"""Central configuration for the TNR incident prediction project.

Every path, random seed, feature list and business assumption lives here so
that the whole pipeline is reproducible and easy to change in one place
(useful for the live viva demo).
"""

from pathlib import Path

# ---------------------------------------------------------------------------
# Paths (resolved relative to the project root so the code runs on any machine)
# ---------------------------------------------------------------------------
PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATA_RAW = PROJECT_ROOT / "data" / "raw" / "TNR_Data.csv"
ARTEFACTS_DIR = PROJECT_ROOT / "artefacts"
MODELS_DIR = ARTEFACTS_DIR / "models"
EXPERIMENTS_DIR = ARTEFACTS_DIR / "experiments"
REGISTRY_FILE = MODELS_DIR / "registry.json"
FIGURES_DIR = PROJECT_ROOT / "reports" / "figures"
LOGS_DIR = PROJECT_ROOT / "logs"
PREDICTION_LOG = LOGS_DIR / "predictions.jsonl"

# ---------------------------------------------------------------------------
# Reproducibility
# ---------------------------------------------------------------------------
RANDOM_STATE = 42
TEST_SIZE = 0.20  # stratified hold-out test set, never used for tuning
CV_FOLDS = 5  # stratified k-fold for model evaluation
TUNING_CV_FOLDS = 3  # folds inside the hyperparameter search (kept small for speed)

# ---------------------------------------------------------------------------
# Data schema (raw file)
# ---------------------------------------------------------------------------
TARGET = "is_incident"
INDEX_COLUMN = "Unnamed: 0"  # leftover pandas index in the raw CSV

RAW_SCHEMA = {
    "origin": "object",
    "dest": "object",
    "location": "object",
    "dwell_time": "float",
    "on_train_bookings": "float",
    "on_train_forecast": "float",
    "off_train_bookings": "float",
    "off_train_forecast": "float",
    "temp": "float",
    "feels_like": "float",
    "temp_min": "float",
    "temp_max": "float",
    "pressure": "float",
    "humidity": "float",
    "wind_speed": "float",
    "rain_1h": "float",
    "snow_1h": "float",
    "clouds_all": "float",
    "weather_main": "object",
    "year": "int",
    "month": "object",
    "day": "object",
    "location_hour": "int",
    "location_part_of_day": "object",
    "origin_part_of_day": "object",
    "dest_part_of_day": "object",
    "train_route_id": "object",
    "train_service": "int",
    "train_class": "object",
    "train_amplitude_record": "float",
    TARGET: "bool",
}

# The model input is every raw column except the target and the index.
INPUT_COLUMNS = [c for c in RAW_SCHEMA if c != TARGET]

# Station names that appear in full instead of their 3 letter CRS code.
STATION_CODE_FIXES = {
    "ST NEOTS": "SNO",
    "HUNTINGDN": "HUN",
}

# ---------------------------------------------------------------------------
# Feature selection (justified in the notebook, Task 3iv)
# ---------------------------------------------------------------------------
DROP_FEATURES = [
    "train_class",  # constant ("Azuma" on every row): zero information
    "train_amplitude_record",  # unique per row, ~0 correlation and ~0 mutual information
    "year",  # only 2023/2024: would not generalise to future years
    "temp_min",  # |r| > 0.98 with feels_like / temp_max: redundant
    "temp_max",  # |r| > 0.98 with feels_like / temp_min: redundant
    "location_part_of_day",  # deterministic function of location_hour
    "month",  # replaced by cyclical month_sin / month_cos
    "day",  # replaced by day_num and is_weekend
    "location_hour",  # replaced by cyclical hour_sin / hour_cos
]

NUMERIC_FEATURES = [
    "dwell_time",
    "on_train_bookings",
    "on_train_forecast",
    "off_train_bookings",
    "off_train_forecast",
    "temp",
    "feels_like",
    "pressure",
    "humidity",
    "wind_speed",
    "rain_1h",
    "snow_1h",
    "clouds_all",
    # engineered features (see features.FeatureEngineer)
    "month_sin",
    "month_cos",
    "hour_sin",
    "hour_cos",
    "day_num",
    "is_weekend",
    "is_peak",
    "adverse_weather",
    "total_forecast_load",
    "booking_gap",
    "load_per_dwell_min",
]

CATEGORICAL_FEATURES = [
    "origin",
    "dest",
    "location",
    "weather_main",
    "origin_part_of_day",
    "dest_part_of_day",
    "train_route_id",
    "train_service",
]

# Heavily right skewed counts that get winsorised (outlier handling) inside the pipeline.
WINSORISE_FEATURES = [
    "on_train_bookings",
    "on_train_forecast",
    "off_train_bookings",
    "off_train_forecast",
    "rain_1h",
    "total_forecast_load",
    "booking_gap",
    "load_per_dwell_min",
]

# ---------------------------------------------------------------------------
# Business assumptions (Task 5v). The brief only gives the £250/minute figure;
# the other three numbers are explicit, documented assumptions you can change.
# ---------------------------------------------------------------------------
COST_PER_DELAY_MINUTE = 250  # £, given in the brief
AVG_DELAY_MINUTES_PER_INCIDENT = 4  # assumption
MITIGATION_COST = 150  # £ per flagged stop (staff, platform marshalling), assumption
MITIGATION_EFFECTIVENESS = 0.5  # share of delay avoided when an incident is flagged, assumption

# ---------------------------------------------------------------------------
# Monitoring thresholds (Population Stability Index)
# ---------------------------------------------------------------------------
PSI_WARNING = 0.10
PSI_ALERT = 0.25
# Absolute increase in a feature's missing rate that raises an alert (e.g. a broken data feed)
MISSING_RATE_ALERT = 0.10
