"""
Test 3: Unreachable Destination (No Path)
Target: No path exists; return clean error
"""

import pytest
from logistics_v2.models import RouteRequest, Status


def test_unreachable_destination(route_handler, disconnected_graph_path):
    """Two disconnected components; no path from A to D"""
    request = RouteRequest(
        request_id="test-no-path-001",
        graph_path=disconnected_graph_path,
        start_node="A",
        end_node="D",
        timeout_ms=5000,
    )

    response = route_handler.handle(request)

    # Assertions
    assert response.status == Status.ERROR_NO_PATH, f"Expected ERROR_NO_PATH, got {response.status}"
    assert response.error_code is not None
    assert response.retry_eligible == False, "No path is not retryable"
    assert response.path is None, "Path should be None on error"
    assert response.total_cost is None, "Cost should be None on error"

    print(f"✓ Unreachable destination test passed: error_code={response.error_code}, retry_eligible={response.retry_eligible}")


def test_invalid_source_node(route_handler, small_positive_graph_path):
    """Request source node not in graph"""
    request = RouteRequest(
        request_id="test-invalid-source-001",
        graph_path=small_positive_graph_path,
        start_node="Z",  # Not in graph
        end_node="B",
        timeout_ms=5000,
    )

    response = route_handler.handle(request)

    # Should return error (either NO_PATH or INTERNAL)
    assert response.status in [Status.ERROR_NO_PATH, Status.ERROR_INTERNAL]
    assert response.path is None

    print(f"✓ Invalid source node test passed: status={response.status}")
