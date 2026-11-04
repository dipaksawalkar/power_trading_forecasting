"""Market and weather analytics from the cleaned 15-minute table.

GET /api/market/historical   prices and volumes, as blocks, hours or days, with date/month/year/time filters
GET /api/market/analytics    peak and off-peak, distribution, daily and monthly trends, volatility
GET /api/weather/historical  weather and price over time
GET /api/weather/relationship  weather against price, and how much the model leans on weather
"""
import logging

import numpy as np
import pandas as pd
from fastapi import APIRouter, Query

from backend.data import ApiError, PENDING_ITEMS, get_clean, get_days, get_model, parse_date, safe

router = APIRouter(prefix="/api", tags=["market and weather"])
log = logging.getLogger("api.market")
MAX_BLOCK_ROWS = 20000


def filtered(start, end, year, month, hour_from, hour_to):
    clean = get_clean()
    s, e = parse_date(start, "start"), parse_date(end, "end")
    if s is not None:
        clean = clean[clean["timestamp"] >= s]
    if e is not None:
        clean = clean[clean["timestamp"] < e + pd.Timedelta(days=1)]
    if year:
        clean = clean[clean["timestamp"].dt.year == year]
    if month:
        clean = clean[clean["timestamp"].dt.month == month]
    if hour_from is not None and hour_to is not None:
        clean = clean[clean["timestamp"].dt.hour.between(hour_from, hour_to)]
    return clean


def resample(df, frequency, columns):
    if frequency == "block":
        out = df[["timestamp"] + columns].copy()
        out["block_number"] = out["timestamp"].dt.hour * 4 + out["timestamp"].dt.minute // 15 + 1
        return out
    rule = {"hourly": "h", "daily": "D", "monthly": "MS"}[frequency]
    return df.set_index("timestamp")[columns].resample(rule).mean().dropna(how="all").reset_index()


@router.get("/market/historical")
def historical(start: str = None, end: str = None, frequency: str = Query("daily", pattern="^(block|hourly|daily|monthly)$"),
               year: int = None, month: int = Query(None, ge=1, le=12), hour_from: int = Query(None, ge=0, le=23), hour_to: int = Query(None, ge=0, le=23)):
    df = filtered(start, end, year, month, hour_from, hour_to)
    if df.empty:
        return safe({"frequency": frequency, "count": 0, "rows": [], "message": "No data for these filters."})
    if frequency == "block" and len(df) > MAX_BLOCK_ROWS:
        raise ApiError(422, f"{len(df):,} blocks selected; the limit is {MAX_BLOCK_ROWS:,}.", "Choose a shorter date range or use hourly or daily frequency.")
    columns = ["mcp_rs_mwh", "mcv_mw", "scheduled_volume_mw"]
    out = resample(df, frequency, columns).rename(columns={"mcp_rs_mwh": "mcp", "mcv_mw": "mcv", "scheduled_volume_mw": "final_scheduled_volume"})
    return safe({"frequency": frequency, "count": len(out), "units": {"mcp": "Rs/MWh", "mcv": "MW", "final_scheduled_volume": "MW"},
                 "note": "Hourly and daily rows are averages of the 15-minute blocks.", "rows": out})


