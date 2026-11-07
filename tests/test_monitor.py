"""Tests for the monitoring logic (src/monitor/track_errors.py) and its API endpoint."""
import json

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

import backend.routers.monitoring as monitoring_api
from backend.main import app
from src.monitor.track_errors import build_summary, judge, match_forecasts, price_level_shift, reference_mae
from tests.conftest import make_days

client = TestClient(app, raise_server_exceptions=False)


def forecasts_frame(days, origins=10, error=0.0):
    """Forecasts for the 7 days after each origin. forecast = real price + `error` (so the error is known)."""
    rows = []
    for k in range(origins):
        origin = days.index[-20] + pd.Timedelta(days=k)
        for h in range(1, 8):
            day = origin + pd.Timedelta(days=h)
            actual = days["price"].get(day, np.nan)
            rows.append({"origin_date": origin, "date": day, "days_ahead": h,
                         "forecast_avg_price_rs_mwh": (actual if not np.isnan(actual) else 5000.0) + error})
    return pd.DataFrame(rows)


def test_match_keeps_only_days_with_a_real_price_and_computes_errors():
    days = make_days(100)
    f = pd.DataFrame({"origin_date": [days.index[-3]] * 4, "date": days.index[-2:].append(pd.date_range(days.index[-1] + pd.Timedelta(days=1), periods=2)),
                      "days_ahead": [1, 2, 3, 4], "forecast_avg_price_rs_mwh": [4000.0, 5000.0, 6000.0, 7000.0]})
    matched = match_forecasts(f, days)
    assert len(matched) == 2                                       # the 2 future days have no real price yet
    first = matched.iloc[0]
    assert first["actual"] == days["price"].iloc[-2]
    assert first["error"] == pytest.approx(first["actual"] - 4000.0)
    assert first["abs_error"] == abs(first["error"])
    assert first["pct_error"] == pytest.approx(first["abs_error"] / first["actual"] * 100)


def test_reference_mae_overall_and_by_horizon():
    test = pd.DataFrame({"days_ahead": [1, 1, 2, 2], "actual": [100.0, 200.0, 100.0, 200.0], "m": [110.0, 190.0, 150.0, 100.0]})
    ref = reference_mae(test, "m")
    assert ref["by_days_ahead"] == {1: 10.0, 2: 75.0}
    assert ref["overall"] == pytest.approx(42.5)


def test_judge_ok_when_live_error_matches_tested_error():
    days = make_days(120)
    matched = match_forecasts(forecasts_frame(days, error=300.0), days)         # every forecast is off by exactly 300
    ref = {"overall": 300.0, "by_days_ahead": {h: 300.0 for h in range(1, 8)}}
    result = judge(matched, ref)
    assert result["status"] == "ok" and result["retrain_recommended"] is False
    assert result["live_mae"] == pytest.approx(300.0) and result["error_ratio"] == pytest.approx(1.0)
    assert result["bias"] == pytest.approx(-300.0)                               # forecasts were too high


def test_judge_degraded_when_live_error_is_much_worse():
    days = make_days(120)
    matched = match_forecasts(forecasts_frame(days, error=900.0), days)          # 3x worse than tested
    ref = {"overall": 300.0, "by_days_ahead": {h: 300.0 for h in range(1, 8)}}
    result = judge(matched, ref)
    assert result["status"] == "degraded" and result["retrain_recommended"] is True
    assert result["error_ratio"] == pytest.approx(3.0)


def test_judge_waits_for_enough_data():
    days = make_days(120)
    matched = match_forecasts(forecasts_frame(days, origins=1, error=900.0), days).head(3)
    result = judge(matched, {"overall": 300.0, "by_days_ahead": {}})
    assert result["status"] == "not_enough_data" and result["retrain_recommended"] is False


def test_judge_with_no_actuals_yet():
    empty = match_forecasts(pd.DataFrame({"origin_date": [pd.Timestamp("2030-01-01")], "date": [pd.Timestamp("2030-01-02")], "days_ahead": [1],
                                          "forecast_avg_price_rs_mwh": [5000.0]}), make_days(100))
    assert empty.empty
    assert judge(empty, {"overall": 1.0, "by_days_ahead": {}})["status"] == "no_actuals_yet"


def test_only_the_recent_window_is_judged():
    days = make_days(150)
    f = forecasts_frame(days, origins=10, error=0.0)
    old = pd.DataFrame({"origin_date": [days.index[10]] * 7, "date": [days.index[10] + pd.Timedelta(days=h) for h in range(1, 8)],
                        "days_ahead": range(1, 8), "forecast_avg_price_rs_mwh": [1.0] * 7})     # terrible, but 100+ days ago
    matched = match_forecasts(pd.concat([old, f]), days)
    ref = {"overall": 300.0, "by_days_ahead": {h: 300.0 for h in range(1, 8)}}
    assert judge(matched, ref, recent_days=14)["live_mae"] == pytest.approx(0.0)


def test_price_level_shift():
    days = make_days(200)
    assert price_level_shift(days)["shifted"] is False
    jumped = days.copy()
    jumped.loc[jumped.index[-28:], "price"] *= 1.6
    assert price_level_shift(jumped)["shifted"] is True
    assert price_level_shift(make_days(60)) is None                # not enough history


def test_summary_is_json_serialisable():
    days = make_days(150)
    matched = match_forecasts(forecasts_frame(days, error=100.0), days)
    test = pd.DataFrame({"days_ahead": [h for h in range(1, 8)] * 5, "actual": 5000.0, "random_forest": 5100.0})
    summary = build_summary(matched, days, test, "random_forest")
    json.dumps(summary, default=str)
    assert summary["model"] == "random_forest" and summary["data_last_day"] == str(days.index.max().date())


# ---------- API ----------
def test_api_says_so_when_tracking_has_not_run(monkeypatch):
    def missing():
        raise monitoring_api.ApiError(404, "No accuracy tracking yet.", "Run it.")
    monkeypatch.setattr(monitoring_api, "load_accuracy", missing)
    response = client.get("/api/monitoring/accuracy")
    assert response.status_code == 404 and response.json()["hint"]


def test_api_returns_summary_and_groups(monkeypatch):
    days = make_days(150)
    matched = match_forecasts(forecasts_frame(days, error=200.0), days)
    monkeypatch.setattr(monitoring_api, "load_accuracy", lambda: matched)
    monkeypatch.setattr(monitoring_api, "load_summary", lambda: {"status": "ok"})
    body = client.get("/api/monitoring/accuracy").json()
    assert body["summary"] == {"status": "ok"}
    assert [r["days_ahead"] for r in body["by_horizon"]] == list(range(1, 8))
    assert all(r["mae"] == pytest.approx(200.0) for r in body["by_horizon"])
    assert body["forecasts_with_real_price"] == len(matched)


def test_api_empty_table_is_not_an_error(monkeypatch):
    monkeypatch.setattr(monitoring_api, "load_accuracy", lambda: pd.DataFrame(columns=["origin_date", "date", "days_ahead", "forecast", "actual", "error", "abs_error", "pct_error"]))
    monkeypatch.setattr(monitoring_api, "load_summary", lambda: None)
    body = client.get("/api/monitoring/accuracy").json()
    assert body["rows"] == [] and body["message"]
