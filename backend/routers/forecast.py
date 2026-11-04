"""Forecast endpoints. Predictions come from the saved model (models/best_daily.joblib) and from forecast_daily,
which forecast.py fills. Nothing here is random or made up.

GET  /api/forecast            daily forecast (frequency=daily); hourly and block answer 'pending'
GET  /api/forecast/daily      same, daily
GET  /api/forecast/hourly     pending
GET  /api/forecast/blocks     pending
GET  /api/forecast/history    every saved forecast (with real price when known) and the predictions made through the API
GET  /api/forecast/export     csv or xlsx download
POST /api/forecast/predict    run the model for any origin day on demand
"""
import io
import logging
from datetime import datetime
from typing import Optional

import pandas as pd
from fastapi import APIRouter, Query
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import inspect

from backend.data import (ApiError, best_model_name, engine, error_ranges, get_days, get_forecasts, get_model, get_test, parse_date, pending,
                          predict, safe)

router = APIRouter(prefix="/api/forecast", tags=["forecast"])
log = logging.getLogger("api.forecast")
HISTORY_TABLE = "prediction_history"


def with_interval(frame):
    """Add a likely range (10th to 90th percentile of how the real price landed in past tests, per forecast day)."""
    test = get_test(required=False)
    frame = frame.copy()
    if test is None:
        frame["low"], frame["high"], frame["interval_source"] = None, None, "not available: run compare_models.py"
        return frame
    ranges = error_ranges(test, best_model_name())
    frame["low"] = [p * ranges[int(h)][0] for p, h in zip(frame["forecast_avg_price_rs_mwh"], frame["days_ahead"])]
    frame["high"] = [p * ranges[int(h)][1] for p, h in zip(frame["forecast_avg_price_rs_mwh"], frame["days_ahead"])]
    frame["interval_source"] = "empirical 10-90% range of past rolling-test errors at this forecast distance"
    return frame


def daily_forecast(origin_date, start, end, horizon, include_history):
    forecasts = get_forecasts()
    if forecasts.empty:
        raise ApiError(404, "No forecast has been saved yet.", "Run: python -m src.models.forecast  (or python run_daily.py)")
    origin = parse_date(origin_date, "origin_date") or forecasts["origin_date"].max()
    chosen = forecasts[forecasts["origin_date"] == origin]
    if chosen.empty:
        available = sorted(forecasts["origin_date"].dt.strftime("%Y-%m-%d").unique())[-10:]
        raise ApiError(404, f"No saved forecast for origin_date {origin.date()}.", f"Recent origin dates: {', '.join(available)}. Or use POST /api/forecast/predict.")
    chosen = chosen[chosen["days_ahead"] <= horizon]
    s, e = parse_date(start, "start_date"), parse_date(end, "end_date")
    if s is not None:
        chosen = chosen[chosen["date"] >= s]
    if e is not None:
        chosen = chosen[chosen["date"] <= e]
    chosen = with_interval(chosen.sort_values("date"))
    rows = [{"timestamp": r["date"], "date": r["date"], "days_ahead": int(r["days_ahead"]), "predicted_mcp": r["forecast_avg_price_rs_mwh"],
             "low": r["low"], "high": r["high"]} for _, r in chosen.iterrows()]
    values = chosen["forecast_avg_price_rs_mwh"]
    out = {"frequency": "daily", "unit": "Rs/MWh", "model": best_model_name(), "origin_date": origin, "count": len(rows), "rows": rows,
           "summary": {"minimum": values.min() if len(values) else None, "maximum": values.max() if len(values) else None,
                       "average": values.mean() if len(values) else None},
           "confidence_interval": chosen["interval_source"].iloc[0] if len(chosen) else None,
           "note": "Each value is the average price of that day."}
    if include_history:
        days = get_days()["price"].dropna()
        out["history"] = [{"date": d, "mcp": v} for d, v in days.loc[origin - pd.Timedelta(days=60):origin].items()]
    return safe(out)


@router.get("")
def forecast(frequency: str = Query("daily", pattern="^(block|hourly|daily)$"), horizon: int = Query(7, ge=1, le=7), origin_date: Optional[str] = None,
             start_date: Optional[str] = None, end_date: Optional[str] = None, include_history: bool = True):
    if frequency == "block":
        return pending("block_forecast")
    if frequency == "hourly":
        return pending("hourly_forecast")
    return daily_forecast(origin_date, start_date, end_date, horizon, include_history)


