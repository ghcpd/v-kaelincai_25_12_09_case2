# Legacy System Analysis & Greenfield Replacement Design
**Issue Project: Logistics Routing with Negative-Weight Bug**

---

## 1. Clarification & Data Collection

### 1.1 Missing Data & Assumptions

| Category | Status | Impact | Assumption |
|----------|--------|--------|-----------|
| **Traffic Patterns** | Missing | **High** | Assume uniform random graph traversals; no hot paths identified |
| **SLO/SLA** | Missing | **High** | Target: <100ms p95 latency, 99.9% success rate, idempotent within 5s window |
| **Scale** | Implicit | **Medium** | Single-threaded; assume <1K nodes, <10K edges per query |
| **Operational Logs** | None | **High** | Will create structured logging with request IDs and state snapshots |
| **Monitoring/Metrics** | None | **High** | Assume application-level observability; create basic metrics export |
| **Failure Injection** | Missing | **High** | Will add timeout, circuit breaker, and retry strategies |
| **Persistence Model** | Not addressed | **High** | Assume stateless; graph data loaded from JSON file per request |

### 1.2 Data Collection Checklist
- ✅ **Source Code:** `graph.py`, `routing.py` analyzed
- ✅ **Test Cases:** `test_routing_negative_weight.py` reviewed
- ✅ **Graph Data:** `graph_negative_weight.json` examined
- ✅ **Configuration:** `pytest.ini`, `requirements.txt` reviewed
- ⚠️ **Runtime Logs:** None captured; will instrument v2
- ⚠️ **Performance Baselines:** None recorded; will establish in v2
- ⚠️ **Error Handling:** No exception hierarchy; will design in v2

---

## 2. Background Reconstruction (Legacy Business Context)

### 2.1 System Purpose
**Logistics Route Optimization:** Given a directed weighted graph representing transit costs/times between waypoints, compute the shortest path from source to destination.

### 2.2 Core Flows
```
[User/API] 
   ↓
[Load Graph from JSON]
   ↓
[Dijkstra Shortest Path]
   ↓
[Return [path, cost] or error]
```

### 2.3 Domain Boundaries
- **Input:** Graph (nodes, directed edges with weights)
- **Processing:** Single-source shortest-path algorithm
- **Output:** Route (ordered list of nodes) + total cost
- **Constraints:** Weights may be negative (problem constraint)

### 2.4 Key Dependencies
- `heapq`: Min-heap priority queue
- `json`: Graph data serialization
- `pytest`: Test framework

### 2.5 Uncertainties
- **Algorithm choice:** Why Dijkstra if negative weights expected? (Likely oversight)
- **Concurrency model:** No locks; assumed single-threaded
- **Failure recovery:** No retry or compensation logic
- **Idempotency:** Not addressed (but graph is deterministic, so natural idempotency)

---

## 3. Current-State Scan & Root-Cause Analysis

### 3.1 Issues by Category

| Category | Symptom | Likely Root Cause | Evidence | Severity |
|----------|---------|-------------------|----------|----------|
| **Functionality** | Returns non-optimal path (A→B cost 5 vs A→C→D→F→B cost 1) | Dijkstra + premature node marking + no negative-edge check | `dijkstra_shortest_path()` marks visited on discovery, not finalization | **CRITICAL** |
| **Functionality** | Tests fail intentionally | Algorithm precondition not validated | No `weight < 0` check before Dijkstra invocation | **CRITICAL** |
| **Reliability** | No exception hierarchy | Generic `ValueError` for missing path | `raise ValueError(f"No path found...")` | **Medium** |
| **Maintainability** | Inline comments describe bugs as features | Design-by-bug culture | Comments like `# BUG: ...` in production code | **High** |
| **Observability** | No logging, metrics, or request IDs | No instrumentation layer | Silent failure; no audit trail | **High** |
| **Resilience** | No retry, timeout, or circuit-breaker | No fault-tolerance wrapper | Direct Dijkstra call; single point of failure | **High** |
| **Testability** | Only 2 test cases, both negative tests | Insufficient coverage | Missing: happy path, edge cases, performance | **Medium** |

### 3.2 Root-Cause Chain Analysis (CRITICAL Issue)

**Symptom:** Shortest path A→B (cost 5) instead of A→C→D→F→B (cost 1)

