"""
Data models for request/response schemas with validation
"""

from typing import Optional, List
from dataclasses import dataclass, asdict
from enum import Enum
import json


class Status(Enum):
    """Response status enumeration"""
    SUCCESS = "SUCCESS"
    ERROR_NO_PATH = "ERROR_NO_PATH"
    ERROR_INVALID_INPUT = "ERROR_INVALID_INPUT"
    ERROR_TIMEOUT = "ERROR_TIMEOUT"
    ERROR_INTERNAL = "ERROR_INTERNAL"
    ERROR_CIRCUIT_OPEN = "ERROR_CIRCUIT_OPEN"


class AlgorithmChoice(Enum):
    """Algorithm selection"""
    AUTO = "auto"
    DIJKSTRA = "dijkstra"
    BELLMAN_FORD = "bellman_ford"


@dataclass
class RouteRequest:
    """Route computation request"""
    request_id: str
    graph_path: str
    start_node: str
    end_node: str
    timeout_ms: int = 5000
    algorithm_hint: AlgorithmChoice = AlgorithmChoice.AUTO

    def to_dict(self):
        return {
            "request_id": self.request_id,
            "graph_path": self.graph_path,
            "start_node": self.start_node,
            "end_node": self.end_node,
            "timeout_ms": self.timeout_ms,
            "algorithm_hint": self.algorithm_hint.value,
        }


@dataclass
class RouteResponse:
    """Route computation response"""
    request_id: str
    status: Status
    path: Optional[List[str]] = None
    total_cost: Optional[float] = None
    algorithm_used: Optional[str] = None
    computation_time_ms: float = 0.0
    has_negative_edges: bool = False
    idempotent_cache_hit: bool = False
    error_code: Optional[str] = None
    error_message: Optional[str] = None
    retry_eligible: bool = False
    retry_after_ms: int = 0

    def to_dict(self):
        return {
            "request_id": self.request_id,
            "status": self.status.value,
            "path": self.path,
            "total_cost": self.total_cost,
            "algorithm_used": self.algorithm_used,
            "computation_time_ms": self.computation_time_ms,
            "has_negative_edges": self.has_negative_edges,
            "idempotent_cache_hit": self.idempotent_cache_hit,
            "error_code": self.error_code,
            "error_message": self.error_message,
            "retry_eligible": self.retry_eligible,
            "retry_after_ms": self.retry_after_ms,
        }

    def to_json(self):
        return json.dumps(self.to_dict(), indent=2)
