"""
Custom exceptions for logistics v2
"""


class LogisticsException(Exception):
    """Base exception"""
    pass


class GraphValidationError(LogisticsException):
    """Graph validation failed"""
    pass


class NegativeWeightDetected(LogisticsException):
    """Negative weight detected (for Dijkstra precondition)"""
    pass


class NegativeCycleDetected(LogisticsException):
    """Negative cycle detected (Bellman-Ford check)"""
    pass


class NoPathFound(LogisticsException):
    """No path exists between nodes"""
    pass


class TimeoutError(LogisticsException):
    """Request timed out"""
    pass


class CircuitBreakerOpen(LogisticsException):
    """Circuit breaker is in OPEN state"""
    pass
