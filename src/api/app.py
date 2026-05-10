"""
Metrics Collection System — FastAPI REST API
=============================================

A Prometheus-inspired metrics collection, storage, and alerting system.

Architecture:
    Services → Metric Agents → Ingestion API → TSDB → Query Engine → Dashboard
                                                  ↓
                                          Alerting Engine

Run with:
    pip install -r requirements.txt && python -m src.api.app
"""

import sys
import os
import time

# Add project root to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from contextlib import asynccontextmanager
from fastapi import FastAPI, HTTPException, Query
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from fastapi.middleware.cors import CORSMiddleware
from typing import Optional

from src.collector.models import (
    MetricDataPoint, MetricsBatch, AlertRule, AggregationType
)
from src.storage.database import TimeSeriesDB
from src.query.query_engine import QueryEngine
from src.alerting.alerting import AlertingEngine
from src.collector.simulator import MetricSimulator
from config.config import Config


# ── Global instances ──────────────────────────────────────────────────────────
db = TimeSeriesDB(db_path=Config.DB_PATH)
query_engine = QueryEngine(db)
alerting_engine = AlertingEngine(db, eval_interval=Config.ALERT_EVAL_INTERVAL)
simulator = MetricSimulator(db, interval=Config.SIMULATOR_INTERVAL, services=Config.SIMULATOR_SERVICES)
START_TIME = time.time()


# ── Application Lifecycle ─────────────────────────────────────────────────────
@asynccontextmanager
async def lifespan(app: FastAPI):
    """Start background services on startup, stop on shutdown."""
    print("=" * 60)
    print("  📊 Metrics Collection System Starting...")
    print("=" * 60)

    # Create default alert rules for demonstration
    _create_default_alerts()

    # Start background services
    simulator.start()
    alerting_engine.start()

    print(f"\n  🌐 Dashboard:  http://localhost:{Config.PORT}")
    print(f"  📡 API Docs:   http://localhost:{Config.PORT}/docs")
    print("=" * 60)

    yield  # Application runs

    print("\n[Shutdown] Stopping background services...")
    simulator.stop()
    alerting_engine.stop()
    print("[Shutdown] Complete.")


# ── FastAPI App ───────────────────────────────────────────────────────────────
app = FastAPI(
    title="📊 Metrics Collection System",
    description="A Prometheus-inspired metrics collection, storage, and alerting system",
    version="1.0.0",
    lifespan=lifespan
)

# CORS for frontend
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# Serve frontend static files
dashboard_path = os.path.join(os.path.dirname(__file__), "..", "dashboard")
if os.path.exists(dashboard_path):
    app.mount("/static", StaticFiles(directory=dashboard_path), name="static")


# ══════════════════════════════════════════════════════════════════════════════
#  ROUTES
# ══════════════════════════════════════════════════════════════════════════════

# ── Dashboard ─────────────────────────────────────────────────────────────────

@app.get("/", include_in_schema=False)
async def serve_dashboard():
    """Serve the visualization dashboard."""
    index_path = os.path.join(dashboard_path, "index.html")
    if os.path.exists(index_path):
        return FileResponse(index_path)
    return {"message": "Dashboard not found. Place frontend files in src/dashboard/"}


# ── Metrics Ingestion ─────────────────────────────────────────────────────────

@app.post("/api/metrics", tags=["Metrics"])
async def push_metric(metric: MetricDataPoint):
    """
    Push a single metric data point.
    
    Each metric has:
    - **metric_name**: Identifier (e.g., "cpu_usage")
    - **metric_type**: counter, gauge, or histogram
    - **value**: Numeric value
    - **timestamp**: Auto-generated if not provided
    - **labels**: Key-value metadata (e.g., {"service": "api-gateway"})
    """
    db.insert_metric(
        metric_name=metric.metric_name,
        metric_type=metric.metric_type.value,
        value=metric.value,
        timestamp=metric.timestamp,
        labels=metric.labels
    )
    return {"status": "ok", "message": "Metric ingested successfully"}


@app.post("/api/metrics/batch", tags=["Metrics"])
async def push_metrics_batch(batch: MetricsBatch):
    """Push multiple metrics in a single request for high throughput."""
    import json
    tuples = [
        (m.metric_name, m.metric_type.value, m.value, m.timestamp, json.dumps(m.labels))
        for m in batch.metrics
    ]
    db.insert_metrics_batch(tuples)
    return {"status": "ok", "message": f"{len(tuples)} metrics ingested"}


# ── Metrics Querying ──────────────────────────────────────────────────────────

@app.get("/api/query", tags=["Query"])
async def query_metrics(
    metric_name: str = Query(..., description="Metric name to query"),
    start_time: Optional[float] = Query(None, description="Start timestamp"),
    end_time: Optional[float] = Query(None, description="End timestamp"),
    aggregation: Optional[AggregationType] = Query(None, description="Aggregation function"),
    interval: Optional[int] = Query(60, description="Aggregation interval (seconds)"),
    service: Optional[str] = Query(None, description="Filter by service label"),
    limit: Optional[int] = Query(1000, description="Max data points")
):
    """
    Query metrics with optional time range, aggregation, and filtering.
    
    Example queries:
    - `/api/query?metric_name=cpu_usage&aggregation=avg&interval=60`
    - `/api/query?metric_name=request_latency_ms&service=api-gateway`
    """
    labels = {"service": service} if service else None
    
    result = query_engine.execute_query(
        metric_name=metric_name,
        start_time=start_time,
        end_time=end_time,
        aggregation=aggregation.value if aggregation else None,
        interval_seconds=interval,
        labels=labels,
        limit=limit
    )
    return result


