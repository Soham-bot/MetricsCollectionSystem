# 📊 Metrics Collection System

A **Prometheus-inspired** metrics collection, storage, and alerting system built with Python, FastAPI, SQLite, and a real-time visualization dashboard.

![Architecture Diagram](docs/architecture_diagram.png)

## Features

- **Metrics Collection** — Collects CPU, memory, latency, error rate from 5 simulated services
- **Time-Series Storage** — SQLite-based TSDB with optimized indexes and WAL mode
- **Real-Time Querying** — Aggregation support (avg, max, min, sum, count) over time windows
- **Alerting System** — Background engine with threshold-based rules and state management
- **Visualization Dashboard** — Real-time charts, service health cards, query explorer

## Sequence Flow

![Sequence Diagram](docs/sequence_diagram.png)

## Quick Start (3 Steps)

```bash
# 1. Setup virtual environment
python3 -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate


# 2. Install dependencies
pip install -r requirements.txt

# 3. Start the server
python -m src.api.app
```

Open **http://localhost:8000** in your browser to see the dashboard.

## How to Run (Detailed)

### Prerequisites
- Python 3.8+
- pip

### Step 1: Clone & Setup Virtual Environment
```bash
git clone <repository-url>
cd MetricsCollectionSystem
python3 -m venv venv
source venv/bin/activate
```

### Step 2: Install Dependencies
```bash
pip install -r requirements.txt
```

### Step 3: Start the API Server
```bash
python -m src.api.app
```

The server starts at `http://localhost:8000`:
- **Dashboard**: http://localhost:8000
- **API Docs (Swagger)**: http://localhost:8000/docs

### Step 4: Run Validation
```bash
python validate.py
```

### Step 5: Run Tests
```bash
./venv/bin/pytest tests/ -v
```

## API Endpoints

Base URL: `http://localhost:8000`

| Method | Endpoint | Description |
|--------|----------|-------------|
| `POST` | `/api/metrics` | Push a single metric data point |
| `POST` | `/api/metrics/batch` | Push multiple metrics at once |
| `GET` | `/api/query` | Query metrics with aggregation |
| `GET` | `/api/metrics/latest` | Get latest values for all metrics |
| `GET` | `/api/metrics/names` | List all metric names |
| `GET` | `/api/services` | List all services |
| `GET` | `/api/dashboard` | Get full dashboard data |
| `POST` | `/api/alerts` | Create an alert rule |
| `GET` | `/api/alerts` | List all alert rules |
| `DELETE` | `/api/alerts/{id}` | Delete an alert rule |
| `GET` | `/api/alerts/history` | Get alert event history |
| `GET` | `/api/system/stats` | Get system statistics |

## Running Tests

```bash
# Run all tests
./venv/bin/pytest tests/ -v

# Run validation script (tests all ps.txt requirements)
python validate.py
```

## Project Structure

```
MetricsCollectionSystem/
├── src/
│   ├── collector/              # Metric collection components
│   │   ├── models.py           # Pydantic data models (Counter, Gauge, Histogram)
│   │   └── simulator.py        # Simulated service metric generator
│   ├── storage/                # Time-series database
│   │   └── database.py         # SQLite TSDB with WAL mode, batch inserts
│   ├── query/                  # Query engine
│   │   └── query_engine.py     # Aggregation, filtering, dashboard data
│   ├── alerting/               # Alerting system
│   │   └── alerting.py         # Background alert evaluation engine
│   ├── api/                    # FastAPI REST API
│   │   └── app.py              # All endpoints: /metrics, /query, /alerts
│   └── dashboard/              # Visualization frontend
│       ├── index.html          # Dashboard HTML
│       ├── style.css           # Dark-mode styling
│       └── app.js              # Chart.js real-time visualization
├── config/
│   └── config.py               # Centralized configuration
├── tests/
│   └── test_metrics.py         # Unit tests (pytest)
├── docs/
│   ├── USAGE_GUIDE.md          # Detailed usage instructions
│   ├── ARCHITECTURE.md         # Component breakdown
│   ├── SYSTEM_DESIGN.md        # Requirements & design decisions
│   └── FLOW.md                 # Detailed flow explanations
├── validate.py                 # Requirements validation script
├── requirements.txt            # Python dependencies
├── ps.txt                      # Problem statement
└── README.md                   # This file
```

## Configuration

Edit `config/config.py` to change:
- Database path
- Server host/port
- Simulator interval and services
- Alert evaluation interval
- Data retention period
- Default alert rules

## License

MIT

## Author

Soham Ahirrao
