"""Tests for the helper logic in backend/data.py: scores, JSON cleaning, dates, fingerprint,
buying backtest and the prediction function (with a tiny model trained on fake data)."""
import math

import numpy as np
import pandas as pd
import pytest
from sklearn.ensemble import RandomForestRegressor

import backend.data as data
from backend.data import ApiError, backtest, error_ranges, fingerprint_days, parse_date, predict, safe, scores
from src.features.daily_features import make_daily_features
from tests.conftest import make_days


# ---------- scores ----------
def test_scores_on_a_simple_example():
    frame = pd.DataFrame({"actual": [100.0, 200.0, 300.0, 400.0], "model": [110.0, 180.0, 330.0, 360.0]})
    s = scores(frame, "model")
    assert s["mae"] == pytest.approx(25.0)                               # errors 10,20,30,40
    assert s["rmse"] == pytest.approx(math.sqrt((100 + 400 + 900 + 1600) / 4))
    assert s["mape"] == pytest.approx((10 / 100 + 20 / 200 + 30 / 300 + 40 / 400) / 4 * 100)
    assert s["wape"] == pytest.approx(100 / 1000 * 100)
    assert s["n"] == 4


def test_scores_perfect_forecast_has_zero_error_and_r2_one():
    frame = pd.DataFrame({"actual": [1.0, 2.0, 3.0], "model": [1.0, 2.0, 3.0]})
    s = scores(frame, "model")
    assert s["mae"] == 0 and s["mape"] == 0 and s["r2"] == pytest.approx(1.0)


def test_scores_ignores_zero_actuals_in_mape():
    frame = pd.DataFrame({"actual": [0.0, 100.0], "model": [50.0, 110.0]})
    assert scores(frame, "model")["mape"] == pytest.approx(10.0)


def test_error_ranges_gives_a_low_below_high_per_forecast_day():
    rng = np.random.default_rng(0)
    rows = [{"days_ahead": h, "actual": 5000 + rng.normal(0, 300), "m": 5000.0} for h in range(1, 8) for _ in range(40)]
    ranges = error_ranges(pd.DataFrame(rows), "m")
    assert sorted(ranges) == list(range(1, 8))
    assert all(low < high for low, high in ranges.values())


# ---------- JSON cleaning ----------
def test_safe_turns_nan_and_inf_into_null():
    out = safe({"a": float("nan"), "b": float("inf"), "c": np.float64("nan"), "d": 1.5})
    assert out == {"a": None, "b": None, "c": None, "d": 1.5}


def test_safe_handles_numpy_pandas_and_dates():
    out = safe({"i": np.int64(3), "t": pd.Timestamp("2026-11-03"), "ok": np.bool_(True), "frame": pd.DataFrame({"x": [1, np.nan]})})
    assert out == {"i": 3, "t": "2026-11-03T00:00:00", "ok": True, "frame": [{"x": 1.0}, {"x": None}]}


def test_safe_output_is_valid_json():
    import json
    json.dumps(safe({"v": [np.nan, 1, {"w": np.inf}]}), allow_nan=False)      # would raise on NaN


# ---------- dates ----------
def test_parse_date():
    assert parse_date("2026-11-03", "d") == pd.Timestamp("2026-11-03")
    assert parse_date(None, "d") is None and parse_date("", "d") is None


def test_parse_date_rejects_garbage_with_a_helpful_error():
    with pytest.raises(ApiError) as error:
        parse_date("not-a-date", "start_date")
    assert error.value.status == 422 and "YYYY-MM-DD" in error.value.hint


# ---------- data fingerprint ----------
def test_fingerprint_is_stable_and_changes_when_prices_change(days):
    assert fingerprint_days(days) == fingerprint_days(days.copy())
    changed = days.copy()
    changed.iloc[10, changed.columns.get_loc("price")] += 5
    assert fingerprint_days(changed) != fingerprint_days(days)
    assert len(fingerprint_days(days)) == 12


# ---------- buying backtest ----------
def make_test_frame(windows=3):
    """windows x 7 forecast rows. Actual prices 1..7 each window, so the cheapest days are known."""
    rows = []
    for w in range(windows):
        origin = pd.Timestamp("2026-06-01") + pd.Timedelta(days=7 * w)
        for h in range(1, 8):
            rows.append({"day": origin + pd.Timedelta(days=h), "days_ahead": h, "actual": float(h * 1000),
                         "random_forest": float(h * 1000),            # a perfect model
                         "same_day_N_days_ago": float((8 - h) * 1000)})   # a baseline that is exactly backwards
    return pd.DataFrame(rows)


