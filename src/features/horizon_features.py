"""Features for a forecast that is `days_ahead` days into the future (1 to 7).

Idea: when we forecast on the evening of day D, the block we predict lies on day D + days_ahead.
The newest data we may use for that block is "the same time `days_ahead` days earlier" (still day D).
So the day-1 forecast can use yesterday's price, the day-7 forecast must use prices 7 days old.

THE RULE: every feature for the block at time t uses only data from t - days_ahead days or older.
"""
import pandas as pd

BLOCKS_PER_DAY = 96


def make_horizon_features(df, days_ahead):
    """df: clean data (one row per 15-minute block). Returns the features for this forecast day."""
    df = df.sort_values("timestamp").reset_index(drop=True)
    h = days_ahead * BLOCKS_PER_DAY            # blocks between "newest allowed data" and the block we predict
    price = df["mcp_rs_mwh"]

    out = pd.DataFrame({"timestamp": df["timestamp"], "mcp_rs_mwh": price})
    out["price_imputed"] = df["price_imputed"]

    # calendar (always known)
    t = df["timestamp"]
    out["hour"] = t.dt.hour
    out["block_of_day"] = t.dt.hour * 4 + t.dt.minute // 15
    out["day_of_week"] = t.dt.dayofweek
    out["is_sunday"] = (t.dt.dayofweek == 6).astype(int)
    out["is_weekend"] = (t.dt.dayofweek >= 5).astype(int)
    out["month"] = t.dt.month

    # the freshest price we are allowed to know: same time, `days_ahead` days earlier
    out["price_fresh"] = price.shift(h)

    # same time on the same weekday, 1 to 4 weeks earlier (allowed for every days_ahead up to 7)
    for weeks in [1, 2, 3, 4]:
        out[f"price_lag_{weeks * 7}d"] = price.shift(BLOCKS_PER_DAY * 7 * weeks)
    out["price_avg_4weeks"] = out[["price_lag_7d", "price_lag_14d", "price_lag_21d", "price_lag_28d"]].mean(axis=1)

    # level of the last full day and the last full week that we know
    last_day = price.rolling(BLOCKS_PER_DAY).agg(["mean", "std"]).shift(h)
    out["price_last_day_mean"] = last_day["mean"]
    out["price_last_day_std"] = last_day["std"]
    last_week = price.rolling(BLOCKS_PER_DAY * 7).agg(["mean", "std"]).shift(h)
    out["price_last_week_mean"] = last_week["mean"]
    out["price_last_week_std"] = last_week["std"]
    out["cap_share_last_day"] = df["at_price_cap"].rolling(BLOCKS_PER_DAY).mean().shift(h)
    out["cap_share_last_week"] = df["at_price_cap"].rolling(BLOCKS_PER_DAY * 7).mean().shift(h)

    # demand and supply at the freshest allowed time
    out["purchase_bid_fresh"] = df["purchase_bid_mw"].shift(h)
    out["sell_bid_fresh"] = df["sell_bid_mw"].shift(h)
    out["bid_ratio_fresh"] = out["purchase_bid_fresh"] / out["sell_bid_fresh"]

    # weather at the freshest allowed time
    for column in ["t2m", "clrsky_sfc_sw_dwn", "ws10m", "qv2m"]:
        out[f"{column}_fresh"] = df[column].shift(h)

    return out.dropna().reset_index(drop=True)