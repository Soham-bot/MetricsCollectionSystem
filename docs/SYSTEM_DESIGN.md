# System Design

## Requirements

### Functional Requirements
1. Collect metrics from multiple services at regular intervals
2. Support different metric types (counter, gauge, histogram)
3. Store metrics with timestamps in a time-series database
4. Query metrics over time ranges with aggregation (avg, max, min, sum, count)
5. Generate alerts when metric values cross configured thresholds
6. Provide a visual dashboard for real-time monitoring

### Non-Functional Requirements
1. **Scalability** — Handle millions of metric data points via batch inserts
2. **Low Latency** — Fast queries via indexed time-series storage
3. **High Availability** — Background threads for continuous monitoring
4. **Durability** — SQLite with WAL mode ensures data is not lost
5. **Efficiency** — Time-bucket aggregation reduces data volume for visualization

## Design Decisions

### Why Time-Series Database?
- Metrics are inherently time-ordered
- Range scans (last 5 min, last 1 hour) are the primary query pattern
- Composite indexes on (metric_name, timestamp) optimize this exact pattern
- Time-bucket aggregation is efficient with integer division grouping

### Push vs Pull Model
- **Push-based** ingestion is used (services push metrics to the API)
- Simpler architecture: no service discovery needed
- Better for environments where services know the collector endpoint
- Pull-based (Prometheus-style scraping) would require a service registry

### Why Aggregation?
- Raw data can have millions of points — impractical for visualization
- Aggregation over time windows (1min, 5min) reveals trends
- Different functions serve different purposes:
  - AVG: typical system behavior
  - MAX: worst-case spikes
  - SUM: total throughput
  - COUNT: event frequency

### Why Alerting?
- Detects issues before they impact users
- Reduces mean-time-to-detection (MTTD)
- State machine (ok → firing → resolved) prevents alert fatigue
- Threshold-based rules are simple to configure and understand

### Storage vs Retention Trade-off
- **Detailed data** (raw points every 5s) is kept for 24 hours
- `cleanup_old_data()` removes data beyond the retention window
- For production: old data would be downsampled (e.g., 1-hour averages)
- Balance between storage cost and historical analysis needs

## Database Schema

### Metrics Table
| Column | Type | Description |
|--------|------|-------------|
| id | INTEGER | Auto-increment primary key |
| metric_name | TEXT | e.g., "cpu_usage" |
| metric_type | TEXT | counter, gauge, histogram |
| value | REAL | Numeric value |
| timestamp | REAL | Unix timestamp |
| labels | TEXT | JSON: {"service": "api-gateway", "region": "us-east-1"} |

**Indexes:** `(metric_name, timestamp)`, `(labels)`

### Alert Rules Table
| Column | Type | Description |
|--------|------|-------------|
| alert_id | TEXT | UUID (8 chars) |
| alert_name | TEXT | Human-readable name |
| metric_name | TEXT | Metric to monitor |
| condition | TEXT | >, <, >=, <=, ==, != |
| threshold | REAL | Threshold value |
| duration_seconds | INTEGER | Persistence duration |
| severity | TEXT | info, warning, critical |
| status | TEXT | ok, firing, resolved |

### Alert History Table
| Column | Type | Description |
|--------|------|-------------|
| alert_id | TEXT | Reference to alert rule |
| status | TEXT | State at the time |
| value | REAL | Metric value when triggered |
| timestamp | REAL | When this event occurred |

## Scalability Considerations
1. **WAL mode** enables concurrent reads during writes
2. **Batch inserts** reduce transaction overhead (25 metrics per batch)
3. **Composite indexes** enable O(log n) range scans
4. **Data retention** prevents unbounded storage growth
5. **Time-bucket aggregation** in SQL avoids transferring raw data

---

## Explanation & Justification

### 1. Why Time-Series DB is Used

A time-series database is specifically optimized for **time-ordered data** where the most common operations are:
- **Writes**: Append-only insertions at the current timestamp (very fast)
- **Reads**: Range scans over a time window (e.g., "last 5 minutes of CPU data")

In our implementation, we use SQLite with a **composite index on `(metric_name, timestamp)`**, which means:
- Looking up "all cpu_usage values between time A and time B" is an O(log n) index scan, not a full table scan
- The index is ordered by time, so range queries naturally return data in chronological order

A regular relational database would work but would be slower for these patterns because it isn't optimized for append-heavy, time-ordered workloads. Production systems like Prometheus use custom TSDB engines with even more aggressive optimizations (memory-mapped files, compressed chunks).

