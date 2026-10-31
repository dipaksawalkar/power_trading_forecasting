"""One LightGBM model for each forecast day (1 to 7) and a rolling test over the last 120 days.

Run from the project folder:   python -m src.models.train_by_day     (takes about 10 minutes)

Every week of the test:  train the 7 models on everything before the week, then use them on every day of that week.
For each forecast day 1 to 7 this gives a score over all weekdays (a real daily forecast would also meet every weekday).
Then move forward one week and repeat. The models are up to 6 days older than in daily use, so the scores are slightly cautious.
The same 120 days as baselines.py and train.py, so the scores can be compared directly.
"""
from pathlib import Path

import joblib
import matplotlib.pyplot as plt
import mlflow
import numpy as np
import pandas as pd
from lightgbm import LGBMRegressor

from src.db import CLEAN_TABLE, engine
from src.features.horizon_features import make_horizon_features
from src.models.metrics import mape

pd.set_option("display.width", 200)          # show all columns of the tables below

TEST_DAYS = 120
PARAMS = dict(objective="regression_l1", n_estimators=300, learning_rate=0.05, num_leaves=31, min_child_samples=50,
              subsample=0.8, subsample_freq=1, colsample_bytree=0.8, random_state=42, verbose=-1)

# ------------------------------------------------------------
# 1. Features for each forecast day
# ------------------------------------------------------------
clean = pd.read_sql(f"SELECT * FROM {CLEAN_TABLE}", engine, parse_dates=["timestamp"])
tables = {}
for days_ahead in range(1, 8):
    table = make_horizon_features(clean, days_ahead)
    tables[days_ahead] = table[table["price_imputed"] == 0].reset_index(drop=True)     # skip made-up prices

inputs = [c for c in tables[1].columns if c not in ["timestamp", "mcp_rs_mwh", "price_imputed"]]
last_time = tables[7]["timestamp"].max()
test_start = last_time.normalize() - pd.Timedelta(days=TEST_DAYS - 1)
print(f"{len(inputs)} features | test from {test_start.date()} to {last_time.date()}")

# ------------------------------------------------------------
# 2. Rolling test, one forecast per week
# ------------------------------------------------------------
end = last_time + pd.Timedelta(minutes=15)
weeks = []
start = test_start
while start < end:
    weeks.append(start)
    start += pd.Timedelta(days=7)

parts = []
for week_number, week_start in enumerate(weeks, 1):
    print(f"week {week_number}/{len(weeks)}  starting {week_start.date()}", flush=True)
    for days_ahead in range(1, 8):
        table = tables[days_ahead]
        test = table[(table["timestamp"] >= week_start) & (table["timestamp"] < week_start + pd.Timedelta(days=7))]
        if test.empty:
            continue
        train = table[table["timestamp"] < week_start]                  # only what was known before the week began
        model = LGBMRegressor(**PARAMS).fit(train[inputs], train["mcp_rs_mwh"])
        part = test[["timestamp", "mcp_rs_mwh"]].copy()
        part["forecast"] = np.clip(model.predict(test[inputs]), 0, 10000)
        part["days_ahead"] = days_ahead
        part["same_time_7_days_ago"] = test["price_lag_7d"]
        part["same_time_days_ahead_ago"] = test["price_fresh"]
        parts.append(part)

result = pd.concat(parts)
result["abs_error"] = (result["mcp_rs_mwh"] - result["forecast"]).abs()

# ------------------------------------------------------------
# 3. Scores
# ------------------------------------------------------------
def mae(a, b):
    return (a - b).abs().mean()

def rmse(a, b):
    return float(np.sqrt(((a - b) ** 2).mean()))

by_day = pd.DataFrame({
    "model_MAE": result.groupby("days_ahead").apply(lambda g: mae(g["mcp_rs_mwh"], g["forecast"]), include_groups=False),
    "same_time_N_days_ago_MAE": result.groupby("days_ahead").apply(lambda g: mae(g["mcp_rs_mwh"], g["same_time_days_ahead_ago"]), include_groups=False),
    "same_time_7_days_ago_MAE": result.groupby("days_ahead").apply(lambda g: mae(g["mcp_rs_mwh"], g["same_time_7_days_ago"]), include_groups=False),
}).round(0)
by_day_mape = pd.DataFrame({
    "model_MAPE_%": result.groupby("days_ahead").apply(lambda g: mape(g["mcp_rs_mwh"], g["forecast"]), include_groups=False),
    "same_time_N_days_ago_MAPE_%": result.groupby("days_ahead").apply(lambda g: mape(g["mcp_rs_mwh"], g["same_time_days_ahead_ago"]), include_groups=False),
    "same_time_7_days_ago_MAPE_%": result.groupby("days_ahead").apply(lambda g: mape(g["mcp_rs_mwh"], g["same_time_7_days_ago"]), include_groups=False),
}).round(1)
print("\nMAE for each forecast day:")
print(by_day)
print("\nMAPE (%) for each forecast day:")
print(by_day_mape)

