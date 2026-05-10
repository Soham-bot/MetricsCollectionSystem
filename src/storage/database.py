"""
Time-Series Database Layer using SQLite.
Optimized for high-throughput writes and time-range queries.

Design Decisions:
- SQLite is used for simplicity and zero-config setup (suitable for student projects).
- Indexes on (metric_name, timestamp) enable fast range scans.
- WAL mode enables concurrent reads during writes.
- Batch inserts improve write throughput significantly.
"""

import sqlite3
import threading
import time
import json
import uuid
import os
from typing import List, Dict, Optional, Tuple
from contextlib import contextmanager


class TimeSeriesDB:
    """
    A lightweight time-series database built on SQLite.
    
    Supports:
    - High-throughput metric ingestion
    - Time-range queries with label filtering
    - Aggregation (avg, max, min, sum, count)
    - Alert rule persistence
    - Data retention policies
    """

    def __init__(self, db_path: str = "data/metrics.db"):
        self.db_path = db_path
        # Ensure data directory exists
        os.makedirs(os.path.dirname(db_path) if os.path.dirname(db_path) else ".", exist_ok=True)
        self._local = threading.local()
        self._write_lock = threading.Lock()
        self._init_db()

        # Statistics tracking
        self._total_ingested = 0
        self._start_time = time.time()

    def _get_conn(self) -> sqlite3.Connection:
        """Get a thread-local database connection."""
        if not hasattr(self._local, 'conn') or self._local.conn is None:
            self._local.conn = sqlite3.connect(self.db_path, check_same_thread=False)
            self._local.conn.execute("PRAGMA journal_mode=WAL")  # Write-Ahead Logging for concurrency
            self._local.conn.execute("PRAGMA synchronous=NORMAL")  # Balance safety vs speed
            self._local.conn.execute("PRAGMA cache_size=-64000")  # 64MB cache
            self._local.conn.row_factory = sqlite3.Row
        return self._local.conn

    @contextmanager
    def _cursor(self):
        """Context manager for database cursors."""
        conn = self._get_conn()
        cursor = conn.cursor()
        try:
            yield cursor
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            cursor.close()

    def _init_db(self):
        """Initialize database schema with optimized indexes."""
        conn = self._get_conn()
        cursor = conn.cursor()

        # ── Metrics Table (Core Time-Series Storage) ──────────────────────
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS metrics (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                metric_name TEXT NOT NULL,
                metric_type TEXT NOT NULL,
                value REAL NOT NULL,
                timestamp REAL NOT NULL,
                labels TEXT DEFAULT '{}'
            )
        """)

        # Composite index for fast time-range queries per metric
        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_metrics_name_time
            ON metrics (metric_name, timestamp)
        """)

        # Index for label-based filtering
        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_metrics_labels
            ON metrics (labels)
        """)

        # ── Alert Rules Table ─────────────────────────────────────────────
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS alert_rules (
                alert_id TEXT PRIMARY KEY,
                alert_name TEXT NOT NULL,
                metric_name TEXT NOT NULL,
                condition TEXT NOT NULL,
                threshold REAL NOT NULL,
                duration_seconds INTEGER DEFAULT 60,
                labels TEXT DEFAULT '{}',
                severity TEXT DEFAULT 'warning',
                status TEXT DEFAULT 'ok',
                last_evaluated REAL,
                last_triggered REAL,
                message TEXT,
                created_at REAL NOT NULL
            )
        """)

        # ── Alert History Table ───────────────────────────────────────────
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS alert_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                alert_id TEXT NOT NULL,
                status TEXT NOT NULL,
                value REAL,
                timestamp REAL NOT NULL,
                message TEXT
            )
        """)

        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_alert_history_time
            ON alert_history (alert_id, timestamp)
        """)

        conn.commit()
        cursor.close()

    # ── INGESTION ─────────────────────────────────────────────────────────────

    def insert_metric(self, metric_name: str, metric_type: str, value: float,
                      timestamp: float, labels: Dict[str, str] = None):
        """Insert a single metric data point."""
        labels_json = json.dumps(labels or {})
        with self._write_lock:
            with self._cursor() as cursor:
                cursor.execute(
                    "INSERT INTO metrics (metric_name, metric_type, value, timestamp, labels) "
                    "VALUES (?, ?, ?, ?, ?)",
                    (metric_name, metric_type, value, timestamp, labels_json)
                )
                self._total_ingested += 1

    def insert_metrics_batch(self, metrics: List[Tuple]):
        """
        Insert multiple metrics in a single transaction for high throughput.
        Each tuple: (metric_name, metric_type, value, timestamp, labels_json)
        """
        with self._write_lock:
            with self._cursor() as cursor:
                cursor.executemany(
                    "INSERT INTO metrics (metric_name, metric_type, value, timestamp, labels) "
                    "VALUES (?, ?, ?, ?, ?)",
                    metrics
                )
                self._total_ingested += len(metrics)

    # ── QUERYING ──────────────────────────────────────────────────────────────

    def query_metrics(self, metric_name: str, start_time: float = None,
                      end_time: float = None, labels: Dict[str, str] = None,
                      limit: int = 1000) -> List[Dict]:
        """
        Query raw metric data points within a time range.
        Supports optional label filtering.
        """
        query = "SELECT metric_name, metric_type, value, timestamp, labels FROM metrics WHERE metric_name = ?"
        params: list = [metric_name]

        if start_time is not None:
            query += " AND timestamp >= ?"
            params.append(start_time)
        if end_time is not None:
            query += " AND timestamp <= ?"
            params.append(end_time)

        # Label filtering using JSON matching
        if labels:
            for key, val in labels.items():
                query += f" AND json_extract(labels, '$.{key}') = ?"
                params.append(val)

        query += " ORDER BY timestamp ASC LIMIT ?"
        params.append(limit)

        with self._cursor() as cursor:
            cursor.execute(query, params)
            rows = cursor.fetchall()

        return [
            {
                "metric_name": row["metric_name"],
                "metric_type": row["metric_type"],
                "value": row["value"],
                "timestamp": row["timestamp"],
                "labels": json.loads(row["labels"])
            }
            for row in rows
        ]

    def query_aggregated(self, metric_name: str, aggregation: str,
                         start_time: float = None, end_time: float = None,
                         interval_seconds: int = 60,
                         labels: Dict[str, str] = None) -> List[Dict]:
        """
        Query metrics with time-bucket aggregation.
        
        Groups data points into fixed-width time buckets and applies
        the specified aggregation function (avg, max, min, sum, count).
        """
        agg_func_map = {
            "avg": "AVG(value)",
            "max": "MAX(value)",
            "min": "MIN(value)",
            "sum": "SUM(value)",
            "count": "COUNT(value)",
            "last": "value"  # handled specially
        }

        agg_sql = agg_func_map.get(aggregation, "AVG(value)")
        
        # Time bucket calculation using integer division
        bucket_expr = f"CAST(timestamp / {interval_seconds} AS INTEGER) * {interval_seconds}"

        query = f"""
            SELECT {bucket_expr} as time_bucket,
                   {agg_sql} as agg_value,
                   COUNT(*) as point_count
            FROM metrics
            WHERE metric_name = ?
        """
        params: list = [metric_name]

        if start_time is not None:
            query += " AND timestamp >= ?"
            params.append(start_time)
        if end_time is not None:
            query += " AND timestamp <= ?"
            params.append(end_time)

        if labels:
            for key, val in labels.items():
                query += f" AND json_extract(labels, '$.{key}') = ?"
                params.append(val)

        query += f" GROUP BY time_bucket ORDER BY time_bucket ASC"

        with self._cursor() as cursor:
            cursor.execute(query, params)
            rows = cursor.fetchall()

        return [
            {
                "timestamp": row["time_bucket"],
                "value": row["agg_value"],
                "count": row["point_count"]
            }
            for row in rows
        ]

    def get_latest_metrics(self) -> List[Dict]:
        """Get the most recent value for each unique metric + label combination."""
        query = """
            SELECT m.metric_name, m.metric_type, m.value, m.timestamp, m.labels
            FROM metrics m
            INNER JOIN (
                SELECT metric_name, labels, MAX(timestamp) as max_ts
                FROM metrics
                GROUP BY metric_name, labels
            ) latest ON m.metric_name = latest.metric_name 
                     AND m.labels = latest.labels 
                     AND m.timestamp = latest.max_ts
            ORDER BY m.metric_name
        """
        with self._cursor() as cursor:
            cursor.execute(query)
            rows = cursor.fetchall()

        return [
            {
                "metric_name": row["metric_name"],
                "metric_type": row["metric_type"],
                "value": row["value"],
                "timestamp": row["timestamp"],
                "labels": json.loads(row["labels"])
            }
            for row in rows
        ]

    def get_distinct_metric_names(self) -> List[str]:
        """Get all unique metric names in the database."""
        with self._cursor() as cursor:
            cursor.execute("SELECT DISTINCT metric_name FROM metrics ORDER BY metric_name")
            return [row["metric_name"] for row in cursor.fetchall()]

    def get_distinct_services(self) -> List[Dict]:
        """Get all distinct services with their metric counts."""
        query = """
            SELECT json_extract(labels, '$.service') as service_name,
                   COUNT(DISTINCT metric_name) as metrics_count,
                   MAX(timestamp) as last_seen,
                   COUNT(*) as total_points
            FROM metrics
            WHERE json_extract(labels, '$.service') IS NOT NULL
            GROUP BY service_name
            ORDER BY service_name
        """
        with self._cursor() as cursor:
            cursor.execute(query)
            rows = cursor.fetchall()

        return [
            {
                "service_name": row["service_name"],
                "metrics_count": row["metrics_count"],
                "last_seen": row["last_seen"],
                "total_points": row["total_points"]
            }
            for row in rows
        ]

    # ── ALERT MANAGEMENT ──────────────────────────────────────────────────────

    def create_alert_rule(self, alert_name: str, metric_name: str, condition: str,
                          threshold: float, duration_seconds: int = 60,
                          labels: Dict[str, str] = None, severity: str = "warning",
                          message: str = None) -> str:
        """Create a new alert rule and return its ID."""
        alert_id = str(uuid.uuid4())[:8]
        labels_json = json.dumps(labels or {})

        with self._cursor() as cursor:
            cursor.execute(
                """INSERT INTO alert_rules 
                   (alert_id, alert_name, metric_name, condition, threshold, 
                    duration_seconds, labels, severity, status, message, created_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'ok', ?, ?)""",
                (alert_id, alert_name, metric_name, condition, threshold,
                 duration_seconds, labels_json, severity, message, time.time())
            )
        return alert_id

    def get_alert_rules(self) -> List[Dict]:
        """Get all alert rules with their current status."""
        with self._cursor() as cursor:
            cursor.execute("SELECT * FROM alert_rules ORDER BY created_at DESC")
            rows = cursor.fetchall()

        return [
            {
                "alert_id": row["alert_id"],
                "alert_name": row["alert_name"],
                "metric_name": row["metric_name"],
                "condition": row["condition"],
                "threshold": row["threshold"],
                "duration_seconds": row["duration_seconds"],
                "labels": json.loads(row["labels"]),
                "severity": row["severity"],
                "status": row["status"],
                "last_evaluated": row["last_evaluated"],
                "last_triggered": row["last_triggered"],
                "message": row["message"]
            }
            for row in rows
        ]

    def update_alert_status(self, alert_id: str, status: str, value: float = None):
        """Update the status of an alert rule."""
        now = time.time()
        with self._cursor() as cursor:
            if status == "firing":
                cursor.execute(
                    "UPDATE alert_rules SET status = ?, last_evaluated = ?, last_triggered = ? WHERE alert_id = ?",
                    (status, now, now, alert_id)
                )
            else:
                cursor.execute(
                    "UPDATE alert_rules SET status = ?, last_evaluated = ? WHERE alert_id = ?",
                    (status, now, alert_id)
                )

            # Record in alert history
            cursor.execute(
                "INSERT INTO alert_history (alert_id, status, value, timestamp, message) VALUES (?, ?, ?, ?, ?)",
                (alert_id, status, value, now, f"Alert {status} with value {value}")
            )

    def delete_alert_rule(self, alert_id: str) -> bool:
        """Delete an alert rule by ID."""
        with self._cursor() as cursor:
            cursor.execute("DELETE FROM alert_rules WHERE alert_id = ?", (alert_id,))
            return cursor.rowcount > 0

    def get_alert_history(self, alert_id: str = None, limit: int = 100) -> List[Dict]:
        """Get alert history, optionally filtered by alert ID."""
        query = "SELECT * FROM alert_history"
        params = []
        if alert_id:
            query += " WHERE alert_id = ?"
            params.append(alert_id)
        query += " ORDER BY timestamp DESC LIMIT ?"
        params.append(limit)

        with self._cursor() as cursor:
            cursor.execute(query, params)
            rows = cursor.fetchall()

        return [
            {
                "alert_id": row["alert_id"],
                "status": row["status"],
                "value": row["value"],
                "timestamp": row["timestamp"],
                "message": row["message"]
            }
            for row in rows
        ]

    # ── DATA MANAGEMENT ───────────────────────────────────────────────────────

    def get_total_data_points(self) -> int:
        """Get the total number of data points stored."""
        with self._cursor() as cursor:
            cursor.execute("SELECT COUNT(*) as cnt FROM metrics")
            return cursor.fetchone()["cnt"]

    def cleanup_old_data(self, retention_seconds: int = 86400):
        """Delete data older than retention period (default: 24 hours)."""
        cutoff = time.time() - retention_seconds
        with self._write_lock:
            with self._cursor() as cursor:
                cursor.execute("DELETE FROM metrics WHERE timestamp < ?", (cutoff,))
                return cursor.rowcount

    def get_ingestion_rate(self) -> float:
        """Calculate the current ingestion rate (points/second)."""
        elapsed = time.time() - self._start_time
        if elapsed > 0:
            return self._total_ingested / elapsed
        return 0.0

    @property
    def total_ingested(self):
        return self._total_ingested
