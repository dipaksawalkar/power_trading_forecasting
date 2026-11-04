"""POST /api/trading/simulate : an electricity buying backtest on past prices.

Each 7-day window: choose the cheapest days by forecast, pay the REAL price of those days. Compare with flat buying,
the baseline forecast (same weekday N days ago) and a perfect forecast (hindsight, for backtesting only).
SIMULATED savings are not realised financial savings.
"""
import logging
from datetime import date
from typing import Literal, Optional

import pandas as pd
from fastapi import APIRouter
from pydantic import BaseModel, Field

from backend.data import ApiError, backtest, best_model_name, get_forecasts, get_test, parse_date, pending, safe

router = APIRouter(prefix="/api/trading", tags=["trading"])
log = logging.getLogger("api.trading")


class SimulateRequest(BaseModel):
    days_to_buy: int = Field(3, ge=1, le=6, description="Days to buy on inside each 7-day window")
    daily_requirement_mwh: float = Field(1.0, gt=0, description="Energy bought on each selected day (MWh)")
    reference: Literal["flat", "baseline"] = Field("flat", description="What the savings are measured against")
    start_date: Optional[str] = Field(None, description="First forecast origin day to include (YYYY-MM-DD)")
    end_date: Optional[str] = Field(None, description="Last forecast origin day to include")
    granularity: Literal["day", "block"] = "day"
    blocks_per_day: int = 96
    blocks_to_buy: int = 48


def cost_block(total, reference_total, windows):
    return {"total_cost": total, "savings": reference_total - total, "savings_pct": (1 - total / reference_total) * 100 if reference_total else None,
            "average_cost_per_window": total / windows}


@router.post("/simulate")
def simulate(request: SimulateRequest):
    if request.granularity == "block":
        return pending("block_trading_simulation")
    test = get_test()
    best = best_model_name()
    costs = backtest(test, best, request.days_to_buy, parse_date(request.start_date, "start_date"), parse_date(request.end_date, "end_date"))
    if costs.empty:
        raise ApiError(422, "No complete 7-day windows for these dates.", f"Test period: {test['day'].min().date()} to {test['day'].max().date()}.")
    r = request.daily_requirement_mwh
    totals = {k: float(costs[k].sum() * r) for k in ["flat", "forecast", "baseline", "perfect"]}
    reference_total = totals["flat"] if request.reference == "flat" else totals["baseline"]
    n = len(costs)
    strategies = {"flat": cost_block(totals["flat"], reference_total, n), "ml_forecast": cost_block(totals["forecast"], reference_total, n),
                  "historical_baseline": cost_block(totals["baseline"], reference_total, n),
                  "perfect_forecast_benchmark": {**cost_block(totals["perfect"], reference_total, n), "note": "Hindsight. Backtesting only, not achievable."}}

    # worst 10% of windows: where the ML strategy saved least against flat buying
    costs = costs.assign(saving=(costs["flat"] - costs["forecast"]) * r)
    worst = costs.nsmallest(max(1, int(round(len(costs) * 0.1))), "saving")
    worst_cost = float(costs["forecast"].quantile(0.9) * r)
    worst_flat = float(costs["flat"].quantile(0.9) * r)

    # recommendation for the latest forecast: the cheapest days are the suggested days to buy
    recommendation = None
    forecasts = get_forecasts()
    if not forecasts.empty:
        origin = forecasts["origin_date"].max()
        latest = forecasts[forecasts["origin_date"] == origin].sort_values("date")
        cheapest = set(latest.nsmallest(request.days_to_buy, "forecast_avg_price_rs_mwh")["date"])
        recommendation = {"origin_date": origin, "days": [{"date": d, "predicted_mcp": p, "recommended_to_buy": d in cheapest,
                                                           "estimated_cost": p * r if d in cheapest else None} for d, p in zip(latest["date"], latest["forecast_avg_price_rs_mwh"])],
                          "estimated_total_cost": float(latest[latest["date"].isin(cheapest)]["forecast_avg_price_rs_mwh"].sum() * r)}
    log.info("simulation days_to_buy=%s windows=%s", request.days_to_buy, n)
    return safe({
        "simulated": True,
        "disclaimer": "These are SIMULATED savings from a backtest on past prices. They are not actual realised financial savings.",
        "settings": request.model_dump(), "model": best, "windows": n,
        "period": {"first_origin": costs["origin"].min(), "last_origin": costs["origin"].max()},
        "unit": "Rs", "reference": request.reference, "strategies": strategies,
        "cost_reduction_vs_reference": {"ml_forecast": strategies["ml_forecast"]["savings"], "historical_baseline": strategies["historical_baseline"]["savings"]},
        "worst_10_percent": {"windows": int(len(worst)), "ml_cost_at_90th_percentile": worst_cost, "flat_cost_at_90th_percentile": worst_flat,
                             "cost_cut_pct": (1 - worst_cost / worst_flat) * 100 if worst_flat else None,
                             "worst_windows": [{"origin": row["origin"], "ml_cost": row["forecast"] * r, "flat_cost": row["flat"] * r, "saving": row["saving"]} for _, row in worst.iterrows()]},
        "daily_recommendation": recommendation,
        "pending": {"block_level": "Choosing cheaper 15-minute blocks inside a day is pending integration (needs the 15-minute model)."},
    })