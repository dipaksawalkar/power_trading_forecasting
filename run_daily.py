"""Run the whole daily chain with one command:   python run_daily.py

Steps: download prices, download weather, load into MySQL, check the data, clean it, (retrain when the model is
older than RETRAIN_DAYS), forecast. It stops at the first step that fails, so a bad day never produces a forecast.
Windows Task Scheduler or cron can run this file every morning.
"""
import subprocess
import sys
import time
from pathlib import Path

RETRAIN_DAYS = 7
MODEL_FILE = Path("models/best_daily.joblib")

steps = [
    ("prices (IEX)", ["src/collect/iex.py"]),
    ("weather (NASA)", ["src/collect/nasa.py"]),
    ("load into MySQL", ["-m", "src.load.to_database"]),
    ("data checks", ["-m", "src.validate.checks"]),
    ("clean data", ["-m", "src.preprocess.preprocess"]),
]
model_age_days = (time.time() - MODEL_FILE.stat().st_mtime) / 86400 if MODEL_FILE.exists() else 999
if model_age_days >= RETRAIN_DAYS:
    steps.append(("retrain and compare models", ["-m", "src.models.compare_models"]))
steps.append(("forecast", ["-m", "src.models.forecast"]))

for name, command in steps:
    print(f"\n=== {name} ===", flush=True)
    if subprocess.run([sys.executable] + command).returncode != 0:
        sys.exit(f"\nStopped: '{name}' failed. Fix it and run again.")
print("\nDone.")