"""
Test 2: Negative Weights (Bellman-Ford Path)
Target: Verify Bellman-Ford handles negative edges correctly
"""

import pytest
from logistics_v2.models import RouteRequest, Status, AlgorithmChoice


def test_negative_weights_bellman_ford(route_handler, negative_weight_graph_path):
    """Negative weights: Bellman-Ford should be selected and find optimal path"""
    request = RouteRequest(
        request_id="test-negative-weights-001",
        graph_path=negative_weight_graph_path,
        start_node="A",
        end_node="B",
        timeout_ms=5000,
        algorithm_hint=AlgorithmChoice.AUTO,
    )

    response = route_handler.handle(request)

    # Assertions
    assert response.status == Status.SUCCESS, f"Expected SUCCESS, got {response.status}"
    assert response.has_negative_edges == True, "Should detect negative edges"
    assert response.algorithm_used == "bellman_ford", f"Expected bellman_ford, got {response.algorithm_used}"
    
    # Path should be optimal despite negative edge
    expected_path = ["A", "C", "D", "F", "B"]
    assert response.path == expected_path, f"Expected {expected_path}, got {response.path}"
    assert abs(response.total_cost - 1.0) < 0.01, f"Expected cost 1.0, got {response.total_cost}"

    print(f"✓ Negative weights test passed: path={response.path}, cost={response.total_cost}, algo=bellman_ford")


def test_dijkstra_rejected_on_negative_weights(route_handler, negative_weight_graph_path):
    """User specifies Dijkstra but graph has negative weights; should either:
    a) Reject with error (precondition), or
    b) Switch to Bellman-Ford
    
    Current implementation uses algorithm_hint as preference but auto-selects; verify.
    """
    request = RouteRequest(
        request_id="test-dijkstra-negative-001",
        graph_path=negative_weight_graph_path,
        start_node="A",
        end_node="B",
        timeout_ms=5000,
        algorithm_hint=AlgorithmChoice.DIJKSTRA,  # User explicitly requests Dijkstra
    )

    response = route_handler.handle(request)

    # Handler should override with Bellman-Ford or reject
    # Current implementation: algorithm selection is auto (ignores hint if negative edges present)
    # So we expect Bellman-Ford to be used automatically
    if response.status == Status.SUCCESS:
        assert response.algorithm_used == "bellman_ford", \
            "Should auto-switch to Bellman-Ford for negative weights"
    else:
        # Alternative: reject with error
        assert "negative" in response.error_message.lower() or response.status == Status.ERROR_INTERNAL

    print(f"✓ Dijkstra rejection test passed: status={response.status}, algo={response.algorithm_used}")
