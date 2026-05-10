# Architecture

## Architecture Diagram

```mermaid
graph LR
    S1[api-gateway] --> C[Collector / Simulator]
    S2[auth-service] --> C
    S3[payment-service] --> C
    S4[database-primary] --> C
    S5[cache-server] --> C
    C -->|POST /api/metrics| I[Ingestion Service - FastAPI]
    I --> T[(Time-Series DB - SQLite)]
    T --> Q[Query Engine]
    T --> A[Alerting Engine]
    Q --> D[Dashboard - Chart.js]
    A -->|Fires alerts| D
    D -->|GET /api/query| Q
```

## Sequence Flow Diagram

```mermaid
sequenceDiagram
    participant S as Services (Simulator)
    participant API as Ingestion API
    participant DB as Time-Series DB
    participant QE as Query Engine
    participant AE as Alerting Engine
    participant UI as Dashboard

    loop Every 5 seconds
        S->>API: POST /api/metrics (batch of 25 metrics)
        API->>DB: INSERT INTO metrics (batch)
        DB-->>API: OK
    end

    loop Every 10 seconds
        AE->>DB: Fetch latest metric values
        DB-->>AE: Latest values per metric
        AE->>AE: Evaluate rules (value > threshold?)
        alt Threshold crossed
            AE->>DB: UPDATE alert status → firing
            AE->>AE: Log alert event
        end
    end

    loop Every 5 seconds (auto-refresh)
        UI->>API: GET /api/dashboard
        API->>QE: get_dashboard_data()
        QE->>DB: SELECT latest, services, stats
        DB-->>QE: Results
        QE-->>API: Dashboard JSON
        API-->>UI: Render charts + stats
    end

    UI->>API: GET /api/query?metric_name=cpu_usage&aggregation=avg
    API->>QE: execute_query()
    QE->>DB: SELECT with GROUP BY time_bucket
    DB-->>QE: Aggregated results
    QE-->>API: JSON response
    API-->>UI: Display chart
```

## Component Breakdown

### 1. Collector (`src/collector/`)
- **models.py** — Pydantic schemas for MetricDataPoint, AlertRule, AggregationType
  - Supports 3 metric types: Counter, Gauge, Histogram
  - Auto-generates timestamps if not provided
- **simulator.py** — Generates realistic synthetic metrics
  - 5 simulated services: api-gateway, auth-service, payment-service, database-primary, cache-server
  - Uses sine waves + random noise for realistic patterns
  - Runs as a background daemon thread

### 2. Storage (`src/storage/`)
- **database.py** — SQLite-based Time-Series Database (TSDB)
  - WAL (Write-Ahead Logging) mode for concurrent read/write
  - Composite index on (metric_name, timestamp) for fast range scans
  - Batch insert support for high throughput
  - JSON label storage with json_extract() for filtering
  - Time-bucket aggregation using integer division

### 3. Query Engine (`src/query/`)
- **query_engine.py** — High-level query interface
  - Executes raw and aggregated queries
  - Supports: AVG, MAX, MIN, SUM, COUNT
  - Assembles dashboard data (latest metrics + services + stats)
  - Label-based filtering for per-service queries

### 4. Alerting (`src/alerting/`)
- **alerting.py** — Background alert evaluation engine
  - Runs periodic evaluation in a daemon thread
  - State machine: ok → firing → resolved → ok
  - Supports operators: >, <, >=, <=, ==, !=
  - Maintains in-memory log + persistent history in DB

### 5. API (`src/api/`)
- **app.py** — FastAPI REST API
  - Metrics ingestion: POST /api/metrics, POST /api/metrics/batch
  - Querying: GET /api/query (with aggregation, time range, service filter)
  - Alert management: POST/GET/DELETE /api/alerts
  - Dashboard data: GET /api/dashboard
  - Serves frontend static files

### 6. Dashboard (`src/dashboard/`)
- **index.html** — Tab-based layout (Overview, Services, Charts, Alerts, Query Explorer)
- **style.css** — Dark-mode design with glassmorphism, gradients, animations
- **app.js** — Real-time Chart.js visualization with auto-refresh

## Data Flow (Text)

```
Service generates metrics
      ↓
Simulator (background thread) generates synthetic data every 5 seconds
      ↓
TimeSeriesDB.insert_metrics_batch() → SQLite with optimized indexes
      ↓
                    ┌──→ Query Engine → Dashboard API → Frontend Charts
                    │
      Database ─────┤
                    │
                    └──→ Alerting Engine (every 10s) → State transitions → Alert History
```
