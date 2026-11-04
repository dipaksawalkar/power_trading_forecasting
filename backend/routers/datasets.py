"""Datasets and their versions (read only; the API never changes data or DVC files).

GET /api/datasets/versions   four datasets: IEX raw, NASA raw, processed, features
GET /api/datasets/preview    first rows of one dataset
"""
import hashlib
import logging
import re
from datetime import datetime
from pathlib import Path

import pandas as pd
from fastapi import APIRouter, Query

from backend.data import ApiError, PENDING_ITEMS, fingerprint_days, get_clean, get_days, make_daily_features, mlflow_client, safe

router = APIRouter(prefix="/api/datasets", tags=["datasets"])
log = logging.getLogger("api.datasets")
FILES = {"iex_raw": Path("data/raw/IEX_DAM_Master.csv"), "nasa_raw": Path("data/raw/nasa_hourly_by_location.csv")}


def file_hash(path):
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def frame_hash(df):
    return hashlib.sha256(pd.util.hash_pandas_object(df, index=True).to_numpy().tobytes()).hexdigest()


def describe(name, label, df, date_column, version, fingerprint, updated, source, extra=None):
    dates = pd.to_datetime(df[date_column], dayfirst=True, errors="coerce") if date_column in df else None
    out = {"name": name, "label": label, "version": version, "rows": int(len(df)), "columns": int(df.shape[1]), "column_names": list(df.columns),
           "date_range": {"from": dates.min() if dates is not None else None, "to": dates.max() if dates is not None else None},
           "missing_values": int(df.isna().sum().sum()), "missing_by_column": {k: int(v) for k, v in df.isna().sum().items() if v},
           "duplicate_records": int(df.duplicated().sum()), "last_updated": updated, "fingerprint": fingerprint, "source": source}
    out.update(extra or {})
    return out


def dvc_info(path):
    """Read the .dvc file next to a dataset, if there is one."""
    info = {"dvc_initialised": Path(".dvc").exists(), "tracked": False}
    pointer = Path(str(path) + ".dvc")
    if pointer.exists():
        text = pointer.read_text()
        md5 = re.search(r"md5:\s*([0-9a-f]+)", text)
        info.update({"tracked": True, "pointer_file": str(pointer), "md5": md5.group(1) if md5 else None})
    return info


def mlflow_versions():
    """Which data versions (fingerprints) were used by which runs, from MLflow."""
    try:
        client = mlflow_client()
        ids = [e.experiment_id for e in client.search_experiments()]
        runs = client.search_runs(ids, filter_string="params.data_fingerprint != ''", max_results=1000, order_by=["attributes.start_time DESC"])
    except Exception:
        log.exception("MLflow not reachable for dataset versions")
        return None
    seen = {}
    for run in runs:
        fp = run.data.params.get("data_fingerprint")
        entry = seen.setdefault(fp, {"fingerprint": fp, "data_last_day": run.data.params.get("data_last_day"), "data_days": run.data.params.get("data_days"), "runs": []})
        entry["runs"].append({"run_id": run.info.run_id, "run_name": run.info.run_name, "run_date": datetime.fromtimestamp(run.info.start_time / 1000).isoformat(timespec="seconds")})
    return list(seen.values())


@router.get("/versions")
def versions():
    datasets = []
    for key, label, date_column in [("iex_raw", "IEX raw dataset", "Date"), ("nasa_raw", "NASA weather dataset (raw, by city)", "timestamp_ist")]:
        path = FILES[key]
        if not path.exists():
            datasets.append({"name": key, "label": label, "available": False, "message": f"File {path} not found."})
            continue
        df = pd.read_csv(path)
        date_col = date_column if date_column in df else next((c for c in df.columns if "date" in c.lower() or "time" in c.lower()), df.columns[0])
        digest = file_hash(path)
        datasets.append(describe(key, label, df, date_col, digest[:8], digest[:16], datetime.fromtimestamp(path.stat().st_mtime).isoformat(timespec="seconds"),
                                 str(path), {"available": True, "dvc": dvc_info(path)}))

    clean, days = get_clean(), get_days()
    price_fp = fingerprint_days(days)
    datasets.append(describe("processed", "Processed dataset (clean_data, 15-minute)", clean, "timestamp", price_fp, frame_hash(clean)[:16],
                             clean["timestamp"].max(), "MySQL table clean_data",
                             {"available": True, "daily_price_fingerprint": price_fp, "dvc": {"tracked": False},
                              "last_updated_note": "Time of the newest data row; MySQL does not store when the table was written."}))
    features = make_daily_features(days, 1).reset_index().rename(columns={"index": "date", "day": "date"})
    datasets.append(describe("features", "Feature-engineered dataset (daily, forecast day 1)", features, "date", price_fp, frame_hash(features)[:16],
                             features["date"].max(), "built on demand by src/features/daily_features.py",
                             {"available": True, "dvc": {"tracked": False}, "note": "Features are rebuilt from clean_data, so they share its version."}))
    seen = mlflow_versions()
    for d in datasets:
        d["linked_mlflow_runs"] = ([v for v in (seen or []) if v["fingerprint"] == d.get("daily_price_fingerprint")] if d.get("daily_price_fingerprint") else None)
    return safe({"datasets": datasets, "data_versions_seen_in_mlflow": seen,
                 "dvc": {"initialised": Path(".dvc").exists(), "lock_file_present": Path("dvc.lock").exists(), "note": PENDING_ITEMS["dvc"]},
                 "note": "Version = first characters of the file or data hash. A new version appears whenever the data changes."})


@router.get("/preview")
def preview(name: str = Query(..., pattern="^(iex_raw|nasa_raw|processed|features)$"), rows: int = Query(20, ge=1, le=200)):
    if name in FILES:
        if not FILES[name].exists():
            raise ApiError(404, f"File {FILES[name]} not found.")
        df = pd.read_csv(FILES[name], nrows=rows)
    elif name == "processed":
        df = get_clean().tail(rows)
    else:
        df = make_daily_features(get_days(), 1).tail(rows).reset_index()
    return safe({"name": name, "rows": df})