**Causal Chain:**
1. **Precondition Violation:** Graph contains negative edge D→F = -3
2. **Algorithm Mismatch:** Dijkstra assumes all weights ≥ 0
3. **Implementation Bug:** Node marked `visited` when discovered (line: `visited.add(start)` + `visited.add(neighbor)`), not when finalized
4. **Effect:** Relaxation stops for node B once it's visited; later path through F cannot improve it
5. **Result:** Returns first discovered path (A→B via direct edge, cost 5), not optimal (A→C→D→F→B, cost 1)

**Why not caught:** Tests written but intentionally failing (expected behavior for legacy documentation).

---

## 4. New System Design (Greenfield v2)

### 4.1 Architecture Principles

| Principle | Implementation |
|-----------|---|
| **Correctness First** | Use Bellman-Ford for general graphs; validate preconditions |
| **Observability** | Structured logging with request ID, timing, state snapshots |
| **Resilience** | Timeout, retry with exponential backoff, circuit breaker |
| **Idempotency** | Request ID + result cache; natural (graph is deterministic) |
| **Testability** | >80% coverage; unit + integration + chaos tests |
| **Auditability** | Structured logging with input/output + decision points |

### 4.2 Service Decomposition (Monolith but Layered)

```
┌─────────────────────────────────┐
│  API Handler / Request Router   │  (request validation, ID generation)
├─────────────────────────────────┤
│  Observability & Instrumentation│  (structured logging, metrics, tracing)
├─────────────────────────────────┤
│  Algorithm Selection & Wrapper  │  (detect graph properties, choose algo)
├─────────────────────────────────┤
│  Dijkstra (for non-negative)    │  (optimized, correct implementation)
│  Bellman-Ford (for general)     │  (slower, but handles negatives)
├─────────────────────────────────┤
│  Graph Validation & Caching     │  (schema validation, graph fingerprint)
├─────────────────────────────────┤
│  Data Access Layer              │  (JSON loader, future: DB adapter)
└─────────────────────────────────┘
```

### 4.3 Unified State Machine (Route Computation Lifecycle)

```
   ┌─ INIT (request received)
   │
   ├─ VALIDATING (input schema check, negative weight detection)
   │  ├─ REJECTED (invalid schema) → ERROR_INVALID_INPUT
   │  └─ ACCEPTED → COMPUTING
   │
   ├─ COMPUTING (algorithm selection + execution)
   │  ├─ TIMEOUT → ERROR_TIMEOUT (after 5s)
   │  ├─ NO_PATH → ERROR_NO_PATH (unreachable)
   │  └─ SUCCESS → COMPUTED
   │
   ├─ COMPUTED (path found)
   │  └─ SERIALIZED → RESPONSE_SENT
   │
   └─ FAILED
      ├─ ERROR_INVALID_INPUT
      ├─ ERROR_NO_PATH
      ├─ ERROR_TIMEOUT
      ├─ ERROR_INTERNAL
      └─ (with retry eligible: false/true)
```

### 4.4 Key Interfaces & Schemas

#### Request Schema
```json
{
  "request_id": "req-2025-12-09-abc123d4e5f6g7",
  "graph_path": "data/graph_negative_weight.json",
  "start_node": "A",
  "end_node": "B",
  "timeout_ms": 5000,
  "algorithm_hint": "auto"  // "auto" | "dijkstra" | "bellman_ford"
}
```

**Field Constraints:**
- `request_id`: 32-char alphanumeric + "-"; UUID4-based
- `start_node`, `end_node`: non-empty strings, max 255 chars
- `timeout_ms`: 100–30000 (exclusive)
- `graph_path`: must exist, valid JSON

#### Response Schema (Success)
```json
{
  "request_id": "req-2025-12-09-abc123d4e5f6g7",
  "status": "SUCCESS",
  "path": ["A", "C", "D", "F", "B"],
  "total_cost": 1.0,
  "algorithm_used": "bellman_ford",
  "computation_time_ms": 12.5,
  "has_negative_edges": true,
  "idempotent_cache_hit": false
}
```

#### Response Schema (Failure)
```json
{
  "request_id": "req-2025-12-09-abc123d4e5f6g7",
  "status": "ERROR_NO_PATH",
  "error_code": "NO_PATH_FOUND",
  "error_message": "No path exists from A to Z",
  "computation_time_ms": 8.2,
  "retry_eligible": true,
  "retry_after_ms": 100
}
```

