"""Proof that the features for each forecast day (1 to 7) do not look too close to the block.

Run:   python -m src.features.test_horizon_leakage

For forecast day h: destroy all data newer than (t - h days), rebuild the features,
and check that the features of block t did not change.
"""
import numpy as np
import pandas as pd

from src.db import CLEAN_TABLE, engine
from src.features.horizon_features import BLOCKS_PER_DAY, make_horizon_features

clean = pd.read_sql(f"SELECT * FROM {CLEAN_TABLE}", engine, parse_dates=["timestamp"]).sort_values("timestamp").reset_index(drop=True)
numbers = clean.select_dtypes("number").columns
random = np.random.default_rng(1)
leaks = 0

for days_ahead in range(1, 8):
    real = make_horizon_features(clean, days_ahead).set_index("timestamp")
    position = int(random.integers(BLOCKS_PER_DAY * 40, len(clean)))
    row_time = clean.loc[position, "timestamp"]
    if row_time not in real.index:
        continue
    damaged = clean.copy()
    damaged.loc[position - days_ahead * BLOCKS_PER_DAY + 1:, numbers] = 999999.0     # newer than t - days_ahead days
    changed = make_horizon_features(damaged, days_ahead).set_index("timestamp").loc[row_time]
    features = [c for c in real.columns if c not in ["mcp_rs_mwh", "price_imputed"]]
    different = [c for c in features if not np.isclose(real.loc[row_time, c], changed[c])]
    print(f"forecast day {days_ahead}: {row_time} ->", "LEAK in " + str(different) if different else "ok")
    leaks += len(different)

print("\nNo leakage found." if leaks == 0 else "\nLEAKAGE FOUND. Fix before training.")