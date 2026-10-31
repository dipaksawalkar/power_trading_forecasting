"""Train Ridge and LightGBM and test them the way they would be used.

Run from the project folder:   python -m src.models.train

Test = the last 120 days, in 7-day steps (like a real weekly forecast):
    train on everything before the week -> forecast the week -> move forward one week -> repeat
The same 120 days are used by baselines.py, so the scores can be compared directly.
"""
import json
from pathlib import Path

import matplotlib.pyplot as plt
import mlflow
import numpy as np
import pandas as pd
from lightgbm import LGBMRegressor
from sklearn.compose import ColumnTransformer
from sklearn.linear_model import Ridge
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from src.db import engine
from src.models.metrics import mape

TEST_DAYS = 120
STEP_DAYS = 7
LIGHTGBM_PARAMS = dict(n_estimators=400, learning_rate=0.05, num_leaves=31, min_child_samples=50,
                       subsample=0.8, subsample_freq=1, colsample_bytree=0.8, random_state=42, verbose=-1)

# ------------------------------------------------------------
# 1. Data
# ------------------------------------------------------------
data = pd.read_sql("SELECT * FROM features", engine, parse_dates=["timestamp"])
data = data[data["price_imputed"] == 0].reset_index(drop=True)      # skip made-up prices
inputs = [c for c in data.columns if c not in ["timestamp", "mcp_rs_mwh", "price_imputed"]]
test_start = data["timestamp"].max().normalize() - pd.Timedelta(days=TEST_DAYS - 1)
print(f"{len(data):,} rows | {len(inputs)} features | test from {test_start.date()}")

# ------------------------------------------------------------
# 2. The two models
# ------------------------------------------------------------
def make_ridge():
    # hour, weekday and month are categories, not "bigger = more"
    categories = ["hour", "day_of_week", "month"]
    numbers = [c for c in inputs if c not in categories]
    prepare = ColumnTransformer([("cat", OneHotEncoder(handle_unknown="ignore"), categories),
                                 ("num", StandardScaler(), numbers)])
    return make_pipeline(prepare, Ridge(alpha=10))


def make_lightgbm():
    return LGBMRegressor(**LIGHTGBM_PARAMS)


models = {"ridge": make_ridge, "lightgbm": make_lightgbm}

# ------------------------------------------------------------
# 3. Rolling test: one forecast per week
# ------------------------------------------------------------
mlflow.set_tracking_uri("sqlite:///mlflow.db")
mlflow.set_experiment("dam_models")

end = data["timestamp"].max() + pd.Timedelta(minutes=15)
weeks = []
week_start = test_start
while week_start < end:
    weeks.append((week_start, min(week_start + pd.Timedelta(days=STEP_DAYS), end)))
    week_start += pd.Timedelta(days=STEP_DAYS)

results = {}
for name, make_model in models.items():
    print(f"\n--- {name}: {len(weeks)} weekly forecasts ---")
    parts = []
    for start, stop in weeks:
        train = data[data["timestamp"] < start]
        test = data[(data["timestamp"] >= start) & (data["timestamp"] < stop)]
        model = make_model().fit(train[inputs], train["mcp_rs_mwh"])
        part = test[["timestamp", "mcp_rs_mwh"]].copy()
        part["forecast"] = np.clip(model.predict(test[inputs]), 0, 10000)      # prices stay between 0 and the cap
        part["days_ahead"] = (part["timestamp"] - start).dt.days + 1
        parts.append(part)
    results[name] = pd.concat(parts)

# the baseline on the same rows: "same time 7 days ago"
reference = results["ridge"].merge(data[["timestamp", "price_lag_7d"]], on="timestamp")
baseline_mae = (reference["mcp_rs_mwh"] - reference["price_lag_7d"]).abs().mean()
baseline_rmse = np.sqrt(((reference["mcp_rs_mwh"] - reference["price_lag_7d"]) ** 2).mean())
baseline_mape = mape(reference["mcp_rs_mwh"], reference["price_lag_7d"])

