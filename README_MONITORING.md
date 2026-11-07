# Monitoring with Prometheus and Grafana

## What each piece does
- **The API** (backend/metrics.py) publishes numbers at http://localhost:8000/metrics
  - how many requests, how many failed, how slow
  - how old the newest data and the model are, and the live forecast error (read from data/forecasts/accuracy_summary.json)
- **Prometheus** reads that page every 15 seconds, stores the numbers, and checks the alert rules (monitoring/prometheus/rules.yml).
- **Grafana** draws the stored numbers as a dashboard. The dashboard is already built (monitoring/grafana/dashboards).

## Start
    docker compose --profile monitoring up --build

| Page | Address | Login |
|---|---|---|
| Grafana dashboard | http://localhost:3000 | admin / admin |
| Prometheus | http://localhost:9090 | none |
| Alerts | http://localhost:9090/alerts | none |
| Raw metrics | http://localhost:8000/metrics | none |

Without `--profile monitoring`, Prometheus and Grafana do not start (they need about half a gigabyte of memory).

## Alerts (shown in Prometheus and on the dashboard)
| Alert | Fires when |
|---|---|
| ApiDown | Prometheus cannot read the API for 1 minute |
| ApiErrors | the API returns 5xx errors for 5 minutes |
| ApiSlow | 95% of requests take over 2 seconds |
| DataIsStale | newest real price is more than 3 days old |
| PipelineNotRunning | no monitoring check for more than 36 hours |
| ModelIsOld | the saved model is older than 14 days |
| LiveErrorTooHigh | live error is more than 1.3x the tested error |
| PriceLevelShifted | price level moved outside 0.75x to 1.25x |

## Good to know
- Grafana only has history from the moment the stack starts. If your laptop and Docker are off, there are gaps.
- Change the Grafana password (GF_SECURITY_ADMIN_PASSWORD in docker-compose.yml) before putting this on a server.
- Alerts only appear on screen; no email or Slack is set up. Alertmanager can be added later.
