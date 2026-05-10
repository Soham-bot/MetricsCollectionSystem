"""
Metric Simulator for the Metrics Collection System.

Simulates realistic metrics from multiple services to demonstrate
the system without requiring actual service instrumentation.

Simulated Services:
- api-gateway: HTTP request handling (latency, error rates, request counts)
- auth-service: Authentication system (login attempts, active sessions)
- payment-service: Payment processing (transaction latency, failure rates)
- database-primary: Database server (CPU, memory, query latency, connections)
- cache-server: Redis-like cache (hit ratio, memory, evictions)
"""

import threading
import time
import random
import math
import json
from typing import Dict, List
from src.storage.database import TimeSeriesDB


class MetricSimulator:
    """
    Generates realistic synthetic metrics for demonstration purposes.
    
    Uses mathematical functions (sine waves, random walks, Poisson distribution)
    to create realistic-looking time series data with:
    - Diurnal patterns (day/night cycles)
    - Random spikes and anomalies
    - Correlated metrics (high CPU → high latency)
    """

    def __init__(self, db: TimeSeriesDB, interval: float = 5.0, services: dict = None):
        """
        Args:
            db: TimeSeriesDB instance to write metrics to
            interval: How often to generate metrics (in seconds)
            services: Dict of service names → labels
        """
        self.db = db
        self.interval = interval
        self._running = False
        self._thread = None
        
        # Running state for counter metrics
        self._counters: Dict[str, float] = {}
        self._cycle_offset = random.uniform(0, 2 * math.pi)

        self.SERVICES = services or {
            "api-gateway": {"region": "us-east-1", "environment": "production"},
            "auth-service": {"region": "us-east-1", "environment": "production"},
            "payment-service": {"region": "us-west-2", "environment": "production"},
            "database-primary": {"region": "us-east-1", "environment": "production"},
            "cache-server": {"region": "us-east-1", "environment": "production"},
        }

    def start(self):
        """Start the simulator in a background thread."""
        if self._running:
            return
        self._running = True
        self._thread = threading.Thread(target=self._simulation_loop, daemon=True)
        self._thread.start()
        print(f"[Simulator] ✅ Started (generating metrics every {self.interval}s for {len(self.SERVICES)} services)")

    def stop(self):
        """Stop the simulator."""
        self._running = False
        if self._thread:
            self._thread.join(timeout=5)
        print("[Simulator] 🛑 Stopped")

    def _simulation_loop(self):
        """Main loop that generates metrics at regular intervals."""
        while self._running:
            try:
                self._generate_all_metrics()
            except Exception as e:
                print(f"[Simulator] ❌ Error: {e}")
            time.sleep(self.interval)

    def _generate_all_metrics(self):
        """Generate one round of metrics for all services."""
        now = time.time()
        batch = []

        # Time-based modulation (creates realistic patterns)
        t = now + self._cycle_offset
        diurnal = 0.5 + 0.3 * math.sin(t / 300)  # ~10 min cycle for demo
        noise_factor = random.uniform(0.9, 1.1)

        for service_name, service_labels in self.SERVICES.items():
            base_labels = {"service": service_name, **service_labels}
            
            if service_name == "api-gateway":
                metrics = self._generate_api_gateway_metrics(diurnal, noise_factor, base_labels)
            elif service_name == "auth-service":
                metrics = self._generate_auth_metrics(diurnal, noise_factor, base_labels)
            elif service_name == "payment-service":
                metrics = self._generate_payment_metrics(diurnal, noise_factor, base_labels)
            elif service_name == "database-primary":
                metrics = self._generate_database_metrics(diurnal, noise_factor, base_labels)
            elif service_name == "cache-server":
                metrics = self._generate_cache_metrics(diurnal, noise_factor, base_labels)
            else:
                continue

            for m in metrics:
                batch.append((
                    m["metric_name"],
                    m["metric_type"],
                    m["value"],
                    now,
                    json.dumps(m["labels"])
                ))

        if batch:
            self.db.insert_metrics_batch(batch)

    # ── Per-Service Metric Generators ─────────────────────────────────────────

    def _generate_api_gateway_metrics(self, diurnal: float, noise: float, 
                                       labels: Dict) -> List[Dict]:
        """API Gateway metrics: CPU, memory, request latency, request count, error rate."""
        cpu = max(0, min(100, 35 * diurnal * noise + random.gauss(0, 5) + 
                         (30 if random.random() < 0.05 else 0)))
        memory = max(0, min(100, 55 + 15 * diurnal + random.gauss(0, 3)))
        
        latency = max(1, 50 * diurnal * noise + random.gauss(0, 10) + 
                       (200 if random.random() < 0.03 else 0))
        
        req_key = f"{labels['service']}_requests"
        self._counters[req_key] = self._counters.get(req_key, 0) + max(1, int(100 * diurnal * noise))
        
        error_rate = max(0, min(10, 1.5 * noise + random.gauss(0, 0.5) +
                                (5 if random.random() < 0.02 else 0)))

        return [
            {"metric_name": "cpu_usage", "metric_type": "gauge", "value": round(cpu, 2), "labels": labels},
            {"metric_name": "memory_usage", "metric_type": "gauge", "value": round(memory, 2), "labels": labels},
            {"metric_name": "request_latency_ms", "metric_type": "histogram", "value": round(latency, 2), "labels": labels},
            {"metric_name": "request_total", "metric_type": "counter", "value": self._counters[req_key], "labels": labels},
            {"metric_name": "error_rate", "metric_type": "gauge", "value": round(error_rate, 3), "labels": labels},
        ]

    def _generate_auth_metrics(self, diurnal: float, noise: float, 
                                labels: Dict) -> List[Dict]:
        """Auth service metrics."""
        cpu = max(0, min(100, 25 * diurnal * noise + random.gauss(0, 4)))
        memory = max(0, min(100, 40 + 10 * diurnal + random.gauss(0, 2)))
        
        login_key = f"{labels['service']}_logins"
        self._counters[login_key] = self._counters.get(login_key, 0) + max(0, int(30 * diurnal * noise))
        
        active_sessions = max(0, int(500 * diurnal * noise + random.gauss(0, 20)))
        auth_latency = max(5, 30 * noise + random.gauss(0, 5))

        return [
            {"metric_name": "cpu_usage", "metric_type": "gauge", "value": round(cpu, 2), "labels": labels},
            {"metric_name": "memory_usage", "metric_type": "gauge", "value": round(memory, 2), "labels": labels},
            {"metric_name": "login_attempts_total", "metric_type": "counter", "value": self._counters[login_key], "labels": labels},
            {"metric_name": "active_sessions", "metric_type": "gauge", "value": active_sessions, "labels": labels},
            {"metric_name": "auth_latency_ms", "metric_type": "histogram", "value": round(auth_latency, 2), "labels": labels},
        ]

    def _generate_payment_metrics(self, diurnal: float, noise: float, 
                                   labels: Dict) -> List[Dict]:
        """Payment service metrics."""
        cpu = max(0, min(100, 30 * diurnal * noise + random.gauss(0, 3)))
        memory = max(0, min(100, 50 + 10 * diurnal + random.gauss(0, 2)))
        
        txn_key = f"{labels['service']}_transactions"
        self._counters[txn_key] = self._counters.get(txn_key, 0) + max(0, int(15 * diurnal * noise))
        
        txn_latency = max(10, 100 * noise + random.gauss(0, 15) +
                          (300 if random.random() < 0.02 else 0))
        failure_rate = max(0, min(5, 0.5 * noise + random.gauss(0, 0.3)))

        return [
            {"metric_name": "cpu_usage", "metric_type": "gauge", "value": round(cpu, 2), "labels": labels},
            {"metric_name": "memory_usage", "metric_type": "gauge", "value": round(memory, 2), "labels": labels},
            {"metric_name": "transaction_total", "metric_type": "counter", "value": self._counters[txn_key], "labels": labels},
            {"metric_name": "transaction_latency_ms", "metric_type": "histogram", "value": round(txn_latency, 2), "labels": labels},
            {"metric_name": "payment_failure_rate", "metric_type": "gauge", "value": round(failure_rate, 3), "labels": labels},
        ]

    def _generate_database_metrics(self, diurnal: float, noise: float, 
                                    labels: Dict) -> List[Dict]:
        """Database metrics."""
        cpu = max(0, min(100, 45 * diurnal * noise + random.gauss(0, 5) +
                         (25 if random.random() < 0.04 else 0)))
        memory = max(0, min(100, 65 + 10 * diurnal + random.gauss(0, 2)))
        
        query_latency = max(1, 20 * noise + random.gauss(0, 5) +
                           (100 if random.random() < 0.03 else 0))
        connections = max(0, int(50 * diurnal * noise + random.gauss(0, 5)))
        disk_usage = max(0, min(100, 40 + 0.001 * time.time() % 30 + random.gauss(0, 1)))

        return [
            {"metric_name": "cpu_usage", "metric_type": "gauge", "value": round(cpu, 2), "labels": labels},
            {"metric_name": "memory_usage", "metric_type": "gauge", "value": round(memory, 2), "labels": labels},
            {"metric_name": "query_latency_ms", "metric_type": "histogram", "value": round(query_latency, 2), "labels": labels},
            {"metric_name": "active_connections", "metric_type": "gauge", "value": connections, "labels": labels},
            {"metric_name": "disk_usage", "metric_type": "gauge", "value": round(disk_usage, 2), "labels": labels},
        ]

    def _generate_cache_metrics(self, diurnal: float, noise: float, 
                                 labels: Dict) -> List[Dict]:
        """Cache server metrics."""
        cpu = max(0, min(100, 15 * diurnal * noise + random.gauss(0, 3)))
        memory = max(0, min(100, 70 + 10 * diurnal + random.gauss(0, 2)))
        
        hit_ratio = max(0, min(100, 92 + random.gauss(0, 3) -
                               (15 if random.random() < 0.03 else 0)))
        evictions = max(0, int(10 * noise + random.gauss(0, 3)))

        return [
            {"metric_name": "cpu_usage", "metric_type": "gauge", "value": round(cpu, 2), "labels": labels},
            {"metric_name": "memory_usage", "metric_type": "gauge", "value": round(memory, 2), "labels": labels},
            {"metric_name": "cache_hit_ratio", "metric_type": "gauge", "value": round(hit_ratio, 2), "labels": labels},
            {"metric_name": "cache_evictions", "metric_type": "counter", "value": evictions, "labels": labels},
        ]

    @property
    def is_running(self):
        return self._running
