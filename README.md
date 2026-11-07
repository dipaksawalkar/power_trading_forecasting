# ⚡ Power Trading Forecasting

A power-price forecasting and analytics project for India's **IEX Day-Ahead Market (DAM)**. It combines historical market data with NASA POWER weather data, trains daily price-forecasting models, exposes forecasts and analytics through FastAPI, and provides a React web dashboard.

> **Forecasts are estimates for analysis, not trading or financial advice.** The current trained pipeline predicts daily average prices for the next seven days. Hourly and 15-minute forecasts are not currently integrated.

## Project status

- **CI:** [![CI](https://github.com/dipaksawalkar/power_trading_forecasting/actions/workflows/ci.yml/badge.svg)](https://github.com/dipaksawalkar/power_trading_forecasting/actions/workflows/ci.yml) — visit the Actions page for the latest run.
- **Local health:** `GET http://localhost:8000/api/health` checks the database, saved model, rolling test file, and MLflow.
- **Known feature gaps:** see [Known limitations](#known-limitations).

## Screenshots

Screenshots below show the main pages of the local application. They are illustrative; displayed values reflect the data available when each screenshot was captured.

### Overview

Summary cards show recent IEX prices, daily forecasts, model errors, and simulated buying savings. The chart compares historical daily prices with the forecast and its empirical likely range.

![Overview dashboard](docs/images/overview.png)

### Price forecasting

Choose the forecast horizon and dates, view forecast values and uncertainty ranges, and inspect scheduled and on-demand prediction history.

![Price forecasting](docs/images/forecasting.png)

![Forecast table and prediction history](docs/images/forecast_history.png)

### Market analytics

Explore market prices, volumes, peak/off-peak periods, price distributions, and volatility with date and grouping filters.

![IEX market analytics](docs/images/market_analytics.png)

### Weather analytics

Compare NASA POWER weather variables with daily market prices. The page labels unavailable precipitation and relative-humidity integrations rather than inventing those data.

![Weather analytics](docs/images/weather_analytics.png)

### Model performance

Compare candidate models and baselines, inspect forecast errors by horizon, and review live accuracy as real prices become available.

![Model performance and live accuracy](docs/images/model_performance.png)

### Trading strategy simulator

Backtest flexible buying schedules against historical prices. Savings are simulated on past data and are not actual financial results.

![Trading strategy simulator](docs/images/trading_strategy.png)

### MLflow experiments

Review experiment runs and the production model recorded by the project.

![MLflow experiments](docs/images/mlflow_experiments.png)

## What the application does

1. Collects IEX 15-minute prices and NASA POWER hourly weather for selected Indian locations.
2. Merges and stores market/weather observations in MySQL.
3. Validates and preprocesses data, preserving flags for imputed observations.
4. Creates daily, horizon-aware features and evaluates six regression algorithms with a rolling test.
5. Saves the best model, creates daily forecasts, and logs experiments and monitoring information to MLflow.
6. Serves data from FastAPI to the React + TypeScript web application.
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

`run_daily.py` orchestrates the normal daily refresh and stops if a stage fails: refresh IEX and NASA data, load MySQL, validate, preprocess, optionally retrain, forecast, then track accuracy. Retraining is triggered when the model is at least seven days old or the latest monitoring summary recommends it. The daily feature builder in `src/features/daily_features.py` enforces horizon-aware inputs to reduce look-ahead leakage.

## Repository map

```text
backend/                 FastAPI app, shared API helpers, route modules, Prometheus metrics
  main.py                API entry point, CORS, routes, /api/health and /api/pending
  data.py                Database/model/MLflow helpers, caching, prediction and scoring
  routers/               Dashboard, forecast, market, model, data, trading, and monitoring APIs
frontend/                React + TypeScript + Vite browser application
  src/main.tsx           Frontend routes and page registration
src/                     Data collection, loading, validation, features, modeling, monitoring
  collect/               IEX and NASA POWER downloads
  load/                   Source merge and MySQL loading
  validate/              Data-quality checks
  preprocess/             Cleans and imputes the 15-minute data
  features/               Daily and horizon-specific feature engineering
  models/                 Model comparison, forecasts, metrics, business evaluation
  monitor/                Live forecast accuracy and drift/retraining recommendation
  analysis/               Exploratory data analysis
data/                     Raw, interim, processed, and forecast data (some files are local/DVC-managed)
models/                   Saved model artifact, including best_daily.joblib
monitoring/               Prometheus rules/config and Grafana provisioning/dashboard
tests/                    pytest tests for API, logic, features, metrics, and monitoring
.github/workflows/ci.yml  GitHub Actions backend tests and frontend build
run_daily.py              End-to-end daily pipeline orchestrator
run_daily.bat             Windows pipeline wrapper with dated logs
schedule_task.ps1          Registers the Windows Task Scheduler job
Dockerfile                FastAPI backend container
frontend/Dockerfile       Frontend build and Nginx container
docker-compose.yml        Local services and optional monitoring profile
README_DOCKER.md          Docker setup
README_MONITORING.md      Prometheus/Grafana setup and alert documentation
```

Important outputs include `data/processed/rolling_compare.csv`, `data/forecasts/`, `models/best_daily.joblib`, `mlflow.db`, and MySQL tables `market_weather_15min`, `clean_data`, `forecast_daily`, and `forecast_accuracy`.

## Frontend pages

The React routes in `frontend/src/main.tsx` are:

| Page | URL path | Purpose |
|---|---|---|
| Overview | `/` | Market and forecast summary |
| Price forecasting | `/forecast` | Daily forecasts and forecast actions |
| Market analytics | `/market` | Market-price analysis |
| Weather analytics | `/weather` | Weather data and analysis |
| Model performance | `/model` | Model comparisons and performance |
| Trading strategy | `/trading` | Buying-strategy simulation/analysis |
| MLflow experiments | `/mlflow` | Experiment tracking view |
| Data management | `/data` | Dataset-related tools and summaries |
| Settings | `/settings` | Configure the API address |

## Quick start: local development on Windows

Use two PowerShell terminals: one for FastAPI and one for Vite. These instructions assume the project is at `E:\projects_github\power_trading_forecasting`; adjust the path if yours differs.

### 1. Set up Python and MySQL

Install Python, Node.js 20, npm, and MySQL. From the repository root:

```powershell
cd E:\projects_github\power_trading_forecasting
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
```

Create a private, untracked `.env` file in the repository root. `src/db.py` reads these MySQL settings:

```dotenv
MYSQL_USER=your_mysql_user
MYSQL_PASSWORD=your_mysql_password
MYSQL_HOST=localhost
MYSQL_PORT=3306
MYSQL_DATABASE=your_database_name
```

MySQL must be running, and the database/user must exist. Never commit `.env` or credentials.

### 2. Install frontend dependencies

```powershell
cd E:\projects_github\power_trading_forecasting\frontend
npm ci
```

### 3. Start the backend and frontend

**Terminal 1 — from repository root:**

```powershell
cd E:\projects_github\power_trading_forecasting
.\.venv\Scripts\Activate.ps1
uvicorn backend.main:app --reload --port 8000
```

**Terminal 2 — from `frontend/`:**

```powershell
cd E:\projects_github\power_trading_forecasting\frontend
npm run dev
```

Open the exact **Local** URL printed by Vite, normally `http://localhost:5173/`. The frontend API base defaults to `http://localhost:8000` and can be changed in Settings. If Vite uses another port, ensure it is allowed by backend `CORS_ORIGINS`.

Useful URLs:

- Website: `http://localhost:5173/`
- FastAPI docs: `http://localhost:8000/docs`
- Health checks: `http://localhost:8000/api/health`
- Pending integrations: `http://localhost:8000/api/pending`
- Prometheus metrics: `http://localhost:8000/metrics`

Stop local services with **Ctrl+C** in each terminal. They do not need to run when you are not using the app.

## Run with Docker Compose instead

Docker is an alternative to starting FastAPI and Vite manually; avoid running both modes on the same host ports at once. Follow [README_DOCKER.md](README_DOCKER.md) to prepare `.env.docker`. MySQL runs on the host; from the backend container its host is normally `host.docker.internal`, not `localhost`.

In PowerShell, from the repository root:

```powershell
$env:GRAFANA_ADMIN_PASSWORD = 'choose-a-unique-strong-password'
docker compose up --build
```

Compose requires `GRAFANA_ADMIN_PASSWORD` even when the optional monitoring profile is not enabled. To include Prometheus and Grafana:

```powershell
docker compose --profile monitoring up --build
```

Stop with **Ctrl+C**, then:

```powershell
docker compose down
```

With monitoring enabled: Prometheus is at `http://localhost:9090`, and Grafana is at `http://localhost:3000` (user `admin`, password from the environment variable). See [README_MONITORING.md](README_MONITORING.md). Monitoring endpoints lack authentication and should not be exposed directly to untrusted networks.

## Which command should I run?

Run pipeline commands from the **repository root**, so relative file paths and `.env` resolve correctly.

| Goal | Command | When to run |
|---|---|---|
| Run backend tests | `python -m pytest -v` | After Python changes; tests use synthetic fixtures and do not need live MySQL |
| Build/type-check frontend | `cd frontend; npm ci; npm run build` | After frontend changes or to verify a clean production build |
| Start API | `uvicorn backend.main:app --reload --port 8000` | During local API development |
| Start frontend | `cd frontend; npm run dev` | During local UI development |
| Refresh IEX source CSV | `python src/collect/iex.py` | Needs existing historical master CSV and Internet access |
| Refresh NASA weather CSVs | `python src/collect/nasa.py` | Needs Internet access |
| Load source CSVs to MySQL | `python -m src.load.to_database` | After updating source CSVs |
| Validate raw data | `python src/validate/checks.py` | Before preprocessing/modeling |
| Rebuild cleaned MySQL table | `python -m src.preprocess.preprocess` | After loading corrected/new source data |
| Compare/train models | `python -m src.models.compare_models` | Initial model creation, evaluation, or intentional retraining; rewrites model/test outputs |
| Generate the 7-day forecast | `python -m src.models.forecast` | After valid cleaned data and a saved model exist |
| Track forecast accuracy/drift | `python -m src.monitor.track_errors` | After forecasts and rolling comparison data exist |
| Run the full daily chain | `python run_daily.py` | Refreshes data through monitoring and writes database/files/MLflow outputs |
| Start Docker app | `docker compose up --build` | Run containers instead of local API/Vite processes |
| Stop Docker app | `docker compose down` | Stop/remove Compose containers; named volumes normally persist |

`python run_daily.py` downloads external data and writes MySQL tables, files, MLflow runs, forecasts, and possibly a new model. Confirm credentials, MySQL, source files, network access, and backups before running. It is not required merely to open the website or run tests.

For Windows automation, `run_daily.bat` writes to `logs\run_YYYY-MM-DD.log`. Register the 19:00 local-time Task Scheduler job once:

```powershell
powershell -ExecutionPolicy Bypass -File .\schedule_task.ps1
```

Inspect, trigger, or remove it:

```powershell
Get-ScheduledTask -TaskName PowerPriceDailyPipeline
Start-ScheduledTask -TaskName PowerPriceDailyPipeline
Unregister-ScheduledTask -TaskName PowerPriceDailyPipeline -Confirm:$false
```

## Tests and CI

GitHub Actions runs `python -m pytest -v`, then in `frontend/` runs `npm ci` and `npm run build`. See the [CI workflow](.github/workflows/ci.yml) and [Actions history](https://github.com/dipaksawalkar/power_trading_forecasting/actions/workflows/ci.yml).

Tests in `tests/conftest.py` deliberately stub the database and use synthetic sample data. Passing tests do not prove local MySQL credentials, external data sources, every browser interaction, or production artifacts are valid. Use health checks and manual UI checks too.

## Health check and troubleshooting

1. Open `http://localhost:8000/api/health`. `status: ok` means the checked database, model, rolling comparison file, and MLflow are available.
2. Open `http://localhost:8000/docs` to confirm FastAPI is responding.
3. Visit the frontend pages and confirm expected charts/tables/data appear.
4. For UI/API errors, check Settings has `http://localhost:8000`, confirm the backend is running, and inspect browser Developer Tools (**F12 → Network/Console**) for failed `/api/` requests or CORS errors.
5. A 404 may mean a forecast/test artifact has not been generated. A 501 may be an intentionally pending feature; see `/api/pending`.
6. Check backend terminal output for tracebacks. API data caching can last up to five minutes.
7. For npm vulnerabilities, inspect with `npm audit`; do not run `npm audit fix --force` without reviewing breaking changes. A Vite chunk-size notice is a performance warning, not necessarily a build failure.

## Known limitations

`backend/data.py` documents pending integrations including hourly/block forecasts and block-level trading simulation, XGBoost, precipitation and relative-humidity inputs, and MLflow model registration. These are not necessarily runtime defects. Prometheus/Grafana alerts are visible in their UIs, but no email or Slack notification receiver is configured. Forecasts are daily averages, not hourly or 15-minute prices.

The repository also has a root `app.py` Streamlit dashboard from an earlier interface. The current React/FastAPI application is started with `uvicorn backend.main:app` and `npm run dev`.

## Security and data handling

- Keep `.env`, `.env.docker`, passwords, and private source data out of Git.
- Do not expose Prometheus, Grafana, or `/metrics` directly to an untrusted network.
- Back up MySQL and generated model/data artifacts before preprocessing, retraining, or replacing outputs.
- Treat forecasts as analytical estimates, not trading advice.

## More documentation

- [Docker setup](README_DOCKER.md)
- [Prometheus/Grafana monitoring](README_MONITORING.md)
- [Frontend setup](frontend/README.md)
- [CI workflow](.github/workflows/ci.yml)
