"""
Test 5: Performance SLO (p50/p95)
Target: Latency within acceptable range
"""

import pytest
import time
from statistics import median, quantiles
from logistics_v2.models import RouteRequest, Status


def test_performance_slo_small_graph(route_handler, small_positive_graph_path):
    """Run 100 requests on small graph; measure p50 and p95 latency"""
    times = []
    num_requests = 100

    for i in range(num_requests):
        request = RouteRequest(
            request_id=f"test-perf-{i:03d}",
            graph_path=small_positive_graph_path,
            start_node="A",
            end_node="B",
            timeout_ms=5000,
        )

        response = route_handler.handle(request)
        assert response.status == Status.SUCCESS
        times.append(response.computation_time_ms)

    times.sort()
    p50 = median(times)
    p95 = quantiles(times, n=20)[18] if len(times) > 20 else times[int(len(times) * 0.95)]

    print(f"\n📊 Performance Metrics:")
    print(f"  Min: {min(times):.2f}ms, Max: {max(times):.2f}ms")
    print(f"  p50: {p50:.2f}ms (target: <50ms)")
    print(f"  p95: {p95:.2f}ms (target: <100ms)")
    print(f"  Mean: {sum(times)/len(times):.2f}ms")

    # SLO assertions
    assert p50 < 50, f"p50 {p50:.2f}ms exceeds target 50ms"
    assert p95 < 100, f"p95 {p95:.2f}ms exceeds target 100ms"

    print(f"✓ Performance SLO test passed")


def test_cache_improves_latency(route_handler, small_positive_graph_path):
    """Verify that cache hits are significantly faster"""
    request = RouteRequest(
        request_id="test-perf-cache-1",
        graph_path=small_positive_graph_path,
        start_node="A",
        end_node="B",
        timeout_ms=5000,
    )

    # First request: not cached
    resp1 = route_handler.handle(request)
    time1 = resp1.computation_time_ms

    # Second request: should be cached
    request2 = RouteRequest(
        request_id="test-perf-cache-2",
        graph_path=small_positive_graph_path,
        start_node="A",
        end_node="B",
        timeout_ms=5000,
    )
    resp2 = route_handler.handle(request2)
    time2 = resp2.computation_time_ms

    assert resp2.idempotent_cache_hit == True
    assert time2 < time1, f"Cache hit ({time2}ms) should be faster than original ({time1}ms)"

    speedup = time1 / time2 if time2 > 0 else float('inf')
    print(f"\n📊 Cache Performance:")
    print(f"  Original: {time1:.2f}ms")
    print(f"  Cached:   {time2:.2f}ms")
    print(f"  Speedup:  {speedup:.1f}x")

    print(f"✓ Cache latency improvement test passed")
