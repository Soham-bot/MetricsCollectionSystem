"""
Query Engine for the Metrics Collection System.

Provides a high-level interface for querying time-series data with
aggregation, label filtering, and result formatting.

Why Aggregation is Required:
- Raw data can contain millions of points, making visualization impractical
- Aggregation reduces data to meaningful summaries (avg CPU over 5 min windows)
- Different aggregations reveal different insights:
  - AVG: typical behavior
  - MAX: worst-case spikes
  - SUM: total throughput
  - COUNT: event frequency
"""

import time
from typing import Dict, List, Optional
from src.storage.database import TimeSeriesDB


class QueryEngine:
    """
    High-level query interface for the time-series database.
    Handles query parsing, execution, and result formatting.
    """

    def __init__(self, db: TimeSeriesDB):
        self.db = db

    def execute_query(self, metric_name: str, start_time: float = None,
                      end_time: float = None, aggregation: str = None,
                      interval_seconds: int = 60,
                      labels: Dict[str, str] = None,
                      limit: int = 1000) -> Dict:
        """
        Execute a metric query with optional aggregation.
        
        Args:
            metric_name: Name of the metric to query
            start_time: Start of time range (Unix timestamp)
            end_time: End of time range (Unix timestamp)
            aggregation: Aggregation function (avg, max, min, sum, count)
            interval_seconds: Time window for aggregation
            labels: Label filters
            limit: Max data points to return
            
        Returns:
            dict with metric_name, data_points, aggregation type, and total count
        """
        # Default time range: last 1 hour
        if end_time is None:
            end_time = time.time()
        if start_time is None:
            start_time = end_time - 3600

        if aggregation:
            data_points = self.db.query_aggregated(
                metric_name=metric_name,
                aggregation=aggregation,
                start_time=start_time,
                end_time=end_time,
                interval_seconds=interval_seconds,
                labels=labels
            )
        else:
            data_points = self.db.query_metrics(
                metric_name=metric_name,
                start_time=start_time,
                end_time=end_time,
                labels=labels,
                limit=limit
            )

        return {
            "metric_name": metric_name,
            "data_points": data_points,
            "aggregation": aggregation,
            "total_points": len(data_points),
            "time_range": {
                "start": start_time,
                "end": end_time
            }
        }

    def get_dashboard_data(self) -> Dict:
        """
        Get a comprehensive dashboard snapshot including:
        - Latest values for all metrics
        - Service list with health info
        - System statistics
        """
        latest = self.db.get_latest_metrics()
        services = self.db.get_distinct_services()
        metric_names = self.db.get_distinct_metric_names()
        total_points = self.db.get_total_data_points()
        alerts = self.db.get_alert_rules()

        firing_count = sum(1 for a in alerts if a["status"] == "firing")

        return {
            "latest_metrics": latest,
            "services": services,
            "metric_names": metric_names,
            "stats": {
                "total_metrics": len(metric_names),
                "total_data_points": total_points,
                "total_services": len(services),
                "total_alerts": len(alerts),
                "firing_alerts": firing_count,
                "ingestion_rate": round(self.db.get_ingestion_rate(), 2)
            }
        }

    def get_service_metrics(self, service_name: str, 
                            time_range_seconds: int = 3600) -> Dict:
        """Get all metrics for a specific service over a time range."""
        end_time = time.time()
        start_time = end_time - time_range_seconds
        
        metric_names = self.db.get_distinct_metric_names()
        service_data = {}
        
        for metric in metric_names:
            data = self.db.query_metrics(
                metric_name=metric,
                start_time=start_time,
                end_time=end_time,
                labels={"service": service_name},
                limit=500
            )
            if data:
                service_data[metric] = data
        
        return {
            "service": service_name,
            "time_range": {"start": start_time, "end": end_time},
            "metrics": service_data
        }
