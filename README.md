# ⚡ Power Trading Forecasting

A power-price forecasting and analytics project for India's **IEX Day-Ahead Market (DAM)**. It combines historical market data with NASA POWER weather data, trains daily price-forecasting models, exposes forecasts and analytics through an API, and provides web dashboards for exploring results.

> **Forecasts are estimates for analysis, not trading or financial advice.** The current trained pipeline predicts daily average prices for the next seven days. Hourly and 15-minute forecasts are not currently integrated.

## Project status

- **CI:** [![CI](https://github.com/dipaksawalkar/power_trading_forecasting/actions/workflows/ci.yml/badge.svg)](https://github.com/dipaksawalkar/power_trading_forecasting/actions/workflows/ci.yml) — check the Actions page for the latest run and its commit.
- **Local health:** `GET http://localhost:8000/api/health` checks the database, saved model, rolling test file, and MLflow. A successful response means those dependencies are available; it does not exercise every UI feature.
- **Known feature gaps:** see [Known limitations](#known-limitations).

## Screenshots

Screenshots of the running application are not currently checked into this repository. Add real screenshots captured from your local app under `docs/images/`, then link them here, for example:

```markdown
![Overview dashboard](docs/images/overview.png)
```

Suggested captures: **Overview**, **Forecast**, **Market analytics**, **Model performance**, and **Settings**. Avoid including credentials, database records that should remain private, or other sensitive information in screenshots. The README intentionally does not embed fabricated or unavailable images.

## What the application does

1. Collects IEX 15-minute prices and NASA POWER hourly weather for selected Indian locations.
2. Merges and stores market/weather observations in MySQL.
3. Validates and preprocesses the data, preserving flags for imputed observations.
4. Creates daily, horizon-aware features and evaluates six regression algorithms with a rolling test.
5. Saves the best model, creates daily forecasts, and logs experiments/monitoring information to MLflow.
6. Serves data from FastAPI to a React + TypeScript web application.
7. Exposes API and pipeline metrics for optional Prometheus/Grafana monitoring.

## Architecture and data flow

```text
IEX ───────────────> data/raw/IEX_DAM_Master.csv ───┐
                                                   ├─> MySQL: market_weather_15min
NASA POWER ────────> data/interim/weather_india_hourly.csv ─┘
                                                        │
                   validate/checks.py <─────────────────┤
                   preprocess/preprocess.py ────────────┴─> MySQL: clean_data
                                                              │
                             daily_features.py <───────────────┤
                             compare_models.py ────────────────┼─> MLflow
                                                              ├─> data/processed/rolling_compare.csv
                                                              └─> models/best_daily.joblib
                                                                     │
                             forecast.py ────────────────────────────┴─> MySQL: forecast_daily
                                                                          + data/forecasts/*.csv
                             track_errors.py ─────────────────────────────> forecast_accuracy
                                                                          + accuracy_summary.json

React/Vite browser ── HTTP ──> FastAPI (backend.main:app)
                                  ├─ MySQL
                                  ├─ saved model and rolling-test data
                                  ├─ MLflow
                                  └─ /metrics ──> optional Prometheus ──> Grafana
```

### Main directories and files

```text
backend/                 FastAPI app, shared API helpers, route modules, Prometheus metrics
  main.py                API entry point, CORS, routes, /api/health and /api/pending
  data.py                Database/model/MLflow access, caching, prediction helpers
  routers/               Dashboard, forecast, market, model, data, trading, and monitoring APIs
frontend/                React + TypeScript + Vite browser application
  src/main.tsx           Frontend routes and page registration
  src/api/client.ts      API base URL, fetch wrapper, and API error handling
src/                     Data collection, loading, validation, features, modeling, monitoring
  collect/               IEX and NASA POWER collectors
  load/                   Source merge and MySQL loading
  validate/              Data-quality checks
  preprocess/             Cleans and imputes the 15-minute data
  features/               Daily and horizon-specific feature engineering
  models/                 Model comparison, forecasts, metrics, business evaluation
  monitor/                Live forecast accuracy and drift/retraining recommendation
  analysis/               Exploratory data analysis
  db.py                   MySQL configuration and shared table names
data/                     Raw, interim, processed, and forecast data (some files are local/DVC-managed)
models/                   Saved model artifact, including best_daily.joblib
monitoring/               Prometheus configuration/rules and Grafana provisioning/dashboard
tests/                    pytest tests for API, logic, features, metrics, monitoring
.github/workflows/ci.yml  GitHub Actions backend test and frontend build workflow
run_daily.py              End-to-end daily pipeline orchestrator
run_daily.bat             Windows pipeline wrapper with dated log files
schedule_task.ps1         Registers the Windows Task Scheduler job
Dockerfile                FastAPI backend container
frontend/Dockerfile       Frontend build and Nginx container
docker-compose.yml        Local services and optional monitoring profile
README_DOCKER.md          Docker setup details
README_MONITORING.md      Prometheus/Grafana setup and alert documentation
```

## Frontend pages

The React application routes, registered in `frontend/src/main.tsx`, are:

| Page | URL path | Purpose |
|---|---|---|
| Overview | `/` | Market and forecast summary |
| Forecasting | `/forecast` | Daily forecasts and forecast actions |
| Market analytics | `/market` | Market-price analysis |
| Weather analytics | `/weather` | Weather data and analysis |
| Model performance | `/model` | Model comparisons and performance |
| Trading strategy | `/trading` | Buying-strategy simulation/analysis |
| MLflow experiments | `/mlflow` | Experiment tracking view |
| Data management | `/data` | Dataset-related tools and summaries |
| Settings | `/settings` | Configure the API address |

## Quick start: local development on Windows

Use two PowerShell terminals: one for FastAPI and one for Vite. These instructions assume the project is at `E:\projects_github\power_trading_forecasting`; adjust the path if yours differs.

### 1. Prerequisites and environment

Install Python, Node.js 20, npm, and MySQL. From the repository root, create a Python environment and install the project requirements:

```powershell
cd E:\projects_github\power_trading_forecasting
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
```

Configure a **private, untracked** `.env` file in the repository root. `src/db.py` reads these MySQL variables:

```dotenv
MYSQL_USER=your_mysql_user
MYSQL_PASSWORD=your_mysql_password
MYSQL_HOST=localhost
MYSQL_PORT=3306
MYSQL_DATABASE=your_database_name
```

Make sure MySQL is running and the database/user already exist. Never commit `.env` or real credentials.

Install frontend dependencies once (and again whenever you intentionally want a clean install):

```powershell
cd E:\projects_github\power_trading_forecasting\frontend
npm ci
```

### 2. Start the backend

In PowerShell terminal 1, from the repository root:

```powershell
cd E:\projects_github\power_trading_forecasting
.\.venv\Scripts\Activate.ps1
uvicorn backend.main:app --reload --port 8000
```

### 3. Start the frontend

In PowerShell terminal 2:

```powershell
cd E:\projects_github\power_trading_forecasting\frontend
npm run dev
```

Open the exact **Local** URL printed by Vite, normally `http://localhost:5173/`. If 5173 is occupied, Vite may choose 5174. The backend's default CORS allowlist includes 5173, not 5174; either stop the process occupying 5173 or set `CORS_ORIGINS` to include both `http://localhost:5174` and `http://127.0.0.1:5174` before starting the backend. The frontend API base defaults to `http://localhost:8000`; it can also be changed on Settings (saved in browser local storage).

Useful URLs:

- Website: `http://localhost:5173/` (or Vite's printed URL)
- FastAPI interactive docs: `http://localhost:8000/docs`
- Health checks: `http://localhost:8000/api/health`
- Known pending integrations: `http://localhost:8000/api/pending`
- Prometheus metrics endpoint: `http://localhost:8000/metrics`

Stop local services by pressing **Ctrl+C** in each terminal. They do not need to run when you are not using the app.

## Run with Docker Compose instead

Docker is an alternative to starting the backend and frontend manually; avoid running both modes on the same host ports at once. Follow [README_DOCKER.md](README_DOCKER.md) for `.env.docker` setup. Docker Compose connects to MySQL already running on the host; inside the backend container the host is normally `host.docker.internal`, not `localhost`.

In PowerShell, from the repository root:

```powershell
$env:GRAFANA_ADMIN_PASSWORD = 'choose-a-unique-strong-password'
docker compose up --build
```

Compose requires `GRAFANA_ADMIN_PASSWORD` to be set even when the optional monitoring profile is not enabled. Add Prometheus and Grafana with:

```powershell
docker compose --profile monitoring up --build
```

Stop containers with **Ctrl+C**, then:

```powershell
docker compose down
```

With monitoring enabled: Prometheus is at `http://localhost:9090`, Grafana at `http://localhost:3000` (user `admin`, password from the environment variable). See [README_MONITORING.md](README_MONITORING.md) for monitoring details. Monitoring endpoints have no authentication and should not be exposed directly to a network.

## Which command should I run?

Run data-pipeline commands from the **repository root**, so relative file paths and `.env` resolve correctly.

| Task | Command | When to run |
|---|---|---|
| Run backend tests | `python -m pytest -v` | After Python changes; tests use synthetic fixtures and do not need live MySQL/data |
| Build/type-check frontend | `cd frontend; npm ci; npm run build` | After frontend changes or to verify a clean production build |
| Start API | `uvicorn backend.main:app --reload --port 8000` | During local app development |
| Start frontend | `cd frontend; npm run dev` | During local UI development |
| Refresh IEX source CSV | `python src/collect/iex.py` | Downloads/replaces recent market-data days; requires the existing historical master CSV and Internet |
| Refresh NASA weather CSVs | `python src/collect/nasa.py` | Downloads weather data; requires Internet |
| Merge/load CSVs to MySQL | `python -m src.load.to_database` | After source CSVs have been refreshed |
| Validate raw market data | `python src/validate/checks.py` | Before preprocessing/modeling |
| Rebuild cleaned MySQL table | `python -m src.preprocess.preprocess` | After loading corrected/new source data |
| Compare/train models | `python -m src.models.compare_models` | Initial model creation, evaluation, or intentional retraining; takes a few minutes and rewrites model/test outputs |
| Generate the 7-day daily forecast | `python -m src.models.forecast` | After valid cleaned data and a saved model exist |
| Measure forecast accuracy/drift | `python -m src.monitor.track_errors` | After forecasts and rolling comparison data exist |
| Run the full daily chain | `python run_daily.py` | Normal data refresh through monitoring; it downloads data and writes database/files/MLflow outputs |
| Start Docker app | `docker compose up --build` | Run containers instead of local API/Vite processes |
| Stop Docker app | `docker compose down` | Stop/remove Compose containers (named volumes normally persist) |

### Full daily pipeline

`python run_daily.py` runs the IEX download, NASA download, MySQL load, data checks, preprocessing, optional retraining, forecast, and monitoring in order. It stops on the first failure. This command **changes data and model outputs**; ensure credentials, MySQL, source files, network access, and backups are in place before running it. It is not required just to open the website or run tests.

For Windows automation, `run_daily.bat` writes logs to `logs\run_YYYY-MM-DD.log` and invokes `.venv\Scripts\python.exe`. Register the 19:00 local-time daily task once with:

```powershell
powershell -ExecutionPolicy Bypass -File .\schedule_task.ps1
```

Inspect/run/remove the scheduled task:

```powershell
Get-ScheduledTask -TaskName PowerPriceDailyPipeline
Start-ScheduledTask -TaskName PowerPriceDailyPipeline
Unregister-ScheduledTask -TaskName PowerPriceDailyPipeline -Confirm:$false
```

The computer, MySQL, and Internet connection must be available for the daily pipeline. If a scheduled run fails, inspect the matching log under `logs/`.

## Tests and CI

GitHub Actions (`.github/workflows/ci.yml`) runs backend tests and the frontend production build. The frontend install step uses `npm ci`; the backend tests are run with `python -m pytest -v`. The latest run and all historical runs are on the [Actions page](https://github.com/dipaksawalkar/power_trading_forecasting/actions/workflows/ci.yml).

The pytest fixtures in `tests/conftest.py` deliberately stub the database and use synthetic data. Passing tests do **not** prove that local MySQL credentials, external data sources, every browser interaction, or production artifacts are valid. Use the local health check and manual UI checks as well.

## Health check and troubleshooting

1. Open `http://localhost:8000/api/health`. `status: ok` means the checked database, saved model, rolling comparison file, and MLflow are available. If `degraded`, inspect each check's `ok` and `detail` fields.
2. Open `http://localhost:8000/docs` to confirm FastAPI is responding.
3. Open the frontend and visit the routes listed above. Check that the expected charts/tables/data appear.
4. If the UI cannot reach the API, verify Settings has `http://localhost:8000`, confirm the backend is running, and inspect browser Developer Tools (**F12 → Network/Console**) for failed `/api/` requests or CORS errors. CORS errors often mean the frontend's port is not in `CORS_ORIGINS`.
5. A 404 can mean a forecast/test artifact has not been generated. A 501 response may be an intentionally unimplemented feature. Check `http://localhost:8000/api/pending`.
6. Check the backend terminal for tracebacks. API data caching can last up to five minutes.
7. If npm reports vulnerabilities, inspect them with `npm audit`; do not run `npm audit fix --force` without reviewing possible breaking changes. A Vite chunk-size warning is a performance warning, not a build failure.

## Known limitations

The backend's `PENDING_ITEMS` in `backend/data.py` documents known gaps including hourly/block forecasts and block-level trading simulation, XGBoost, precipitation and relative-humidity inputs, and MLflow model registration. These are not necessarily runtime failures. Prometheus/Grafana alerts are visible in their UIs, but no email/Slack notification receiver is configured. Forecasts are daily averages, not single-hour or 15-minute prices.

The repository also has a root `app.py` Streamlit dashboard from an earlier interface. The current React/FastAPI application is started with `uvicorn backend.main:app` and `npm run dev`; do not confuse the two entry points.

## Security and data handling

- Keep `.env`, `.env.docker`, passwords, and private source data out of Git.
- Do not expose Prometheus, Grafana, or `/metrics` directly to an untrusted network; review [README_MONITORING.md](README_MONITORING.md).
- Back up MySQL and generated model/data artifacts before preprocessing, retraining, or other commands that replace outputs.
- Treat forecasts as analytical estimates, not trading advice.

## Additional documentation

- [Docker setup](README_DOCKER.md)
- [Prometheus/Grafana monitoring](README_MONITORING.md)
- [Frontend setup](frontend/README.md)
- [CI workflow](.github/workflows/ci.yml)
- [Latest CI run #8](https://github.com/dipaksawalkar/power_trading_forecasting/actions/runs/42363315886) (historical run link; use the Actions page for the newest run)
