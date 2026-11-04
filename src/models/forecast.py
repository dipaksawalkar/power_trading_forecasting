"""Forecast the average price of each of the next 7 days.

Run from the project folder:   python -m src.models.forecast

Uses models/best_daily.joblib (made by compare_models.py) and only data up to the last complete day (the "origin day").
Writes   table forecast_daily   (origin_date, date, days_ahead, forecast_avg_price_rs_mwh)
         data/forecasts/forecast_daily_<origin_date>.csv
Running it again on the same origin day replaces that day's rows.
"""
from pathlib import Path

import joblib
import pandas as pd
from sqlalchemy import inspect, text

from src.db import engine
from src.features.daily_features import load_days, make_daily_features

MODEL_FILE = "models/best_daily.joblib"
FORECAST_TABLE = "forecast_daily"

saved = joblib.load(MODEL_FILE)
days = load_days()
origin = days["price"].last_valid_index()                                 # last complete day with a real price
print(f"Model: {saved['name']} | last complete day in the data: {origin.date()}")

# add 7 empty future days, so the features of the forecast days can be built the same way as in training
days = days.reindex(pd.date_range(days.index.min(), origin + pd.Timedelta(days=7), freq="D"))

rows = []
for h in range(1, 8):
    day = origin + pd.Timedelta(days=h)
    features = make_daily_features(days, h, keep_future=True)
    if day not in features.index:
        raise SystemExit(f"Cannot build features for {day.date()}: the data around {origin.date()} has gaps.")
    value = saved["models"][h].predict(features.loc[[day], saved["inputs"]])[0]
    rows.append({"origin_date": origin.date(), "date": day.date(), "days_ahead": h,
                 "forecast_avg_price_rs_mwh": round(float(min(max(value, 0), 10000)), 1)})
result = pd.DataFrame(rows)

# ---- save: replace the rows of this origin day, keep every earlier forecast ----
with engine.begin() as connection:
    if inspect(connection).has_table(FORECAST_TABLE):
        connection.execute(text(f"DELETE FROM {FORECAST_TABLE} WHERE origin_date = :d"), {"d": str(origin.date())})
    result.to_sql(FORECAST_TABLE, connection, if_exists="append", index=False)

Path("data/forecasts").mkdir(parents=True, exist_ok=True)
csv_file = f"data/forecasts/forecast_daily_{origin.date()}.csv"
result.to_csv(csv_file, index=False)

print("\nForecast of the average price (Rs/MWh):")
print(result[["date", "days_ahead", "forecast_avg_price_rs_mwh"]].to_string(index=False))
print("\nSaved to table", FORECAST_TABLE, "and", csv_file)