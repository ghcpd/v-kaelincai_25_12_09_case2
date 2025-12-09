Design & Analysis - Greenfield Appointment Replacement

1. Clarifications & Missing Data

1.1 Missing data / assumptions
- Real traffic profiles (QPS), peak concurrency, latency budgets.
- DB schema and retention requirements for appointments and events.
- Downstream integration contracts (notification, calendar, billing).
- Operational constraints: runbook, SRE playbooks, deployment platform (k8s, VMs).
- Security: auth (OAuth/JWT), PII handling and masking policies.

Assumptions:
- Low-to-medium QPS for initial rollout; can scale horizontally.
- Durable storage will be replaced by an RDBMS or key-value store in prod.
- Downstream systems offer idempotent endpoints or accept idempotency keys.

1.2 Collection checklist (for migration & incident analysis)
- Code: repository, tests, CI setup, dependency tree.
- Logs: structured logs (request_id, component, level, message, masked fields).
- Traces: distributed tracing (trace_id, span_id, duration, error tags).
- Metrics: success rate, retries, latency p50/p95, circuit-open count, queue length.
- DB snapshots: appointment table dump, outbox table state before/after migration.
- Traffic: sample requests/headers, rate/time-of-day distribution.
- Alerts & Runbooks: existing alert thresholds and incident response steps.

2. Background reconstruction (from repo assets)

- Legacy context: A minimal logistics routing module with an intentional bug where Dijkstra is run on a graph containing a negative-weight edge. Root cause: missing validation and wrong algorithm choice.
- Core flows: request → route computation → return path & cost (legacy). In replacement scenario we model appointment scheduling life-cycle: create → notify → confirm/cancel.
- Boundaries & dependencies: downstream notifications, calendar service, persistent storage (not present in prototype), monitoring stack (not present).

Uncertainties:
- What is the authoritative store in production? (RDBMS / NoSQL)
- SLAs for notifications (timeout / retry budget)
- Auth and tenancy model

3. Current-State Scan & Root-Cause Analysis

Table: Category | Symptom | Likely Root Cause | Evidence / Needed Evidence

- Functionality | Incorrect shortest path returned for graphs with negative edges | Using Dijkstra on graphs with negative weight + marking nodes visited prematurely | README & tests show negative-weight graph and tests failing

- Reliability | Message delivery can fail silently in naive app | No outbox/retry; no circuit breaker or backoff | No existing reliability mechanisms in legacy routing repo; replacement implements outbox

- Maintainability | Hard-coded algorithm choice and minimal validation | Missing input validation, brittle code comments | Small codebase; KNOWN_ISSUE explains fix ideas

- Observability | Limited structured logs & tracing | No standardized logging schema | Repo has minimal prints; replacement adds structured logs

High-priority issue example: Using Dijkstra where negative weights exist
- Hypothesis: input graph includes negative-weight edge; algorithm assumptions violated (non-negative edges) → Dijkstra yields suboptimal path
- Validation: run failing test graph (we did). Fix path: input validation rejecting negative edges or switch to Bellman-Ford. Root-cause chain: missing validation → wrong algorithm used → incorrect early node finalization → suboptimal path.

4. New System Design (Greenfield)

4.1 Target state & capability boundaries
- Lightweight scheduling service handling appointment lifecycle (create, notify, confirm, cancel).
- Durable storage for appointments and outbox (RDBMS table or K/V + append-only event store).
- Worker to deliver outbox messages with retry+backoff and circuit breaker.
- Reconciliation job for failed messages (audit + retry).
- External interfaces: REST API or gRPC endpoints; event emission on success.

4.2 Service decomposition
- API Gateway / Load Balancer (auth, routing)
- Appointment API (stateless app servers)
- Delivery Worker (outbox processor, idempotent sender)
- Notification Service (external)
- Monitoring/Alerting stack (metrics, tracing)
- Reconciliation Service (periodic replays)

4.3 State machine & failure strategies
- Appointment lifecycle: INIT → CREATED → NOTIFIED → CONFIRMED | CANCELLED
- Idempotency: client-provided idempotency_key for create operations
- Retry strategy: exponential backoff (base 100ms, factor 2, jitter), max_retries configurable
- Circuit breaker: open after N failed attempts across sliding window; auto-close after cooldown
- Compensation: if external notification fails and circuit remains open, create compensation event (CANCELLED) and emit audit event
- Outbox: transactional write of appointment + outbox record; worker reads outbox entries and marks sent after success

ASCII Architecture (simplified)

