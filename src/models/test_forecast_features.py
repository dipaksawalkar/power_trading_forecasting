"""Check that the forecast uses the same features as training did.

Run:   python -m src.models.test_forecast_features

Pretend today is an earlier day. Build the features for the next 7 days the way forecast.py does
(from data up to that day only) and compare them with the features that training built from the full data.
They must be identical, which also proves nothing from after that day was used.
"""
import numpy as np
import pandas as pd

from src.db import CLEAN_TABLE, engine
from src.features.horizon_features import make_horizon_features
from src.models.forecast import DAY, make_future_features

clean = pd.read_sql(f"SELECT * FROM {CLEAN_TABLE}", engine, parse_dates=["timestamp"]).sort_values("timestamp")
last_day = clean["timestamp"].max().normalize()
bad = 0

for origin_day in [last_day - 30 * DAY, last_day - 60 * DAY]:
    for days_ahead in range(1, 8):
        from_forecast = make_future_features(clean, origin_day, days_ahead).set_index("timestamp")
        from_training = make_horizon_features(clean, days_ahead).set_index("timestamp").loc[from_forecast.index]
        columns = [c for c in from_forecast.columns if c not in ["mcp_rs_mwh", "price_imputed"]]     # the answer is unknown in a forecast
        same = np.allclose(from_forecast[columns].values, from_training[columns].values)
        print(f"origin {origin_day.date()}  forecast day {days_ahead}: {'identical' if same else 'DIFFERENT'}")
        bad += 0 if same else 1

print("\nForecast features match training features." if bad == 0 else "\nMISMATCH. Do not trust the forecast.")