"""MLflow experiments (read only). This API never creates, changes or deletes an experiment, run or model.

GET /api/mlflow/experiments       existing experiments with run counts; flags expected ones that are missing
GET /api/mlflow/runs              runs of one experiment, or specific run_ids to compare
GET /api/mlflow/production-model  registered models in the MLflow registry, and the model file that is serving
"""
import logging
from typing import Optional

from fastapi import APIRouter, Query

from backend.data import ApiError, COMPARISON_EXPERIMENT, EXPECTED_EXPERIMENTS, PENDING_ITEMS, get_model, mlflow_client, run_to_dict, safe

router = APIRouter(prefix="/api/mlflow", tags=["mlflow"])
log = logging.getLogger("api.mlflow")


def client_or_error():
    try:
        client = mlflow_client()
        client.search_experiments(max_results=1)
        return client
    except Exception as error:
        log.exception("MLflow not reachable")
        raise ApiError(503, "MLflow is not reachable.", f"Check MLFLOW_TRACKING_URI (now sqlite:///mlflow.db unless set) and run from the project folder. ({error.__class__.__name__})")


@router.get("/experiments")
def experiments():
    client = client_or_error()
    found = {e.name: e for e in client.search_experiments()}
    rows = []
    for name, e in found.items():
        if name == "Default" and not client.search_runs([e.experiment_id], max_results=1):
            continue
        runs = client.search_runs([e.experiment_id], max_results=1000)
        rows.append({"experiment_id": e.experiment_id, "name": name, "run_count": len(runs), "expected": name in EXPECTED_EXPERIMENTS or name == COMPARISON_EXPERIMENT,
                     "last_run_date": max((r.info.start_time for r in runs), default=None), "tracking_uri": client.tracking_uri})
    for row in rows:
        row["last_run_date"] = None if row["last_run_date"] is None else __import__("datetime").datetime.fromtimestamp(row["last_run_date"] / 1000).isoformat(timespec="seconds")
    return safe({"experiments": rows, "missing_expected": [n for n in EXPECTED_EXPERIMENTS if n not in found]})


@router.get("/runs")
def runs(experiment: Optional[str] = Query(None, description="Experiment name, for example dam_models"), run_ids: Optional[str] = Query(None, description="Comma-separated run ids to compare"),
         limit: int = Query(30, ge=1, le=200), include_artifacts: bool = False):
    client = client_or_error()
    names = {e.experiment_id: e.name for e in client.search_experiments()}
    selected = []
    if run_ids:
        for run_id in [r.strip() for r in run_ids.split(",") if r.strip()]:
            try:
                selected.append(client.get_run(run_id))
            except Exception:
                raise ApiError(404, f"Run '{run_id}' not found.")
    else:
        if experiment:
            match = [i for i, n in names.items() if n == experiment]
            if not match:
                raise ApiError(404, f"Experiment '{experiment}' does not exist.", f"Existing: {', '.join(sorted(names.values()))}")
            ids = match
        else:
            ids = list(names)
        selected = client.search_runs(ids, order_by=["attributes.start_time DESC"], max_results=limit)
    rows = []
    for run in selected:
        artifacts = None
        if include_artifacts or len(selected) <= 10:
            try:
                artifacts = [{"path": a.path, "is_dir": a.is_dir, "size": a.file_size} for a in client.list_artifacts(run.info.run_id)]
            except Exception:
                artifacts = []
        rows.append(run_to_dict(run, names.get(run.info.experiment_id), artifacts))
    out = {"count": len(rows), "runs": rows}
    if run_ids:                                                         # side-by-side comparison of parameters and metrics
        keys = sorted({k for r in rows for k in r["metrics"]})
        pkeys = sorted({k for r in rows for k in r["params"]})
        out["comparison"] = {"metrics": {k: {r["run_id"]: r["metrics"].get(k) for r in rows} for k in keys},
                             "params": {k: {r["run_id"]: r["params"].get(k) for r in rows} for k in pkeys}}
    return safe(out)


@router.get("/production-model")
def production_model():
    client = client_or_error()
    registered = []
    for model in client.search_registered_models():
        versions = client.search_model_versions(f"name='{model.name}'")
        registered.append({"name": model.name, "aliases": dict(model.aliases or {}),
                           "versions": [{"version": v.version, "stage": v.current_stage, "run_id": v.run_id, "status": v.status} for v in versions]})
    saved = get_model()
    return safe({"registered_models": registered,
                 "registry_note": None if registered else PENDING_ITEMS["model_registry"],
                 "serving_model": {"name": saved["name"], "file": "models/best_daily.joblib", "trained_on": saved["trained_on"],
                                   "data_last_day": saved.get("data_last_day"), "data_fingerprint": saved.get("data_fingerprint"),
                                   "note": "This is the model file the forecast and the API use."}})