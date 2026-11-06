"""API tests: the FastAPI app answers correctly, fails politely, and never makes numbers up.
No database or trained model is needed; the data helpers are replaced with fake data."""
import pandas as pd
import pytest
from fastapi.testclient import TestClient

import backend.main as main
import backend.routers.market as market
import backend.routers.trading as trading
from backend.data import ApiError, PENDING_ITEMS
from backend.main import app

client = TestClient(app, raise_server_exceptions=False)


# ---------- system ----------
def test_pending_lists_what_is_not_built():
    body = client.get("/api/pending").json()["pending_integration"]
    assert {"xgboost", "dvc", "model_registry", "hourly_forecast"} <= set(body)
    assert body == PENDING_ITEMS


def test_root_redirects_to_docs():
    response = client.get("/", follow_redirects=False)
    assert response.status_code in (302, 307) and response.headers["location"] == "/docs"


def test_cors_allows_the_frontend_origin():
    response = client.get("/api/pending", headers={"Origin": "http://localhost:5173"})
    assert response.headers.get("access-control-allow-origin") == "http://localhost:5173"


def test_health_is_degraded_not_crashed_when_the_database_is_down():
    response = client.get("/api/health")
    body = response.json()
    assert response.status_code == 200
    assert body["status"] == "degraded"
    assert body["checks"]["database"]["ok"] is False


def test_health_reports_the_last_price_day_when_data_is_there(monkeypatch, days):
    monkeypatch.setattr(main, "get_days", lambda: days)
    body = client.get("/api/health").json()
    assert body["checks"]["database"] == {"ok": True, "last_price_day": str(days.index.max().date())}
    assert body["checks"]["mlflow"]["ok"] is True


# ---------- polite errors ----------
def test_database_down_gives_a_503_with_a_hint_not_a_crash():
    response = client.get("/api/dashboard/summary")
    assert response.status_code == 503
    body = response.json()
    assert body["error"] and body["hint"]


def test_unexpected_errors_become_a_clean_500(monkeypatch):
    def boom():
        raise RuntimeError("secret internals")
    monkeypatch.setattr(market, "get_clean", boom)
    response = client.get("/api/market/historical")
    assert response.status_code == 500
    assert response.json()["error"] == "Unexpected server error."
    assert "secret internals" not in response.text


# ---------- pending integration (no made-up data) ----------
@pytest.mark.parametrize("path,feature", [("/api/forecast/hourly", "hourly_forecast"), ("/api/forecast/blocks", "block_forecast"),
                                          ("/api/forecast?frequency=hourly", "hourly_forecast"), ("/api/forecast?frequency=block", "block_forecast")])
def test_unbuilt_forecasts_answer_501(path, feature):
    response = client.get(path)
    assert response.status_code == 501
    assert response.json()["status"] == "pending_integration" and response.json()["feature"] == feature


def test_forecast_rejects_bad_parameters():
    assert client.get("/api/forecast?horizon=8").status_code == 422
    assert client.get("/api/forecast?frequency=yearly").status_code == 422


# ---------- market data ----------
@pytest.fixture
def fake_clean(monkeypatch, clean):
    monkeypatch.setattr(market, "get_clean", lambda: clean)
    return clean


def test_market_historical_daily_has_one_row_per_day(fake_clean):
    body = client.get("/api/market/historical?frequency=daily").json()
    assert body["count"] == 40
    assert set(body["rows"][0]) >= {"timestamp", "mcp", "mcv", "final_scheduled_volume"}


def test_market_historical_filters_by_date(fake_clean):
    body = client.get("/api/market/historical?frequency=daily&start=2026-03-05&end=2026-03-07").json()
    assert body["count"] == 3


def test_market_historical_hourly_is_an_average_of_four_blocks(fake_clean, clean):
    body = client.get("/api/market/historical?frequency=hourly&start=2026-03-01&end=2026-03-01").json()
    assert body["count"] == 24
    expected = clean.iloc[:4]["mcp_rs_mwh"].mean()
    assert body["rows"][0]["mcp"] == pytest.approx(expected)


def test_market_historical_empty_filter_returns_a_message_not_an_error(fake_clean):
    body = client.get("/api/market/historical?start=2030-01-01&end=2030-01-02").json()
    assert body["count"] == 0 and body["message"]


def test_market_historical_block_limit(fake_clean, monkeypatch):
    monkeypatch.setattr(market, "MAX_BLOCK_ROWS", 100)
    response = client.get("/api/market/historical?frequency=block")
    assert response.status_code == 422 and "limit" in response.json()["error"]


