"""
Test 6: Circuit Breaker
Target: Circuit breaker protects against cascading failures
"""

import pytest
from logistics_v2.models import RouteRequest, Status
from logistics_v2.handler import RouteHandler
from logistics_v2.circuit_breaker import CircuitBreaker, CircuitState
from unittest.mock import patch, MagicMock


def test_circuit_breaker_opens_on_failures():
    """Circuit breaker transitions to OPEN after threshold of failures"""
    cb = CircuitBreaker(
        failure_threshold_rate=0.5,  # 50% error rate triggers open
        failure_count_window=10,
        recovery_timeout_seconds=1,
    )

    # Simulate 6 failures out of 10 requests
    for _ in range(6):
        cb.record_failure()

    for _ in range(4):
        cb.record_success()

    # Should be OPEN
    assert cb.get_state() == CircuitState.OPEN
    assert not cb.is_available()

    print(f"✓ Circuit breaker opens on failures: state={cb.get_state()}")


def test_circuit_breaker_half_open_after_timeout():
    """Circuit breaker transitions to HALF_OPEN after recovery timeout"""
    import time

    cb = CircuitBreaker(
        failure_threshold_rate=0.5,
        failure_count_window=10,
        recovery_timeout_seconds=1,
    )

    # Open the circuit
    for _ in range(6):
        cb.record_failure()
    for _ in range(4):
        cb.record_success()

    assert cb.get_state() == CircuitState.OPEN

    # Wait for recovery timeout
    time.sleep(1.1)

    # Should allow a request (HALF_OPEN)
    assert cb.is_available()
    assert cb.get_state() == CircuitState.HALF_OPEN

    print(f"✓ Circuit breaker enters HALF_OPEN after timeout: state={cb.get_state()}")


def test_circuit_breaker_closes_on_success():
    """Circuit breaker returns to CLOSED after successful request in HALF_OPEN"""
    import time

    cb = CircuitBreaker(
        failure_threshold_rate=0.5,
        failure_count_window=10,
        recovery_timeout_seconds=1,
    )

    # Open the circuit
    for _ in range(6):
        cb.record_failure()
    for _ in range(4):
        cb.record_success()

    assert cb.get_state() == CircuitState.OPEN

    # Wait and allow recovery attempt
    time.sleep(1.1)
    assert cb.get_state() == CircuitState.HALF_OPEN

    # Success closes the circuit
    cb.record_success()
    assert cb.get_state() == CircuitState.CLOSED

    print(f"✓ Circuit breaker closes on HALF_OPEN success: state={cb.get_state()}")


def test_route_handler_circuit_breaker_rejects(small_positive_graph_path):
    """RouteHandler circuit breaker rejects requests when OPEN"""
    handler = RouteHandler(max_retries=1)

    # Manually open the circuit breaker
    handler.circuit_breaker.record_failure()
    handler.circuit_breaker.record_failure()
    handler.circuit_breaker.record_failure()
    handler.circuit_breaker.record_failure()
    handler.circuit_breaker.record_failure()
    handler.circuit_breaker.record_failure()
    for _ in range(4):
        handler.circuit_breaker.record_success()

    assert handler.circuit_breaker.get_state() == CircuitState.OPEN

    # Request should be rejected
    request = RouteRequest(
        request_id="test-cb-reject-001",
        graph_path=small_positive_graph_path,
        start_node="A",
        end_node="B",
        timeout_ms=5000,
    )

    response = handler.handle(request)

    assert response.status == Status.ERROR_CIRCUIT_OPEN
    assert response.retry_eligible == True
    assert response.computation_time_ms < 10, "Should reject instantly without computation"

    print(f"✓ Circuit breaker rejection test passed: status={response.status}")
