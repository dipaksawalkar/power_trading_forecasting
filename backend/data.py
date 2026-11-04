"""Shared helpers for the API: cached data loading, scores, error ranges, JSON cleaning, MLflow access.

Nothing here invents numbers. Every value comes from MySQL, the saved model, the rolling test file or MLflow.
"""
import hashlib
import logging
import math
import os
import time
from datetime import date, datetime
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from fastapi.responses import JSONResponse
from sqlalchemy import inspect

from src.db import CLEAN_TABLE, engine
from src.features.daily_features import load_days, make_daily_features

log = logging.getLogger("api.data")

TEST_FILE = Path("data/processed/rolling_compare.csv")
MODEL_FILE = Path("models/best_daily.joblib")
MLFLOW_URI = os.getenv("MLFLOW_TRACKING_URI", "sqlite:///mlflow.db")
EXPECTED_EXPERIMENTS = ["dam_eda", "dam_preprocessing", "dam_features", "dam_baselines", "dam_models", "dam_tuning", "dam_business"]
COMPARISON_EXPERIMENT = "dam_daily_comparison"
MODEL_NAMES = {"random_forest": "Random Forest", "extra_trees": "Extra Trees", "lightgbm": "LightGBM", "hist_gb": "Gradient Boosting (HistGB)",
               "svr": "Support Vector Regression", "ridge": "Ridge (linear)", "same_day_N_days_ago": "Baseline: same weekday N days ago"}
PENDING_ITEMS = {
    "block_forecast": "15-minute block forecasts: the 15-minute model was removed. Only daily averages are forecast.",
    "hourly_forecast": "Hourly forecasts: need the 15-minute model. Only daily averages are forecast.",
    "block_trading_simulation": "Buying simulation by 15-minute block (for example 48 of 96): needs 15-minute forecasts.",
    "xgboost": "XGBoost has not been trained. The comparison has six models.",
    "linear_regression": "Plain Linear Regression has not been trained. Ridge (regularised linear regression) is used instead.",
    "precipitation": "Precipitation is not downloaded. nasa.py requests temperature, humidity, solar, wind and UV only.",
    "relative_humidity": "The weather data has specific humidity (QV2M, g/kg), not relative humidity.",
    "dvc": "DVC is not set up unless a .dvc folder and .dvc files exist. The API only reads them and never changes them.",
    "model_registry": "No model is registered in the MLflow Model Registry unless you register one.",
}


class ApiError(Exception):
    """An error the client should see: status code, message and a hint on how to fix it."""
    def __init__(self, status, message, hint=None):
        self.status, self.message, self.hint = status, message, hint


def pending(feature):
    """A clear 'not built yet' answer instead of made-up data."""
    return JSONResponse(status_code=501, content={"status": "pending_integration", "feature": feature,
                                                  "reason": PENDING_ITEMS.get(feature, "Not integrated yet.")})


