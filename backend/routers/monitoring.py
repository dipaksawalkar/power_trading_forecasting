"""GET /api/monitoring/accuracy : how accurate the past forecasts were, now that the real prices have arrived.

Written by src/monitor/track_errors.py (table forecast_accuracy and data/forecasts/accuracy_summary.json).
Nothing here is invented: if no forecast has a real price yet, the answer says so.
"""
import json
import logging

import pandas as pd
from fastapi import APIRouter, Query
from sqlalchemy import inspect

from backend.data import ApiError, engine, safe
from src.monitor.track_errors import LEVEL_LIMITS, MIN_FORECASTS, RECENT_DAYS, SUMMARY_FILE, TABLE, TOLERANCE

router = APIRouter(prefix="/api/monitoring", tags=["monitoring"])
log = logging.getLogger("api.monitoring")


def load_accuracy():
    """The forecast_accuracy table."""
    try:
        if not inspect(engine).has_table(TABLE):
            raise ApiError(404, "No accuracy tracking yet.", "Run: python -m src.monitor.track_errors (after the daily forecast).")
        return pd.read_sql(f"SELECT * FROM {TABLE}", engine, parse_dates=["origin_date", "date"])
    except ApiError:
        raise
    except Exception as error:
        log.exception("could not read %s", TABLE)
        raise ApiError(503, "Could not read the accuracy table.", f"Check MySQL and .env. ({error.__class__.__name__})")


def load_summary():
    if not SUMMARY_FILE.exists():
        return None
    try:
        return json.loads(SUMMARY_FILE.read_text())
    except (ValueError, OSError):
        log.exception("could not read %s", SUMMARY_FILE)
        return None


@router.get("/accuracy")
def accuracy(limit: int = Query(120, ge=1, le=2000)):
    rows = load_accuracy()
    summary = load_summary()
    thresholds = {"window_days": RECENT_DAYS, "min_forecasts": MIN_FORECASTS, "degraded_when_error_ratio_above": TOLERANCE,
                  "price_level_ratio_limits": list(LEVEL_LIMITS)}
    if rows.empty:
        return safe({"summary": summary, "thresholds": thresholds, "by_day": [], "by_horizon": [], "rows": [], "unit": "Rs/MWh",
                     "message": "No forecast has a real price yet."})
    by_day = rows.groupby("date").agg(mae=("abs_error", "mean"), mape=("pct_error", "mean"), bias=("error", "mean"), forecasts=("abs_error", "size")).reset_index()
    by_horizon = rows.groupby("days_ahead").agg(mae=("abs_error", "mean"), mape=("pct_error", "mean"), bias=("error", "mean"), forecasts=("abs_error", "size")).reset_index()
    recent = rows.sort_values(["date", "days_ahead"]).tail(limit)
    return safe({"summary": summary, "thresholds": thresholds, "unit": "Rs/MWh", "forecasts_with_real_price": int(len(rows)),
                 "by_day": by_day.tail(limit), "by_horizon": by_horizon, "rows": recent})
