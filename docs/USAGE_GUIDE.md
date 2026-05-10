# Usage Guide

## Starting the System

```bash
# 1. Setup (one time)
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt

# 2. Start the server
python -m src.api.app
```

The system will:
- Initialize the SQLite database in `data/metrics.db`
- Create 4 default alert rules (High CPU, High Memory, High Error Rate, High Latency)
- Start the metric simulator (generates data every 5 seconds)
- Start the alerting engine (evaluates rules every 10 seconds)
- Serve the dashboard at http://localhost:8000

## Using the Dashboard

### Overview Tab
- **Stats cards**: Total metrics, data points, services, ingestion rate, alerts
- **CPU & Memory charts**: Real-time line charts for all services

### Services Tab
- Shows health status of each service (Healthy / Warning / Critical)
- Displays CPU, memory, metric count, and last seen time per service

### Charts Tab
- Detailed charts for CPU, Memory, Latency, and Error Rate
- Time range selector: 5m, 15m, 1h
- All 5 services plotted as separate lines

### Alerts Tab
- **Create Alert**: Set metric, condition, threshold, severity
- **Alert Rules List**: Shows current status (ok / firing / resolved)
- **Alert History**: Timeline of all alert state transitions

### Query Explorer
- Select metric, service, aggregation, time range, and interval
- Execute custom queries and see results in a chart

## Using the API

### Push a Metric
```bash
curl -X POST http://localhost:8000/api/metrics \
  -H "Content-Type: application/json" \
  -d '{
    "metric_name": "cpu_usage",
    "metric_type": "gauge",
    "value": 75.5,
    "labels": {"service": "my-service", "region": "us-east-1"}
  }'
```

### Query Metrics
```bash
# Raw data
curl "http://localhost:8000/api/query?metric_name=cpu_usage&service=api-gateway"

# With aggregation (average over 1-minute buckets)
curl "http://localhost:8000/api/query?metric_name=cpu_usage&aggregation=avg&interval=60"
```

### Create an Alert
```bash
curl -X POST http://localhost:8000/api/alerts \
  -H "Content-Type: application/json" \
  -d '{
    "alert_name": "Disk Full",
    "metric_name": "disk_usage",
    "condition": ">",
    "threshold": 90,
    "severity": "critical"
  }'
```

### Get System Stats
```bash
curl http://localhost:8000/api/system/stats
```

## Running Tests

```bash
# Unit tests
./venv/bin/pytest tests/ -v

# Validation (checks all requirements)
python validate.py
```

## Troubleshooting

### Issue: ModuleNotFoundError: No module named 'src'
Run from the project root directory:
```bash
cd /path/to/MetricsCollectionSystem
python -m src.api.app
```

### Issue: sqlite3.OperationalError: unable to open database file
The `data/` directory is created automatically. If needed:
```bash
mkdir -p data
```

### Issue: Port 8000 already in use
Edit `config/config.py` and change `PORT = 8000` to another port.
