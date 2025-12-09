# Greenfield Replacement — Appointment Service

This document summarizes findings from the legacy scan, describes the new design (greenfield), and includes testing, migration, and acceptance criteria. It is focused on an appointment booking scenario and maps lifecycle/initiation → success/failure with crash points and suggested mitigations.

## 1) Missing data / Assumptions

- Missing real production logs, error stack traces, traffic patterns (requests/sec), and occurrence rate of faults. 
- No DB snapshots or schema were available — assumed relational/NoSQL could be used in prod. For tests we used in-memory storage.
- No SLAs or SLOs were provided for latency, retry budgets, or concurrency.

Assumptions:
- The legacy system example showed algorithmic errors in routing; the appointment scenario uses an outbound dependency (calendar & notification) and should handle distributed failure modes.

## 2) Collection checklist (recommended)

- Codebase: repository checkout, package versions, dependency graph.
- Logs: structured logs from services (correlate by request/appointment id).
- Traffic: request traces, per-endpoint QPS, error rates.
- DB snapshots: schema + data for booking state, idempotency store, outbox tables.
- Monitoring: metrics (latency, retries, failures), distributed tracing.
- Test artifacts: failing test logs, test cases that reproduce failure.

## 3) Background reconstruction (legacy)

- Business context: appointment booking (user requests to book time slots). External dependencies: calendar provider and notification service.
- Core flow: reserve appointment idempotently → create remote calendar entry → confirm locally → send notification → succeed. Failure modes include remote transient failures and notification failures requiring compensation.

Uncertainties:
- Concurrency patterns (are requests de-duplicated at edge or only by idempotency key?).
- Persistent storage design (we used in-memory for this POC).

## 4) Current-state scan & root-cause analysis

Category | Symptom | Likely Root Cause | Evidence / Needed Evidence
---|---:|---|---
Functionality | Wrong shortest path chosen | Use of Dijkstra on negative-edge graph + prematurely finalizing nodes | `routing.py` code comments and `KNOWN_ISSUE.md` + tests in `issue_project`
Reliability | Missing idempotency & compensation in legacy flow (simulated risk) | No transactional outbox or saga patterns | test scenarios and `routing` example; missing logs/trace for partial failures
Performance | No rate limiting / backpressure | No circuit breaker or timeout policy present | no existing timeout handling in sample code; tests reveal blocking retries
Security | No sensitive data masking in logs | Not present — e.g., request IDs and payloads printed raw in legacy code | source inspection shows prints without masks
Maintainability | Tight coupling to synchronous downstream calls | No abstractions for pluggable adapters or testing harness | tests are brittle and legacy algorithm is intentionally flawed

High-priority issues with hypotheses & validation:
- Hypothesis: negative-edge graphs are processed by Dijkstra and produce incorrect results.
  - Validation: use a negative-weight fixture (`data/graph_negative_weight.json`) — run tests to verify discrepancy. Fix options: reject graph with negatives or switch to Bellman-Ford.

## 5) New system design (Greenfield replacement)

Requirements:
- Correctness: deterministic idempotent bookings; support for compensation if outbound steps fail.
- Reliability: retries + exponential backoff, timeouts, circuit breaker on downstreams.
- Observability: structured logs (request_id, appointment_id), metrics for retries, failures, success rate.
- Testing: deterministic integration tests to validate crash points.

High-level architecture & decomposition

- API gate / Ingress (HTTP) —> Orchestrator / Booking service —> Adapter layer → Calendar provider & Notification provider
- Components: Idempotency store, Outbox/Saga engine, Circuit-breaker per downstream, Retry/backoff strategy, Structured logging + tracing

ASCII Diagram

    [Client] ---> [API/Ingress] ---> [Booking Orchestrator]
                                    |---> [Calendar Adapter] (circuit, timeout)
                                    |---> [Notification Adapter] (outbox with retry)
                                    |---> [Idempotency Store]

Data flow (create appointment)

1. Client -> Booking Orchestrator (idempotency key present)
2. Orchestrator reserves appointment in idempotency store
3. Orchestrator calls Calendar adapter (retry/backoff). On success marks CONFIRMED.
4. Orchestrator adds outbound notification to transactional outbox and attempts delivery (retry); on repeated failure triggers a compensation workflow (cancel calendar event and update state).

Interfaces & schema (simplified):

AppointmentRequest:
{
  "request_id": "uuid",
  "idempotency_key": "string (<=64 chars)",
  "user_id": "string",
  "start": "ISO8601",
  "end": "ISO8601",
  "payload": {"optional": "json"}
}

