Compare Report - Replacement vs Legacy

Summary:
- Legacy: Single-process routing module with a known algorithmic bug (Dijkstra used on negative-weight graph). Poor validation and limited observability.
- Replacement (this project): Appointment-oriented microservice prototype demonstrating patterns: idempotency, transactional outbox, retry/backoff, circuit breaker, compensation (saga), and structured logging.

Correctness & Safety:
- Idempotent creates prevent duplicate appointments on retries.
- Outbox ensures reliable delivery to downstream systems even if notification fails.
- Circuit breaker and compensation limit blast radius and enforce graceful degradation.

Performance:
- Prototype uses in-memory DB for simplicity; in production replace with durable DB and background workers.

Rollout Guidance:
1. Deploy replacement services alongside legacy for shadow traffic and compare outcomes.
2. Begin with read-only shadow: replicate requests and compare results.
3. Enable write-forwarding (dual-write) with reconciliation to detect divergence.
4. Gradual cutover by user cohort, monitor aggregated_metrics.json for success rates and retry counts.

Metrics to monitor:
- success_rate >= 99%
- average retries per message <= 0.5
- circuit_open_count == 0 (except during test scenarios)

Notes:
This repository is a design and integration test harness; adapt storage, authentication, and network boundaries before production.