naive_mae = mae(result["mcp_rs_mwh"], result["same_time_days_ahead_ago"])
naive_rmse = rmse(result["mcp_rs_mwh"], result["same_time_days_ahead_ago"])
naive_mape = mape(result["mcp_rs_mwh"], result["same_time_days_ahead_ago"])
overall_mape = mape(result["mcp_rs_mwh"], result["forecast"])
base_mape = mape(result["mcp_rs_mwh"], result["same_time_7_days_ago"])
overall_mae = mae(result["mcp_rs_mwh"], result["forecast"])
overall_rmse = rmse(result["mcp_rs_mwh"], result["forecast"])
base_mae = mae(result["mcp_rs_mwh"], result["same_time_7_days_ago"])
base_rmse = rmse(result["mcp_rs_mwh"], result["same_time_7_days_ago"])
print(f"\n{'':<28}{'MAE':>8}{'RMSE':>8}{'MAPE %':>9}")
print(f"{'baseline: 7 days ago':<28}{base_mae:>8.0f}{base_rmse:>8.0f}{base_mape:>9.1f}")
print(f"{'baseline: N days ago':<28}{naive_mae:>8.0f}{naive_rmse:>8.0f}{naive_mape:>9.1f}   (same time as the forecast day's own lag)")
print(f"{'one model per forecast day':<28}{overall_mae:>8.0f}{overall_rmse:>8.0f}{overall_mape:>9.1f}")

# ------------------------------------------------------------
# 4. MLflow
# ------------------------------------------------------------
mlflow.set_tracking_uri("sqlite:///mlflow.db")
mlflow.set_experiment("dam_models")
with mlflow.start_run(run_name="lightgbm_by_forecast_day"):
    mlflow.set_tag("stage", "model")
    mlflow.log_param("model", "lightgbm, one per forecast day")
    mlflow.log_param("test_days", TEST_DAYS)
    mlflow.log_param("features", len(inputs))
    mlflow.log_params({"lgbm_" + key: value for key, value in PARAMS.items()})
    mlflow.log_metric("mae", overall_mae)
    mlflow.log_metric("rmse", overall_rmse)
    mlflow.log_metric("mape", overall_mape)
    mlflow.log_metric("baseline_mape", base_mape)
    mlflow.log_metric("baseline_n_days_ago_mape", naive_mape)
    mlflow.log_metric("baseline_mae", base_mae)
    mlflow.log_metric("baseline_n_days_ago_mae", naive_mae)
    mlflow.log_metric("baseline_n_days_ago_rmse", naive_rmse)
    mlflow.log_metric("mae_better_than_baseline_pct", (base_mae - overall_mae) / base_mae * 100)
    for days_ahead, value in by_day_mape["model_MAPE_%"].items():
        mlflow.log_metric("mape_by_days_ahead", value, step=int(days_ahead))
    for days_ahead, row in by_day.iterrows():
        mlflow.log_metric("mae_by_days_ahead", row["model_MAE"], step=int(days_ahead))
        mlflow.log_metric("baseline_mae_by_days_ahead", row["same_time_7_days_ago_MAE"], step=int(days_ahead))

    by_day.plot(marker="o", figsize=(8, 4), title="Error by forecast day")
    plt.xlabel("Forecast day")
    plt.ylabel("MAE (Rs/MWh)")
    mlflow.log_figure(plt.gcf(), "mae_by_forecast_day.png")
    plt.close()

    last = result[result["timestamp"] >= result["timestamp"].max() - pd.Timedelta(days=14)].sort_values("timestamp")
    plt.figure(figsize=(12, 4))
    plt.plot(last["timestamp"], last["mcp_rs_mwh"], label="Real price")
    plt.plot(last["timestamp"], last["forecast"], label="Forecast")
    plt.title("Last 14 days of the test")
    plt.ylabel("Rs/MWh")
    plt.legend()
    mlflow.log_figure(plt.gcf(), "forecast_last_14_days.png")
    plt.close()

    mlflow.log_text(result.to_csv(index=False), "forecasts.csv")
    mlflow.log_artifact(__file__, "source_code")

# ------------------------------------------------------------
# 5. Final models on ALL data (these make the real forecast)
# ------------------------------------------------------------
final = {}
for days_ahead in range(1, 8):
    table = tables[days_ahead]
    final[days_ahead] = LGBMRegressor(**PARAMS).fit(table[inputs], table["mcp_rs_mwh"])

Path("models").mkdir(exist_ok=True)
joblib.dump({"models": final, "inputs": inputs}, "models/lightgbm_by_day.joblib")
print("\nSaved: models/lightgbm_by_day.joblib")