Client --> API --> App Servers --> [DB: Appointments + Outbox]
                              |
                              v
                       Delivery Worker --> Notification API

4.4 Key interfaces / Schemas
- Create Appointment (POST /appointments)
  Request JSON:
  {
    "idempotency_key": "str, optional, <=64",
    "user_id": "str, required",
    "time_slot": "ISO8601, required"
  }
  Response:
  {
    "appointment_id": "uuid",
    "state": "CREATED"
  }

- Outbox message schema (stored):
  {
    "id": uuid,
    "type": "appointment.created|appointment.cancelled",
    "payload": {...},
    "sent": bool,
    "retries": int,
    "last_error": "optional string"
  }

Validation constraints:
- idempotency_key: alphanumeric, max length 64
- time_slot: ISO8601; reject past times if required

4.5 Migration & Parallel Run
- Step 0: Add observability and metrics to legacy app (if possible).
- Step 1: Deploy replacement service in parallel; enable shadow traffic (read-only): for each incoming request, send to both systems and compare outputs in the shadow log.
- Step 2: Enable dual-write for non-destructive operations (writes to both systems) with reconciliation job comparing authoritative data.
- Step 3: Run canary: small % of real traffic goes to replacement (read & write). Monitor aggregated_metrics.json for success_rate and anomalies.
- Cutover: Once confidence high, flip traffic fully, keep legacy as fallback for some time (rollback path).

Rollback:
- Ensure dual-write allows redistributing authoritative data back to legacy if needed.
- Keep reconciliation scripts to move data from replacement DB to legacy until rollback window ends.

5. Testing & Acceptance (Dynamically Generated)

5.1 Integration tests (created in tests/):
- Healthy path
  Target issue: correctness of happy path and notification
  Preconditions: notifier succeeds
  Steps: create appointment -> deliver outbox
  Expected: outbox sent, appointment exists
  Observability: logs include request_id; metrics success True

- Idempotency test
  Preconditions: same idempotency_key used twice
  Steps: call create twice -> check DB
  Expected: only one appointment created
  Observability: outbox length == 1, logs show idempotency hit

- Retry/backoff test
  Preconditions: notifier fails N times then succeeds
  Steps: create appointment -> deliver_outbox
  Expected: eventual success, notifier.calls == N+1
  Observability: metrics include retries and backoff timing

- Timeout & circuit breaker test
  Preconditions: notifier times out repeatedly
  Steps: deliver until circuit opens
  Expected: circuit open, outbox message remains unsent, compensation created
  Observability: circuit_open event in logs, circuit_open_until timestamp

- Saga/outbox compensation
  Preconditions: create appointment then cancel before delivery
  Steps: create -> cancel -> deliver outbox
  Expected: both created and cancelled events delivered; appointment state CANCELLED
  Observability: both messages sent and audit log emitted

Each test writes a results/*.json file that the run_all.sh aggregates into results/aggregated_metrics.json.

Acceptance Criteria (SLOs):
- Given normal downstream behavior, 99% of notifications succeed within 3 attempts.
- Given transient downstream failures, automated retry recovers without duplication (idempotency preserved).
- Circuit break triggers within failure budget and opens for defined window; compensation applied if needed.
- Observability: every API operation has a request_id and trace_id; logs and metrics allow end-to-end audit.

6. Structured Logging Schema
- Fields: timestamp, level, request_id (uuid), trace_id (optional), component, message, event, masked_fields={...}
- Example log:
  {"ts":"2025-12-09T13:00:00Z","level":"INFO","request_id":"...","component":"appointments.api","msg":"Appointment created","appointment_id":"..."}
- Mask sensitive fields (PII) in middleware before logging.

7. One-click test fixture
- run_tests.bat / run_tests.sh: run pytest then aggregate per-test metrics into results/aggregated_metrics.json
- The aggregated JSON includes per-test success and key metrics: retries, notifier_calls, outbox_len

8. Next Steps & Recommendations
- Replace in-memory DB with durable storage (postgres) and implement transactional outbox atomically.
- Add authentication and authorization (JWT/OAuth) on API.
- Add distributed tracing (W3C Trace Context) and export to a tracing backend.
- Add more edge tests: clock skew (time_slot in past), concurrent creates with same idempotency key across nodes.
- Implement long-term reconciliation and alerting on divergence.

Appendix: where to find artifacts
- src/: example service (in-memory) with idempotency and outbox
- tests/: pytest integration tests that drive scenarios
- results/: per-test metrics and aggregated_metrics.json
- run_tests.sh / run_tests.bat: one-click test runner
- DESIGN.md: this document