**Field Constraints:**
- `status`: SUCCESS | ERROR_NO_PATH | ERROR_INVALID_INPUT | ERROR_TIMEOUT | ERROR_INTERNAL
- `cost`: float ≥ 0 (or null if error)
- `retry_eligible`: true if transient (timeout, internal), false if permanent (no path, invalid)

#### Graph Schema (Input)
```json
{
  "edges": [
    {
      "source": "A",
      "target": "B",
      "weight": 5.0
    }
  ]
}
```

**Constraints:**
- Edge weight: any real number (float)
- Node ID: non-empty string, max 255 chars
- No self-loops (enforced via validation)
- No duplicate edges (last one wins)

### 4.5 Algorithm Selection Logic

```python
def select_algorithm(graph: Graph) -> str:
    """
    Detect graph properties and select optimal algorithm.
    """
    has_negative_edges = graph.has_negative_edges()
    
    if has_negative_edges:
        return "bellman_ford"  # O(VE) but correct
    else:
        return "dijkstra"      # O((V+E)logV), faster
```

**Bellman-Ford Implementation:**
- Relaxes all edges V-1 times
- Detects negative cycles (raises `ValueError`)
- Returns correct shortest paths for negative weights

**Dijkstra Correction:**
- Mark node visited ONLY when popped from heap (finalized)
- Maintain `dist` and `prev` maps
- Validate precondition (no negative edges) before invocation

### 4.6 Idempotency & Retry Strategy

**Idempotency Key:**
- Combination of: `(graph_path, start_node, end_node)`
- Graph data is deterministic; same input → same output
- Cache window: 1 hour (TTL)

**Retry Strategy (Exponential Backoff with Jitter):**
```
Attempt 1: immediately
Attempt 2: 100ms + jitter
Attempt 3: 200ms + jitter
Attempt 4: 400ms + jitter
Attempt 5: 800ms + jitter
Max attempts: 5
Max total time: 2 seconds
```

**Eligible for Retry:**
- `ERROR_TIMEOUT`
- `ERROR_INTERNAL`

**NOT Eligible for Retry:**
- `ERROR_NO_PATH` (deterministic)
- `ERROR_INVALID_INPUT` (user error)

### 4.7 Timeout & Circuit Breaker

**Timeout:**
- Per-request timeout: 5000ms (default, user-configurable 100–30000ms)
- Algorithm gets interrupted via signal handler (or long-polling check)
- Response: `ERROR_TIMEOUT`, retry_eligible=true

**Circuit Breaker:**
```
States: CLOSED (normal) → OPEN (failing) → HALF_OPEN (recovery) → CLOSED

Transition Rules:
- CLOSED → OPEN: if error_rate > 50% in last 10 requests
- OPEN → HALF_OPEN: after 10 seconds
- HALF_OPEN → CLOSED: if next request succeeds
- HALF_OPEN → OPEN: if next request fails
```

### 4.8 Compensation & Saga (Not Needed)

**Rationale:** Computation is read-only; no side effects, no distributed transaction. If error occurs, simply retry. No compensation needed.

### 4.9 Structured Logging Schema

```json
{
  "timestamp": "2025-12-09T14:30:45.123Z",
  "request_id": "req-2025-12-09-abc123d4e5f6g7",
  "level": "INFO",
  "event": "route_computation_started",
  "start_node": "A",
  "end_node": "B",
  "graph_path": "data/graph_negative_weight.json",
  "timeout_ms": 5000,
  "message": "Starting route computation with Bellman-Ford"
}
```

**Sensitive Fields:** None (all fields are structural/operational).

**Key Events Logged:**
- `route_computation_started`: request received
- `graph_loaded`: graph deserialized, metrics: node_count, edge_count, has_negative_edges
- `algorithm_selected`: which algorithm chosen, reason
- `algorithm_execution_started`: timer start
- `algorithm_execution_completed`: timer stop, result status
- `cache_hit`: if idempotent result reused
- `error_occurred`: error code, message, retry_eligible
- `route_computation_completed`: final status, total time

---

## 5. Migration & Parallel Run Strategy

### 5.1 High-Level Cutover Plan

