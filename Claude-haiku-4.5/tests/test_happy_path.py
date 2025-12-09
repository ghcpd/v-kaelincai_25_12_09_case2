"""
Test 1: Happy Path (Small Graph, Positive Weights)
Target: Verify correct algorithm selection + path computation
"""

import pytest
from logistics_v2.models import RouteRequest, Status, AlgorithmChoice


def test_happy_path_small_positive(route_handler, small_positive_graph_path):
    """Happy path: small positive-weight graph, Dijkstra expected"""
    request = RouteRequest(
        request_id="test-happy-path-001",
        graph_path=small_positive_graph_path,
        start_node="A",
        end_node="B",
        timeout_ms=5000,
        algorithm_hint=AlgorithmChoice.AUTO,
    )

    response = route_handler.handle(request)

    # Assertions
    assert response.status == Status.SUCCESS, f"Expected SUCCESS, got {response.status}"
    assert response.path == ["A", "C", "B"], f"Expected path [A, C, B], got {response.path}"
    assert abs(response.total_cost - 3.0) < 0.01, f"Expected cost 3.0, got {response.total_cost}"
    assert response.algorithm_used == "dijkstra", f"Expected dijkstra, got {response.algorithm_used}"
    assert response.computation_time_ms < 100, f"Expected <100ms, got {response.computation_time_ms}ms"
    assert response.idempotent_cache_hit == False, "First request should not be a cache hit"

    print(f"✓ Happy path test passed: path={response.path}, cost={response.total_cost}, time={response.computation_time_ms}ms")


def test_happy_path_idempotency_cache(route_handler, small_positive_graph_path):
    """Idempotency: same request returns cached result"""
    request = RouteRequest(
        request_id="test-idempotency-001",
        graph_path=small_positive_graph_path,
        start_node="A",
        end_node="B",
        timeout_ms=5000,
    )

    # First request
    response1 = route_handler.handle(request)
    assert response1.status == Status.SUCCESS
    assert response1.idempotent_cache_hit == False
    time1 = response1.computation_time_ms

    # Second request (same parameters)
    request2 = RouteRequest(
        request_id="test-idempotency-002",
        graph_path=small_positive_graph_path,
        start_node="A",
        end_node="B",
        timeout_ms=5000,
    )
    response2 = route_handler.handle(request2)
    assert response2.status == Status.SUCCESS
    assert response2.idempotent_cache_hit == True, "Second request should be a cache hit"
    assert response2.path == response1.path, "Cached result should match original"
    assert abs(response2.total_cost - response1.total_cost) < 0.01
    time2 = response2.computation_time_ms

    # Cache should be faster
    assert time2 <= time1, f"Cache hit ({time2}ms) should be ≤ original ({time1}ms)"

    # Avoid division by zero in ultra-fast cached responses
    speedup = float('inf') if time2 == 0 else time1 / time2
    print(f"✓ Idempotency test passed: cache_hit={response2.idempotent_cache_hit}, speedup={speedup:.1f}x")
