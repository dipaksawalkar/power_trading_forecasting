"""Shared test setup.

Tests must never need MySQL, the internet, MLflow history or your trained model.
So: (1) src.db is replaced by a stub, (2) MLflow points to a throw-away folder,
(3) every test gets small, fake but realistic data built here.
"""
import os
import sys
import tempfile
import types
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.chdir(ROOT)                                    # the code uses relative paths like models/best_daily.joblib

os.environ["MLFLOW_TRACKING_URI"] = "sqlite:///" + str(Path(tempfile.mkdtemp()) / "test_mlflow.db")

db_stub = types.ModuleType("src.db")              # no MySQL in tests
db_stub.engine = None
db_stub.CLEAN_TABLE = "clean_data"
db_stub.TABLE_NAME = "market_weather_15min"
sys.modules["src.db"] = db_stub


def make_days(n=220, seed=0, start="2026-01-01"):
    """One row per day, same columns that load_days() returns."""
    rng = np.random.default_rng(seed)
    index = pd.date_range(start, periods=n, freq="D")
    price = 4500 + 1200 * np.sin(np.arange(n) / 9) + (index.dayofweek >= 5) * -400 + rng.normal(0, 250, n)
    days = pd.DataFrame(index=index)
    days["price"] = price.clip(500, 10000)
    days["price_std"] = rng.uniform(500, 2500, n)
    days["cap_share"] = rng.uniform(0, 0.4, n)
    days["imputed"] = 0.0
    days["blocks"] = 96
    days["purchase_bid"] = rng.uniform(5000, 9000, n)
    days["sell_bid"] = rng.uniform(6000, 11000, n)
    days["t2m"] = 25 + 5 * np.sin(np.arange(n) / 30) + rng.normal(0, 1, n)
    days["clrsky"] = rng.uniform(3, 7, n)
    days["ws10m"] = rng.uniform(1, 5, n)
    days["qv2m"] = rng.uniform(5, 18, n)
    days["bid_ratio"] = days["purchase_bid"] / days["sell_bid"]
    return days


def make_clean(n_days=40, seed=1, start="2026-03-01"):
    """A fake clean_data table: 96 blocks a day."""
    rng = np.random.default_rng(seed)
    stamps = pd.date_range(start, periods=n_days * 96, freq="15min")
    clean = pd.DataFrame({"timestamp": stamps})
    clean["mcp_rs_mwh"] = rng.uniform(2000, 9000, len(clean)).round(2)
    clean["mcv_mw"] = rng.uniform(4000, 8000, len(clean))
    clean["scheduled_volume_mw"] = rng.uniform(3500, 7500, len(clean))
    clean["purchase_bid_mw"] = rng.uniform(5000, 9000, len(clean))
    clean["sell_bid_mw"] = rng.uniform(6000, 11000, len(clean))
    clean["t2m"] = rng.uniform(20, 35, len(clean))
    clean["clrsky_sfc_sw_dwn"] = rng.uniform(0, 8, len(clean))
    clean["ws10m"] = rng.uniform(1, 5, len(clean))
    clean["qv2m"] = rng.uniform(5, 18, len(clean))
    clean["at_price_cap"] = (clean["mcp_rs_mwh"] >= 10000).astype(int)
    clean["price_imputed"] = False
    return clean


@pytest.fixture
def days():
    return make_days()


@pytest.fixture
def clean():
    return make_clean()


@pytest.fixture(autouse=True)
def fresh_cache():
    import backend.data as data
    data.clear_cache()
    yield
    data.clear_cache()
