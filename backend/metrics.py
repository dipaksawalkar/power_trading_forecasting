"""Prometheus metrics for the API, exposed on GET /metrics.

Pipeline and model metrics are read from files written by the daily pipeline.
Missing or malformed files are reported with explicit presence gauges so alert
rules can distinguish "healthy" from "no data".
"""
import json
import logging
import math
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
LATENCY = Histogram(
    "http_request_duration_seconds",
    "API request time in seconds",
    ["method", "path"],
    buckets=(0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2.5, 5, 10),
)


def gauge(name, help_text, value, labels=None, label_values=None):
    metric = GaugeMetricFamily(name, help_text, labels=labels or [])
    metric.add_metric(label_values or [], float(value))
    return metric


def finite_number(value):
    """Return a finite float or None for absent/invalid values."""
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


class PipelineCollector:
    """Build pipeline/model gauges when Prometheus scrapes the API."""

    def collect(self):
        model_present = MODEL_FILE.is_file()
        yield gauge("dam_model_present", "1 if the saved model file exists", int(model_present))
        if model_present:
            try:
                age_days = max((time.time() - MODEL_FILE.stat().st_mtime) / 86400, 0)
                yield gauge("dam_model_age_days", "Days since the saved model file was written", age_days)
            except OSError:
                log.exception("could not stat %s", MODEL_FILE)
                yield gauge("dam_model_present", "1 if the saved model file exists", 0)

        summary = None
        if SUMMARY_FILE.is_file():
            try:
                loaded = json.loads(SUMMARY_FILE.read_text(encoding="utf-8"))
                if isinstance(loaded, dict):
                    summary = loaded
            except (ValueError, OSError):
                log.exception("could not read %s", SUMMARY_FILE)
        yield gauge("dam_monitoring_summary_present", "1 if a valid monitoring summary file was read", int(summary is not None))
        if summary is None:
            return

        raw_day = summary.get("data_last_day")
        if raw_day:
            try:
                age_days = (date.today() - date.fromisoformat(raw_day)).days
                yield gauge("dam_data_last_day_age_days", "Days between today and the newest day with a real price", max(age_days, 0))
            except (TypeError, ValueError):
                log.warning("invalid data_last_day in %s", SUMMARY_FILE)

        raw_checked_at = summary.get("checked_at")
        if raw_checked_at:
            try:
                checked_at = datetime.fromisoformat(raw_checked_at)
                now = datetime.now(checked_at.tzinfo) if checked_at.tzinfo else datetime.now()
                age_hours = max((now - checked_at).total_seconds() / 3600, 0)
                yield gauge("dam_monitoring_last_check_age_hours", "Hours since track_errors.py last ran", age_hours)
            except (TypeError, ValueError):
                log.warning("invalid checked_at in %s", SUMMARY_FILE)

        metrics = [
            ("live_mae", "dam_live_mae", "Live forecast error, MAE in Rs/MWh (recent days)"),
            ("expected_mae", "dam_tested_mae", "Error the model had in testing, MAE in Rs/MWh"),
            ("error_ratio", "dam_live_error_ratio", "Live error divided by tested error"),
            ("live_mape", "dam_live_mape_percent", "Live forecast error, MAPE in percent"),
            ("forecasts_judged", "dam_forecasts_judged", "Forecasts with a known real price in the recent window"),
        ]
        for key, name, help_text in metrics:
            value = finite_number(summary.get(key))
            if value is not None:
                yield gauge(name, help_text, value)

        yield gauge("dam_retrain_recommended", "1 if monitoring recommends retraining", int(bool(summary.get("retrain_recommended"))))

        level = summary.get("price_level")
        if isinstance(level, dict):
            ratio = finite_number(level.get("ratio"))
            if ratio is not None:
                yield gauge("dam_price_level_ratio", "Last 28 days mean price divided by the 90 days before", ratio)
            if "shifted" in level:
                yield gauge("dam_price_level_shifted", "1 if the price level moved outside its limits", int(bool(level["shifted"])))

        status = GaugeMetricFamily("dam_monitoring_status", "Current monitoring status (1 for the active one)", labels=["status"])
        for item in STATUSES:
            status.add_metric([item], 1.0 if summary.get("status") == item else 0.0)
        yield status


def install_metrics(app: FastAPI):
    """Add request tracking and the /metrics endpoint to the app."""
    try:
        REGISTRY.register(PipelineCollector())
    except ValueError:  # already registered (for example, repeated app imports in tests)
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
            path = route.path if route is not None else "unmatched"
            REQUESTS.labels(request.method, path, str(status)).inc()
            LATENCY.labels(request.method, path).observe(time.perf_counter() - start)

    @app.get("/metrics", include_in_schema=False)
    def metrics():
        return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)
