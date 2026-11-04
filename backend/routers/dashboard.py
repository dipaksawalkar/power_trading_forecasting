"""GET /api/dashboard/summary : the numbers for the Overview KPI cards."""
import logging

import pandas as pd
from fastapi import APIRouter

from backend.data import (PENDING_ITEMS, backtest, best_model_name, get_clean, get_days, get_forecasts, get_model, get_test, safe, scores)

router = APIRouter(prefix="/api/dashboard", tags=["dashboard"])
log = logging.getLogger("api.dashboard")


@router.get("/summary")
def summary():
    days, clean, forecasts = get_days(), get_clean(), get_forecasts()
    test = get_test(required=False)
    prices = days["price"].dropna()
    last_block = clean.iloc[-1]
    out = {"latest_mcp": {"value": last_block["mcp_rs_mwh"], "timestamp": last_block["timestamp"], "unit": "Rs/MWh",
                          "latest_day_average": prices.iloc[-1], "latest_day": prices.index[-1],
                          "change_vs_previous_day_pct": (prices.iloc[-1] / prices.iloc[-2] - 1) * 100 if len(prices) > 1 else None}}

    if forecasts.empty:
        out["forecast"] = None
    else:
        origin = forecasts["origin_date"].max()
        latest = forecasts[forecasts["origin_date"] == origin]
        values = latest["forecast_avg_price_rs_mwh"]
        week = prices.tail(7).mean()
        out["forecast"] = {"origin_date": origin, "from": latest["date"].min(), "to": latest["date"].max(),
                           "average": values.mean(), "lowest": values.min(), "lowest_day": latest.loc[values.idxmin(), "date"],
                           "highest": values.max(), "highest_day": latest.loc[values.idxmax(), "date"],
                           "average_vs_last_7_days_pct": (values.mean() / week - 1) * 100, "unit": "Rs/MWh", "frequency": "daily"}

    if test is None:
        out["model"], out["savings"] = None, None
    else:
        best = best_model_name()
        overall, base = scores(test, best), scores(test, "same_day_N_days_ago")
        day1 = scores(test[test["days_ahead"] == 1], best)
        out["model"] = {"name": best, "test_days": int(test["day"].nunique()), "mae": overall["mae"], "mape": overall["mape"], "wape": overall["wape"],
                        "rmse": overall["rmse"], "day1_mae": day1["mae"], "day1_mape": day1["mape"], "day1_wape": day1["wape"],
                        "baseline_mae": base["mae"], "mae_better_than_baseline_pct": (1 - overall["mae"] / base["mae"]) * 100,
                        "trained_on": get_model()["trained_on"], "source": "data/processed/rolling_compare.csv (rolling test)"}
        costs = backtest(test, best, 3)
        out["savings"] = {"simulated": True, "days_to_buy": 3, "window_days": 7, "windows": int(len(costs)),
                          "forecast_vs_flat_pct": (1 - costs["forecast"].sum() / costs["flat"].sum()) * 100,
                          "baseline_vs_flat_pct": (1 - costs["baseline"].sum() / costs["flat"].sum()) * 100,
                          "perfect_vs_flat_pct": (1 - costs["perfect"].sum() / costs["flat"].sum()) * 100,
                          "note": "Simulated backtest on past prices. It is not realised financial saving."}
    out["pending"] = {k: PENDING_ITEMS[k] for k in ["block_forecast", "hourly_forecast", "precipitation"]}
    return safe(out)