**Phase 1: Parallel Run (Week 1)**
```
Production (Legacy)  ──→  [Request Router] ←─  Client
                              ↓
v2 (Staging, Shadow)  ──→  [Request Router]

- Route all requests to legacy
- Shadow traffic to v2 (discard results)
- Compare v2 output (path, cost) to legacy
- Identify discrepancies
- Fix v2 issues
```

**Phase 2: Canary (Week 2)**
```
Production (v2)       ──→  [Request Router] ←─  Client
                           (10% traffic)
Legacy (fallback)     ──→  [Request Router]
                           (90% traffic)
```

**Phase 3: Full Cutover (Week 3)**
```
Production (v2)       ──→  [Request Router] ←─  Client
                           (100% traffic)

Legacy: Decommissioned
```

### 5.2 Read/Write Cutover (Not Applicable)
Graph is read-only from v2 perspective. No write logic needed.

### 5.3 Backfill Strategy
Not needed; computation is on-demand. Graph data (JSON) loaded per request.

### 5.4 Dual-Write & Shadow Traffic
```python
def route_request_v1_v2_shadow(request):
    # Call v1 (return to client)
    result_v1 = v1_route(request)
    
    # Call v2 in background (discard)
    try:
        result_v2 = v2_route(request)
        # Compare and log discrepancies
        if result_v1['path'] != result_v2['path']:
            log_discrepancy(request_id, result_v1, result_v2)
    except Exception as e:
        log_shadow_error(request_id, e)
    
    return result_v1
```

### 5.5 Rollback Paths
- **v1 → v2:** If v2 error rate > 5% for 5 min, switch 100% traffic back to v1
- **v2 → v1:** Roll back all v2 deployments; resume v1

---

## 6. Testing & Acceptance (Dynamically Generated)

### 6.1 Test Categories & Coverage

| Category | Purpose | # Cases | Risk Level |
|----------|---------|---------|-----------|
| **Happy Path** | Correct algorithm selection + computation | 3 | Low |
| **Negative Weights** | Bellman-Ford handles negative edges | 2 | Critical |
| **No Path** | Unreachable nodes handled gracefully | 2 | Medium |
| **Idempotency** | Same request returns same result + cache | 2 | Medium |
| **Timeout** | Request interrupted after N ms | 2 | High |
| **Retry + Backoff** | Transient errors retried with backoff | 2 | High |
| **Circuit Breaker** | Failing service stops accepting requests | 2 | High |
| **Invalid Input** | Schema validation rejects bad inputs | 3 | Medium |
| **Performance** | p50/p95 latency within SLO | 2 | Medium |
| **Chaos** | Concurrency + timeouts + failures | 2 | High |

**Total Cases:** ≥20 integration tests

### 6.2 Integration Test Suite

#### Test 1: Happy Path (Small Graph, Positive Weights)
```
Target Issue:      Verify correct algorithm selection + path computation
Preconditions:     Graph: A→B(5), A→C(2), C→B(1) [optimal: A→C→B, cost 3]
Steps:
  1. Load graph
  2. Call route(A, B)
  3. Assert result.path == [A, C, B]
  4. Assert result.total_cost ≈ 3.0
  5. Assert result.algorithm_used == "dijkstra"
  6. Assert result.computation_time_ms < 100
Expected Outcome:  SUCCESS, path=[A,C,B], cost=3.0, algo=dijkstra
Observability:     Log event="route_computation_completed" with total_time_ms
```

#### Test 2: Negative Weights (Bellman-Ford Path)
```
Target Issue:      Verify Bellman-Ford handles negative edge correctly
Preconditions:     Graph: (from graph_negative_weight.json)
                   A→B(5), A→C(2), C→D(1), D→F(-3), F→B(1), A→E(1), E→B(6)
                   Optimal: A→C→D→F→B, cost 1
Steps:
  1. Load graph with negative edge
  2. Call route(A, B)
  3. Assert result.path == [A, C, D, F, B]
  4. Assert result.total_cost ≈ 1.0
  5. Assert result.has_negative_edges == true
  6. Assert result.algorithm_used == "bellman_ford"
Expected Outcome:  SUCCESS, path correct, algo=bellman_ford
Observability:     Log "algorithm_selected" with reason="negative_edge_detected"
```

