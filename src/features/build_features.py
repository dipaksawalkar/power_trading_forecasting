"""Build the model inputs (features) from the clean data.

Run from the project folder:   python -m src.features.build_features

Reads  table clean_data   (written by preprocess.py)
Writes table features     (one row per 15-minute block)

THE RULE: for the block at time t, every feature uses only data from t - 7 days or older.
That is the earliest we can know it when forecasting up to 7 days ahead.
"""
import mlflow
import pandas as pd

from src.db import CLEAN_TABLE, engine

FEATURE_TABLE = "features"
WEEK = 96 * 7            # 672 blocks = 7 days


def make_features(df):
    """df: the clean data (one row per 15-minute block, sorted). Returns the features table."""
    df = df.sort_values("timestamp").reset_index(drop=True)
    out = pd.DataFrame({"timestamp": df["timestamp"], "mcp_rs_mwh": df["mcp_rs_mwh"]})
    out["price_imputed"] = df["price_imputed"]          # not a feature: used to skip made-up rows when scoring

    # --- 1. Calendar (always known) ---
    t = df["timestamp"]
    out["hour"] = t.dt.hour
    out["block_of_day"] = t.dt.hour * 4 + t.dt.minute // 15
    out["day_of_week"] = t.dt.dayofweek
    out["is_sunday"] = (t.dt.dayofweek == 6).astype(int)
    out["is_weekend"] = (t.dt.dayofweek >= 5).astype(int)
    out["month"] = t.dt.month
    out["day_of_year"] = t.dt.dayofyear

    # --- 2. Price at the same time 7, 14, 21, 28 days earlier ---
    for weeks in [1, 2, 3, 4]:
        out[f"price_lag_{weeks * 7}d"] = df["mcp_rs_mwh"].shift(WEEK * weeks)
    lags = ["price_lag_7d", "price_lag_14d", "price_lag_21d", "price_lag_28d"]
    out["price_avg_4weeks"] = out[lags].mean(axis=1)

    # --- 3. Price level in the 7 days that ended 7 days ago ---
    last_week = df["mcp_rs_mwh"].rolling(WEEK).agg(["mean", "std"]).shift(WEEK)
    out["price_week_mean"] = last_week["mean"]
    out["price_week_std"] = last_week["std"]
    out["cap_share_week"] = df["at_price_cap"].rolling(WEEK).mean().shift(WEEK)

    # --- 4. Demand and supply 7 days earlier ---
    out["purchase_bid_lag_7d"] = df["purchase_bid_mw"].shift(WEEK)
    out["sell_bid_lag_7d"] = df["sell_bid_mw"].shift(WEEK)
    out["bid_ratio_lag_7d"] = out["purchase_bid_lag_7d"] / out["sell_bid_lag_7d"]

    # --- 5. Weather 7 days earlier (real forecasts can be added later) ---
    for column in ["t2m", "clrsky_sfc_sw_dwn", "ws10m", "qv2m"]:
        out[f"{column}_lag_7d"] = df[column].shift(WEEK)

    # the first 4 weeks have no history: drop them
    return out.dropna().reset_index(drop=True)


if __name__ == "__main__":
    mlflow.set_tracking_uri("sqlite:///mlflow.db")
    mlflow.set_experiment("dam_features")
    mlflow.start_run(run_name="build_features")

    clean = pd.read_sql(f"SELECT * FROM {CLEAN_TABLE}", engine, parse_dates=["timestamp"])
    features = make_features(clean)

    input_columns = [c for c in features.columns if c not in ["timestamp", "mcp_rs_mwh", "price_imputed"]]
    print("Rows in :", len(clean))
    print("Rows out:", len(features), "| from", features["timestamp"].min(), "to", features["timestamp"].max())
    print("Features:", len(input_columns))
    print(input_columns)

    features.to_sql(FEATURE_TABLE, engine, if_exists="replace", index=False, chunksize=10000)
    print("Saved to table:", FEATURE_TABLE)

    mlflow.log_param("source_table", CLEAN_TABLE)
    mlflow.log_param("rule", "every feature is 7 days old or older")
    mlflow.log_dict({"features": input_columns}, "feature_list.json")
    mlflow.log_metric("rows", len(features))
    mlflow.log_metric("n_features", len(input_columns))
    mlflow.log_artifact(__file__, "source_code")
    mlflow.end_run()