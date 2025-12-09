"""
Test 4: Input Validation
Target: Malformed requests rejected before execution
"""

import pytest
from logistics_v2.models import RouteRequest, Status, AlgorithmChoice
import tempfile
import os


def test_invalid_input_same_source_destination(route_handler, small_positive_graph_path):
    """Source == Destination; validation should reject"""
    request = RouteRequest(
        request_id="test-validation-001",
        graph_path=small_positive_graph_path,
        start_node="A",
        end_node="A",  # Same as start
        timeout_ms=5000,
    )

    response = route_handler.handle(request)

    assert response.status == Status.ERROR_INVALID_INPUT
    assert response.retry_eligible == False
    assert response.computation_time_ms < 10, "Validation should be fast"

    print(f"✓ Validation test (same start/end) passed: status={response.status}")


def test_invalid_timeout_ms_too_small(route_handler, small_positive_graph_path):
    """timeout_ms < 100 should be rejected"""
    request = RouteRequest(
        request_id="test-validation-002",
        graph_path=small_positive_graph_path,
        start_node="A",
        end_node="B",
        timeout_ms=50,  # Below minimum
    )

    response = route_handler.handle(request)

    assert response.status == Status.ERROR_INVALID_INPUT
    assert response.retry_eligible == False

    print(f"✓ Validation test (timeout too small) passed: status={response.status}")


def test_invalid_timeout_ms_too_large(route_handler, small_positive_graph_path):
    """timeout_ms > 30000 should be rejected"""
    request = RouteRequest(
        request_id="test-validation-003",
        graph_path=small_positive_graph_path,
        start_node="A",
        end_node="B",
        timeout_ms=40000,  # Above maximum
    )

    response = route_handler.handle(request)

    assert response.status == Status.ERROR_INVALID_INPUT

    print(f"✓ Validation test (timeout too large) passed: status={response.status}")


def test_invalid_graph_path_not_exists(route_handler):
    """Graph file does not exist"""
    request = RouteRequest(
        request_id="test-validation-004",
        graph_path="/nonexistent/path/graph.json",
        start_node="A",
        end_node="B",
        timeout_ms=5000,
    )

    response = route_handler.handle(request)

    assert response.status == Status.ERROR_INVALID_INPUT
    assert response.retry_eligible == False

    print(f"✓ Validation test (graph not found) passed: status={response.status}")


def test_empty_node_id(route_handler, small_positive_graph_path):
    """Empty start_node should be rejected"""
    request = RouteRequest(
        request_id="test-validation-005",
        graph_path=small_positive_graph_path,
        start_node="",  # Empty
        end_node="B",
        timeout_ms=5000,
    )

    response = route_handler.handle(request)

    assert response.status == Status.ERROR_INVALID_INPUT

    print(f"✓ Validation test (empty node) passed: status={response.status}")
