"""Daily monitoring: how wrong were our past forecasts, now that the real prices have arrived?

Run after the daily forecast:   python -m src.monitor.track_errors

What it does
  1. Reads every saved forecast (table forecast_daily) and the real daily prices.
  2. Keeps the forecasts whose day has now happened and writes them with their errors to table forecast_accuracy.
  3. Compares the recent live error with the error the model had in testing (rolling_compare.csv).
     Live error much worse than tested error  ->  status "degraded"  ->  retraining is recommended.
  4. Looks for a shift in the price level (last 28 days against the 90 days before).
  5. Writes data/forecasts/accuracy_summary.json (run_daily.py reads it) and logs to MLflow experiment dam_monitoring.
"""
import json
import os
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd

from src.db import engine

TABLE = "forecast_accuracy"
SUMMARY_FILE = Path("data/forecasts/accuracy_summary.json")
TEST_FILE = Path("data/processed/rolling_compare.csv")
MODEL_FILE = Path("models/best_daily.joblib")

RECENT_DAYS = 14        # judge the forecasts for the most recent 14 days
MIN_FORECASTS = 10      # need at least this many forecasts with a known real price
TOLERANCE = 1.30        # "degraded" when live error is more than 30% above the tested error
LEVEL_LIMITS = (0.75, 1.25)   # price level shift: 28-day mean vs the 90 days before


def match_forecasts(forecasts, days):
    """Attach the real price to each forecast whose day has happened, and compute the errors."""
    f = forecasts.rename(columns={"forecast_avg_price_rs_mwh": "forecast"}).copy()
    f["date"] = pd.to_datetime(f["date"]).dt.normalize()
    f["origin_date"] = pd.to_datetime(f["origin_date"]).dt.normalize()
    f["actual"] = f["date"].map(days["price"])
    f = f.dropna(subset=["actual", "forecast"])
    f["error"] = f["actual"] - f["forecast"]                       # positive = real price was higher
    f["abs_error"] = f["error"].abs()
    f["pct_error"] = np.where(f["actual"] > 0, f["abs_error"] / f["actual"] * 100, np.nan)
    columns = ["origin_date", "date", "days_ahead", "forecast", "actual", "error", "abs_error", "pct_error"]
    return f[columns].sort_values(["date", "days_ahead"]).reset_index(drop=True)


def reference_mae(test, model_name):
    """The error the model had in testing: overall and for each forecast day (1 to 7)."""
    error = (test["actual"] - test[model_name]).abs()
    return {"overall": float(error.mean()), "by_days_ahead": {int(h): float(v) for h, v in error.groupby(test["days_ahead"]).mean().items()}}


def judge(matched, reference, recent_days=RECENT_DAYS, tolerance=TOLERANCE, min_forecasts=MIN_FORECASTS):
    """Is the live error still close to the tested error?"""
    if matched.empty:
        return {"status": "no_actuals_yet", "forecasts_judged": 0, "retrain_recommended": False,
                "message": "No forecast has a real price yet. Check again after the forecast days have passed."}
    last_day = matched["date"].max()
    recent = matched[matched["date"] > last_day - pd.Timedelta(days=recent_days)]
    n = len(recent)
    live_mae = float(recent["abs_error"].mean())
    expected = float(recent["days_ahead"].map(reference["by_days_ahead"]).fillna(reference["overall"]).mean())
    ratio = live_mae / expected if expected else None
    if n < min_forecasts:
        status, message = "not_enough_data", f"Only {n} forecasts judged so far; need {min_forecasts}."
    elif ratio > tolerance:
        status, message = "degraded", f"Live error is {ratio:.2f}x the tested error (limit {tolerance:.2f}x). Retraining is recommended."
    else:
        status, message = "ok", f"Live error is {ratio:.2f}x the tested error (limit {tolerance:.2f}x)."
    return {"status": status, "message": message, "retrain_recommended": status == "degraded", "forecasts_judged": int(n),
            "window_days": int(recent_days), "last_judged_day": str(last_day.date()), "live_mae": live_mae, "expected_mae": expected,
            "error_ratio": ratio, "live_mape": float(recent["pct_error"].mean()), "bias": float(recent["error"].mean()),
            "bias_note": "bias = average (real - forecast); positive means the model forecast too low"}


def price_level_shift(days, limits=LEVEL_LIMITS):
    """Has the price level moved? Last 28 days against the 90 days before them."""
    prices = days["price"].dropna()
    if len(prices) < 120:
        return None
    recent, before = float(prices.tail(28).mean()), float(prices.iloc[-118:-28].mean())
    ratio = recent / before
    return {"last_28d_mean": recent, "previous_90d_mean": before, "ratio": ratio, "shifted": bool(ratio < limits[0] or ratio > limits[1])}


def build_summary(matched, days, test, model_name):
    summary = judge(matched, reference_mae(test, model_name))
    summary.update({"checked_at": datetime.now().isoformat(timespec="seconds"), "model": model_name,
                    "data_last_day": str(days["price"].last_valid_index().date()), "price_level": price_level_shift(days)})
    return summary


def main():
    import joblib
    import mlflow
    from sqlalchemy import inspect
    from src.features.daily_features import load_days

    if not inspect(engine).has_table("forecast_daily"):
        print("No saved forecasts yet (table forecast_daily). Run the daily forecast first.")
        return
    forecasts = pd.read_sql("SELECT * FROM forecast_daily", engine, parse_dates=["origin_date", "date"])
    days = load_days()
    matched = match_forecasts(forecasts, days)
    test = pd.read_csv(TEST_FILE, parse_dates=["day"])
    model_name = joblib.load(MODEL_FILE)["name"]

    matched.to_sql(TABLE, engine, if_exists="replace", index=False)
    summary = build_summary(matched, days, test, model_name)
    SUMMARY_FILE.parent.mkdir(parents=True, exist_ok=True)
    SUMMARY_FILE.write_text(json.dumps(summary, indent=2, default=str))

    print(f"Forecasts with a real price so far: {len(matched)} (of {len(forecasts)} saved)")
    print(f"Status: {summary['status']}. {summary['message']}")
    if summary.get("live_mae") is not None:
        print(f"Live MAE {summary['live_mae']:,.0f} | tested MAE {summary['expected_mae']:,.0f} | live MAPE {summary['live_mape']:.1f}% | bias {summary['bias']:+,.0f}")
    shift = summary["price_level"]
    if shift:
        print(f"Price level: last 28 days {shift['last_28d_mean']:,.0f} vs previous 90 days {shift['previous_90d_mean']:,.0f}"
              f" ({'SHIFTED' if shift['shifted'] else 'stable'})")

    mlflow.set_tracking_uri(os.getenv("MLFLOW_TRACKING_URI", "sqlite:///mlflow.db"))
    mlflow.set_experiment("dam_monitoring")
    with mlflow.start_run(run_name=f"monitor_{summary['data_last_day']}"):
        mlflow.set_tags({"status": summary["status"], "model": model_name, "retrain_recommended": str(summary["retrain_recommended"])})
        mlflow.log_param("data_last_day", summary["data_last_day"])
        for key in ["forecasts_judged", "live_mae", "expected_mae", "error_ratio", "live_mape", "bias"]:
            if summary.get(key) is not None:
                mlflow.log_metric(key, summary[key])
        if shift:
            mlflow.log_metric("price_level_ratio", shift["ratio"])
        mlflow.log_artifact(str(SUMMARY_FILE))


if __name__ == "__main__":
    main()