# ------------------------------------------------------------
# 4. Scores and MLflow
# ------------------------------------------------------------
print(f"\n{'model':<28}{'MAE':>8}{'RMSE':>8}{'MAPE %':>9}")
print(f"{'baseline: 7 days ago':<28}{baseline_mae:>8.0f}{baseline_rmse:>8.0f}{baseline_mape:>9.1f}")

for name, result in results.items():
    error = result["mcp_rs_mwh"] - result["forecast"]
    mae = error.abs().mean()
    rmse = np.sqrt((error ** 2).mean())
    mape_value = mape(result["mcp_rs_mwh"], result["forecast"])
    print(f"{name:<28}{mae:>8.0f}{rmse:>8.0f}{mape_value:>9.1f}")

    result = result.assign(abs_error=error.abs())
    mae_by_hour = result.groupby(result["timestamp"].dt.hour)["abs_error"].mean()
    mae_by_day_ahead = result.groupby("days_ahead")["abs_error"].mean()
    mape_by_hour = result.groupby(result["timestamp"].dt.hour).apply(lambda g: mape(g["mcp_rs_mwh"], g["forecast"]), include_groups=False)

    with mlflow.start_run(run_name=name):
        mlflow.set_tag("stage", "model")
        mlflow.log_param("model", name)
        mlflow.log_param("test_days", TEST_DAYS)
        mlflow.log_param("features", len(inputs))
        mlflow.log_param("train_rows_last_week", len(data[data["timestamp"] < weeks[-1][0]]))
        if name == "lightgbm":
            mlflow.log_params({"lgbm_" + key: value for key, value in LIGHTGBM_PARAMS.items()})
        mlflow.log_metric("mae", mae)
        mlflow.log_metric("rmse", rmse)
        mlflow.log_metric("mape", mape_value)
        mlflow.log_metric("baseline_mape", baseline_mape)
        mlflow.log_metric("baseline_mae", baseline_mae)
        mlflow.log_metric("mae_better_than_baseline_pct", (baseline_mae - mae) / baseline_mae * 100)
        for days_ahead, value in mae_by_day_ahead.items():
            mlflow.log_metric("mae_by_days_ahead", value, step=int(days_ahead))
        for hour, value in mae_by_hour.items():
            mlflow.log_metric("mae_by_hour", value, step=int(hour))
        for hour, value in mape_by_hour.items():
            mlflow.log_metric("mape_by_hour", value, step=int(hour))

        # graph: forecast against the real price for the last 14 days
        last = result[result["timestamp"] >= result["timestamp"].max() - pd.Timedelta(days=14)]
        plt.figure(figsize=(12, 4))
        plt.plot(last["timestamp"], last["mcp_rs_mwh"], label="Real price")
        plt.plot(last["timestamp"], last["forecast"], label="Forecast")
        plt.title(f"{name}: last 14 days")
        plt.ylabel("Rs/MWh")
        plt.legend()
        mlflow.log_figure(plt.gcf(), "forecast_last_14_days.png")
        plt.close()

        mlflow.log_text(result.to_csv(index=False), "forecasts.csv")
        mlflow.log_artifact(__file__, "source_code")

# ------------------------------------------------------------
# 5. Final LightGBM on ALL data (this is the one used for the real forecast)
# ------------------------------------------------------------
final = make_lightgbm().fit(data[inputs], data["mcp_rs_mwh"])
importance = pd.Series(final.feature_importances_, index=inputs).sort_values(ascending=False)
print("\nMost used features:")
print(importance.head(8))

Path("models").mkdir(exist_ok=True)
import joblib
joblib.dump({"model": final, "inputs": inputs}, "models/lightgbm_latest.joblib")
with mlflow.start_run(run_name="lightgbm_final_fit"):
    mlflow.set_tag("stage", "final_model")
    mlflow.log_dict(json.loads(importance.to_json()), "feature_importance.json")
    mlflow.log_artifact("models/lightgbm_latest.joblib", "model")
print("\nSaved: models/lightgbm_latest.joblib")