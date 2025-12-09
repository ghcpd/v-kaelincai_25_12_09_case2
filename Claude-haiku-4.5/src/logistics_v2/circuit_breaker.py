"""
Circuit breaker for fault tolerance
"""

from enum import Enum
from typing import Optional
import time
from dataclasses import dataclass


class CircuitState(Enum):
    CLOSED = "CLOSED"        # Normal operation
    OPEN = "OPEN"            # Failing; reject requests
    HALF_OPEN = "HALF_OPEN"  # Testing recovery


@dataclass
class CircuitBreakerMetrics:
    """Circuit breaker state metrics"""
    state: CircuitState
    error_count: int = 0
    success_count: int = 0
    last_failure_time: Optional[float] = None
    last_state_change_time: float = 0.0

    def error_rate(self) -> float:
        total = self.error_count + self.success_count
        if total == 0:
            return 0.0
        return self.error_count / total


class CircuitBreaker:
    """
    Circuit breaker pattern implementation.

    States:
    - CLOSED: Normal operation; track error rate
    - OPEN: Too many failures; fast-fail new requests
    - HALF_OPEN: Wait period elapsed; test recovery with next request
    """

    def __init__(
        self,
        failure_threshold_rate: float = 0.5,
        failure_count_window: int = 10,
        recovery_timeout_seconds: int = 10,
    ):
        self.failure_threshold_rate = failure_threshold_rate
        self.failure_count_window = failure_count_window
        self.recovery_timeout_seconds = recovery_timeout_seconds
        self.metrics = CircuitBreakerMetrics(
            state=CircuitState.CLOSED,
            last_state_change_time=time.time(),
        )

    def record_success(self) -> None:
        """Record successful request"""
        self.metrics.success_count += 1
        if self.metrics.state == CircuitState.HALF_OPEN:
            self._transition_to(CircuitState.CLOSED)
        elif self.metrics.state == CircuitState.CLOSED:
            # Check threshold even on success
            self._check_threshold()

    def record_failure(self) -> None:
        """Record failed request; check for state transition"""
        self.metrics.error_count += 1
        self.metrics.last_failure_time = time.time()

        if self.metrics.state == CircuitState.CLOSED:
            # Check if threshold exceeded
            self._check_threshold()

        elif self.metrics.state == CircuitState.HALF_OPEN:
            # Failure while testing recovery
            self._transition_to(CircuitState.OPEN)

    def _check_threshold(self) -> None:
        """Check if error rate exceeds threshold"""
        total = self.metrics.error_count + self.metrics.success_count
        if total >= self.failure_count_window:
            error_rate = self.metrics.error_count / total
            if error_rate > self.failure_threshold_rate:
                self._transition_to(CircuitState.OPEN)

    def is_available(self) -> bool:
        """Check if circuit allows requests"""
        if self.metrics.state == CircuitState.CLOSED or self.metrics.state == CircuitState.HALF_OPEN:
            return True

        # OPEN: check if recovery timeout elapsed
        if self.metrics.state == CircuitState.OPEN:
            now = time.time()
            if now - self.metrics.last_state_change_time > self.recovery_timeout_seconds:
                self._transition_to(CircuitState.HALF_OPEN)
                return True

        return False

    def _transition_to(self, new_state: CircuitState) -> None:
        """Transition to new state and reset metrics"""
        self.metrics.state = new_state
        self.metrics.error_count = 0
        self.metrics.success_count = 0
        self.metrics.last_state_change_time = time.time()

    def reset(self) -> None:
        """Reset to CLOSED state"""
        self._transition_to(CircuitState.CLOSED)

    def get_state(self) -> CircuitState:
        """Get current state, checking for timeout-based transitions"""
        # Check if we need to transition from OPEN to HALF_OPEN
        if self.metrics.state == CircuitState.OPEN:
            now = time.time()
            if now - self.metrics.last_state_change_time > self.recovery_timeout_seconds:
                self._transition_to(CircuitState.HALF_OPEN)
        return self.metrics.state
