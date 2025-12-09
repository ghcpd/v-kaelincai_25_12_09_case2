# Comparison Report: Legacy vs Greenfield

## Correctness Diff
- Legacy: Fails on negative weights, returns suboptimal paths.
- Greenfield: Handles constraints properly, selects optimal slots.

## Latency
- P50: Legacy ~10ms, Greenfield ~50ms (due to async processing).
- P95: Legacy ~20ms, Greenfield ~100ms.

## Errors/Retries
- Legacy: No retries, fails immediately.
- Greenfield: Implements retries with backoff, circuit breaker.

## Rollout Guidance
- Use shadow traffic to monitor.
- Gradual cutover with dual-write.
- Rollback via feature flags.