@app.get("/api/metrics/latest", tags=["Query"])
async def get_latest_metrics():
    """Get the most recent value for each metric + label combination."""
    return db.get_latest_metrics()


@app.get("/api/metrics/names", tags=["Query"])
async def get_metric_names():
    """Get all distinct metric names in the system."""
    return db.get_distinct_metric_names()


# ── Services ──────────────────────────────────────────────────────────────────

@app.get("/api/services", tags=["Services"])
async def get_services():
    """List all services that have reported metrics."""
    return db.get_distinct_services()


@app.get("/api/services/{service_name}/metrics", tags=["Services"])
async def get_service_metrics(
    service_name: str,
    time_range: int = Query(3600, description="Time range in seconds")
):
    """Get all metrics for a specific service."""
    return query_engine.get_service_metrics(service_name, time_range)


# ── Dashboard Data ────────────────────────────────────────────────────────────

@app.get("/api/dashboard", tags=["Dashboard"])
async def get_dashboard_data():
    """Get comprehensive dashboard data (latest metrics, services, stats)."""
    data = query_engine.get_dashboard_data()
    data["stats"]["uptime_seconds"] = round(time.time() - START_TIME, 1)
    return data


# ── Alert Management ─────────────────────────────────────────────────────────

@app.post("/api/alerts", tags=["Alerts"])
async def create_alert(rule: AlertRule):
    """
    Create a new alert rule.
    
    Alert rules are evaluated periodically by the alerting engine.
    When the condition is met, the alert transitions to 'firing' state.
    """
    alert_id = db.create_alert_rule(
        alert_name=rule.alert_name,
        metric_name=rule.metric_name,
        condition=rule.condition.value,
        threshold=rule.threshold,
        duration_seconds=rule.duration_seconds,
        labels=rule.labels,
        severity=rule.severity,
        message=rule.message
    )
    return {"status": "ok", "alert_id": alert_id, "message": f"Alert rule '{rule.alert_name}' created"}


@app.get("/api/alerts", tags=["Alerts"])
async def get_alerts():
    """Get all alert rules and their current status."""
    return db.get_alert_rules()


@app.delete("/api/alerts/{alert_id}", tags=["Alerts"])
async def delete_alert(alert_id: str):
    """Delete an alert rule by ID."""
    success = db.delete_alert_rule(alert_id)
    if not success:
        raise HTTPException(status_code=404, detail="Alert rule not found")
    return {"status": "ok", "message": f"Alert '{alert_id}' deleted"}


@app.get("/api/alerts/history", tags=["Alerts"])
async def get_alert_history(
    alert_id: Optional[str] = None,
    limit: int = Query(100, description="Max number of events")
):
    """Get alert history events."""
    return db.get_alert_history(alert_id=alert_id, limit=limit)


@app.get("/api/alerts/recent", tags=["Alerts"])
async def get_recent_alert_events():
    """Get recent in-memory alert events (for real-time dashboard)."""
    return alerting_engine.get_recent_alerts()


# ── System Stats ──────────────────────────────────────────────────────────────

@app.get("/api/system/stats", tags=["System"])
async def get_system_stats():
    """Get overall system statistics."""
    return {
        "total_data_points": db.get_total_data_points(),
        "total_metrics": len(db.get_distinct_metric_names()),
        "total_services": len(db.get_distinct_services()),
        "total_alerts": len(db.get_alert_rules()),
        "firing_alerts": sum(1 for a in db.get_alert_rules() if a["status"] == "firing"),
        "ingestion_rate": round(db.get_ingestion_rate(), 2),
        "uptime_seconds": round(time.time() - START_TIME, 1),
        "simulator_running": simulator.is_running,
        "alerting_running": alerting_engine.is_running
    }


@app.post("/api/system/cleanup", tags=["System"])
async def cleanup_old_data(retention_hours: int = Query(24, description="Hours of data to retain")):
    """Delete data older than the retention period."""
    deleted = db.cleanup_old_data(retention_seconds=retention_hours * 3600)
    return {"status": "ok", "deleted_points": deleted}


# ── Default Alert Rules ──────────────────────────────────────────────────────

def _create_default_alerts():
    """Create sample alert rules if none exist."""
    existing = db.get_alert_rules()
    if existing:
        return

    print("[Setup] Creating default alert rules...")
    for alert_def in Config.DEFAULT_ALERTS:
        db.create_alert_rule(**alert_def)
    print(f"[Setup] ✅ {len(Config.DEFAULT_ALERTS)} default alert rules created")


# ══════════════════════════════════════════════════════════════════════════════
#  RUN
# ══════════════════════════════════════════════════════════════════════════════

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host=Config.HOST, port=Config.PORT, log_level=Config.LOG_LEVEL)
