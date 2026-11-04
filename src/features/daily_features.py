"""Daily features: one row per day, for a forecast `days_ahead` days into the future (1 to 7).

Same rule as always: for forecast day h, only data that is at least h days old may be used.
"""
import pandas as pd

from src.db import CLEAN_TABLE, engine


def load_days():
    """Read clean_data and make one row per complete day."""
    clean = pd.read_sql(f"SELECT * FROM {CLEAN_TABLE}", engine, parse_dates=["timestamp"])
    clean["day"] = clean["timestamp"].dt.floor("D")
    days = clean.groupby("day").agg(price=("mcp_rs_mwh", "mean"), price_std=("mcp_rs_mwh", "std"),
                                    cap_share=("at_price_cap", "mean"), imputed=("price_imputed", "mean"),
                                    blocks=("timestamp", "size"),
                                    purchase_bid=("purchase_bid_mw", "mean"), sell_bid=("sell_bid_mw", "mean"),
                                    t2m=("t2m", "mean"), clrsky=("clrsky_sfc_sw_dwn", "mean"),
                                    ws10m=("ws10m", "mean"), qv2m=("qv2m", "mean"))
    days = days[(days["blocks"] == 96) & (days["imputed"] < 0.5)]       # complete days with real prices
    days = days.asfreq("D")                                              # missing days become empty rows
    days["bid_ratio"] = days["purchase_bid"] / days["sell_bid"]
    return days


def make_daily_features(days, days_ahead, keep_future=False):
    """Features for the daily average of day D, using only days up to D - days_ahead.

    keep_future=True also keeps days whose price is not known yet (used by forecast.py)."""
    h = days_ahead
    out = pd.DataFrame(index=days.index)
    out["price"] = days["price"]
    out["day_of_week"] = days.index.dayofweek
    out["is_weekend"] = (days.index.dayofweek >= 5).astype(int)
    out["month"] = days.index.month
    out["day_of_year"] = days.index.dayofyear

    out["price_fresh"] = days["price"].shift(h)                              # the newest day we may know
    for weeks in [1, 2, 3, 4]:
        out[f"price_lag_{weeks * 7}d"] = days["price"].shift(7 * weeks)      # same weekday, weeks earlier
    out["price_avg_4weeks"] = out[["price_lag_7d", "price_lag_14d", "price_lag_21d", "price_lag_28d"]].mean(axis=1)
    out["price_last_7d_mean"] = days["price"].rolling(7, min_periods=5).mean().shift(h)
    out["price_last_28d_mean"] = days["price"].rolling(28, min_periods=20).mean().shift(h)
    out["price_last_7d_std"] = days["price"].rolling(7, min_periods=5).std().shift(h)
    out["price_std_fresh"] = days["price_std"].shift(h)
    out["cap_share_fresh"] = days["cap_share"].shift(h)
    out["cap_share_last_7d"] = days["cap_share"].rolling(7, min_periods=5).mean().shift(h)
    out["bid_ratio_fresh"] = days["bid_ratio"].shift(h)
    for column in ["t2m", "clrsky", "ws10m", "qv2m"]:
        out[f"{column}_fresh"] = days[column].shift(h)
    out = out.dropna(subset=[c for c in out.columns if c != "price"])
    return out if keep_future else out.dropna(subset=["price"])