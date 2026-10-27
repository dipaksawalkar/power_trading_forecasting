import json

import mlflow
import pandas as pd

from src.db import CLEAN_TABLE, TABLE_NAME, engine

BLOCKS_PER_WEEK = 96 * 7            # 672 blocks of 15 minutes = 7 days

mlflow.set_tracking_uri("sqlite:///mlflow.db")
mlflow.set_experiment("dam_preprocessing")
mlflow.start_run(run_name="preprocessing")
mlflow.set_tag("stage", "preprocessing")

# ------------------------------------------------------------
# 1. Read the data from MySQL
# ------------------------------------------------------------
df = pd.read_sql(f"SELECT * FROM {TABLE_NAME}", engine, parse_dates=["timestamp"])
rows_in = len(df)
print("Rows read from MySQL:", rows_in)

iex_columns = ["purchase_bid_mw", "sell_bid_mw", "mcv_mw", "scheduled_volume_mw", "mcp_rs_mwh"]
weather_columns = ["clrsky_sfc_sw_dwn", "t2m", "qv2m", "ws10m", "ws50m", "allsky_sfc_uv_index"]

# ------------------------------------------------------------
# 2. Basic cleaning: duplicates and order
# ------------------------------------------------------------
duplicates = df["timestamp"].duplicated().sum()
df = df.drop_duplicates(subset="timestamp", keep="last")
df = df.sort_values("timestamp")
print("Duplicates removed:", duplicates)

# ------------------------------------------------------------
# 3. Full 15-minute time grid (so every row has all its neighbours)
#    Missing blocks become empty rows
# ------------------------------------------------------------
df = df.set_index("timestamp")
full_grid = pd.date_range(df.index.min(), df.index.max(), freq="15min")
df = df.reindex(full_grid)
df.index.name = "timestamp"
missing_blocks = df["mcp_rs_mwh"].isna().sum()
print("Missing 15-minute blocks added as empty rows:", missing_blocks)

# ------------------------------------------------------------
# 4. Fill the missing market data with the same time one week earlier
#    (a whole day cannot be guessed by drawing a line, but the same day last week is a fair copy)
#    price_imputed = 1 marks these rows, so they are never used as a "true" answer later
# ------------------------------------------------------------
df["price_imputed"] = df["mcp_rs_mwh"].isna().astype(int)
last_week = df[iex_columns].shift(BLOCKS_PER_WEEK)
df[iex_columns] = df[iex_columns].fillna(last_week)
print("Market rows still empty after the fill:", df["mcp_rs_mwh"].isna().sum())

# ------------------------------------------------------------
# 5. Fill the missing weather with the typical value for that month and hour
#    weather_filled = 1 marks these rows
# ------------------------------------------------------------
df["weather_filled"] = df[weather_columns].isna().any(axis=1).astype(int)
weather_cells_filled = 0
for column in weather_columns:
    typical = df.groupby([df.index.month, df.index.hour])[column].transform("mean")
    empty = df[column].isna()
    df.loc[empty, column] = typical[empty]
    weather_cells_filled += int(empty.sum())
print("Weather values filled:", weather_cells_filled)

# ------------------------------------------------------------
# 6. Price cap flag (the cap is real, so the rows are kept)
# ------------------------------------------------------------
df["at_price_cap"] = (df["mcp_rs_mwh"] >= 10000).astype(int)

# ------------------------------------------------------------
# 7. Final checks
# ------------------------------------------------------------
remaining_empty = int(df[iex_columns + weather_columns].isna().sum().sum())
print("Empty cells left:", remaining_empty)
print("Rows:", len(df), "| from", df.index.min(), "to", df.index.max())

# ------------------------------------------------------------
# 8. Save the clean data to MySQL
# ------------------------------------------------------------
df = df.reset_index()
df.to_sql(CLEAN_TABLE, engine, if_exists="replace", index=False, chunksize=10000)
print(pd.read_sql(f"SELECT COUNT(*) AS rows_in_{CLEAN_TABLE} FROM {CLEAN_TABLE}", engine))

# ------------------------------------------------------------
# 9. Send the numbers to MLflow
# ------------------------------------------------------------
mlflow.log_param("source_table", TABLE_NAME)
mlflow.log_param("clean_table", CLEAN_TABLE)
mlflow.log_param("fill_missing_market_with", "same time one week earlier")
mlflow.log_param("fill_missing_weather_with", "average of the same month and hour")

mlflow.log_metric("rows_in", rows_in)
mlflow.log_metric("rows_out", len(df))
mlflow.log_metric("duplicates_removed", duplicates)
mlflow.log_metric("missing_blocks_added", missing_blocks)
mlflow.log_metric("rows_with_imputed_price", df["price_imputed"].sum())
mlflow.log_metric("rows_with_filled_weather", df["weather_filled"].sum())
mlflow.log_metric("weather_values_filled", weather_cells_filled)
mlflow.log_metric("blocks_at_price_cap", df["at_price_cap"].sum())
mlflow.log_metric("empty_cells_left", remaining_empty)

summary = {
    "rows_in": rows_in,
    "rows_out": len(df),
    "start": str(df["timestamp"].min()),
    "end": str(df["timestamp"].max()),
    "imputed_price_days": sorted({str(day) for day in df.loc[df["price_imputed"] == 1, "timestamp"].dt.date}),
}
mlflow.log_dict(summary, "preprocessing_summary.json")
mlflow.log_artifact(__file__, "source_code")
mlflow.end_run()

print("Done. Clean data is in the table:", CLEAN_TABLE)