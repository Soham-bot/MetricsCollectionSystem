# Metrics Collection System — Tests

import sys
import os
import time
import json
import pytest

# Add project root to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.storage.database import TimeSeriesDB
from src.query.query_engine import QueryEngine
from src.alerting.alerting import AlertingEngine
from src.collector.simulator import MetricSimulator


# ── Fixtures ──────────────────────────────────────────────────────────────────

@pytest.fixture
def db(tmp_path):
    """Create a temporary test database."""
    db_path = str(tmp_path / "test_metrics.db")
    return TimeSeriesDB(db_path=db_path)


@pytest.fixture
def query_engine(db):
    return QueryEngine(db)


@pytest.fixture
def alerting_engine(db):
    return AlertingEngine(db, eval_interval=1)


# ══════════════════════════════════════════════════════════════════════════════
#  DATABASE TESTS
# ══════════════════════════════════════════════════════════════════════════════

class TestTimeSeriesDB:
    """Tests for the time-series database layer."""

    def test_insert_single_metric(self, db):
        """Test inserting a single metric data point."""
        db.insert_metric("cpu_usage", "gauge", 45.5, time.time(), {"service": "api-gateway"})
        assert db.get_total_data_points() == 1

    def test_insert_batch_metrics(self, db):
        """Test batch insertion of metrics."""
        now = time.time()
        batch = [
            ("cpu_usage", "gauge", 45.5, now, json.dumps({"service": "api"})),
            ("memory_usage", "gauge", 72.3, now, json.dumps({"service": "api"})),
            ("error_rate", "gauge", 1.2, now, json.dumps({"service": "api"})),
        ]
        db.insert_metrics_batch(batch)
        assert db.get_total_data_points() == 3

    def test_query_metrics_by_name(self, db):
        """Test querying metrics by name."""
        now = time.time()
        db.insert_metric("cpu_usage", "gauge", 50.0, now, {"service": "api"})
        db.insert_metric("cpu_usage", "gauge", 55.0, now + 1, {"service": "api"})
        db.insert_metric("memory_usage", "gauge", 70.0, now, {"service": "api"})

        results = db.query_metrics("cpu_usage")
        assert len(results) == 2
        assert all(r["metric_name"] == "cpu_usage" for r in results)

    def test_query_metrics_with_time_range(self, db):
        """Test querying metrics within a specific time range."""
        base_time = time.time()
        db.insert_metric("cpu_usage", "gauge", 40.0, base_time - 100, {"service": "api"})
        db.insert_metric("cpu_usage", "gauge", 50.0, base_time, {"service": "api"})
        db.insert_metric("cpu_usage", "gauge", 60.0, base_time + 100, {"service": "api"})

        results = db.query_metrics("cpu_usage", start_time=base_time - 10, end_time=base_time + 10)
        assert len(results) == 1
        assert results[0]["value"] == 50.0

    def test_query_metrics_with_labels(self, db):
        """Test filtering metrics by labels."""
        now = time.time()
        db.insert_metric("cpu_usage", "gauge", 50.0, now, {"service": "api-gateway"})
        db.insert_metric("cpu_usage", "gauge", 30.0, now, {"service": "auth-service"})

        results = db.query_metrics("cpu_usage", labels={"service": "api-gateway"})
        assert len(results) == 1
        assert results[0]["value"] == 50.0

    def test_aggregated_query_avg(self, db):
        """Test aggregation with AVG function."""
        now = time.time()
        for i in range(5):
            db.insert_metric("cpu_usage", "gauge", 40.0 + i * 10, now + i, {"service": "api"})

        results = db.query_aggregated("cpu_usage", "avg", start_time=now - 1, end_time=now + 100, interval_seconds=200)
        assert len(results) >= 1
        # Average of 40, 50, 60, 70, 80 = 60
        assert abs(results[0]["value"] - 60.0) < 0.1

    def test_aggregated_query_max(self, db):
        """Test aggregation with MAX function."""
        now = time.time()
        for val in [10, 50, 30, 80, 20]:
            db.insert_metric("cpu_usage", "gauge", val, now, {"service": "api"})

        results = db.query_aggregated("cpu_usage", "max", start_time=now - 1, end_time=now + 1, interval_seconds=10)
        assert results[0]["value"] == 80.0

    def test_aggregated_query_sum(self, db):
        """Test aggregation with SUM function."""
        now = time.time()
        for val in [10, 20, 30]:
            db.insert_metric("requests", "counter", val, now, {"service": "api"})

        results = db.query_aggregated("requests", "sum", start_time=now - 1, end_time=now + 1, interval_seconds=10)
        assert results[0]["value"] == 60.0

    def test_get_latest_metrics(self, db):
        """Test getting the latest value for each metric."""
        now = time.time()
        db.insert_metric("cpu_usage", "gauge", 40.0, now - 10, {"service": "api"})
        db.insert_metric("cpu_usage", "gauge", 80.0, now, {"service": "api"})

        latest = db.get_latest_metrics()
        cpu = [m for m in latest if m["metric_name"] == "cpu_usage"]
        assert len(cpu) == 1
        assert cpu[0]["value"] == 80.0

    def test_distinct_metric_names(self, db):
        """Test getting distinct metric names."""
        now = time.time()
        db.insert_metric("cpu_usage", "gauge", 50.0, now, {})
        db.insert_metric("memory_usage", "gauge", 70.0, now, {})
        db.insert_metric("cpu_usage", "gauge", 55.0, now + 1, {})

        names = db.get_distinct_metric_names()
        assert set(names) == {"cpu_usage", "memory_usage"}

    def test_distinct_services(self, db):
        """Test getting distinct services."""
        now = time.time()
        db.insert_metric("cpu_usage", "gauge", 50.0, now, {"service": "api-gateway"})
        db.insert_metric("cpu_usage", "gauge", 30.0, now, {"service": "auth-service"})

        services = db.get_distinct_services()
        service_names = [s["service_name"] for s in services]
        assert "api-gateway" in service_names
        assert "auth-service" in service_names

    def test_data_cleanup(self, db):
        """Test data retention and cleanup."""
        old_time = time.time() - 100000  # Very old data
        db.insert_metric("cpu_usage", "gauge", 50.0, old_time, {})
        db.insert_metric("cpu_usage", "gauge", 60.0, time.time(), {})

        deleted = db.cleanup_old_data(retention_seconds=3600)
        assert deleted == 1
        assert db.get_total_data_points() == 1