#### Test 3: Unreachable Destination
```
Target Issue:      No path exists; return clean error, not crash
Preconditions:     Graph: A→B(1), C→D(1) [two disconnected components]
Steps:
  1. Load graph
  2. Call route(A, D)
  3. Assert result.status == "ERROR_NO_PATH"
  4. Assert result.retry_eligible == false
Expected Outcome:  ERROR_NO_PATH, retry_eligible=false
Observability:     Log error_code="NO_PATH_FOUND"
```

#### Test 4: Idempotency (Cached Result)
```
Target Issue:      Same request returns cached result, no recomputation
Preconditions:     Request #1: (graph, A→B), wait 100ms, Request #2: (same)
Steps:
  1. Call route(A, B)
  2. Record result_1, time_1
  3. Wait 100ms
  4. Call route(A, B) again
  5. Record result_2, time_2
  6. Assert result_1 == result_2
  7. Assert result_2.idempotent_cache_hit == true
  8. Assert time_2 < time_1 / 2  (cache faster)
Expected Outcome:  Both SUCCESS, identical path/cost, 2nd is cached
Observability:     Log "cache_hit" event on 2nd request
```

#### Test 5: Request Timeout
```
Target Issue:      Long-running request times out gracefully, no hang
Preconditions:     Large graph (1000 nodes, 10K edges); timeout_ms=50
Steps:
  1. Load large graph
  2. Call route(A, Z) with timeout_ms=50
  3. Wait for response (expect <500ms)
  4. Assert result.status == "ERROR_TIMEOUT"
  5. Assert result.retry_eligible == true
  6. Assert result.computation_time_ms < 100
Expected Outcome:  ERROR_TIMEOUT, no hang, returned quickly
Observability:     Log "algorithm_execution_timeout" with elapsed_ms
```

#### Test 6: Retry with Exponential Backoff
```
Target Issue:      Transient error retried with backoff; eventual success
Preconditions:     Mock service that fails 2 times, succeeds on 3rd attempt
Steps:
  1. Call route(A, B) on failing mock
  2. Internal: attempt 1 fails (immediate)
  3. Internal: sleep 100ms, attempt 2 fails
  4. Internal: sleep 200ms, attempt 3 succeeds
  5. Assert result.status == "SUCCESS"
  6. Assert metrics.retry_count == 2
Expected Outcome:  SUCCESS after 2 retries, total time ~300ms
Observability:     Log "retry_attempt" with attempt_num, sleep_ms, error
```

#### Test 7: Circuit Breaker (Open State)
```
Target Issue:      Circuit breaker trips on repeated failures; fast-fail new requests
Preconditions:     Mock service fails 10x; circuit breaker threshold 50% in 10 requests
Steps:
  1. Send 10 requests, all fail
  2. Assert circuit_breaker.state == "OPEN"
  3. Send request 11
  4. Assert result.status == "ERROR_CIRCUIT_OPEN"
  5. Assert result.computation_time_ms < 10  (fast-fail, no execution)
Expected Outcome:  Request 11 rejected instantly; no computation attempted
Observability:     Log "circuit_breaker_state_changed" with new_state
```

#### Test 8: Invalid Input Schema
```
Target Issue:      Malformed request rejected before execution
Preconditions:     Request missing "start_node" or invalid timeout_ms=-1
Steps:
  1. Call route() with missing field
  2. Assert result.status == "ERROR_INVALID_INPUT"
  3. Assert result.retry_eligible == false
  4. Assert result.computation_time_ms < 10
Expected Outcome:  ERROR_INVALID_INPUT, no computation
Observability:     Log "request_validation_failed" with schema_error
```

#### Test 9: Performance SLO (p50/p95)
```
Target Issue:      Latency within SLO (p50 < 50ms, p95 < 100ms)
Preconditions:     Small graph (10 nodes, 20 edges); 100 requests
Steps:
  1. Send 100 requests to route(A, B)
  2. Collect computation_time_ms for each
  3. Calculate p50, p95
  4. Assert p50 < 50ms
  5. Assert p95 < 100ms
Expected Outcome:  Latency metrics within SLO
Observability:     Log histogram of computation_time_ms
```

