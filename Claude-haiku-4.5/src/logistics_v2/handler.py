"""
Main request handler with full lifecycle management
"""

import time
import random
from typing import Optional
from .models import RouteRequest, RouteResponse, Status, AlgorithmChoice
from .graph import Graph
from .routing import dijkstra_shortest_path, bellman_ford_shortest_path
from .algorithm import AlgorithmSelector
from .validator import validate_route_request
from .cache import IdempotencyCache
from .circuit_breaker import CircuitBreaker, CircuitState
from .logger import logger
from .exceptions import (
    LogisticsException,
    GraphValidationError,
    NegativeWeightDetected,
    NegativeCycleDetected,
    NoPathFound,
)


class RouteHandler:
    """Handle route computation requests with full resilience"""

    def __init__(
        self,
        max_retries: int = 5,
        initial_backoff_ms: int = 100,
        cache_ttl_seconds: int = 3600,
    ):
        self.max_retries = max_retries
        self.initial_backoff_ms = initial_backoff_ms
        self.cache = IdempotencyCache(ttl_seconds=cache_ttl_seconds)
        self.circuit_breaker = CircuitBreaker(
            failure_threshold_rate=0.5,
            failure_count_window=10,
            recovery_timeout_seconds=10,
        )

    def handle(self, request: RouteRequest) -> RouteResponse:
        """
        Process route request with full lifecycle:
        1. Validation
        2. Circuit breaker check
        3. Idempotency cache check
        4. Graph loading
        5. Algorithm selection
        6. Route computation (with retry)
        7. Response creation
        """
        start_time = time.time()

        # 1. Validate request
        try:
            validate_route_request(request)
        except GraphValidationError as e:
            logger.request_validation_failed(request.request_id, str(e))
            self.circuit_breaker.record_failure()
            return RouteResponse(
                request_id=request.request_id,
                status=Status.ERROR_INVALID_INPUT,
                error_code="INVALID_INPUT",
                error_message=str(e),
                retry_eligible=False,
                computation_time_ms=self._elapsed_ms(start_time),
            )

        logger.route_computation_started(
            request.request_id, request.start_node, request.end_node,
            request.graph_path, request.timeout_ms
        )

        # 2. Check circuit breaker
        if not self.circuit_breaker.is_available():
            logger.circuit_breaker_state_changed(
                request.request_id,
                "?", self.circuit_breaker.get_state().value
            )
            self.circuit_breaker.record_failure()
            return RouteResponse(
                request_id=request.request_id,
                status=Status.ERROR_CIRCUIT_OPEN,
                error_code="CIRCUIT_OPEN",
                error_message="Circuit breaker is OPEN; service temporarily unavailable",
                retry_eligible=True,
                retry_after_ms=self.initial_backoff_ms,
                computation_time_ms=self._elapsed_ms(start_time),
            )

        # 3. Check idempotency cache
        cache_result = self.cache.get(
            request.graph_path, request.start_node, request.end_node
        )
        if cache_result:
            logger.cache_hit(request.request_id, f"{request.graph_path}:{request.start_node}:{request.end_node}")
            # Parse cached JSON result and mark as cache hit
            import json
            cached_dict = json.loads(cache_result)
            response = RouteResponse(
                request_id=request.request_id,
                status=Status(cached_dict["status"]),
                path=cached_dict.get("path"),
                total_cost=cached_dict.get("total_cost"),
                algorithm_used=cached_dict.get("algorithm_used"),
                has_negative_edges=cached_dict.get("has_negative_edges", False),
                idempotent_cache_hit=True,
                computation_time_ms=self._elapsed_ms(start_time),
            )
            self.circuit_breaker.record_success()
            return response

        logger.cache_miss(request.request_id, f"{request.graph_path}:{request.start_node}:{request.end_node}")

        # 4. Load graph
        try:
            graph = Graph.from_json_file(request.graph_path)
            graph.validate()
            logger.graph_loaded(
                request.request_id,
                graph.node_count(), graph.edge_count(),
                graph.has_negative_edges()
            )
        except (GraphValidationError, Exception) as e:
            logger.error_occurred(
                request.request_id,
                "GRAPH_LOAD_FAILED",
                str(e),
                retry_eligible=False
            )
            self.circuit_breaker.record_failure()
            return RouteResponse(
                request_id=request.request_id,
                status=Status.ERROR_INVALID_INPUT,
                error_code="GRAPH_LOAD_FAILED",
                error_message=f"Failed to load graph: {e}",
                retry_eligible=False,
                computation_time_ms=self._elapsed_ms(start_time),
            )

        # 5. Select algorithm
        selector = AlgorithmSelector()
        algorithm = selector.select(graph)
        if request.algorithm_hint != AlgorithmChoice.AUTO:
            algorithm = request.algorithm_hint.value

        reason = selector.explain(algorithm, graph)
        logger.algorithm_selected(request.request_id, algorithm, reason)

        # 6. Compute route with retry
        response = self._compute_with_retry(
            request, graph, algorithm, start_time
        )

        # Cache successful results
        if response.status == Status.SUCCESS:
            self.cache.put(
                request.graph_path,
                request.start_node,
                request.end_node,
                response.to_json()
            )

        # Update circuit breaker
        if response.status == Status.SUCCESS:
            self.circuit_breaker.record_success()
        else:
            self.circuit_breaker.record_failure()

        logger.route_computation_completed(
            request.request_id, response.status.value, response.computation_time_ms
        )

        return response

    def _compute_with_retry(
        self,
        request: RouteRequest,
        graph: Graph,
        algorithm: str,
        start_time: float,
    ) -> RouteResponse:
        """Compute route with exponential backoff retry"""
        last_error: Optional[RouteResponse] = None

        for attempt in range(self.max_retries):
            try:
                response = self._compute_once(
                    request, graph, algorithm, start_time
                )
                return response
            except (NegativeWeightDetected, NegativeCycleDetected, NoPathFound) as e:
                # Non-retryable errors
                logger.error_occurred(
                    request.request_id,
                    e.__class__.__name__,
                    str(e),
                    retry_eligible=False
                )
                return RouteResponse(
                    request_id=request.request_id,
                    status=Status.ERROR_NO_PATH if isinstance(e, NoPathFound) else Status.ERROR_INTERNAL,
                    error_code=e.__class__.__name__,
                    error_message=str(e),
                    retry_eligible=isinstance(e, NoPathFound) is False,
                    computation_time_ms=self._elapsed_ms(start_time),
                )
            except Exception as e:
                # Internal/transient errors: retry
                logger.error_occurred(
                    request.request_id,
                    "INTERNAL_ERROR",
                    str(e),
                    retry_eligible=True
                )
                last_error = RouteResponse(
                    request_id=request.request_id,
                    status=Status.ERROR_INTERNAL,
                    error_code="INTERNAL_ERROR",
                    error_message=str(e),
                    retry_eligible=True,
                    computation_time_ms=self._elapsed_ms(start_time),
                )

                if attempt < self.max_retries - 1:
                    backoff_ms = self.initial_backoff_ms * (2 ** attempt)
                    jitter_ms = random.randint(0, backoff_ms // 2)
                    sleep_ms = backoff_ms + jitter_ms
                    logger.retry_attempt(
                        request.request_id,
                        attempt + 1,
                        sleep_ms,
                        str(e)
                    )
                    time.sleep(sleep_ms / 1000.0)

        return last_error or RouteResponse(
            request_id=request.request_id,
            status=Status.ERROR_INTERNAL,
            error_code="MAX_RETRIES_EXCEEDED",
            error_message="Max retries exceeded",
            retry_eligible=True,
            computation_time_ms=self._elapsed_ms(start_time),
        )

    def _compute_once(
        self,
        request: RouteRequest,
        graph: Graph,
        algorithm: str,
        start_time: float,
    ) -> RouteResponse:
        """Single computation attempt"""
        logger.algorithm_execution_started(
            request.request_id,
            request.start_node,
            request.end_node,
            algorithm
        )

        algo_start = time.time()

        if algorithm == "dijkstra":
            path, cost = dijkstra_shortest_path(
                graph, request.start_node, request.end_node,
                timeout_ms=request.timeout_ms
            )
        else:  # bellman_ford
            path, cost = bellman_ford_shortest_path(
                graph, request.start_node, request.end_node,
                timeout_ms=request.timeout_ms
            )

        algo_elapsed_ms = (time.time() - algo_start) * 1000

        logger.algorithm_execution_completed(
            request.request_id,
            algo_elapsed_ms,
            "SUCCESS"
        )

        return RouteResponse(
            request_id=request.request_id,
            status=Status.SUCCESS,
            path=path,
            total_cost=cost,
            algorithm_used=algorithm,
            computation_time_ms=self._elapsed_ms(start_time),
            has_negative_edges=graph.has_negative_edges(),
            idempotent_cache_hit=False,
        )

    @staticmethod
    def _elapsed_ms(start_time: float) -> float:
        return (time.time() - start_time) * 1000
