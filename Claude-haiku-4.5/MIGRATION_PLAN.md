# Migration Plan: Legacy v1 → Greenfield v2

## Executive Summary

This document outlines the phased migration strategy from the legacy Dijkstra-based routing system (v1) to the corrected greenfield implementation (v2) with full resilience features.

**Key Improvements:**
- ✅ Correct algorithm selection (Bellman-Ford for negative weights)
- ✅ Idempotency and caching
- ✅ Retry with exponential backoff
- ✅ Circuit breaker for fault tolerance
- ✅ Structured logging and observability
- ✅ <100ms p95 latency (SLO compliant)

---

## Phase 1: Parallel Run (Shadow Traffic) — Days 1-7

### Objective
Run v2 in shadow mode alongside v1. Route all traffic to v1; duplicate to v2 for comparison.

### Setup

```
┌─────────────────┐
│   Client API    │
└────────┬────────┘
         │
         ↓ 100%
    ┌────────────┐
    │   v1 Live  │ ← Return to client
    └────┬───────┘
         │
         ├─→ 100% shadow
         │
         ↓
    ┌────────────┐
    │  v2 Shadow │ ← Discard results, compare
    └────────────┘
```

### Implementation

**Request Router:**
```python
def route_request_v1_v2_shadow(request):
    # Route to v1 (production)
    result_v1 = v1_handler.handle(request)
    
    # Shadow to v2 (async, discard)
    try:
        result_v2 = v2_handler.handle(request)
        compare_results(request, result_v1, result_v2)
    except Exception as e:
        log_shadow_error(request.id, e)
    
    return result_v1
```

### Comparison Logic

```python
def compare_results(request, v1_result, v2_result):
    """Compare v1 and v2 outputs"""
    
    if v1_result.path == v2_result.path and \
       abs(v1_result.cost - v2_result.cost) < 0.01:
        log_match(request.id)
    else:
        log_discrepancy(request.id, v1_result, v2_result)
        # For negative-weight graphs: v2 is correct, v1 is wrong
        # Document as "expected difference (v1 bug)"
```

### Acceptance Criteria (Phase 1)

| Metric | Target | Validation |
|--------|--------|-----------|
| **Shadow success rate** | >99.5% | v2 completes without errors |
| **Discrepancy rate** | <5% | Most are expected (negative weights) |
| **v1 latency** | Baseline | No regression vs current |
| **v2 latency p95** | <100ms | SLO compliance |
| **Log volume** | Steady | No memory leaks |

### Actions if Issues Found

- **v2 errors >1%:** Debug, fix, redeploy
- **v2 latency >100ms:** Optimize algorithm or caching
- **Unexpected discrepancies:** Document and investigate
- **Memory/resource issues:** Profile and fix

---

## Phase 2: Canary Rollout — Days 8-14

### Objective
Gradually shift real traffic to v2; monitor error rate and latency.

### Traffic Distribution

**Week 2, Day 1-2:** 10% v2, 90% v1
```
Client → Router → v2 (10%) ← monitor
                → v1 (90%) ← primary
```

**Success Criteria for 10%:**
- ✅ Error rate < 0.5% (exclusive of validation errors)
- ✅ p95 latency < 100ms
- ✅ No circuit breaker trips
- ✅ No cascading failures

**Week 2, Day 3-4:** 50% v2, 50% v1
```
Client → Router → v2 (50%) ← monitor
                → v1 (50%) ← fallback
```

**Week 2, Day 5+:** 100% v2
```
Client → Router → v2 (100%)
```

### Rollback Triggers

Auto-rollback to 100% v1 if ANY of:
- Error rate > 5% for 5 minutes
- p95 latency > 200ms for 5 minutes
- Circuit breaker state = OPEN for 10+ seconds
- Data loss or corruption detected

### Rollback Procedure

```bash
# Automated rollback command
$ ./rollback_to_v1.sh

# Steps:
# 1. Stop routing to v2
# 2. Drain in-flight v2 requests (timeout: 5s)
# 3. Switch 100% to v1
# 4. Alert on-call engineer
# 5. Preserve v2 logs for debugging
```

---

## Phase 3: Full Cutover — Days 15+

### Objective
v2 fully live; v1 deprecated and eventually decommissioned.

### Pre-Cutover Checklist

- [ ] Phase 2 canary passed all criteria
- [ ] 24h+ monitoring at 100% v2 without issues
- [ ] All key metrics within SLO
- [ ] Runbooks updated for v2 behavior
- [ ] On-call team trained on v2 specifics
- [ ] v1 code archived (not deleted)
- [ ] Backup/restore procedures updated

### Go-Live

```
Client → Router → v2 (100%) ← Only option
```

**Monitoring Dashboards:**

| Dashboard | Metrics | Alert Threshold |
|-----------|---------|-----------------|
| **Latency** | p50, p95, p99 | p95 > 100ms |
| **Errors** | ERROR_*, retry count | Error rate > 1% |
| **Circuit** | State, open count | OPEN > 30s |
| **Cache** | Hit rate, TTL evictions | Hit rate < 40% (degradation) |
| **Availability** | Request success rate | <99.5% |

### v1 Decommissioning (Day 30+)

After 2 weeks of stable v2 operation:

