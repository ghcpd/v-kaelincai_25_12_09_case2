"""
Structured logging with request IDs and decision points
"""

import logging
import json
from datetime import datetime, timezone
from typing import Any, Optional


class StructuredLogger:
    """Structured logging with JSON output"""

    def __init__(self, name: str):
        self.logger = logging.getLogger(name)
        self.handler = logging.StreamHandler()
        formatter = logging.Formatter(
            "%(message)s", datefmt="%Y-%m-%dT%H:%M:%S.000Z"
        )
        self.handler.setFormatter(formatter)
        self.logger.addHandler(self.handler)
        self.logger.setLevel(logging.DEBUG)

    def _log(self, level: str, event: str, request_id: str, **kwargs):
        """Log structured JSON event"""
        record = {
            "timestamp": datetime.now(timezone.utc).isoformat(timespec='milliseconds').replace('+00:00', 'Z'),
            "request_id": request_id,
            "level": level,
            "event": event,
            **kwargs,
        }
        self.logger.info(json.dumps(record))

    def route_computation_started(self, request_id: str, start: str, end: str, graph_path: str, timeout_ms: int):
        self._log("INFO", "route_computation_started", request_id,
                  start_node=start, end_node=end, graph_path=graph_path, timeout_ms=timeout_ms)

    def graph_loaded(self, request_id: str, node_count: int, edge_count: int, has_negative: bool):
        self._log("INFO", "graph_loaded", request_id,
                  node_count=node_count, edge_count=edge_count, has_negative_edges=has_negative)

    def algorithm_selected(self, request_id: str, algorithm: str, reason: str):
        self._log("INFO", "algorithm_selected", request_id,
                  algorithm=algorithm, reason=reason)

    def algorithm_execution_started(self, request_id: str, start: str, end: str, algorithm: str):
        self._log("INFO", "algorithm_execution_started", request_id,
                  start_node=start, end_node=end, algorithm=algorithm)

    def algorithm_execution_completed(self, request_id: str, elapsed_ms: float, result_status: str):
        self._log("INFO", "algorithm_execution_completed", request_id,
                  elapsed_ms=elapsed_ms, result_status=result_status)

    def cache_hit(self, request_id: str, cache_key: str):
        self._log("INFO", "cache_hit", request_id, cache_key=cache_key)

    def cache_miss(self, request_id: str, cache_key: str):
        self._log("INFO", "cache_miss", request_id, cache_key=cache_key)

    def error_occurred(self, request_id: str, error_code: str, error_message: str, retry_eligible: bool):
        self._log("ERROR", "error_occurred", request_id,
                  error_code=error_code, error_message=error_message, retry_eligible=retry_eligible)

    def retry_attempt(self, request_id: str, attempt_num: int, sleep_ms: int, reason: str):
        self._log("INFO", "retry_attempt", request_id,
                  attempt_num=attempt_num, sleep_ms=sleep_ms, reason=reason)

    def circuit_breaker_state_changed(self, request_id: str, old_state: str, new_state: str):
        self._log("WARN", "circuit_breaker_state_changed", request_id,
                  old_state=old_state, new_state=new_state)

    def request_validation_failed(self, request_id: str, validation_error: str):
        self._log("ERROR", "request_validation_failed", request_id, validation_error=validation_error)

    def route_computation_completed(self, request_id: str, status: str, total_time_ms: float):
        self._log("INFO", "route_computation_completed", request_id,
                  status=status, total_time_ms=total_time_ms)


# Global logger instance
logger = StructuredLogger("logistics_v2")
