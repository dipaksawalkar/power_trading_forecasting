"""Tests for the Prometheus metrics page (backend/metrics.py)."""
import json
from datetime import date, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from prometheus_client.parser import text_string_to_metric_families

import backend.metrics as metrics
from backend.main import app

client = TestClient(app, raise_server_exceptions=False)


def read_metrics():
    """Return /metrics as {(name, frozenset(labels)): value}."""
    response = client.get("/metrics")
    assert response.status_code == 200 and response.headers["content-type"].startswith("text/plain")
    out = {}
    for family in text_string_to_metric_families(response.text):
        for sample in family.samples:
            out[(sample.name, frozenset(sample.labels.items()))] = sample.value
    return out


def value(found, name, **labels):
    return found[(name, frozenset(labels.items()))]


@pytest.fixture
def summary_file(tmp_path, monkeypatch):
    path = tmp_path / "accuracy_summary.json"
    monkeypatch.setattr(metrics, "SUMMARY_FILE", path)
    monkeypatch.setattr(metrics, "MODEL_FILE", tmp_path / "no_model.joblib")
    return path


def test_pipeline_gauges_come_from_the_summary_file(summary_file):
    summary_file.write_text(json.dumps({
        "status": "degraded", "retrain_recommended": True, "forecasts_judged": 30, "live_mae": 1100.0, "expected_mae": 724.0, "error_ratio": 1.52,
        "live_mape": 21.2, "data_last_day": str(date.today() - timedelta(days=2)), "checked_at": (datetime.now() - timedelta(hours=3)).isoformat(timespec="seconds"),
        "price_level": {"ratio": 0.68, "shifted": True}}))
    found = read_metrics()
    assert value(found, "dam_monitoring_summary_present") == 1
    assert value(found, "dam_model_present") == 0
    assert value(found, "dam_live_mae") == 1100.0 and value(found, "dam_tested_mae") == 724.0
    assert value(found, "dam_live_error_ratio") == pytest.approx(1.52)
    assert value(found, "dam_forecasts_judged") == 30
    assert value(found, "dam_retrain_recommended") == 1
    assert value(found, "dam_data_last_day_age_days") == 2
    assert value(found, "dam_monitoring_last_check_age_hours") == pytest.approx(3, abs=0.1)
    assert value(found, "dam_price_level_ratio") == pytest.approx(0.68) and value(found, "dam_price_level_shifted") == 1
    assert value(found, "dam_monitoring_status", status="degraded") == 1
    assert value(found, "dam_monitoring_status", status="ok") == 0


def test_missing_summary_is_reported_not_crashed(summary_file):
    found = read_metrics()
    assert value(found, "dam_monitoring_summary_present") == 0
    assert value(found, "dam_model_present") == 0
    assert not any(name == "dam_live_mae" for name, _ in found)


def test_broken_summary_file_is_reported_without_breaking_scrape(summary_file):
    summary_file.write_text("{not json")
    found = read_metrics()
    assert value(found, "dam_monitoring_summary_present") == 0
    assert value(found, "dam_model_present") == 0


def test_malformed_optional_values_do_not_break_scrape(summary_file):
    summary_file.write_text(json.dumps({"data_last_day": "not-a-date", "checked_at": "not-a-time", "live_mae": "nan",
                                        "price_level": {"ratio": "inf", "shifted": True}}))
    found = read_metrics()
    assert value(found, "dam_monitoring_summary_present") == 1
    assert not any(name in {"dam_data_last_day_age_days", "dam_monitoring_last_check_age_hours", "dam_live_mae", "dam_price_level_ratio"}
                   for name, _ in found)


def test_model_age_is_reported_when_the_file_exists(summary_file, tmp_path, monkeypatch):
    model = tmp_path / "best_daily.joblib"
    model.write_bytes(b"x")
    monkeypatch.setattr(metrics, "MODEL_FILE", model)
    found = read_metrics()
    assert value(found, "dam_model_present") == 1
    assert value(found, "dam_model_age_days") == pytest.approx(0, abs=0.01)


def test_requests_are_counted_with_the_route_template_and_status(summary_file):
    before = read_metrics().get(("http_requests_total", frozenset({"method": "GET", "path": "/api/pending", "status": "200"}.items())), 0)
    client.get("/api/pending")
    client.get("/api/pending")
    after = value(read_metrics(), "http_requests_total", method="GET", path="/api/pending", status="200")
    assert after - before == 2


def test_errors_and_unknown_paths_are_counted(summary_file):
    client.get("/api/does-not-exist")
    client.get("/api/forecast?horizon=99")
    found = read_metrics()
    assert value(found, "http_requests_total", method="GET", path="unmatched", status="404") >= 1
    assert value(found, "http_requests_total", method="GET", path="/api/forecast", status="422") >= 1


def test_latency_histogram_is_recorded(summary_file):
    client.get("/api/pending")
    found = read_metrics()
    assert value(found, "http_request_duration_seconds_count", method="GET", path="/api/pending") >= 1


def test_the_metrics_page_does_not_count_itself(summary_file):
    client.get("/metrics")
    assert not any(labels and dict(labels).get("path") == "/metrics" for _, labels in read_metrics())
