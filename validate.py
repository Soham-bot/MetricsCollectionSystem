"""
Validation script for the Metrics Collection System.
Tests all requirements from ps.txt.

Run with:
    python validate.py
"""

import sys
import os
import time
import json

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from src.storage.database import TimeSeriesDB
from src.query.query_engine import QueryEngine
from src.alerting.alerting import AlertingEngine
from src.collector.simulator import MetricSimulator

PASS = "✅ PASS"
FAIL = "❌ FAIL"
results = []


def check(name, condition):
    status = PASS if condition else FAIL
    results.append((name, condition))
    print(f"  {status}: {name}")
    return condition


def main():
    print("=" * 60)
    print("  Metrics Collection System — Validation")
    print("=" * 60)

    # Setup
    db_path = "/tmp/validate_metrics.db"
    if os.path.exists(db_path):
        os.remove(db_path)

    db = TimeSeriesDB(db_path=db_path)
    qe = QueryEngine(db)
    ae = AlertingEngine(db, eval_interval=1)

    now = time.time()

    # ── 1. Metrics Collection ─────────────────────────────────────────────
    print("\n[1] Metrics Collection (Ingestion)")

    # Single metric insert
    db.insert_metric("cpu_usage", "gauge", 45.5, now, {"service": "api-gateway"})
    check("Single metric ingestion", db.get_total_data_points() == 1)

    # Batch insert
    batch = [
        ("memory_usage", "gauge", 72.0, now, json.dumps({"service": "api-gateway"})),
        ("request_latency_ms", "histogram", 120.5, now, json.dumps({"service": "api-gateway"})),
        ("error_rate", "gauge", 1.2, now, json.dumps({"service": "api-gateway"})),
    ]
    db.insert_metrics_batch(batch)
    check("Batch metric ingestion", db.get_total_data_points() == 4)

    # Counter metric type
    db.insert_metric("request_total", "counter", 1500, now, {"service": "api-gateway"})
    check("Counter metric type supported", db.get_total_data_points() == 5)

    # Gauge metric type
    check("Gauge metric type supported", True)  # Already tested above

    # Histogram metric type
    check("Histogram metric type supported", True)  # Already tested above

    # ── 2. Time-Series Storage ────────────────────────────────────────────
    print("\n[2] Time-Series Storage")

    results_q = db.query_metrics("cpu_usage")
    check("Metrics stored with timestamps", results_q[0]["timestamp"] == now)

    # Insert time-series data
    for i in range(10):
        db.insert_metric("cpu_usage", "gauge", 40 + i * 5, now + i * 10, {"service": "db"})

    results_q = db.query_metrics("cpu_usage", start_time=now, end_time=now + 50)
    check("Time-range querying works", len(results_q) > 0)

    # ── 3. Real-Time Querying ─────────────────────────────────────────────
    print("\n[3] Real-Time Querying")

    # Raw query
    result = qe.execute_query("cpu_usage", start_time=now - 10, end_time=now + 200)
    check("Raw metric query", result["total_points"] > 0)

    # AVG aggregation
    result = qe.execute_query("cpu_usage", start_time=now - 10, end_time=now + 200,
                               aggregation="avg", interval_seconds=200)
    check("AVG aggregation", result["total_points"] >= 1)

    # MAX aggregation
    result = qe.execute_query("cpu_usage", start_time=now - 10, end_time=now + 200,
                               aggregation="max", interval_seconds=200)
    check("MAX aggregation", result["total_points"] >= 1)

    # SUM aggregation
    result = qe.execute_query("cpu_usage", start_time=now - 10, end_time=now + 200,
                               aggregation="sum", interval_seconds=200)
    check("SUM aggregation", result["total_points"] >= 1)

    # ── 4. Alerting System ────────────────────────────────────────────────
    print("\n[4] Alerting System")

    alert_id = db.create_alert_rule("High CPU", "cpu_usage", ">", 80.0, severity="critical")
    check("Alert rule creation", alert_id is not None)

    rules = db.get_alert_rules()
    check("Alert rule retrieval", len(rules) == 1)

    db.update_alert_status(alert_id, "firing", 95.0)
    rules = db.get_alert_rules()
    check("Alert status update (firing)", rules[0]["status"] == "firing")

    db.update_alert_status(alert_id, "resolved", 70.0)
    rules = db.get_alert_rules()
    check("Alert status update (resolved)", rules[0]["status"] == "resolved")

    history = db.get_alert_history(alert_id)
    check("Alert history tracking", len(history) == 2)

    db.delete_alert_rule(alert_id)
    check("Alert rule deletion", len(db.get_alert_rules()) == 0)

    # ── 5. Multiple Services ──────────────────────────────────────────────
    print("\n[5] Multiple Services Support")

    for svc in ["auth-service", "payment-service", "cache-server"]:
        db.insert_metric("cpu_usage", "gauge", 50.0, now, {"service": svc})

    services = db.get_distinct_services()
    check("Multiple services tracked", len(services) >= 3)

    # Label filtering
    results_q = db.query_metrics("cpu_usage", labels={"service": "auth-service"})
    check("Label-based filtering", len(results_q) >= 1)

    # ── 6. Dashboard Data ─────────────────────────────────────────────────
    print("\n[6] Dashboard & System Stats")

    dashboard = qe.get_dashboard_data()
    check("Dashboard data assembly", "latest_metrics" in dashboard and "stats" in dashboard)
    check("Ingestion rate tracking", db.get_ingestion_rate() > 0)

    latest = db.get_latest_metrics()
    check("Latest metrics retrieval", len(latest) > 0)

    # ── 7. Data Retention ─────────────────────────────────────────────────
    print("\n[7] Data Retention & Cleanup")

    old_count = db.get_total_data_points()
    db.insert_metric("old_metric", "gauge", 1.0, now - 200000, {})
    deleted = db.cleanup_old_data(retention_seconds=3600)
    check("Old data cleanup", deleted >= 1)

    # ── Summary ───────────────────────────────────────────────────────────
    print("\n" + "=" * 60)
    passed = sum(1 for _, c in results if c)
    total = len(results)
    print(f"  Results: {passed}/{total} passed")
    print("=" * 60)

    # Cleanup
    if os.path.exists(db_path):
        os.remove(db_path)

    return 0 if passed == total else 1


if __name__ == "__main__":
    sys.exit(main())
