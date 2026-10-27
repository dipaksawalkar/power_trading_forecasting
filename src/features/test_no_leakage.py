"""Proof that no feature looks at data newer than 7 days before the block.

Run:   python -m src.features.test_no_leakage

It takes the clean data, destroys everything newer than (t - 7 days) for some block t,
rebuilds the features, and checks that the features of block t did not change.
"""
import numpy as np
import pandas as pd

from src.db import CLEAN_TABLE, engine
from src.features.build_features import WEEK, make_features

clean = pd.read_sql(f"SELECT * FROM {CLEAN_TABLE}", engine, parse_dates=["timestamp"]).sort_values("timestamp").reset_index(drop=True)
real = make_features(clean).set_index("timestamp")

random = np.random.default_rng(0)
numbers = clean.select_dtypes("number").columns
bad = 0

for position in random.choice(np.arange(WEEK * 5, len(clean)), size=5, replace=False):
    row_time = clean.loc[position, "timestamp"]
    if row_time not in real.index:
        continue
    damaged = clean.copy()
    damaged.loc[position - WEEK + 1:, numbers] = 999999.0             # destroy everything newer than t - 7 days
    changed = make_features(damaged).set_index("timestamp").loc[row_time]
    # calendar columns and the answer itself are allowed to be different/known
    features = [c for c in real.columns if c not in ["mcp_rs_mwh", "price_imputed"]]
    different = [c for c in features if not np.isclose(real.loc[row_time, c], changed[c])]
    print(row_time, "->", "LEAK in " + str(different) if different else "ok")
    bad += len(different)

print("\nNo leakage found." if bad == 0 else "\nLEAKAGE FOUND. Fix before training.")