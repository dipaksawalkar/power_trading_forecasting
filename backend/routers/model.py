"""Model performance. Metrics come from MLflow (experiment dam_daily_comparison); R2 and the chart data come from the
rolling test file, because R2 is not logged in MLflow.

GET /api/model/metrics?model=...&horizon=...   one model in detail
GET /api/model/comparison                      every model side by side
"""
import logging

import numpy as np
import pandas as pd
from fastapi import APIRouter, Query

from backend.data import (ApiError, MODEL_NAMES, PENDING_ITEMS, best_model_name, get_model, get_test, latest_comparison_runs, model_columns, safe, scores)

router = APIRouter(prefix="/api/model", tags=["model"])
log = logging.getLogger("api.model")


def mlflow_scores(run):
    m = run.data.metrics
    return {"mae": m.get("MAE"), "rmse": m.get("RMSE"), "mape": m.get("MAPE_pct"), "wape": m.get("WAPE_pct"), "run_id": run.info.run_id,
            "run_date": run.info.start_time}


@router.get("/comparison")
def comparison():
    test = get_test()
    runs = latest_comparison_runs()
    best = best_model_name()
    rows = []
    for name in model_columns(test):
        row = {"model": name, "label": MODEL_NAMES.get(name, name), "is_baseline": name == "same_day_N_days_ago", "is_saved_model": name == best}
        calculated = scores(test, name)
        row.update({"r2": calculated["r2"], "test_rows": calculated["n"]})
        if name in runs:
            row.update(mlflow_scores(runs[name]))
            row["source"] = "MLflow (dam_daily_comparison); R2 calculated from rolling_compare.csv"
        else:
            row.update({k: calculated[k] for k in ["mae", "rmse", "mape", "wape"]})
            row.update({"run_id": None, "source": "rolling_compare.csv (not found in MLflow)"})
        rows.append(row)
    models_only = [r for r in rows if not r["is_baseline"]]
    best_by_mae = min(models_only, key=lambda r: r["mae"])["model"]
    for r in rows:
        r["best_performing"] = r["model"] == best_by_mae
    rows.sort(key=lambda r: r["mae"])
    return safe({"unit": "Rs/MWh", "target": "daily average price", "test_days": int(test["day"].nunique()), "best_model": best_by_mae, "saved_model": best,
                 "models": rows, "not_trained": {k: PENDING_ITEMS[k] for k in ["xgboost", "linear_regression"]}})


@router.get("/metrics")
def metrics(model: str = None, horizon: int = Query(None, ge=1, le=7)):
    test = get_test()
    name = model or best_model_name()
    if name not in model_columns(test):
        raise ApiError(404, f"Unknown model '{name}'.", f"Choose one of: {', '.join(model_columns(test))}")
    frame = test if horizon is None else test[test["days_ahead"] == horizon]
    runs = latest_comparison_runs()
    overall = scores(frame, name)
    source = "calculated from rolling_compare.csv"
    if horizon is None and name in runs:
        overall.update({k: v for k, v in mlflow_scores(runs[name]).items() if k in ("mae", "rmse", "mape", "wape", "run_id")})
        source = "MLflow (dam_daily_comparison); R2 from rolling_compare.csv"
    by_horizon = []
    for h, g in test.groupby("days_ahead"):
        s, b = scores(g, name), scores(g, "same_day_N_days_ago")
        by_horizon.append({"days_ahead": int(h), "mae": s["mae"], "rmse": s["rmse"], "mape": s["mape"], "wape": s["wape"], "baseline_mae": b["mae"],
                           "mae_better_than_baseline_pct": (1 - s["mae"] / b["mae"]) * 100})
    residual = (frame["actual"] - frame[name]).to_numpy()
    counts, edges = np.histogram(residual, bins=30)
    series = frame.sort_values("day")[["day", "days_ahead", "actual", name]].rename(columns={"day": "date", name: "predicted"})
    return safe({"model": name, "label": MODEL_NAMES.get(name, name), "horizon_days": horizon, "is_saved_model": name == best_model_name(),
                 "metrics": overall, "metrics_source": source, "error_by_horizon": by_horizon,
                 "residual_distribution": {"definition": "actual minus predicted (Rs/MWh)", "mean": residual.mean(), "std": residual.std(),
                                           "bins": [{"from": edges[i], "to": edges[i + 1], "count": int(counts[i])} for i in range(len(counts))]},
                 "actual_vs_predicted": series, "model_trained_on": get_model()["trained_on"]})