# ══════════════════════════════════════════════════════════════════════════════
#  ALERT TESTS
# ══════════════════════════════════════════════════════════════════════════════

class TestAlertSystem:
    """Tests for the alerting system."""

    def test_create_alert_rule(self, db):
        """Test creating an alert rule."""
        alert_id = db.create_alert_rule(
            alert_name="High CPU",
            metric_name="cpu_usage",
            condition=">",
            threshold=80.0,
            severity="critical"
        )
        assert alert_id is not None
        rules = db.get_alert_rules()
        assert len(rules) == 1
        assert rules[0]["alert_name"] == "High CPU"

    def test_delete_alert_rule(self, db):
        """Test deleting an alert rule."""
        alert_id = db.create_alert_rule("Test Alert", "cpu_usage", ">", 90.0)
        assert db.delete_alert_rule(alert_id) is True
        assert len(db.get_alert_rules()) == 0

    def test_alert_status_update(self, db):
        """Test updating alert status from ok to firing."""
        alert_id = db.create_alert_rule("High CPU", "cpu_usage", ">", 80.0)
        db.update_alert_status(alert_id, "firing", 95.0)

        rules = db.get_alert_rules()
        assert rules[0]["status"] == "firing"
        assert rules[0]["last_triggered"] is not None

    def test_alert_history(self, db):
        """Test alert history recording."""
        alert_id = db.create_alert_rule("High CPU", "cpu_usage", ">", 80.0)
        db.update_alert_status(alert_id, "firing", 95.0)
        db.update_alert_status(alert_id, "resolved", 70.0)

        history = db.get_alert_history(alert_id)
        assert len(history) == 2


# ══════════════════════════════════════════════════════════════════════════════
#  QUERY ENGINE TESTS
# ══════════════════════════════════════════════════════════════════════════════

class TestQueryEngine:
    """Tests for the query engine."""

    def test_execute_query_raw(self, db, query_engine):
        """Test raw query execution."""
        now = time.time()
        db.insert_metric("cpu_usage", "gauge", 50.0, now, {"service": "api"})

        result = query_engine.execute_query("cpu_usage", start_time=now - 10, end_time=now + 10)
        assert result["metric_name"] == "cpu_usage"
        assert result["total_points"] == 1

    def test_execute_query_with_aggregation(self, db, query_engine):
        """Test aggregated query execution."""
        now = time.time()
        for val in [40, 60, 80]:
            db.insert_metric("cpu_usage", "gauge", val, now, {"service": "api"})

        result = query_engine.execute_query(
            "cpu_usage", start_time=now - 10, end_time=now + 10,
            aggregation="avg", interval_seconds=100
        )
        assert result["aggregation"] == "avg"
        assert result["total_points"] >= 1

    def test_dashboard_data(self, db, query_engine):
        """Test dashboard data assembly."""
        now = time.time()
        db.insert_metric("cpu_usage", "gauge", 50.0, now, {"service": "api"})

        data = query_engine.get_dashboard_data()
        assert "latest_metrics" in data
        assert "services" in data
        assert "stats" in data
        assert data["stats"]["total_data_points"] == 1


# ══════════════════════════════════════════════════════════════════════════════
#  INGESTION RATE TEST
# ══════════════════════════════════════════════════════════════════════════════

class TestIngestionRate:
    """Test ingestion performance."""

    def test_ingestion_rate_tracking(self, db):
        """Test that ingestion rate is tracked correctly."""
        batch = [
            ("cpu_usage", "gauge", 50.0, time.time(), json.dumps({}))
            for _ in range(100)
        ]
        db.insert_metrics_batch(batch)
        assert db.total_ingested == 100
        assert db.get_ingestion_rate() > 0