```bash
# Archive v1 code
$ git tag -a v1-deprecated -m "Legacy Dijkstra implementation"
$ git rm -r src/v1_legacy/

# Remove v1 infrastructure
$ decommission_v1_service.sh

# Update documentation
$ update_docs_remove_v1.sh
```

---

## Backfill & Data Migration

**Not applicable** — routing is stateless, on-demand computation. No database migration needed.

---

## Dual-Write & Compensation

**Not applicable** — read-only operation; no writes to compensate.

---

## Monitoring & Observability

### Structured Logging

All requests logged with:
- `request_id`: Unique identifier (UUIDv4)
- `start_node`, `end_node`: Routing parameters
- `algorithm_used`: "dijkstra" or "bellman_ford"
- `computation_time_ms`: Latency metric
- `status`: SUCCESS, ERROR_*, etc.
- `retry_count`: Number of retries
- `cache_hit`: Boolean

### Log Aggregation

```json
{
  "timestamp": "2025-12-09T14:30:45.123Z",
  "request_id": "req-2025-12-09-abc123d4e5f6g7",
  "status": "SUCCESS",
  "algorithm_used": "bellman_ford",
  "computation_time_ms": 12.5,
  "has_negative_edges": true,
  "retry_count": 0,
  "cache_hit": false
}
```

Send to: ELK, Splunk, or CloudWatch for real-time dashboards.

### Key Metrics to Track

| Metric | Target | Tool |
|--------|--------|------|
| **Latency p50** | <50ms | Histogram |
| **Latency p95** | <100ms | Histogram |
| **Error rate** | <1% | Counter |
| **Retry rate** | <5% of requests | Counter |
| **Cache hit rate** | >50% (if repeats) | Counter |
| **Circuit breaker opens** | <5% of day | Event log |
| **Algorithm selection** | Auto matches graph | Audit log |

---

## Risk Assessment & Mitigation

| Risk | Impact | Likelihood | Mitigation |
|------|--------|------------|-----------|
| **Negative cycle not detected** | Bellman-Ford hangs | Low | Unit test + timeout enforcement |
| **Cache key collision** | Wrong path returned | Low | Hash(graph_path, start, end) + salt |
| **Timeout not enforced** | Hanging requests | Medium | Signal handlers + polling heartbeat |
| **Circuit breaker too strict** | Service unavailable | Medium | Tuning: threshold=50%, window=10 |
| **Performance regression** | SLO miss | Medium | Benchmark before/after; Dijkstra for pos-only |
| **Concurrency issue** | Race in cache/CB | Low | Thread-safe data structures + locks |

---

## Rollout Guidance

### Success Metrics

After **Phase 3** cutover, verify:
- ✅ Error rate ≤ 1% (steady state)
- ✅ Latency p95 ≤ 100ms
- ✅ Retry rate ≤ 5%
- ✅ Cache hit rate ≥ 50% (if repeated requests)
- ✅ Zero data loss / correctness failures

### Communication

- **Day 0:** Announce shadow traffic to v2
- **Day 7:** Kickoff canary; 10% traffic
- **Day 9:** Escalate to 50% (if healthy)
- **Day 12:** Full cutover (100%)
- **Day 15+:** Announce v1 deprecation; begin archival
- **Day 30:** v1 decommissioned

### Rollback Decision Tree

```
Error Rate > 5% for 5 min?
  ├─ YES → ROLLBACK to v1, page on-call
  └─ NO → continue

p95 Latency > 200ms for 5 min?
  ├─ YES → ROLLBACK to v1, investigate
  └─ NO → continue

Circuit Breaker OPEN > 10s?
  ├─ YES → ROLLBACK to v1, debug
  └─ NO → continue

All OK for 24h?
  ├─ YES → Proceed to Phase 3 (full cutover)
  └─ NO → Extend canary, investigate
```

---

## Post-Cutover Validation

### Week 1 (Post-Cutover)

- Monitor all dashboards (no alerts)
- Spot-check random requests in logs
- Verify negative-weight route correctness (vs. v1 data)
- Check cache hit rates

### Week 2+

- Establish baseline SLO metrics
- Archive all v1 code and documentation
- Schedule v1 infrastructure decommissioning
- Update runbooks for v2 behavior

---

## Appendix: Key Scripts

### Phase 1: Start Shadow Traffic
```bash
./start_v1_v2_shadow.sh
# Starts request router with shadow mode
```

### Phase 2: Canary Deployment
```bash
./deploy_v2_canary.sh --traffic 10
# Routes 10% to v2, 90% to v1
```

### Phase 3: Full Cutover
```bash
./deploy_v2_full.sh
# Routes 100% to v2
```

### Emergency Rollback
```bash
./rollback_to_v1.sh
# Reverts to 100% v1 immediately
```

---

## Conclusion

This phased migration strategy minimizes risk through:
1. **Shadow traffic** to validate correctness
2. **Canary rollout** to catch unforeseen issues
3. **Automated rollback** to protect against cascading failures
4. **Comprehensive monitoring** to track health

**Expected Timeline:** 30 days from shadow start to v1 decommissioning.

**Expected Outcome:** 
- ✅ Correct routing (Bellman-Ford for negative weights)
- ✅ Resilient (retry, circuit breaker, timeout)
- ✅ Observable (structured logging, metrics)
- ✅ Fast (<100ms p95)
