# Flow Explanations

## 1. Metric Ingestion Flow

```
Simulator.start()
    ↓
Background thread runs every 5 seconds
    ↓
_generate_all_metrics() creates metrics for 5 services
    ↓
Each service generates ~5 metrics (CPU, memory, latency, etc.)
    ↓
Metrics batched as tuples: (name, type, value, timestamp, labels_json)
    ↓
db.insert_metrics_batch() → Single SQL transaction
    ↓
SQLite writes to WAL → Indexes updated
```

**Total per cycle:** ~25 metrics inserted in one batch transaction.

## 2. Query Flow

```
User hits GET /api/query?metric_name=cpu_usage&aggregation=avg&interval=60
    ↓
FastAPI parses query parameters
    ↓
QueryEngine.execute_query() called
    ↓
If aggregation specified:
    db.query_aggregated() → SQL GROUP BY time_bucket
    Time bucket = CAST(timestamp / interval AS INTEGER) * interval
Else:
    db.query_metrics() → Raw SELECT with WHERE clause
    ↓
Results filtered by time range + labels
    ↓
JSON response: {metric_name, data_points[], aggregation, total_points}
```

## 3. Alert Evaluation Flow

```
AlertingEngine.start()
    ↓
Background thread runs every 10 seconds
    ↓
_evaluate_all_rules()
    ↓
Fetch all alert rules from DB
    ↓
Fetch latest metric values (one query)
    ↓
For each rule:
    Find matching metrics (by name + labels)
    Apply comparison: value {condition} threshold
    ↓
    State Transitions:
    ┌─────────┐    condition met     ┌─────────┐
    │   OK    │ ──────────────────→  │ FIRING  │
    └─────────┘                      └─────────┘
         ↑                                │
         │     auto                       │ condition cleared
         │                                ↓
    ┌──────────┐                    ┌──────────┐
    │          │ ←────────────────  │ RESOLVED │
    └──────────┘                    └──────────┘
    ↓
Update DB status + Record in alert_history table
```

## 4. Dashboard Data Flow

```
Frontend app.js → fetch('/api/dashboard') every 5 seconds
    ↓
API handler calls QueryEngine.get_dashboard_data()
    ↓
Assembles:
    - db.get_latest_metrics() → Most recent value per metric+service
    - db.get_distinct_services() → Service list with counts
    - db.get_distinct_metric_names() → All metric names
    - db.get_alert_rules() → Alert status counts
    ↓
JSON response sent to frontend
    ↓
app.js updates:
    - Stats cards (total metrics, data points, services, alerts)
    - Real-time charts (CPU, memory per service)
    - Alert badge (firing count)
```

## 5. API Request Flow (Push Metrics)

```
External service → POST /api/metrics
    Body: {metric_name, metric_type, value, labels}
    ↓
FastAPI validates with Pydantic MetricDataPoint model
    Auto-generates timestamp if not provided
    ↓
db.insert_metric() → Acquires write lock → SQL INSERT
    ↓
Response: {"status": "ok"}
```

## 6. Alert Creation Flow

```
User → POST /api/alerts
    Body: {alert_name, metric_name, condition, threshold, severity}
    ↓
Pydantic validates AlertRule model
    ↓
db.create_alert_rule() → Generates 8-char UUID → SQL INSERT
    ↓
Response: {"status": "ok", "alert_id": "abc12345"}
    ↓
Next evaluation cycle picks up the new rule automatically
```