AppointmentRecord (DB):
{
  "appointment_id": "uuid",
  "idempotency_key": "string",
  "user_id": "string",
  "start": "ISO8601",
  "end": "ISO8601",
  "status": "PENDING|CONFIRMED|CANCELLED",
  "created_at": "ts",
  "last_updated": "ts"
}

Validation constraints:
- idempotency_key: ASCII, [1..64], unique per request flow
- start/end: ISO8601, start < end

Reliability strategies
- Idempotency: reserve at entry and return early on repeated requests
- Retries: exponential backoff with limit and overall timeout per operation
- Circuit breaker: per-adapter CB with sliding window and failure threshold
- Compensation: if downstream notification fails after retries, cancel remote calendar event via compensation and mark appointment CANCELLED
- Outbox: transactional outbox / outbox table to ensure reliable fan-out

Migration and parallel-run plan

- Shadow run: instrument the new service (`/v2/appointments`) and run in shadow mode alongside legacy system; collect differences (heads-up: migrations may need data backfills for idempotency/outbox).
- Read/write cutover: 1) start with reads only to validate responses match legacy for a subset of traffic, 2) dual-write mode (new service writes primary-candidate state and store outbox, legacy still accepts writes), 3) switch new service to primary and gradually turn off legacy.
- Backfill: scan legacy bookings and populate idempotency/outbox table for missing entries.
- Rollback: Use dual-write pattern and retain a reconciliation/audit job that compares states and can backfill or re-route live traffic back to legacy in case of incident.

## 6) Tests & Acceptance — Derived Integration Tests

We provide at least these repeatable tests (implemented under `tests/` and `run_scenarios.py`):

1) Healthy path
  - Preconditions: calendar & notification succeed quickly
  - Steps: call create -> confirm local stored appointment
  - Expected outcome: appointment CONFIRMED, calendar entry present, notification delivered
  - Observability: structured logs show appointment_id, request_id, 0 retries

2) Idempotency
  - Preconditions: same idempotency_key, second request sent after first completes
  - Steps: call create twice
  - Expected outcome: both requests return same appointment_id; no duplicate calendar entries
  - Observability: logs: "idempotent hit on reserve" and single calendar create metric

3) Retry + Backoff (transient failure)
  - Preconditions: calendar fails once, then ok
  - Steps: call create with behavior set to fail-first
  - Expected outcome: booking succeeds after retry; calendar attempts >= 2
  - Observability: metrics for retries; latency p50/p95 increased accordingly

4) Notification failure → Compensation (Saga/outbox)
  - Preconditions: notifications consistently fail
  - Steps: call create
  - Expected outcome: booking is CANCELLED due to compensation; calendar cancel called as best-effort
  - Observability: events in outbox, logs show compensation and `CANCELLED` state

5) Circuit-breaker / Timeout
  - Preconditions: calendar repeatedly fails
  - Steps: multiple failing requests until circuit trips
  - Expected outcome: later calls fail fast (circuit open) with clear error
  - Observability: metrics show failure burst, then open circuit logs

Acceptance criteria (sample / measurable):
- Healthy path: 95% success for baseline synthetic tests; 100% deterministic in unit/integration tests
- Retries: global operation timeout <= 1500ms (configurable)
- Circuit break: trips after N failures (configurable), fails fast with error message

## 7) Observability & Logging schema

- All logs must include: request_id (uuid), appointment_id (uuid), idempotency_key, user_id (pseudonymized where sensitive), step (reserve/calendar/notify/cancel), outcome
- Mask sensitive fields (e.g. phone numbers) with `"<masked>"` in logs

Example log:

  INFO|received create_appointment|{"request_id":"...","idempotency_key":"X"}

## 8) One-click test harness

- `run_scenarios.py` reads `data/test_data.json`, runs the flows through the in-memory implementation, and writes `results/results_post.json` containing per-case results and a summary (success/failed counts, attempt counts).

Run it:

    python run_scenarios.py

Then check `results/results_post.json` and `logs/` for structured logs.

## 9) Limitations & Next steps

- This POC uses in-memory stores and simple mocks; production requires durable storage, transactional outbox, and real adapters.
- Add tracing (OpenTelemetry), metrics export (Prometheus), and production-ready backoff/retry libraries.
- Expand tests to include concurrency stress tests and long-running reconciliation tests.

---

Artifacts: `src/`, `mocks/`, `data/`, `tests/`, `run_scenarios.py`, `run_tests.sh`, `setup.sh`, `README.md`.