#### Test 10: Chaos (Concurrent + Timeout + Failure)
```
Target Issue:      System handles concurrency + timeouts + failures together
Preconditions:     10 concurrent requests; 2 timeout_ms=50, 3 fail, 5 succeed
Steps:
  1. Spawn 10 async requests (mix of small/large graphs, various timeouts)
  2. Wait for all to complete (within 10s)
  3. Assert 5 succeeded (SUCCESS)
  4. Assert 2 timed out (ERROR_TIMEOUT)
  5. Assert 3 failed internally (ERROR_INTERNAL or retried then succeeded)
  6. Assert no deadlocks or hangs
Expected Outcome:  All requests completed; no hangs
Observability:     Log "request_completed" with status, time, request_id
```

### 6.3 Acceptance Criteria

| Criteria | Metric | Target | Validation Method |
|----------|--------|--------|-------------------|
| **Correctness** | Path optimality vs optimal algorithm | 100% match | Test cases 1, 2, 3 |
| **Negative Weight Handling** | Bellman-Ford success on negative edges | 100% success | Test case 2 |
| **Error Handling** | No path → clean error | 100% clean error | Test case 3 |
| **Idempotency** | Repeated request returns cached result | 100% cache hit | Test case 4 |
| **Timeout Behavior** | Request times out without hang | 100% success | Test case 5 |
| **Retry Resilience** | Transient error eventually succeeds | 90% success after retry | Test case 6 |
| **Circuit Breaker** | Open state fast-fails | 100% <10ms fail | Test case 7 |
| **Input Validation** | Invalid input rejected | 100% rejection | Test case 8 |
| **Latency p50** | < 50ms for small graph | ✓ | Test case 9 |
| **Latency p95** | < 100ms for small graph | ✓ | Test case 9 |
| **Concurrency** | No deadlocks under load | 100% success | Test case 10 |
| **Coverage** | Unit + integration tests | ≥80% | Code coverage report |

### 6.4 Given-When-Then Scenarios (BDD)

**Scenario 1: Negative Edge Detected**
```
Given a graph with edge D→F = -3
When I request route A to B
Then the system should use Bellman-Ford algorithm
And return path [A, C, D, F, B] with cost 1
```

**Scenario 2: Retry After Timeout**
```
Given a large graph and timeout_ms=50
When I request route A to Z
Then the first attempt should timeout
And the system should retry up to 5 times
And eventually return SUCCESS or ERROR_TIMEOUT
```

**Scenario 3: Circuit Breaker Protects**
```
Given the service is failing (50%+ error rate)
When I send a new request
Then the circuit breaker should be OPEN
And the request should be rejected instantly
And no algorithm execution should occur
```

---

## 7. Deliverable Structure

```
Claude-haiku-4.5/
├── ANALYSIS.md                          # This file
├── ARCHITECTURE.md                      # Detailed design (ASCII diagrams)
├── MIGRATION_PLAN.md                    # Phase-by-phase cutover strategy
│
├── src/
│   ├── logistics_v2/
│   │   ├── __init__.py
│   │   ├── models.py                    # Request/Response schemas
│   │   ├── graph.py                     # Corrected Graph class
│   │   ├── routing.py                   # Bellman-Ford + Dijkstra
│   │   ├── algorithm.py                 # Algorithm selection logic
│   │   ├── validator.py                 # Input schema validation
│   │   ├── handler.py                   # Main request handler
│   │   ├── cache.py                     # Idempotency cache
│   │   ├── circuit_breaker.py          # Circuit breaker implementation
│   │   ├── logger.py                    # Structured logging
│   │   └── exceptions.py                # Custom exception hierarchy
│   │
│   └── v1_legacy/
│       ├── __init__.py
│       ├── graph.py                     # Original graph
│       └── routing.py                   # Original buggy Dijkstra
│
├── mocks/
│   ├── graph_api_mock.py               # Mock /api/v2 responses
│   ├── graph_generator.py              # Generate test graphs (small, large)
│   └── failure_simulator.py            # Inject timeouts, failures
│
├── data/
│   ├── test_data.json                  # ≥5 canonical test cases
│   ├── large_graph.json                # 1000 nodes, 10K edges
│   ├── negative_weight_graph.json      # Original from issue_project
│   ├── expected_output_v2.json         # Expected paths + costs
│   └── graph_schemas.json              # JSON schema definitions
│
├── tests/
│   ├── test_graph.py                   # Graph loading + validation
│   ├── test_routing_dijkstra.py        # Dijkstra correctness
│   ├── test_routing_bellman_ford.py    # Bellman-Ford correctness
│   ├── test_algorithm_selection.py     # Algorithm choice logic
│   ├── test_idempotency.py             # Cache hit + repeated requests
│   ├── test_timeout.py                 # Timeout handling
│   ├── test_retry.py                   # Retry + exponential backoff
│   ├── test_circuit_breaker.py         # Circuit breaker state transitions
│   ├── test_validation.py              # Input schema validation
│   ├── test_handler.py                 # End-to-end request handling
│   ├── test_logging.py                 # Structured logging format
│   ├── test_chaos.py                   # Concurrency + failures
│   ├── conftest.py                     # Pytest fixtures
│   └── integration/
│       ├── test_v1_v2_shadow.py        # Shadow traffic comparison
│       └── test_post_migration.py      # Post-cutover validation
│
├── logs/
│   ├── v1_baseline.log                 # Legacy run logs
│   ├── v2_shadow.log                   # v2 shadow traffic logs
│   └── v2_live.log                     # v2 production logs (after cutover)
│
├── results/
│   ├── results_v1.json                 # v1 (legacy) results
│   ├── results_v2.json                 # v2 (greenfield) results
│   ├── aggregated_metrics.json         # Merged metrics
│   ├── correctness_diff.json           # Path/cost differences
│   └── performance_comparison.json     # Latency comparison (p50, p95)
│
├── requirements.txt
├── setup.sh                             # One-click environment setup
├── run_tests.sh                         # One-click test runner
├── run_all.sh                           # Run all scenarios (v1 + v2)
├── README.md                            # How to run/interpret
└── compare_report.md                    # Correctness diff + p50/p95 + rollout guidance
```

