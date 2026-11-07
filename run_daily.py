"""Run the whole daily chain with one command:   python run_daily.py

Steps: download prices, download weather, load into MySQL, check the data, clean it, (retrain when needed),
forecast, then track how accurate the past forecasts were. It stops at the first step that fails, so a bad day
never produces a forecast.
Retraining happens when the model is older than RETRAIN_DAYS, OR when the last monitoring run found the live
error much worse than the tested error (see src/monitor/track_errors.py).
Windows Task Scheduler or cron can run this file every day (run_daily.bat does this on Windows).
"""
import json
import subprocess
import sys
import time
from pathlib import Path

RETRAIN_DAYS = 7
MODEL_FILE = Path("models/best_daily.joblib")
SUMMARY_FILE = Path("data/forecasts/accuracy_summary.json")


def monitoring_says_retrain():
    """True when the last monitoring run said 'degraded' and the model has not been retrained since."""
    if not (SUMMARY_FILE.exists() and MODEL_FILE.exists()):
        return False
    if SUMMARY_FILE.stat().st_mtime < MODEL_FILE.stat().st_mtime:      # model is newer than that check
        return False
    try:
        return bool(json.loads(SUMMARY_FILE.read_text()).get("retrain_recommended"))
    except (ValueError, OSError):
        return False


steps = [
    ("prices (IEX)", ["src/collect/iex.py"]),
    ("weather (NASA)", ["src/collect/nasa.py"]),
    ("load into MySQL", ["-m", "src.load.to_database"]),
    ("data checks", ["-m", "src.validate.checks"]),
    ("clean data", ["-m", "src.preprocess.preprocess"]),
]
model_age_days = (time.time() - MODEL_FILE.stat().st_mtime) / 86400 if MODEL_FILE.exists() else 999
if model_age_days >= RETRAIN_DAYS:
    print(f"Model is {model_age_days:.0f} days old: it will be retrained.")
    steps.append(("retrain and compare models", ["-m", "src.models.compare_models"]))
elif monitoring_says_retrain():
    print("Monitoring found the live forecast error much worse than tested: the model will be retrained.")
    steps.append(("retrain and compare models", ["-m", "src.models.compare_models"]))
steps.append(("forecast", ["-m", "src.models.forecast"]))
steps.append(("track forecast errors", ["-m", "src.monitor.track_errors"]))

for name, command in steps:
    print(f"\n=== {name} ===", flush=True)
    if subprocess.run([sys.executable] + command).returncode != 0:
        sys.exit(f"\nStopped: '{name}' failed. Fix it and run again.")
print("\nDone.")