def test_backtest_costs_for_a_known_case():
    costs = backtest(make_test_frame(3), "random_forest", 3)
    assert len(costs) == 3
    row = costs.iloc[0]
    assert row["perfect"] == 1000 + 2000 + 3000
    assert row["forecast"] == row["perfect"]                       # perfect model picks the 3 cheapest days
    assert row["flat"] == pytest.approx(4000 * 3)                  # mean price 4000 x 3 days
    assert row["baseline"] == 5000 + 6000 + 7000                   # backwards baseline picks the 3 dearest days
    assert row["perfect"] <= row["forecast"] <= row["flat"] <= row["baseline"]


def test_backtest_skips_incomplete_windows_and_respects_dates():
    test = make_test_frame(3)
    short = test.drop(test.index[:2])                              # first window now has 5 rows
    assert len(backtest(short, "random_forest", 3)) == 2
    only_last = backtest(test, "random_forest", 3, start=pd.Timestamp("2026-06-15"))
    assert len(only_last) == 1


# ---------- prediction from a saved model ----------
@pytest.fixture
def tiny_saved_model():
    """A real (small) model per forecast day, trained on fake data, in the same dict format compare_models.py saves."""
    days = make_days(250, seed=3)
    models, inputs = {}, None
    for h in range(1, 8):
        table = make_daily_features(days, h)
        inputs = [c for c in table.columns if c != "price"]
        models[h] = RandomForestRegressor(n_estimators=10, max_depth=5, random_state=0).fit(table[inputs], table["price"])
    return days, {"name": "random_forest", "models": models, "inputs": inputs, "data_last_day": str(days.index.max().date()),
                  "trained_on": "2026-11-03T00:00:00"}


def test_predict_returns_seven_sensible_days(monkeypatch, tiny_saved_model):
    days, saved = tiny_saved_model
    monkeypatch.setattr(data, "get_model", lambda: saved)
    monkeypatch.setattr(data, "get_days", lambda: days)
    origin = days.index.max()
    result, in_sample = predict(origin, 7)
    assert len(result) == 7
    assert list(result["days_ahead"]) == list(range(1, 8))
    assert list(result["date"]) == [origin + pd.Timedelta(days=h) for h in range(1, 8)]
    assert result["forecast_avg_price_rs_mwh"].between(0, 10000).all()
    assert in_sample is False                                      # these days are after the data the model saw


def test_predict_flags_days_the_model_has_already_seen(monkeypatch, tiny_saved_model):
    days, saved = tiny_saved_model
    monkeypatch.setattr(data, "get_model", lambda: saved)
    monkeypatch.setattr(data, "get_days", lambda: days)
    _, in_sample = predict(days.index.max() - pd.Timedelta(days=30), 3)
    assert in_sample is True


def test_predict_refuses_a_future_or_too_early_origin(monkeypatch, tiny_saved_model):
    days, saved = tiny_saved_model
    monkeypatch.setattr(data, "get_model", lambda: saved)
    monkeypatch.setattr(data, "get_days", lambda: days)
    with pytest.raises(ApiError) as late:
        predict(days.index.max() + pd.Timedelta(days=5), 7)
    with pytest.raises(ApiError) as early:
        predict(days.index.min() + pd.Timedelta(days=10), 7)
    assert late.value.status == 422 and early.value.status == 422


def test_predict_does_not_use_data_after_the_origin(monkeypatch, tiny_saved_model):
    """Change every price after the origin: the forecast must not move."""
    days, saved = tiny_saved_model
    origin = days.index[200]
    monkeypatch.setattr(data, "get_model", lambda: saved)
    monkeypatch.setattr(data, "get_days", lambda: days)
    first, _ = predict(origin, 7)
    altered = days.copy()
    altered.loc[altered.index > origin, ["price", "t2m", "cap_share"]] *= 3
    monkeypatch.setattr(data, "get_days", lambda: altered)
    second, _ = predict(origin, 7)
    pd.testing.assert_series_equal(first["forecast_avg_price_rs_mwh"], second["forecast_avg_price_rs_mwh"])
