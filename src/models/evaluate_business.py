"""Check the project's success criteria with numbers a trader understands (daily average price).

Run from the project folder (after compare_models.py):   python -m src.models.evaluate_business

Part 1  Error of the best model against the baselines, overall and for each forecast day.
        MAPE is shown next to WAPE (total error / total price), which is not distorted by cheap days.
Part 2  Buying test. Every day we look at the next 7 days and must buy power on DAYS_TO_BUY of them (flexible demand).
        Flat buying : an average day (no forecast)
        Baseline    : the days that were cheapest "same day N days ago"
        Model       : the days the model forecast as cheapest
        Perfect     : the truly cheapest days
        Real prices are always used to pay. Savings = how much cheaper than flat buying.
The demand rule is only an example. Change DAYS_TO_BUY to try other cases.
"""
import joblib
import mlflow
import pandas as pd

from src.models.metrics import mape

pd.set_option("display.width", 200)
DAYS_TO_BUY = 3

result = pd.read_csv("data/processed/rolling_compare.csv", parse_dates=["day"])
best = joblib.load("models/best_daily.joblib")["name"]
FORECASTS = {"model": best, "baseline_N_days_ago": "same_day_N_days_ago"}
print(f"Best model: {best} | {result['day'].nunique()} test days")

# ------------------------------------------------------------
# Part 1. Error
# ------------------------------------------------------------
def score(g, column):
    error = (g["actual"] - g[column]).abs()
    return pd.Series({"MAE": error.mean(), "MAPE_%": mape(g["actual"], g[column]), "WAPE_%": error.sum() / g["actual"].sum() * 100})

overall = pd.DataFrame({name: score(result, column) for name, column in FORECASTS.items()}).T.round(1)
print("\nDaily average price, all forecast days together:")
print(overall)
by_day = pd.concat({name: result.groupby("days_ahead").apply(lambda g: score(g, column), include_groups=False)
                    for name, column in FORECASTS.items()}, axis=1).round(1)
print("\nBy forecast day:")
print(by_day)

# ------------------------------------------------------------
# Part 2. Buying test
# ------------------------------------------------------------
result["origin"] = result["day"] - pd.to_timedelta(result["days_ahead"], unit="D")      # the day the forecast was made
rows = []
for origin, group in result.groupby("origin"):
    if len(group) < 7:
        continue                                                                          # need the full 7 days
    cost = {"flat": group["actual"].mean() * DAYS_TO_BUY,
            "perfect": group.nsmallest(DAYS_TO_BUY, "actual")["actual"].sum()}
    for name, column in FORECASTS.items():
        cost[name] = group.nsmallest(DAYS_TO_BUY, column)["actual"].sum()
    rows.append(cost)
costs = pd.DataFrame(rows)

summary = pd.DataFrame({name: {"savings_vs_flat_%": (1 - costs[name].sum() / costs["flat"].sum()) * 100,
                               "worst_10%_cost_cut_%": (1 - costs[name].quantile(0.9) / costs["flat"].quantile(0.9)) * 100}
                        for name in ["model", "baseline_N_days_ago", "perfect"]}).T.round(1)
print(f"\nBuying on the {DAYS_TO_BUY} cheapest of the next 7 days, {len(costs)} seven-day windows (one starting every day):")
print(summary)
share = summary.loc["model", "savings_vs_flat_%"] / summary.loc["perfect", "savings_vs_flat_%"] * 100
print(f"The model captures {share:.0f}% of the savings a perfect forecast would give.")

# ------------------------------------------------------------
# MLflow
# ------------------------------------------------------------
mlflow.set_tracking_uri("sqlite:///mlflow.db")
mlflow.set_experiment("dam_business")
with mlflow.start_run(run_name="success_criteria_daily"):
    mlflow.log_param("best_model", best)
    mlflow.log_param("days_to_buy", DAYS_TO_BUY)
    mlflow.log_metric("daily_mape", overall.loc["model", "MAPE_%"])
    mlflow.log_metric("daily_wape", overall.loc["model", "WAPE_%"])
    mlflow.log_metric("day1_mape", by_day.loc[1, ("model", "MAPE_%")])
    mlflow.log_metric("savings_vs_flat_pct", summary.loc["model", "savings_vs_flat_%"])
    mlflow.log_metric("baseline_savings_vs_flat_pct", summary.loc["baseline_N_days_ago", "savings_vs_flat_%"])
    mlflow.log_metric("perfect_savings_vs_flat_pct", summary.loc["perfect", "savings_vs_flat_%"])
    mlflow.log_artifact(__file__, "source_code")