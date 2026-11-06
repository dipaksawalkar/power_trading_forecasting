"""Tests for src/features/daily_features.py, including the most important rule of the project:
for a forecast made h days ahead, only data that is at least h days old may be used (no leakage)."""
import numpy as np
import pandas as pd
import pytest

from src.features.daily_features import load_days, make_daily_features

EXPECTED_INPUTS = 21
HORIZONS = range(1, 8)


def inputs_of(table):
    return [c for c in table.columns if c != "price"]


def test_has_21_input_columns_and_no_empty_cells(days):
    for h in HORIZONS:
        table = make_daily_features(days, h)
        assert len(inputs_of(table)) == EXPECTED_INPUTS
        assert not table[inputs_of(table)].isna().any().any()
        assert not table["price"].isna().any()


def test_calendar_features_are_correct(days):
    table = make_daily_features(days, 1)
    assert (table["day_of_week"] == table.index.dayofweek).all()
    assert (table["is_weekend"] == (table.index.dayofweek >= 5)).all()
    assert (table["month"] == table.index.month).all()


def test_weekly_lags_point_to_the_same_weekday(days):
    table = make_daily_features(days, 1)
    day = table.index[60]
    assert table.loc[day, "price_lag_7d"] == days.loc[day - pd.Timedelta(days=7), "price"]
    assert table.loc[day, "price_lag_28d"] == days.loc[day - pd.Timedelta(days=28), "price"]


def test_price_fresh_is_exactly_h_days_old(days):
    for h in HORIZONS:
        table = make_daily_features(days, h)
        day = table.index[50]
        assert table.loc[day, "price_fresh"] == days.loc[day - pd.Timedelta(days=h), "price"]


@pytest.mark.parametrize("h", HORIZONS)
def test_no_leakage_destroying_newer_data_changes_nothing(days, h):
    """Wipe every day newer than (D - h). The features of day D must stay exactly the same."""
    target = days.index[120]
    normal = make_daily_features(days, h, keep_future=True).loc[target, inputs_of(make_daily_features(days, h))]

    wiped = days.copy()
    wiped.loc[wiped.index > target - pd.Timedelta(days=h), :] = np.nan
    after = make_daily_features(wiped, h, keep_future=True).loc[target, normal.index]

    pd.testing.assert_series_equal(normal, after, check_names=False)


@pytest.mark.parametrize("h", HORIZONS)
def test_newest_allowed_day_is_really_used(days, h):
    """The leakage test above only means something if features DO react to allowed data.
    Change the newest day we may know (D - h) and the features must change."""
    target = days.index[120]
    before = make_daily_features(days, h, keep_future=True).loc[target]
    changed = days.copy()
    changed.loc[target - pd.Timedelta(days=h), "price"] += 1000
    after = make_daily_features(changed, h, keep_future=True).loc[target]
    assert before["price_fresh"] != after["price_fresh"]


def test_leakage_test_would_catch_a_leaky_feature(days):
    """Test the test: a feature that peeks one day too far MUST be seen as a leak."""
    h = 3
    target = days.index[120]
    wiped = days["price"].copy()
    wiped[wiped.index > target - pd.Timedelta(days=h)] = np.nan
    leaky_full = days["price"].shift(h - 1).loc[target]     # one day too fresh
    leaky_wiped = wiped.shift(h - 1).loc[target]
    assert np.isnan(leaky_wiped) and not np.isnan(leaky_full)      # the wipe exposes the leak
    honest_full = days["price"].shift(h).loc[target]
    honest_wiped = wiped.shift(h).loc[target]
    assert honest_full == honest_wiped                             # an honest feature does not change


def test_keep_future_keeps_days_without_price(days):
    future = days.reindex(pd.date_range(days.index.min(), days.index.max() + pd.Timedelta(days=7), freq="D"))
    for_training = make_daily_features(future, 3)
    for_forecast = make_daily_features(future, 3, keep_future=True)
    assert for_training.index.max() == days.index.max()
    assert for_forecast.index.max() == days.index.max() + pd.Timedelta(days=3)    # h days beyond the last known price
    assert for_forecast["price"].isna().sum() > 0


def test_a_gap_in_the_data_drops_only_the_rows_it_touches(days):
    gap = days.copy()
    gap.loc[gap.index[100], :] = np.nan
    table = make_daily_features(gap, 1)
    assert gap.index[100] not in table.index                # its own price is missing
    assert gap.index[130] in table.index                    # far away rows are fine


def test_load_days_keeps_only_complete_real_days(monkeypatch, clean):
    """load_days() reads clean_data. Complete days stay, broken days become empty rows."""
    clean = clean[clean["timestamp"] < "2026-03-06"].copy()                       # 5 days
    day3 = clean["timestamp"].dt.floor("D") == pd.Timestamp("2026-03-03")
    clean = clean.drop(clean[day3].index[:10])                                     # day 3: only 86 blocks
    day4 = clean["timestamp"].dt.floor("D") == pd.Timestamp("2026-03-04")
    clean.loc[day4, "price_imputed"] = True                                        # day 4: all prices were filled in
    monkeypatch.setattr(pd, "read_sql", lambda *args, **kwargs: clean)

    result = load_days()

    assert list(result.index) == list(pd.date_range("2026-03-01", "2026-03-05", freq="D"))     # no day skipped
    assert result["price"].notna().tolist() == [True, True, False, False, True]
    assert (result["blocks"].dropna() == 96).all()
    first = clean[clean["timestamp"].dt.floor("D") == "2026-03-01"]
    assert result.loc["2026-03-01", "price"] == pytest.approx(first["mcp_rs_mwh"].mean())