# ------------------------------------------------------------
# JSON cleaning (NaN is not valid JSON)
# ------------------------------------------------------------
def safe(obj):
    if isinstance(obj, dict):
        return {str(k): safe(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [safe(v) for v in obj]
    if isinstance(obj, pd.DataFrame):
        return safe(obj.to_dict(orient="records"))
    if isinstance(obj, pd.Series):
        return safe(obj.to_dict())
    if isinstance(obj, (pd.Timestamp, datetime, date)):
        return obj.isoformat()
    if isinstance(obj, (np.integer,)):
        return int(obj)
    if isinstance(obj, (float, np.floating)):
        return None if (math.isnan(obj) or math.isinf(obj)) else float(obj)
    if isinstance(obj, np.bool_):
        return bool(obj)
    if obj is pd.NaT:
        return None
    return obj


# ------------------------------------------------------------
# Cached loaders
# ------------------------------------------------------------
_cache = {}


def cached(name, seconds, loader):
    hit = _cache.get(name)
    if hit and time.time() - hit[0] < seconds:
        return hit[1]
    value = loader()
    _cache[name] = (time.time(), value)
    return value


def clear_cache():
    _cache.clear()


def get_days():
    try:
        return cached("days", 300, load_days)
    except Exception as error:
        log.exception("could not load daily data")
        raise ApiError(503, "Could not read the clean data from the database.", f"Check MySQL and .env. ({error.__class__.__name__})")


def get_clean():
    """The cleaned 15-minute table (table clean_data)."""
    def load():
        return pd.read_sql(f"SELECT * FROM {CLEAN_TABLE}", engine, parse_dates=["timestamp"]).sort_values("timestamp").reset_index(drop=True)
    try:
        return cached("clean", 300, load)
    except Exception as error:
        log.exception("could not load clean_data")
        raise ApiError(503, "Could not read clean_data from the database.", f"Check MySQL and .env. ({error.__class__.__name__})")


def get_forecasts():
    """Every saved daily forecast (table forecast_daily). Empty frame if none yet."""
    try:
        if not inspect(engine).has_table("forecast_daily"):
            return pd.DataFrame(columns=["origin_date", "date", "days_ahead", "forecast_avg_price_rs_mwh"])
        return pd.read_sql("SELECT * FROM forecast_daily", engine, parse_dates=["origin_date", "date"])
    except Exception as error:
        log.exception("could not read forecast_daily")
        raise ApiError(503, "Could not read forecast_daily.", error.__class__.__name__)


def get_test(required=True):
    """The rolling test written by compare_models.py: real forecasts against real prices."""
    if not TEST_FILE.exists():
        if required:
            raise ApiError(404, "No test results yet.", "Run: python -m src.models.compare_models")
        return None
    return cached("test", 300, lambda: pd.read_csv(TEST_FILE, parse_dates=["day"]))


def get_model():
    if not MODEL_FILE.exists():
        raise ApiError(404, "No trained model found.", "Run: python -m src.models.compare_models")

    def load():
        saved = joblib.load(MODEL_FILE)
        saved["trained_on"] = datetime.fromtimestamp(MODEL_FILE.stat().st_mtime).isoformat(timespec="seconds")
        return saved
    return cached("model:" + str(MODEL_FILE.stat().st_mtime), 3600, load)


def model_columns(test):
    return [c for c in test.columns if c not in ["day", "days_ahead", "actual"]]


def best_model_name():
    return get_model()["name"]


# ------------------------------------------------------------
# Scores and ranges
# ------------------------------------------------------------
def scores(frame, column):
    actual, forecast = frame["actual"].to_numpy(float), frame[column].to_numpy(float)
    error = np.abs(actual - forecast)
    keep = actual != 0
    total = ((actual - actual.mean()) ** 2).sum()
    return {"mae": float(error.mean()), "rmse": float(np.sqrt((error ** 2).mean())),
            "mape": float((error[keep] / np.abs(actual[keep])).mean() * 100),
            "wape": float(error.sum() / actual.sum() * 100),
            "r2": float(1 - (error ** 2).sum() / total) if total else None, "n": int(len(frame))}


def error_ranges(test, model):
    """Where the real price landed compared with the forecast in 80% of past cases (10th to 90th percentile), per forecast day."""
    out = {}
    for h, g in test.groupby("days_ahead"):
        ratio = (g["actual"] / g[model]).replace([np.inf, -np.inf], np.nan).dropna()
        out[int(h)] = (float(ratio.quantile(0.1)), float(ratio.quantile(0.9)))
    return out


def fingerprint_days(days):
    """Same fingerprint compare_models.py saves in MLflow, so datasets and runs can be linked."""
    return hashlib.sha256(days["price"].round(2).fillna(-1).to_numpy().tobytes()).hexdigest()[:12]


def parse_date(value, name):
    if value in (None, ""):
        return None
    try:
        return pd.Timestamp(value).normalize()
    except Exception:
        raise ApiError(422, f"'{name}' is not a valid date: {value}", "Use the format YYYY-MM-DD.")


# ------------------------------------------------------------
# Prediction from the saved model
# ------------------------------------------------------------
def predict(origin, horizon):
    """Forecast the daily average price for origin+1 ... origin+horizon with the saved model.
    Uses only data up to the end of `origin`. Returns (DataFrame, in_sample flag)."""
    saved = get_model()
    days = get_days()
    last_day = days["price"].last_valid_index()
    if origin > last_day:
        raise ApiError(422, f"origin_date {origin.date()} is after the last day with data ({last_day.date()}).",
                       "Pick an origin date on or before the last day with data.")
    if origin < days.index.min() + pd.Timedelta(days=35):
        raise ApiError(422, "origin_date is too early: the model needs about 35 days of history.")
    window = days.loc[:origin].reindex(pd.date_range(days.index.min(), origin + pd.Timedelta(days=7), freq="D"))
    rows = []
    for h in range(1, horizon + 1):
        day = origin + pd.Timedelta(days=h)
        features = make_daily_features(window, h, keep_future=True)
        if day not in features.index:
            raise ApiError(422, f"Cannot build features for {day.date()}: data around {origin.date()} has gaps.")
        value = float(saved["models"][h].predict(features.loc[[day], saved["inputs"]])[0])
        rows.append({"origin_date": origin, "date": day, "days_ahead": h, "forecast_avg_price_rs_mwh": round(min(max(value, 0), 10000), 1)})
    data_end = pd.Timestamp(saved.get("data_last_day") or last_day)
    in_sample = bool(origin + pd.Timedelta(days=1) <= data_end)        # the model has already seen these days
    return pd.DataFrame(rows), in_sample


# ------------------------------------------------------------
# Buying backtest (shared by the dashboard summary and the simulator)
# ------------------------------------------------------------
def backtest(test, model, days_to_buy, start=None, end=None):
    """For each 7-day window (one per forecast origin) pick the cheapest days by forecast and pay the REAL price.
    Returns one row per window with the cost of each strategy for 1 MWh a day."""
    t = test.copy()
    t["origin"] = t["day"] - pd.to_timedelta(t["days_ahead"], unit="D")
    if start is not None:
        t = t[t["origin"] >= start]
    if end is not None:
        t = t[t["origin"] <= end]
    rows = []
    for origin, g in t.groupby("origin"):
        if len(g) < 7:
            continue
        rows.append({"origin": origin, "flat": g["actual"].mean() * days_to_buy,
                     "forecast": g.nsmallest(days_to_buy, model)["actual"].sum(),
                     "baseline": g.nsmallest(days_to_buy, "same_day_N_days_ago")["actual"].sum(),
                     "perfect": g.nsmallest(days_to_buy, "actual")["actual"].sum()})
    return pd.DataFrame(rows)


# ------------------------------------------------------------
# MLflow (read only)
# ------------------------------------------------------------
def mlflow_client():
    from mlflow import MlflowClient
    return MlflowClient(MLFLOW_URI)


def run_to_dict(run, experiment_name=None, artifacts=None):
    start = datetime.fromtimestamp(run.info.start_time / 1000).isoformat(timespec="seconds") if run.info.start_time else None
    params = dict(run.data.params)
    return {"run_id": run.info.run_id, "run_name": run.info.run_name, "experiment": experiment_name, "status": run.info.status,
            "run_date": start, "model": params.get("model") or run.info.run_name, "params": params, "metrics": dict(run.data.metrics),
            "tags": {k: v for k, v in run.data.tags.items() if not k.startswith("mlflow.")},
            "dataset": {k: params.get(k) for k in ["data_fingerprint", "data_days", "data_last_day", "test_days", "features", "target"] if k in params},
            "artifacts": artifacts}


def latest_comparison_runs():
    """The newest run of each algorithm in dam_daily_comparison, or {} when MLflow or the experiment is not available."""
    try:
        client = mlflow_client()
        experiment = client.get_experiment_by_name(COMPARISON_EXPERIMENT)
        if experiment is None:
            return {}
        runs = client.search_runs([experiment.experiment_id], order_by=["attributes.start_time DESC"], max_results=200)
        latest = {}
        for run in runs:
            latest.setdefault(run.info.run_name, run)
        return latest
    except Exception:
        log.exception("MLflow is not reachable")
        return {}