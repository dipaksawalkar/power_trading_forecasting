"""Compare 6 algorithms on the DAILY AVERAGE price and keep the best one.

Run from the project folder:   python -m src.models.compare_models     (a few minutes)

Same rolling test as everything else: last 120 days, retrain every week on data before the week,
a separate model for each forecast day 1 to 7, and only data that is at least h days old for forecast day h.

Algorithms
  ridge          straight-line model (needs scaled inputs)
  random_forest  many deep trees, averaged
  extra_trees    like random forest, with random split points
  hist_gb        scikit-learn gradient boosting
  lightgbm       gradient boosting, the one we used so far
  svr            support vector regression (needs scaled inputs and a scaled target)
Reference (not a model): "same day N days ago" - the fair baseline.

The winner (lowest MAE over all 7 forecast days) is retrained on all data and saved to models/best_daily.joblib.
Note: the winner is chosen on the same 120 days it is scored on, so its score is a little optimistic.
"""
import hashlib
from pathlib import Path

import joblib
import mlflow
import numpy as np
import pandas as pd
from lightgbm import LGBMRegressor
from sklearn.compose import TransformedTargetRegressor
from sklearn.ensemble import ExtraTreesRegressor, HistGradientBoostingRegressor, RandomForestRegressor
from sklearn.linear_model import Ridge
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.svm import SVR

from src.features.daily_features import load_days, make_daily_features
from src.models.metrics import mape

pd.set_option("display.width", 200)
TEST_DAYS = 120


def algorithms():
    """A fresh, untrained model of each kind."""
    return {
        "ridge": make_pipeline(StandardScaler(), Ridge(alpha=10)),
        "random_forest": RandomForestRegressor(n_estimators=300, min_samples_leaf=5, max_features=0.5, n_jobs=-1, random_state=42),
        "extra_trees": ExtraTreesRegressor(n_estimators=300, min_samples_leaf=5, max_features=0.5, n_jobs=-1, random_state=42),
        "hist_gb": HistGradientBoostingRegressor(loss="absolute_error", learning_rate=0.05, max_iter=200, max_leaf_nodes=7,
                                                 min_samples_leaf=20, random_state=42),
        "lightgbm": LGBMRegressor(objective="regression_l1", n_estimators=200, learning_rate=0.05, num_leaves=7,
                                  min_child_samples=20, subsample=0.8, subsample_freq=1, colsample_bytree=0.8,
                                  random_state=42, verbose=-1),
        "svr": TransformedTargetRegressor(regressor=make_pipeline(StandardScaler(), SVR(C=1.0, epsilon=0.1)),
                                          transformer=StandardScaler()),
    }


# ------------------------------------------------------------
# 1. Data
# ------------------------------------------------------------
days = load_days()
tables = {h: make_daily_features(days, h) for h in range(1, 8)}
inputs = [c for c in tables[1].columns if c != "price"]
last_day = days.index.max()
test_start = last_day - pd.Timedelta(days=TEST_DAYS - 1)
print(f"{len(days)} days | {len(inputs)} features | test from {test_start.date()} to {last_day.date()}")

# a short fingerprint of the data used, saved with every run (see "data versioning")
fingerprint = hashlib.sha256(days["price"].round(2).fillna(-1).to_numpy().tobytes()).hexdigest()[:12]

# ------------------------------------------------------------
# 2. Rolling test for every algorithm
# ------------------------------------------------------------
parts = []
week_start = test_start
week = 0
while week_start <= last_day:
    week += 1
    week_end = week_start + pd.Timedelta(days=7)
    print(f"week {week} starting {week_start.date()}", flush=True)
    for h in range(1, 8):
        table = tables[h]
        train = table[table.index < week_start]
        test = table[(table.index >= week_start) & (table.index < week_end)]
        if test.empty:
            continue
        part = pd.DataFrame({"day": test.index, "days_ahead": h, "actual": test["price"],
                             "same_day_N_days_ago": test["price_fresh"]})
        for name, model in algorithms().items():
            model.fit(train[inputs], train["price"])
            part[name] = np.clip(model.predict(test[inputs]), 0, 10000)
        parts.append(part)
    week_start = week_end
result = pd.concat(parts, ignore_index=True)
Path("data/processed").mkdir(parents=True, exist_ok=True)
result.to_csv("data/processed/rolling_compare.csv", index=False)

# ------------------------------------------------------------
# 3. Scores
# ------------------------------------------------------------
names = list(algorithms()) + ["same_day_N_days_ago"]
rows = {}
for name in names:
    error = (result["actual"] - result[name]).abs()
    rows[name] = {"MAE": error.mean(),
                  "RMSE": float(np.sqrt((error ** 2).mean())),
                  "MAPE_%": mape(result["actual"], result[name]),
                  "WAPE_%": error.sum() / result["actual"].sum() * 100}
scores = pd.DataFrame(rows).T.sort_values("MAE").round(1)
print(f"\nDaily average price, {result['day'].nunique()} test days, all forecast days together (best first):")
print(scores)

by_day = pd.DataFrame({name: result.groupby("days_ahead").apply(lambda g: (g["actual"] - g[name]).abs().mean(), include_groups=False)
                       for name in names}).round(0)
print("\nMAE by forecast day:")
print(by_day)

models_only = [n for n in scores.index if n != "same_day_N_days_ago"]
best = models_only[0]
print(f"\nBest algorithm: {best}  (MAE {scores.loc[best, 'MAE']:.0f} against {scores.loc['same_day_N_days_ago', 'MAE']:.0f} for the baseline)")

# ------------------------------------------------------------
# 4. MLflow: one run per algorithm
# ------------------------------------------------------------
mlflow.set_tracking_uri("sqlite:///mlflow.db")
mlflow.set_experiment("dam_daily_comparison")
for name in names:
    with mlflow.start_run(run_name=name):
        mlflow.set_tag("stage", "model")
        mlflow.set_tag("best", str(name == best))
        mlflow.log_param("target", "daily average price")
        mlflow.log_param("test_days", TEST_DAYS)
        mlflow.log_param("features", len(inputs))
        mlflow.log_param("data_fingerprint", fingerprint)
        mlflow.log_param("data_days", len(days))
        mlflow.log_param("data_last_day", str(last_day.date()))
        for metric, value in scores.loc[name].items():
            mlflow.log_metric(metric.replace("%", "pct"), value)
        for h, value in by_day[name].items():
            mlflow.log_metric("mae_by_days_ahead", value, step=int(h))
        mlflow.log_artifact(__file__, "source_code")

# ------------------------------------------------------------
# 5. Keep the best: retrain on all data and save
# ------------------------------------------------------------
final = {}
for h in range(1, 8):
    final[h] = algorithms()[best].fit(tables[h][inputs], tables[h]["price"])
Path("models").mkdir(exist_ok=True)
joblib.dump({"name": best, "models": final, "inputs": inputs, "data_fingerprint": fingerprint, "data_last_day": str(last_day.date())},
            "models/best_daily.joblib")
print("Saved: models/best_daily.joblib")