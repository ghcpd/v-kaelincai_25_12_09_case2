# Greenfield Replacement Analysis and Design

This document captures the analysis, assumptions, missing data, current-state reconstruction, root-cause hypotheses, greenfield architecture, migration strategy, testing plan and acceptance criteria for replacing the legacy appointment system with a new service-oriented design.

1. Clarifications & Missing Data

1.1 Missing Data / Assumptions
- Production traffic patterns, request volumes, peak qps, and p50/p95 latency unknown. We assume low-to-moderate QPS (~10-100) for PoC.
- Database technology in legacy system unknown; assume we can migrate from relational store (Postgres) or similar.
- SLAs and SLOs not given; propose defaults (99.9% availability, p95 latency < 500ms for internal operations).
- Authentication/authorization model and PII requirements not specified. Assume OAuth 2.0 for API and PCI/PHI not present; sensitive fields must be masked.

1.2 Collection Checklist (Immediate)
- Codebase: Full app, libraries, infra-as-code
- Traffic: 7-day request logs (nb: traces, sampling)
- DB snapshots: production DB dump + valid schema + sample dataset
- Error logs: stack traces and correlated request IDs
- Monitoring: dashboards (CPU, mem, request latency, retry counters)
- External system contracts: calendar API schema & SLA
- Runbook: incident playbooks and on-call calendar

2. Background Reconstruction (Inferred)

2.1 Business Context & Core Flow
- Core business: schedule and confirm appointments via an external calendar system.
- Core flow: Client -> App API -> create appointment record -> send event to calendar -> update appointment to CONFIRMED
- Weaknesses inferred: insufficient idempotency, missing backpressure and retry controls, out-of-band updates causing eventual consistency surprises.

2.2 Boundaries & Dependencies
- Boundaries: HTTP API boundary, persistent datastore, ack/async boundary with external calendar provider.
- Dependencies: external calendar service, potentially a message bus, auth service, monitoring/alerting pipeline.

2.3 Uncertainties
- Whether external calendar supports idempotent event ingestion
- Transactionality expected across calendar + DB
- Whether bulk migration window allowed

3. Current-State Scan & Root-Cause Analysis

Category | Symptom | Likely Root Cause | Evidence / Needed Evidence
---|---|---|---
Functionality | Duplicate bookings; inconsistent status | Missing idempotency keys + race conditions between writes and external calls | Repro script, logs with repeated request IDs
Reliability | App fails on transient calendar errors causing PENDING states | No outbox/retry pattern; external calls executed synchronously | Stack traces showing failed calendar call; missing outbox table
Performance | High tail latency when calendar is slow | Blocking external calls inline | Correlated trace latency
Maintainability | Tight coupling & monolith; unclear separation | Single code path for sync/async; lack of clear interfaces | Code review evidence
Security | Sensitive info in logs | Unstructured logging, missing masking | Log sample
Cost | Inefficient synchronous retries and failed state | Backoff and circuit-breaker missing | Monitoring showing high CPU for retry storms

4. Hypothesis Chains & Validation Methods (High-priority)
- Symptom: PENDING states persist and never reconcile
  - Hypothesis: Outbox worker is not resilient and messages are not retried; events marked processed prematurely
  - Validation: Search outbox table for processed==0; reproduce test with failing calendar and observe attempts counter
  - Fix: Implement transactional outbox + retry with backoff and visibility; add dead-letter queue and reconciliation job

- Symptom: Duplicate bookings
  - Hypothesis: No idempotency key enforced at external calls and dedupe at DB level missing
  - Validation: Recreate flow with same client request repeated; inspect DB uniqueness constraints
  - Fix: Enforce request_id uniqueness and propagate idempotency key to calendar REST call

5. Greenfield Design (Target State)

5.1 Design Principles
- Small services with clear capability boundaries
- Persistent outbox for at-least-once delivery to external systems
- Idempotent APIs and operations
- Retries with exponential backoff and circuit-breaking
- Observability-first: each request flows with request_id, structured logs and metrics

5.2 Service Decomposition
- appointment-api (HTTP/REST): public surface, validation, auth
- appointment-core: orchestrates create/read, persists appointments & outbox
- connector-calendar: resilient client, idempotency headers, rate limiting
- reconciliation-service: scheduled job that reconciles failed outbox entries

5.3 Unified State Machine / SAGA
- States: CREATED -> PENDING -> CONFIRMED | CANCELLED | FAILED
- Saga: On create: persist local record + outbox event; outbox worker delivers to calendar; on success -> CONFIRMED; failures > threshold -> compensate (e.g., CANCEL / send failure notification)

5.4 Resiliency Patterns
- Idempotency: dedupe by request_id and idempotency-key header
- Retry/backoff: exponential with jitter (base 100ms, max 30s)
- Circuit breaker: opens on failure rate and short-circuits to fallback
- Compensation: Saga compensating action recorded in outbox

5.5 Interfaces & Schemas
- CreateAppointmentRequest
  - request_id: string (uuid), required
  - customer_id: string, required
  - start_time: ISO8601 required
  - duration_min: int, >0
  - title: string, <=255
  - idempotency_key: string, optional
- Appointment record (DB)
  - id: serial
  - request_id: string unique
  - payload: JSON
  - status: enum [CREATED,PENDING,CONFIRMED,FAILED]

6. Migration & Parallel Run

- Phase 1: Deploy new services shadowing traffic (read-only) and record diffs
- Phase 2: Dual-write to legacy and new system (with a feature flag) for comparison; use reconciliation to detect drift
- Phase 3: Backfill historical data into new store via idempotent import jobs and verify checksums
- Cutover: route 10% traffic to new system and ramp; monitor p50/p95 and error rates; rollback via traffic switch

7. Testing & Acceptance

7.1 Integration Test Cases (derived from risks)
- Test 1: Idempotent create - repeated identical requests result in single appointment record and single calendar event
- Test 2: Retry with backoff - transient calendar failures are retried until success
- Test 3: Timeout propagation & circuit-breaker - long calendar latency triggers circuit breaker and the API returns 503
- Test 4: Compensation - fatal downstream errors trigger compensation and no confirmed appointment remains
- Test 5: Reconciliation/audit - reconcile job ensures outbox drained and appointments reach final state

Each test shall assert logs/metrics presence for observability (request_id, retries, attempts)

7.2 Acceptance Criteria (sample)
- Given valid requests, when the calendar succeeds, then appointments are CONFIRMED within 30s (p95)
- Given transient failures, system retries and succeeds with at most 5 retries; success rate >99%
- SLA: 99.9% uptime for API; SLO: p95 response time < 500ms for synchronous endpoints

8. Deliverables & Run Instructions

- src/: integration runtime showing patterns (outbox, idempotency)
- mocks/: external connectors for tests
- tests/: pytest cases
- run_all.sh: bootstraps and runs tests

9. Next Steps
- Gather missing telemetry and production DB snapshots
- Identify legacy integration touchpoints and migration constraints
- Define rollout & rollback gates and run pilot on 5% of traffic

