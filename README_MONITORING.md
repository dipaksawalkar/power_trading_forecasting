# Monitoring with Prometheus and Grafana

## What each piece does
- **The API** publishes request counts/latency and pipeline/model health at `/metrics`.
- **Prometheus** scrapes the API every 15 seconds, stores metrics, and evaluates `monitoring/prometheus/rules.yml`.
- **Grafana** displays the provisioned dashboard in `monitoring/grafana/dashboards`.

## Start locally
Set a non-empty Grafana admin password in your shell before running Docker Compose:

```bash
export GRAFANA_ADMIN_PASSWORD='use-a-unique-strong-password'
docker compose --profile monitoring up --build
```

In PowerShell:

```powershell
$env:GRAFANA_ADMIN_PASSWORD = 'use-a-unique-strong-password'
docker compose --profile monitoring up --build
```

| Page | Address | Login |
|---|---|---|
| Grafana | http://localhost:3000 | admin / value of `GRAFANA_ADMIN_PASSWORD` |
| Prometheus | http://localhost:9090 | No authentication; loopback-only by default |
| Alerts | http://localhost:9090/alerts | No authentication; loopback-only by default |
| Raw metrics | http://localhost:8000/metrics | No authentication; loopback-only by default |

Compose publishes service ports on `127.0.0.1` only. This prevents other machines from reaching them through the host's network interfaces, but does not replace host security. Prometheus and `/metrics` have no built-in authentication here. Do not bind these ports publicly. For remote use, put them behind a properly configured TLS/authenticating reverse proxy or use a secured monitoring platform; configure alert notifications separately.

Without `--profile monitoring`, Prometheus and Grafana do not start. Docker Compose still requires `GRAFANA_ADMIN_PASSWORD` to be set because Compose interpolates the Grafana configuration even when its profile is inactive.

## Alerts
| Alert | Fires when |
|---|---|
| ApiDown / ApiTargetMissing | The API scrape fails or its target disappears |
| MonitoringSummaryMissing | The monitoring summary is missing or unreadable |
| ModelFileMissing | The saved model file is missing |
| DataAgeMetricMissing / PipelineCheckMetricMissing | The summary lacks a valid date or check timestamp |
| ApiErrors | The API returns over 0.1 server errors per second for 5 minutes |
| ApiSlow | A route's 95th-percentile latency exceeds 2 seconds for 10 minutes |
| DataIsStale | Newest real price is more than 3 days old |
| PipelineNotRunning | No monitoring check for more than 36 hours |
| ModelIsOld | The saved model is older than 14 days |
| LiveErrorTooHigh | Live error is more than 1.3x the tested error |
| PriceLevelShifted | Price level moved outside 0.75x to 1.25x |

Alerts currently appear only in Prometheus/Grafana. No email, Slack, or other notification receiver is configured; add and test Alertmanager before relying on alerts for unattended operations. Prometheus stores up to 30 days of history in a named Docker volume; gaps occur while the stack is stopped.
