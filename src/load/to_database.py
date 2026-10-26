"""Merge IEX prices + NASA weather (15-minute rows) and save them in MySQL.

Run from the project folder:   python src/load/to_mysql.py

Reads   data/raw/IEX_DAM_Master.csv
        data/interim/weather_india_hourly.csv
Writes  MySQL table  market_weather_15min   (one row per 15-minute block)

Every run adds the new rows and updates the changed ones. Nothing is deleted.
"""
import os
from pathlib import Path

import pandas as pd
from dotenv import load_dotenv
from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL

IEX_FILE = Path("data/raw/IEX_DAM_Master.csv")
WEATHER_FILE = Path("data/interim/weather_india_hourly.csv")
TABLE = "market_weather_15min"

IEX_NAMES = {
    "Purchase Bid (MW)": "purchase_bid_mw",
    "Sell Bid (MW)": "sell_bid_mw",
    "MCV (MW)": "mcv_mw",
    "Final Scheduled Volume (MW)": "scheduled_volume_mw",
    "MCP (Rs/MWh)": "mcp_rs_mwh",
}
WEATHER_NAMES = {c: c.lower() for c in
                 ["CLRSKY_SFC_SW_DWN", "T2M", "QV2M", "WS10M", "WS50M", "ALLSKY_SFC_UV_INDEX"]}

# ------------------------------------------------------------
# 1. IEX: one timestamp per 15-minute block
# ------------------------------------------------------------
iex = pd.read_csv(IEX_FILE)
text_time = iex["Date"].astype(str).str[:10] + " " + iex["Time Block"].str[:5]     # "2026-10-27 00:15"
iex["timestamp"] = pd.to_datetime(text_time, format="%Y-%m-%d %H:%M")
iex = iex.rename(columns=IEX_NAMES)
iex = iex[["timestamp"] + list(IEX_NAMES.values())]
iex = iex.drop_duplicates("timestamp", keep="last").sort_values("timestamp")
print("IEX rows    :", len(iex), "|", iex["timestamp"].min(), "to", iex["timestamp"].max())

# ------------------------------------------------------------
# 2. Weather: hourly -> every 15 minutes
# ------------------------------------------------------------
weather = pd.read_csv(WEATHER_FILE, parse_dates=["timestamp_ist"]).set_index("timestamp_ist")
weather = weather.rename(columns=WEATHER_NAMES).sort_index()
grid = pd.date_range(weather.index.min(), weather.index.max(), freq="15min")
weather = weather.reindex(grid)
weather = weather.interpolate(method="time", limit=7, limit_area="inside").ffill(limit=3)
weather.index.name = "timestamp"
weather = weather.reset_index()
print("Weather rows:", len(weather), "|", weather["timestamp"].min(), "to", weather["timestamp"].max())

# ------------------------------------------------------------
# 3. Merge on timestamp (keep every IEX block)
# ------------------------------------------------------------
data = iex.merge(weather, on="timestamp", how="left")
print("Merged rows :", len(data))
print("Blocks without weather:", int(data["t2m"].isna().sum()))

# ------------------------------------------------------------
# 4. Save to MySQL: add new rows, update changed rows
# ------------------------------------------------------------
load_dotenv()
engine = create_engine(URL.create(
    "mysql+pymysql",
    username=os.getenv("MYSQL_USER"),
    password=os.getenv("MYSQL_PASSWORD"),      # URL.create handles special characters like @ or #
    host=os.getenv("MYSQL_HOST", "localhost"),
    port=int(os.getenv("MYSQL_PORT", "3306")),
    database=os.getenv("MYSQL_DATABASE"),
))

columns = [c for c in data.columns if c != "timestamp"]
column_sql = ",\n    ".join(f"{c} DOUBLE NULL" for c in columns)
update_sql = ", ".join(f"{c} = VALUES({c})" for c in columns)
all_columns = ", ".join(["timestamp"] + columns)

with engine.begin() as connection:
    connection.execute(text(f"CREATE TABLE IF NOT EXISTS {TABLE} (\n    timestamp DATETIME NOT NULL PRIMARY KEY,\n    {column_sql}\n)"))
    before = connection.execute(text(f"SELECT COUNT(*) FROM {TABLE}")).scalar()

    data.to_sql("staging_market_weather", connection, if_exists="replace", index=False, chunksize=10000)
    connection.execute(text(
        f"INSERT INTO {TABLE} ({all_columns}) SELECT {all_columns} FROM staging_market_weather "
        f"ON DUPLICATE KEY UPDATE {update_sql}"))
    connection.execute(text("DROP TABLE staging_market_weather"))

    after = connection.execute(text(f"SELECT COUNT(*) FROM {TABLE}")).scalar()
    first, last = connection.execute(text(f"SELECT MIN(timestamp), MAX(timestamp) FROM {TABLE}")).one()

print(f"\nTable {TABLE}: {before:,} rows before, {after:,} rows after ({after - before:,} new)")
print("Period in MySQL:", first, "to", last)