@router.get("/daily")
def forecast_daily(horizon: int = Query(7, ge=1, le=7), origin_date: Optional[str] = None, start_date: Optional[str] = None,
                   end_date: Optional[str] = None, include_history: bool = False):
    return daily_forecast(origin_date, start_date, end_date, horizon, include_history)


@router.get("/hourly")
def forecast_hourly():
    return pending("hourly_forecast")


@router.get("/blocks")
def forecast_blocks():
    return pending("block_forecast")


class PredictRequest(BaseModel):
    origin_date: Optional[str] = Field(None, description="Last day of data to use, YYYY-MM-DD. Default: the last day with data.")
    horizon: int = Field(7, ge=1, le=7)


@router.post("/predict")
def make_prediction(request: PredictRequest):
    days = get_days()
    origin = parse_date(request.origin_date, "origin_date") or days["price"].last_valid_index()
    result, in_sample = predict(origin, request.horizon)
    saved = get_model()
    result["model"], result["created_at"], result["in_sample"] = saved["name"], datetime.now().isoformat(timespec="seconds"), in_sample
    try:
        result.to_sql(HISTORY_TABLE, engine, if_exists="append", index=False)
    except Exception:
        log.exception("could not save prediction history")
    actual = days["price"].dropna()
    result["actual_mcp"] = [actual.get(d) for d in result["date"]]
    framed = with_interval(result)
    log.info("prediction origin=%s horizon=%s in_sample=%s", origin.date(), request.horizon, in_sample)
    return safe({"model": saved["name"], "model_trained_on": saved["trained_on"], "origin_date": origin, "horizon": request.horizon, "in_sample": in_sample,
                 "warning": ("The model was trained on data that includes these days, so this is not a fair test of accuracy." if in_sample else None),
                 "rows": [{"date": r["date"], "days_ahead": int(r["days_ahead"]), "predicted_mcp": r["forecast_avg_price_rs_mwh"], "low": r["low"], "high": r["high"],
                           "actual_mcp": r["actual_mcp"]} for _, r in framed.iterrows()]})


@router.get("/history")
def history(limit: int = Query(200, ge=1, le=2000)):
    days = get_days()["price"].dropna()
    saved = get_forecasts()
    if not saved.empty:
        saved["actual_mcp"] = [days.get(d) for d in saved["date"]]
        saved["miss"] = (saved["actual_mcp"] - saved["forecast_avg_price_rs_mwh"]).abs()
        saved = saved.sort_values(["origin_date", "date"], ascending=False).head(limit)
    api_calls = pd.DataFrame()
    if inspect(engine).has_table(HISTORY_TABLE):
        api_calls = pd.read_sql(f"SELECT * FROM {HISTORY_TABLE}", engine).sort_values("created_at", ascending=False).head(limit)
    return safe({"scheduled_forecasts": saved, "api_predictions": api_calls,
                 "note": "scheduled_forecasts are saved by forecast.py (daily run). api_predictions are made through POST /api/forecast/predict."})


@router.get("/export")
def export(format: str = Query("csv", pattern="^(csv|xlsx)$"), origin_date: Optional[str] = None, horizon: int = Query(7, ge=1, le=7)):
    data = daily_forecast(origin_date, None, None, horizon, False)
    frame = pd.DataFrame(data["rows"])[["date", "days_ahead", "predicted_mcp", "low", "high"]]
    frame["date"] = frame["date"].astype(str).str[:10]
    frame.columns = ["date", "days_ahead", "predicted_mcp_rs_per_mwh", "likely_low", "likely_high"]
    name = f"forecast_{str(data['origin_date'])[:10]}"
    if format == "csv":
        return StreamingResponse(io.StringIO(frame.to_csv(index=False)), media_type="text/csv", headers={"Content-Disposition": f"attachment; filename={name}.csv"})
    buffer = io.BytesIO()
    frame.to_excel(buffer, index=False, sheet_name="Forecast")
    buffer.seek(0)
    return StreamingResponse(buffer, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                             headers={"Content-Disposition": f"attachment; filename={name}.xlsx"})