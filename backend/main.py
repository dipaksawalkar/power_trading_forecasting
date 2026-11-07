"""FastAPI backend.   Run from the project folder:   uvicorn backend.main:app --reload --port 8000
Open http://localhost:8000/docs for the interactive list of endpoints.
"""
import logging
import os

from dotenv import load_dotenv
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, RedirectResponse

load_dotenv()
logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"), format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("api")

from backend.data import ApiError, PENDING_ITEMS, TEST_FILE, MODEL_FILE, engine, get_days, mlflow_client  # noqa: E402
from backend.routers import dashboard, datasets, forecast, market, mlflow_api, model, monitoring, trading  # noqa: E402
app = FastAPI(title="Power price forecasting API", version="1.0",
              description="Forecasts of the IEX day-ahead market price from the trained model, with model metrics, MLflow runs, datasets and a buying simulator.")
app.add_middleware(CORSMiddleware, allow_origins=os.getenv("CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173,http://localhost:3000").split(","),
                   allow_methods=["*"], allow_headers=["*"])


@app.exception_handler(ApiError)
async def api_error_handler(request: Request, error: ApiError):
    log.warning("%s %s -> %s %s", request.method, request.url.path, error.status, error.message)
    return JSONResponse(status_code=error.status, content={"error": error.message, "hint": error.hint})


@app.exception_handler(Exception)
async def unexpected_error_handler(request: Request, error: Exception):
    log.exception("unexpected error on %s", request.url.path)
    return JSONResponse(status_code=500, content={"error": "Unexpected server error.", "hint": f"{error.__class__.__name__}. See the API log."})


for module in [dashboard, market, forecast, model, monitoring, mlflow_api, datasets, trading]:
       app.include_router(module.router)


from backend.metrics import install_metrics  # noqa: E402
install_metrics(app)

@app.get("/", include_in_schema=False)
def home():
    return RedirectResponse("/docs")


@app.get("/api/health", tags=["system"])
def health():
    """Which parts of the system are reachable."""
    checks = {}
    try:
        days = get_days()
        checks["database"] = {"ok": True, "last_price_day": str(days["price"].last_valid_index().date())}
    except ApiError as error:
        checks["database"] = {"ok": False, "detail": error.message}
    checks["model_file"] = {"ok": MODEL_FILE.exists(), "path": str(MODEL_FILE)}
    checks["rolling_test_file"] = {"ok": TEST_FILE.exists(), "path": str(TEST_FILE)}
    try:
        mlflow_client().search_experiments(max_results=1)
        checks["mlflow"] = {"ok": True}
    except Exception as error:
        checks["mlflow"] = {"ok": False, "detail": error.__class__.__name__}
    return {"status": "ok" if all(c["ok"] for c in checks.values()) else "degraded", "checks": checks}


@app.get("/api/pending", tags=["system"])
def pending_items():
    """Everything the spec asks for that is not integrated yet, and why."""
    return {"pending_integration": PENDING_ITEMS}