@router.get("/market/analytics")
def analytics(start: str = None, end: str = None, peak_from: int = Query(18, ge=0, le=23), peak_to: int = Query(22, ge=0, le=23)):
    df = filtered(start, end, None, None, None, None)
    if df.empty:
        return safe({"message": "No data for these dates."})
    df = df.copy()
    df["hour"] = df["timestamp"].dt.hour
    df["is_peak"] = df["hour"].between(peak_from, peak_to)
    peak, off = df[df["is_peak"]]["mcp_rs_mwh"], df[~df["is_peak"]]["mcp_rs_mwh"]
    daily = df.set_index("timestamp")["mcp_rs_mwh"].resample("D").agg(["mean", "std", "min", "max"]).dropna(how="all")
    monthly = df.set_index("timestamp")[["mcp_rs_mwh", "mcv_mw", "scheduled_volume_mw"]].resample("MS").mean().dropna(how="all")
    counts, edges = np.histogram(df["mcp_rs_mwh"], bins=30)
    volatility = pd.DataFrame({"daily_std": daily["std"], "rolling_30d_mean_of_daily_std": daily["std"].rolling(30, min_periods=10).mean(),
                               "daily_range": daily["max"] - daily["min"]})
    return safe({
        "range": {"from": df["timestamp"].min(), "to": df["timestamp"].max(), "blocks": len(df)},
        "peak_definition": f"Peak = {peak_from}:00 to {peak_to}:59. Off-peak = every other hour.",
        "peak_offpeak": {"peak_mean": peak.mean(), "offpeak_mean": off.mean(), "peak_premium_pct": (peak.mean() / off.mean() - 1) * 100},
        "by_hour": df.groupby("hour")["mcp_rs_mwh"].agg(["mean", "min", "max"]).reset_index().rename(columns={"mean": "avg_mcp"}),
        "distribution": [{"from": edges[i], "to": edges[i + 1], "count": int(counts[i])} for i in range(len(counts))],
        "share_at_price_cap_pct": float((df["mcp_rs_mwh"] >= 9999).mean() * 100),
        "daily": daily.reset_index().rename(columns={"timestamp": "date", "mean": "avg_mcp"}),
        "monthly": monthly.reset_index().rename(columns={"timestamp": "month", "mcp_rs_mwh": "avg_mcp", "mcv_mw": "avg_mcv", "scheduled_volume_mw": "avg_final_scheduled_volume"}),
        "volatility": volatility.reset_index().rename(columns={"timestamp": "date"}),
        "price_summary": df["mcp_rs_mwh"].describe(),
    })


WEATHER = {"t2m": "Temperature (°C)", "qv2m": "Specific humidity (g/kg)", "clrsky_sfc_sw_dwn": "Clear-sky solar radiation (kWh/m²/hour)", "ws10m": "Wind speed at 10 m (m/s)"}


@router.get("/weather/historical")
def weather_historical(start: str = None, end: str = None, frequency: str = Query("daily", pattern="^(hourly|daily|monthly)$")):
    df = filtered(start, end, None, None, None, None)
    if df.empty:
        return safe({"count": 0, "rows": [], "message": "No data for these dates."})
    out = resample(df, frequency, list(WEATHER) + ["mcp_rs_mwh"]).rename(columns={"mcp_rs_mwh": "mcp"})
    return safe({"frequency": frequency, "count": len(out), "variables": WEATHER,
                 "pending": {k: PENDING_ITEMS[k] for k in ["precipitation", "relative_humidity"]},
                 "note": "Weather is the average of six cities (Delhi, Mumbai, Kolkata, Chennai, Ahmedabad, Jaipur). Filled values are included.",
                 "rows": out})


@router.get("/weather/relationship")
def weather_relationship(start: str = None, end: str = None, horizon: int = Query(1, ge=1, le=7), max_points: int = Query(600, ge=50, le=3000)):
    days = get_days()
    s, e = parse_date(start, "start"), parse_date(end, "end")
    df = days[["price", "t2m", "qv2m", "clrsky", "ws10m"]].dropna()
    if s is not None:
        df = df[df.index >= s]
    if e is not None:
        df = df[df.index <= e]
    if len(df) < 10:
        return safe({"message": "Not enough days for these dates."})
    names = {"t2m": "Temperature", "qv2m": "Specific humidity", "clrsky": "Solar radiation", "ws10m": "Wind speed"}
    correlation = {names[c]: df["price"].corr(df[c]) for c in names}
    sample = df.sample(min(max_points, len(df)), random_state=0).sort_index()
    influence = None
    saved = get_model()
    model = saved["models"].get(horizon)
    if hasattr(model, "feature_importances_"):
        weather_inputs = [c for c in saved["inputs"] if c.split("_fresh")[0] in ("t2m", "clrsky", "ws10m", "qv2m")]
        total = float(np.sum(model.feature_importances_))
        influence = {"model": saved["name"], "horizon_days": horizon,
                     "weather_share_pct": float(sum(model.feature_importances_[saved["inputs"].index(c)] for c in weather_inputs) / total * 100),
                     "inputs": [{"input": c, "importance_pct": float(model.feature_importances_[saved["inputs"].index(c)] / total * 100)} for c in weather_inputs]}
    return safe({"days": len(df), "correlation_with_daily_price": correlation, "scatter": sample.reset_index().rename(columns={"day": "date", "index": "date"}),
                 "model_influence": influence or {"message": "The saved model type does not report feature importances."},
                 "note": "Correlation is not cause. The model's weather share shows how much it relies on weather."})