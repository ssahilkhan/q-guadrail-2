# Monitoring Reference

Q-Guardian exposes Prometheus text metrics at `GET /metrics`. The endpoint
requires `QGUARDIAN_METRICS_TOKEN` and returns `403` when the token is unset.

## Scrape setup

1. Copy `prometheus.yml` and `prometheus-alerts.yml` into the Prometheus
   configuration directory.
2. Put the metrics token in `qguardian-metrics-token` with restrictive file
   permissions.
3. Replace `qguardian.example.com` with the real hostname.
4. Load the rule file and reload Prometheus.

```yaml
scrape_configs:
  - job_name: q-guardian
    metrics_path: /metrics
    scheme: https
    authorization:
      type: Bearer
      credentials_file: /etc/prometheus/qguardian-metrics-token
    static_configs:
      - targets: ["qguardian.example.com"]
```

## Signals

| Metric | Meaning |
|---|---|
| `qg_process_uptime_seconds` | Process uptime; a reset indicates a restart |
| `qg_database_ready` | `1` when the MongoDB readiness probe succeeds |
| `qg_http_requests_total` | Request count by method, route template, and status |
| `qg_http_request_duration_milliseconds_sum` | Cumulative handling time by route |
| `qg_http_request_duration_milliseconds_max` | Maximum observed handling time by route |
| `qg_scans_total` | Scan outcomes by decision |

## Limitations

- Metrics are process-local. A multi-worker or multi-replica deployment needs
  aggregation or a shared metrics backend before the totals are meaningful.
- The token is a bearer secret. Scrape it only over TLS from the monitoring
  network and rotate it with the deployment secret rotation process.
