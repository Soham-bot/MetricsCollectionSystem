"""
Configuration for the Metrics Collection System.
Centralized settings for all components.
"""


class Config:
    """System-wide configuration."""

    # ── Database ──────────────────────────────────────────────────────────
    DB_PATH = "data/metrics.db"

    # ── Server ────────────────────────────────────────────────────────────
    HOST = "0.0.0.0"
    PORT = 8000
    LOG_LEVEL = "info"

    # ── Simulator ─────────────────────────────────────────────────────────
    SIMULATOR_INTERVAL = 5.0  # seconds between metric generation
    SIMULATOR_SERVICES = {
        "api-gateway": {
            "region": "us-east-1",
            "environment": "production"
        },
        "auth-service": {
            "region": "us-east-1",
            "environment": "production"
        },
        "payment-service": {
            "region": "us-west-2",
            "environment": "production"
        },
        "database-primary": {
            "region": "us-east-1",
            "environment": "production"
        },
        "cache-server": {
            "region": "us-east-1",
            "environment": "production"
        }
    }

    # ── Alerting ──────────────────────────────────────────────────────────
    ALERT_EVAL_INTERVAL = 10  # seconds between alert evaluations

    # ── Data Retention ────────────────────────────────────────────────────
    RETENTION_HOURS = 24  # hours of data to keep
    MAX_QUERY_POINTS = 1000  # max data points per query

    # ── Default Alert Rules ───────────────────────────────────────────────
    DEFAULT_ALERTS = [
        {
            "alert_name": "High CPU Usage",
            "metric_name": "cpu_usage",
            "condition": ">",
            "threshold": 80.0,
            "duration_seconds": 60,
            "severity": "critical",
            "message": "CPU usage exceeds 80%"
        },
        {
            "alert_name": "High Memory Usage",
            "metric_name": "memory_usage",
            "condition": ">",
            "threshold": 90.0,
            "duration_seconds": 60,
            "severity": "warning",
            "message": "Memory usage exceeds 90%"
        },
        {
            "alert_name": "High Error Rate",
            "metric_name": "error_rate",
            "condition": ">",
            "threshold": 5.0,
            "duration_seconds": 30,
            "severity": "critical",
            "message": "Error rate exceeds 5%"
        },
        {
            "alert_name": "High Request Latency",
            "metric_name": "request_latency_ms",
            "condition": ">",
            "threshold": 200.0,
            "duration_seconds": 30,
            "severity": "warning",
            "message": "Request latency exceeds 200ms"
        }
    ]