def test_market_historical_validates_inputs(fake_clean):
    assert client.get("/api/market/historical?month=13").status_code == 422
    assert client.get("/api/market/historical?frequency=weekly").status_code == 422
    assert client.get("/api/market/historical?start=garbage").status_code == 422


# ---------- trading simulator ----------
def costs_frame():
    return pd.DataFrame({"origin": pd.date_range("2026-06-01", periods=10, freq="7D"),
                         "flat": [12000.0] * 10, "forecast": [9000.0] * 10, "baseline": [11800.0] * 10, "perfect": [8000.0] * 10})


@pytest.fixture
def fake_simulation(monkeypatch):
    monkeypatch.setattr(trading, "get_test", lambda: pd.DataFrame())
    monkeypatch.setattr(trading, "best_model_name", lambda: "random_forest")
    monkeypatch.setattr(trading, "backtest", lambda *a, **k: costs_frame())
    monkeypatch.setattr(trading, "get_forecasts", lambda: pd.DataFrame(columns=["origin_date", "date", "days_ahead", "forecast_avg_price_rs_mwh"]))


def test_simulator_maths_and_honesty_label(fake_simulation):
    body = client.post("/api/trading/simulate", json={"days_to_buy": 3}).json()
    assert body["simulated"] is True and "SIMULATED" in body["disclaimer"]
    s = body["strategies"]
    assert s["flat"]["total_cost"] == 120000 and s["flat"]["savings"] == 0
    assert s["ml_forecast"]["total_cost"] == 90000
    assert s["ml_forecast"]["savings"] == 30000
    assert s["ml_forecast"]["savings_pct"] == pytest.approx(25.0)
    assert s["perfect_forecast_benchmark"]["savings"] > s["ml_forecast"]["savings"]
    assert body["windows"] == 10 and body["daily_recommendation"] is None


def test_simulator_scales_with_daily_requirement(fake_simulation):
    one = client.post("/api/trading/simulate", json={"daily_requirement_mwh": 1}).json()
    ten = client.post("/api/trading/simulate", json={"daily_requirement_mwh": 10}).json()
    assert ten["strategies"]["ml_forecast"]["total_cost"] == pytest.approx(10 * one["strategies"]["ml_forecast"]["total_cost"])
    assert ten["strategies"]["ml_forecast"]["savings_pct"] == pytest.approx(one["strategies"]["ml_forecast"]["savings_pct"])


def test_simulator_recommends_the_cheapest_forecast_days(fake_simulation, monkeypatch):
    dates = pd.date_range("2026-11-04", periods=7, freq="D")
    forecasts = pd.DataFrame({"origin_date": pd.Timestamp("2026-11-03"), "date": dates, "days_ahead": range(1, 8),
                              "forecast_avg_price_rs_mwh": [5000, 4000, 4500, 6000, 3500, 7000, 5500]})
    monkeypatch.setattr(trading, "get_forecasts", lambda: forecasts)
    body = client.post("/api/trading/simulate", json={"days_to_buy": 3}).json()
    chosen = [d["predicted_mcp"] for d in body["daily_recommendation"]["days"] if d["recommended_to_buy"]]
    assert sorted(chosen) == [3500, 4000, 4500]
    assert body["daily_recommendation"]["estimated_total_cost"] == 12000


def test_simulator_block_level_is_pending():
    response = client.post("/api/trading/simulate", json={"granularity": "block"})
    assert response.status_code == 501 and response.json()["feature"] == "block_trading_simulation"


@pytest.mark.parametrize("payload", [{"days_to_buy": 0}, {"days_to_buy": 7}, {"daily_requirement_mwh": 0}, {"reference": "magic"}])
def test_simulator_rejects_bad_input(payload):
    assert client.post("/api/trading/simulate", json=payload).status_code == 422


def test_simulator_says_so_when_no_windows_match(monkeypatch):
    monkeypatch.setattr(trading, "get_test", lambda: pd.DataFrame({"day": pd.to_datetime(["2026-06-01"])}))
    monkeypatch.setattr(trading, "best_model_name", lambda: "random_forest")
    monkeypatch.setattr(trading, "backtest", lambda *a, **k: pd.DataFrame())
    response = client.post("/api/trading/simulate", json={})
    assert response.status_code == 422 and response.json()["hint"]