**Code reference**: `src/storage/database.py` — `query_metrics()` and `query_aggregated()` use the indexed columns.

### 2. Push vs Pull Model

| Aspect | Push Model (Our System) | Pull Model (Prometheus) |
|--------|------------------------|------------------------|
| **How it works** | Services send metrics TO the collector | Collector scrapes metrics FROM services |
| **Service discovery** | Not needed — services know the endpoint | Required — collector must find all services |
| **Firewall friendly** | Services initiate connections outward | Collector must reach into services |
| **Complexity** | Simpler to implement | Requires service registry + scrape config |
| **Real-time** | Metrics arrive when generated | Limited by scrape interval |

We chose **push-based** because:
- No need for a service registry or discovery mechanism
- Any service can push metrics with a simple HTTP POST
- Easier to implement and understand for a student project
- Works well when services know the collector endpoint

**Code reference**: `src/api/app.py` — `POST /api/metrics` endpoint accepts pushed metrics.

### 3. Why Aggregation is Required

Raw metrics generate **~25 data points every 5 seconds** = 300 points/minute = 18,000 points/hour for our 5 services. Displaying all raw points on a chart would be:
- **Visually cluttered** — too many points to see trends
- **Slow to render** — thousands of points per chart line
- **Bandwidth heavy** — sending all raw data to the frontend

Aggregation solves this by **grouping data into time buckets** and applying a function:

| Function | Purpose | Example |
|----------|---------|---------|
| `AVG` | Typical behavior | "Average CPU was 45% over the last hour" |
| `MAX` | Worst-case spikes | "CPU peaked at 92% in the last hour" |
| `MIN` | Best case / baseline | "CPU never dropped below 10%" |
| `SUM` | Total throughput | "5000 total requests in the last hour" |
| `COUNT` | Event frequency | "120 error events in 5 minutes" |

**Code reference**: `src/storage/database.py` — `query_aggregated()` uses SQL `GROUP BY` on time buckets calculated as `CAST(timestamp / interval AS INTEGER) * interval`.

### 4. Why Alerting is Important

Without alerting, engineers must **manually watch dashboards** 24/7 — which is impractical. Alerting provides:

1. **Early detection** — CPU spike detected in seconds, not when users complain
2. **Automated response** — Alerts can trigger notifications (email/SMS in production)
3. **Reduced MTTD** — Mean-Time-To-Detection drops from hours to seconds
4. **Historical tracking** — Alert history shows patterns (e.g., "CPU spikes every day at 3 PM")

Our alerting engine uses a **state machine** to prevent alert fatigue:
```
    ┌─────────┐   condition met    ┌─────────┐
    │   OK    │ ─────────────────→ │ FIRING  │
    └─────────┘                    └─────────┘
         ↑                              │
         │  auto-reset               condition cleared
         │                              ↓
    ┌──────────┐                  ┌──────────┐
    │   OK     │ ←──────────────  │ RESOLVED │
    └──────────┘                  └──────────┘
```

This prevents getting the same alert repeatedly — once it fires, it stays in "firing" until the condition clears, then transitions to "resolved" before going back to "ok".

**Code reference**: `src/alerting/alerting.py` — `_evaluate_single_rule()` implements the state machine.

### 5. Trade-off Between Storage vs Retention

| Approach | Storage Cost | Query Detail | Use Case |
|----------|-------------|-------------|----------|
| **Keep all raw data forever** | Very high (grows unbounded) | Full resolution | Forensic analysis |
| **Keep raw data for 24h, delete old** | Moderate (bounded) | Recent: full, old: none | Our approach |
| **Downsample old data** | Low (compressed) | Recent: full, old: summarized | Production systems |
| **Keep only aggregated summaries** | Minimal | Low resolution only | Cost-constrained |

Our system uses **24-hour retention** with `cleanup_old_data()`:
- Recent data (last 24h): full resolution (every 5 seconds)
- Older data: deleted to prevent unbounded growth

In a production system, you would add a **downsampling layer**:
- Raw data → keep for 24 hours
- 1-minute averages → keep for 7 days
- 1-hour averages → keep for 1 year

This gives you detailed data for recent debugging while maintaining long-term trends at lower cost.

**Code reference**: `src/storage/database.py` — `cleanup_old_data()` and `config/config.py` — `RETENTION_HOURS = 24`.
