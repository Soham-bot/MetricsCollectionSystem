"""
Pydantic models for the Metrics Collection System.
Defines data schemas for metrics ingestion, querying, and alerting.
"""

from pydantic import BaseModel, Field
from typing import Optional, Dict, List
from enum import Enum
import time


# ── Metric Types ──────────────────────────────────────────────────────────────

class MetricType(str, Enum):
    """
    Supported metric types:
    - COUNTER: Monotonically increasing value (e.g., total requests)
    - GAUGE: Value that can go up or down (e.g., CPU usage, temperature)
    - HISTOGRAM: Distribution of values (e.g., request latency buckets)
    """
    COUNTER = "counter"
    GAUGE = "gauge"
    HISTOGRAM = "histogram"


# ── Metric Ingestion Models ───────────────────────────────────────────────────

class MetricDataPoint(BaseModel):
    """A single metric data point pushed by a service."""
    metric_name: str = Field(..., description="Name of the metric (e.g., cpu_usage, request_latency)")
    metric_type: MetricType = Field(..., description="Type of metric: counter, gauge, or histogram")
    value: float = Field(..., description="Numeric value of the metric")
    timestamp: Optional[float] = Field(default=None, description="Unix timestamp; auto-generated if not provided")
    labels: Dict[str, str] = Field(default_factory=dict, description="Key-value labels (e.g., service, region, endpoint)")

    def model_post_init(self, __context):
        if self.timestamp is None:
            self.timestamp = time.time()


class MetricsBatch(BaseModel):
    """Batch of metrics pushed in a single request."""
    metrics: List[MetricDataPoint]


# ── Query Models ──────────────────────────────────────────────────────────────

class AggregationType(str, Enum):
    """Supported aggregation functions for time-series queries."""
    AVG = "avg"
    MAX = "max"
    MIN = "min"
    SUM = "sum"
    COUNT = "count"
    LAST = "last"


class MetricQuery(BaseModel):
    """Query parameters for fetching metrics."""
    metric_name: str = Field(..., description="Name of the metric to query")
    start_time: Optional[float] = Field(default=None, description="Start of time range (Unix timestamp)")
    end_time: Optional[float] = Field(default=None, description="End of time range (Unix timestamp)")
    aggregation: Optional[AggregationType] = Field(default=None, description="Aggregation function to apply")
    interval_seconds: Optional[int] = Field(default=60, description="Aggregation interval in seconds")
    labels: Optional[Dict[str, str]] = Field(default=None, description="Label filters")
    limit: Optional[int] = Field(default=1000, description="Max number of data points to return")


# ── Alert Models ──────────────────────────────────────────────────────────────

class AlertCondition(str, Enum):
    """Alert trigger conditions."""
    GREATER_THAN = ">"
    LESS_THAN = "<"
    GREATER_EQUAL = ">="
    LESS_EQUAL = "<="
    EQUAL = "=="
    NOT_EQUAL = "!="


class AlertStatus(str, Enum):
    """Current status of an alert."""
    OK = "ok"
    FIRING = "firing"
    RESOLVED = "resolved"


class AlertRule(BaseModel):
    """Definition of an alert rule."""
    alert_name: str = Field(..., description="Human-readable alert name")
    metric_name: str = Field(..., description="Metric to monitor")
    condition: AlertCondition = Field(..., description="Comparison operator")
    threshold: float = Field(..., description="Threshold value to compare against")
    duration_seconds: int = Field(default=60, description="How long the condition must persist before firing")
    labels: Optional[Dict[str, str]] = Field(default=None, description="Label filters for the metric")
    severity: str = Field(default="warning", description="Severity level: info, warning, critical")
    message: Optional[str] = Field(default=None, description="Custom alert message")


class AlertRuleResponse(BaseModel):
    """Alert rule with its current status."""
    alert_id: str
    alert_name: str
    metric_name: str
    condition: str
    threshold: float
    duration_seconds: int
    labels: Optional[Dict[str, str]]
    severity: str
    status: str
    last_evaluated: Optional[float]
    last_triggered: Optional[float]
    message: Optional[str]


# ── Response Models ───────────────────────────────────────────────────────────

class MetricResponse(BaseModel):
    """Response for a metrics query."""
    metric_name: str
    data_points: List[Dict]
    aggregation: Optional[str] = None
    total_points: int


class ServiceInfo(BaseModel):
    """Information about a registered service."""
    service_name: str
    metrics_count: int
    last_seen: float
    labels: Dict[str, str]


class SystemStats(BaseModel):
    """Overall system statistics."""
    total_metrics: int
    total_data_points: int
    total_services: int
    total_alerts: int
    firing_alerts: int
    ingestion_rate: float  # points per second
    uptime_seconds: float