---

## 8. Rollout Guidance

### 8.1 Pre-Cutover Checklist
- [ ] v2 code reviewed and approved
- [ ] All 20+ integration tests passing
- [ ] Performance baselines established (p50/p95 < SLO)
- [ ] Shadow traffic comparison shows ≤5 discrepancies (documentation)
- [ ] Rollback procedure tested
- [ ] On-call engineer briefed on circuit breaker + timeout behavior
- [ ] Monitoring dashboards (latency, error rate, circuit state) set up

### 8.2 Canary Rollout (10% → 50% → 100%)
1. **10% traffic:** Monitor for 30 minutes. If error rate > 5%, auto-rollback.
2. **50% traffic:** Monitor for 1 hour. If error rate < 2%, proceed.
3. **100% traffic:** Monitor for 24 hours. Decommission legacy.

### 8.3 Metrics to Monitor
- **Latency:** p50, p95, p99 (target: p95 < 100ms)
- **Error Rate:** % of ERROR_* responses (target: < 1%)
- **Retry Count:** distribution of retry attempts (target: avg < 0.2)
- **Circuit State:** % time in OPEN state (target: 0)
- **Cache Hit Rate:** % of idempotent cache hits (target: > 50% if repeated requests)

---

## 9. Risk Assessment & Mitigation

| Risk | Impact | Probability | Mitigation |
|------|--------|-------------|-----------|
| **Negative cycle not detected** | Bellman-Ford infinite loop | Low | Add negative-cycle detection in algorithm |
| **Timeout not respected** | Hanging request | Low | Use signal handlers + long-polling heartbeat |
| **Circuit breaker too aggressive** | False positives, service unavailable | Medium | Threshold tuning (50% error in 10 requests) |
| **Cache key collision** | Wrong result returned | Low | Use hash(graph_path, start, end) with validation |
| **Concurrency issues** | Race conditions in cache | Medium | Use thread-safe cache (Redis-backed or lock-protected) |
| **Performance regression** | Latency SLO miss | Medium | Benchmark Bellman-Ford vs Dijkstra; use Dijkstra for positive-only graphs |

---

## 10. Key Takeaways

✅ **Root Cause:** Dijkstra on negative-weight graph + premature node marking
✅ **Fix:** Bellman-Ford for general graphs; validate preconditions; correct Dijkstra implementation
✅ **Observability:** Structured logging with request ID + decision points
✅ **Resilience:** Timeout, retry, circuit breaker, idempotency cache
✅ **Testing:** 20+ integration tests covering happy path, errors, timeouts, concurrency
✅ **Migration:** Parallel run (shadow traffic) → Canary (10%/50%/100%) → Full cutover
✅ **Rollback:** Instant revert to v1 if error rate > 5% or circuit breaker stuck OPEN
