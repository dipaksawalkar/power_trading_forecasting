"""Prometheus metrics for the API.   Prometheus reads them from  GET /metrics

Two kinds of numbers:
  1. API health: how many requests, how many failed, how slow (measured on every request).
  2. Pipeline and model health: how old the data and model are, and the live forecast error.
     These are read from files the daily pipeline already writes (no database call, so scraping is cheap):
       data/forecasts/accuracy_summary.json   (written by src/monitor/track_errors.py)
       models/best_daily.joblib               (age of the model file)
"""
import json
import logging
import time
from datetime import date, datetime
from pathlib import Path

from fastapi import FastAPI, Request, Response
from prometheus_client import CONTENT_TYPE_LATEST, REGISTRY, Counter, Histogram, generate_latest
from prometheus_client.core import GaugeMetricFamily

SUMMARY_FILE = Path("data/forecasts/accuracy_summary.json")
MODEL_FILE = Path("models/best_daily.joblib")
STATUSES = ["ok", "degraded", "not_enough_data", "no_actuals_yet"]

log = logging.getLogger("api.metrics")

REQUESTS = Counter("http_requests", "API requests", ["method", "path", "status"])
LATENCY = Histogram("http_request_duration_seconds", "API request time in seconds", ["method", "path"],
                    buckets=(0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2.5, 5, 10))


def gauge(name, help_text, value, labels=None, label_values=None):
    g = GaugeMetricFamily(name, help_text, labels=labels or [])
    g.add_metric(label_values or [], float(value))
    return g


class PipelineCollector:
    """Builds the pipeline and model gauges each time Prometheus asks."""

    def collect(self):
        if MODEL_FILE.exists():
            yield gauge("dam_model_age_days", "Days since the saved model file was written", (time.time() - MODEL_FILE.stat().st_mtime) / 86400)
        summary = None
        if SUMMARY_FILE.exists():
            try:
                summary = json.loads(SUMMARY_FILE.read_text())
            except (ValueError, OSError):
                log.exception("could not read %s", SUMMARY_FILE)
        yield gauge("dam_monitoring_summary_present", "1 if the monitoring summary file could be read", 1 if summary else 0)
        if not summary:
            return

        if summary.get("data_last_day"):
            last = date.fromisoformat(summary["data_last_day"])
            yield gauge("dam_data_last_day_age_days", "Days between today and the newest day with a real price", (date.today() - last).days)
        if summary.get("checked_at"):
            hours = (datetime.now() - datetime.fromisoformat(summary["checked_at"])).total_seconds() / 3600
            yield gauge("dam_monitoring_last_check_age_hours", "Hours since track_errors.py last ran", max(hours, 0))

        for key, name, help_text in [("live_mae", "dam_live_mae", "Live forecast error, MAE in Rs/MWh (recent days)"),
                                     ("expected_mae", "dam_tested_mae", "Error the model had in testing, MAE in Rs/MWh"),
                                     ("error_ratio", "dam_live_error_ratio", "Live error divided by tested error (flag above 1.3)"),
                                     ("live_mape", "dam_live_mape_percent", "Live forecast error, MAPE in percent"),
                                     ("forecasts_judged", "dam_forecasts_judged", "Forecasts with a known real price in the recent window")]:
            if summary.get(key) is not None:
                yield gauge(name, help_text, summary[key])
        yield gauge("dam_retrain_recommended", "1 if monitoring recommends retraining", 1 if summary.get("retrain_recommended") else 0)

        level = summary.get("price_level")
        if level:
            yield gauge("dam_price_level_ratio", "Last 28 days mean price divided by the 90 days before", level["ratio"])
            yield gauge("dam_price_level_shifted", "1 if the price level moved outside its limits", 1 if level.get("shifted") else 0)

        status = GaugeMetricFamily("dam_monitoring_status", "Current monitoring status (1 for the active one)", labels=["status"])
        for s in STATUSES:
            status.add_metric([s], 1.0 if summary.get("status") == s else 0.0)
        yield status


def install_metrics(app: FastAPI):
    """Add request tracking and the /metrics page to the app."""
    try:
        REGISTRY.register(PipelineCollector())
    except ValueError:      # already registered (tests import the app more than once)
        pass

    @app.middleware("http")
    async def track_requests(request: Request, call_next):
        if request.url.path == "/metrics":
            return await call_next(request)
        start, status = time.perf_counter(), 500
        try:
            response = await call_next(request)
            status = response.status_code
            return response
        finally:
            route = request.scope.get("route")
            path = route.path if route is not None else "unmatched"     # route template, so ids never create endless labels
            REQUESTS.labels(request.method, path, str(status)).inc()
            LATENCY.labels(request.method, path).observe(time.perf_counter() - start)

    @app.get("/metrics", include_in_schema=False)
    def metrics():
        return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)
