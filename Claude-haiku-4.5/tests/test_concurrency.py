"""
Test 7: Concurrent Requests (Chaos Testing)
Target: System handles concurrency without deadlocks
"""

import pytest
import threading
import time
from logistics_v2.models import RouteRequest, Status
from logistics_v2.handler import RouteHandler


def test_concurrent_requests(small_positive_graph_path, negative_weight_graph_path):
    """Send multiple concurrent requests; verify no deadlocks"""
    handler = RouteHandler(max_retries=3)

    results = []
    errors = []

    def send_request(graph_path, start, end, request_id):
        try:
            request = RouteRequest(
                request_id=request_id,
                graph_path=graph_path,
                start_node=start,
                end_node=end,
                timeout_ms=5000,
            )
            response = handler.handle(request)
            results.append((request_id, response.status))
        except Exception as e:
            errors.append((request_id, str(e)))

    # Spawn 20 concurrent requests
    threads = []
    for i in range(10):
        t = threading.Thread(
            target=send_request,
            args=(small_positive_graph_path, "A", "B", f"test-concurrent-pos-{i:02d}"),
        )
        threads.append(t)

    for i in range(10):
        t = threading.Thread(
            target=send_request,
            args=(negative_weight_graph_path, "A", "B", f"test-concurrent-neg-{i:02d}"),
        )
        threads.append(t)

    # Start all threads
    for t in threads:
        t.start()

    # Wait for all to complete (with timeout)
    for t in threads:
        t.join(timeout=10)

    # Verify all completed
    assert len(results) == 20, f"Expected 20 results, got {len(results)}"
    assert len(errors) == 0, f"Unexpected errors: {errors}"

    # Verify success
    success_count = sum(1 for _, status in results if status == Status.SUCCESS)
    assert success_count == 20, f"Expected 20 successes, got {success_count}"

    print(f"✓ Concurrent requests test passed: {success_count}/20 successful, no deadlocks")


def test_cache_thread_safety(small_positive_graph_path):
    """Test that cache is thread-safe under concurrent access"""
    import time
    handler = RouteHandler(max_retries=1)

    cache_hits = []
    cache_misses = []

    def access_cache(request_id, delay_ms=0):
        if delay_ms > 0:
            time.sleep(delay_ms / 1000.0)
        request = RouteRequest(
            request_id=request_id,
            graph_path=small_positive_graph_path,
            start_node="A",
            end_node="B",
            timeout_ms=5000,
        )
        response = handler.handle(request)
        if response.idempotent_cache_hit:
            cache_hits.append(request_id)
        else:
            cache_misses.append(request_id)

    # Concurrent cache accesses with staggered starts
    threads = []
    for i in range(10):
        # First thread has no delay; subsequent threads delay slightly
        # This ensures first thread completes and caches before others check
        delay = 10 if i > 0 else 0
        t = threading.Thread(target=access_cache, args=(f"test-cache-{i:02d}", delay))
        threads.append(t)

    for t in threads:
        t.start()

    for t in threads:
        t.join(timeout=10)

    # First request should be a miss, rest should be hits
    assert len(cache_misses) >= 1, "At least one cache miss expected"
    assert len(cache_hits) >= 1, "At least one cache hit expected"

    print(f"✓ Cache thread safety test passed: {len(cache_hits)} hits, {len(cache_misses)} misses")
