"""
Alerting Engine for the Metrics Collection System.

Periodically evaluates alert rules against the latest metric values
and triggers state transitions (ok → firing → resolved).

Why Alerting is Important:
- Detects issues early before they impact users
- Enables proactive response to anomalies (CPU spikes, high error rates)
- Reduces mean-time-to-detection (MTTD)
- Automates monitoring that would be impractical to do manually
"""

import threading
import time
import operator
from typing import Dict, List, Callable
from src.storage.database import TimeSeriesDB


class AlertingEngine:
    """
    Background alerting engine that evaluates rules at regular intervals.
    
    Features:
    - Configurable evaluation interval
    - Support for all comparison operators
    - Alert state management (ok/firing/resolved)
    - Alert history tracking
    - Thread-safe operation
    """

    # Mapping from string operators to Python comparison functions
    OPERATORS: Dict[str, Callable] = {
        ">": operator.gt,
        "<": operator.lt,
        ">=": operator.ge,
        "<=": operator.le,
        "==": operator.eq,
        "!=": operator.ne,
    }

    def __init__(self, db: TimeSeriesDB, eval_interval: int = 15):
        """
        Initialize the alerting engine.
        
        Args:
            db: TimeSeriesDB instance
            eval_interval: How often to evaluate rules (in seconds)
        """
        self.db = db
        self.eval_interval = eval_interval
        self._running = False
        self._thread = None
        self._alert_log: List[Dict] = []  # In-memory log of recent alerts

    def start(self):
        """Start the background alert evaluation thread."""
        if self._running:
            return
        self._running = True
        self._thread = threading.Thread(target=self._evaluation_loop, daemon=True)
        self._thread.start()
        print(f"[Alerting] ✅ Engine started (eval every {self.eval_interval}s)")

    def stop(self):
        """Stop the background alert evaluation thread."""
        self._running = False
        if self._thread:
            self._thread.join(timeout=5)
        print("[Alerting] 🛑 Engine stopped")

    def _evaluation_loop(self):
        """Main evaluation loop running in a background thread."""
        while self._running:
            try:
                self._evaluate_all_rules()
            except Exception as e:
                print(f"[Alerting] ❌ Error during evaluation: {e}")
            time.sleep(self.eval_interval)

    def _evaluate_all_rules(self):
        """Evaluate all configured alert rules."""
        rules = self.db.get_alert_rules()
        if not rules:
            return

        # Get latest metric values for efficient evaluation
        latest_metrics = self.db.get_latest_metrics()
        metrics_by_name = {}
        for m in latest_metrics:
            key = m["metric_name"]
            if key not in metrics_by_name:
                metrics_by_name[key] = []
            metrics_by_name[key].append(m)

        for rule in rules:
            self._evaluate_single_rule(rule, metrics_by_name)

    def _evaluate_single_rule(self, rule: Dict, metrics_by_name: Dict):
        """
        Evaluate a single alert rule against the latest metric values.
        
        State transitions:
        - ok → firing: when condition is met
        - firing → resolved: when condition is no longer met
        - resolved → ok: automatic (resolved is transient)
        """
        metric_name = rule["metric_name"]
        condition_str = rule["condition"]
        threshold = rule["threshold"]
        rule_labels = rule.get("labels", {})

        # Find matching metrics
        matching_metrics = metrics_by_name.get(metric_name, [])
        
        if rule_labels:
            matching_metrics = [
                m for m in matching_metrics
                if all(m["labels"].get(k) == v for k, v in rule_labels.items())
            ]

        if not matching_metrics:
            return

        # Get the comparison function
        compare_fn = self.OPERATORS.get(condition_str)
        if not compare_fn:
            return

        # Check if condition is met for any matching metric
        is_triggered = False
        trigger_value = None
        
        for metric in matching_metrics:
            value = metric["value"]
            if compare_fn(value, threshold):
                is_triggered = True
                trigger_value = value
                break

        # State transitions
        current_status = rule["status"]
        
        if is_triggered and current_status != "firing":
            # Transition to FIRING
            self.db.update_alert_status(rule["alert_id"], "firing", trigger_value)
            alert_event = {
                "alert_id": rule["alert_id"],
                "alert_name": rule["alert_name"],
                "status": "firing",
                "value": trigger_value,
                "threshold": threshold,
                "condition": condition_str,
                "severity": rule["severity"],
                "timestamp": time.time(),
                "message": rule.get("message") or f"{metric_name} is {condition_str} {threshold} (current: {trigger_value})"
            }
            self._alert_log.append(alert_event)
            if len(self._alert_log) > 100:
                self._alert_log = self._alert_log[-100:]
            print(f"[Alerting] 🔥 FIRING: {rule['alert_name']} — {metric_name} = {trigger_value} {condition_str} {threshold}")

        elif not is_triggered and current_status == "firing":
            # Transition to RESOLVED
            self.db.update_alert_status(rule["alert_id"], "resolved", trigger_value)
            alert_event = {
                "alert_id": rule["alert_id"],
                "alert_name": rule["alert_name"],
                "status": "resolved",
                "value": trigger_value,
                "threshold": threshold,
                "condition": condition_str,
                "severity": rule["severity"],
                "timestamp": time.time(),
                "message": f"{metric_name} has recovered (current: {trigger_value})"
            }
            self._alert_log.append(alert_event)
            print(f"[Alerting] ✅ RESOLVED: {rule['alert_name']} — {metric_name} = {trigger_value}")

        elif current_status == "resolved":
            # Auto-transition resolved → ok
            self.db.update_alert_status(rule["alert_id"], "ok")

    def get_recent_alerts(self, limit: int = 50) -> List[Dict]:
        """Get recent alert events from the in-memory log."""
        return list(reversed(self._alert_log[-limit:]))

    @property
    def is_running(self):
        return self._running
