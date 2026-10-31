"""Simple forecasts that any real model must beat.

Run from the project folder:   python -m src.models.baselines

Test period = the last 120 days. Rows built from filled-in prices are skipped.
"""
import mlflow
import numpy as np
import pandas as pd

from src.models.metrics import mape

from src.db import engine

TEST_DAYS = 120

data = pd.read_sql("SELECT * FROM features", engine, parse_dates=["timestamp"])
data = data[data["price_imputed"] == 0]

test_start = data["timestamp"].max().normalize() - pd.Timedelta(days=TEST_DAYS - 1)
train = data[data["timestamp"] < test_start]
test = data[data["timestamp"] >= test_start]
print(f"Train: {len(train):,} rows | Test: {len(test):,} rows ({test['timestamp'].min().date()} to {test['timestamp'].max().date()})")

# each baseline = one column that is used as the forecast
forecasts = {
    "same_time_7_days_ago": test["price_lag_7d"],
    "same_time_14_days_ago": test["price_lag_14d"],
    "average_of_last_4_weeks": test["price_avg_4weeks"],
    "one_fixed_average": pd.Series(train["mcp_rs_mwh"].mean(), index=test.index),
}

mlflow.set_tracking_uri("sqlite:///mlflow.db")
mlflow.set_experiment("dam_baselines")

print(f"\n{'forecast':<28}{'MAE':>8}{'RMSE':>8}{'MAPE %':>9}")
for name, forecast in forecasts.items():
    error = test["mcp_rs_mwh"] - forecast
    mae = error.abs().mean()
    rmse = np.sqrt((error ** 2).mean())
    mape_value = mape(test["mcp_rs_mwh"], forecast)
    print(f"{name:<28}{mae:>8.0f}{rmse:>8.0f}{mape_value:>9.1f}")

    with mlflow.start_run(run_name=name):
        mlflow.set_tag("stage", "baseline")
        mlflow.log_param("test_days", TEST_DAYS)
        mlflow.log_param("test_start", str(test_start.date()))
        mlflow.log_metric("mae", mae)
        mlflow.log_metric("rmse", rmse)
        mlflow.log_metric("mape", mape_value)