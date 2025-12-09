"""
Input validation for route requests
"""

from .models import RouteRequest, AlgorithmChoice
from .exceptions import GraphValidationError
import os


def validate_route_request(request: RouteRequest) -> None:
    """
    Validate route request schema and preconditions.

    Raises:
        GraphValidationError: If any validation fails
    """
    # Validate request_id
    if not request.request_id or len(request.request_id) == 0:
        raise GraphValidationError("request_id must be non-empty")
    if len(request.request_id) > 64:
        raise GraphValidationError("request_id must be ≤64 characters")

    # Validate node IDs
    if not request.start_node or len(request.start_node) == 0:
        raise GraphValidationError("start_node must be non-empty")
    if not request.end_node or len(request.end_node) == 0:
        raise GraphValidationError("end_node must be non-empty")
    if len(request.start_node) > 255:
        raise GraphValidationError("start_node must be ≤255 characters")
    if len(request.end_node) > 255:
        raise GraphValidationError("end_node must be ≤255 characters")

    if request.start_node == request.end_node:
        raise GraphValidationError("start_node and end_node must be different")

    # Validate timeout_ms
    if request.timeout_ms < 100 or request.timeout_ms > 30000:
        raise GraphValidationError(
            f"timeout_ms must be in range [100, 30000], got {request.timeout_ms}"
        )

    # Validate graph_path
    if not request.graph_path or len(request.graph_path) == 0:
        raise GraphValidationError("graph_path must be non-empty")
    if not os.path.exists(request.graph_path):
        raise GraphValidationError(f"graph_path does not exist: {request.graph_path}")

    # Validate algorithm_hint
    if request.algorithm_hint not in AlgorithmChoice:
        raise GraphValidationError(
            f"algorithm_hint must be one of {[a.value for a in AlgorithmChoice]}"
        )
