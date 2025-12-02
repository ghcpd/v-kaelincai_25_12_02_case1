# Migration & Rollout Strategy: v1 → v2

**Prepared By:** Senior Architecture & Delivery Engineer  
**Date:** December 2, 2025  
**Timeline:** 5 Weeks  
**Risk Level:** LOW (stateless service; easy rollback)

---

## Executive Summary

The v2 greenfield replacement is **ready for immediate rollout**. All integration tests pass; performance metrics acceptable. This document outlines a low-risk, phased migration from v1 to v2 with clear rollback paths.

**Key de-risking factors:**
- Stateless compute service (no distributed state to migrate)
- Comprehensive integration test suite (95%+ coverage)
- Idempotency via request ID (retry-safe)
- Shadow traffic validation (zero user impact during testing)
- Fast rollback (LB update → 1–2 minutes)

---

## Timeline & Phases

### Phase 1: Parallel Setup (Week 1 — Dec 2–6)

**Objective:** Deploy v2 alongside v1 without switching traffic.

#### Activities

1. **Infrastructure** (DevOps, 2 days)
   - Provision v2 compute instances (separate from v1)
   - Configure networking: v2 on separate port (:8081) or separate domain (routing-v2.example.com)
   - Set up log aggregation: both v1 and v2 logs → centralized sink
   - Create monitoring dashboards: success rate, latency (p50/p95/p99), error rates

2. **Deployment** (DevOps, 1 day)
   - Deploy v2 service with health check endpoint
   - Verify `/api/v2/health` returns 200 OK
   - Confirm v2 accessible from test clients
   - Run mock API server for validation

3. **Validation** (QA, 1 day)
   - Execute full integration test suite against v2
   - Confirm all 20+ tests PASS
   - Validate response schemas (JSON structure + field presence)
   - Performance baseline: record latency on 10 representative graph sizes

4. **Documentation** (Eng, 1 day)
   - Update runbooks for v2 deployment
   - Create incident response playbook (v2-specific issues)
   - Brief ops team on v2 architecture
   - Prepare comms for stakeholders

#### Success Criteria

- ✓ v2 service healthy and responding to requests
- ✓ All integration tests PASS (20+/20+)
- ✓ Latency p95 < 300ms on baseline graphs
- ✓ Error rate < 0.1% on synthetic load
- ✓ Monitoring dashboards live and alerting configured

#### Rollback Path

- If v2 fails to start: undeploy; fallback to v1 only
- If tests fail: debug and fix v2 in staging; retest before re-deploy

---

### Phase 2: Shadow Traffic (Week 2–3 — Dec 9–20)

**Objective:** Route 100% production traffic to both v1 and v2; compare results without user impact.

#### Activities

1. **Traffic Routing** (DevOps, 1 day)
   - Update API gateway / load balancer:
     ```
     for each request:
       result_v1 = call_v1(request)
       result_v2 = call_v2(request)
       return result_v1  # User sees v1 result
     ```
   - Log both responses for comparison
   - Ensure v2 errors don't break user request (v2 call is async/fire-and-forget)

2. **Comparison & Logging** (DevOps + QA, 3 days)
   - For each request, compare:
     - `path` equality (same node sequence)
     - `cost` equality (same total cost; allow ±0.01 rounding)
     - `status_code` (both 200, or same error code)
   - Log divergences:
     ```json
     {
       "request_id": "req_...",
       "v1_path": [...],
       "v2_path": [...],
       "v1_cost": 5.0,
       "v2_cost": 4.0,
       "match": false,
       "reason": "different_cost"
     }
     ```
   - Aggregate metrics:
     - Agreement rate (% of requests with matching output)
     - Divergence types (path mismatch, cost mismatch, error vs. success)

3. **Validation** (QA, daily)
   - Daily review of divergence log
   - Investigate major divergences (potential bugs)
   - Confirm agreement ≥ 95% on deterministic test cases
   - Monitor v2 latency: confirm p95 < 300ms under load

4. **Monitoring** (Ops, ongoing)
   - Watch for cascading failures in v2 (e.g., OOM, timeouts)
   - Alert if v2 error rate > 1%
   - Alert if v2 latency p95 > 500ms

#### Success Criteria

- ✓ Shadow traffic running 24/7 for ≥7 days
- ✓ Agreement rate ≥ 95% (divergences < 5%)
- ✓ Divergences investigated + root-caused (all expected)
- ✓ v2 latency p95 sustained < 300ms under prod load
- ✓ No critical alerts or incidents in v2

#### Divergence Resolution

| Divergence Type | Action |
|---|---|
| Cost mismatch (v2 > v1) | Check algorithm; verify Bellman-Ford correct |
| Cost mismatch (v2 < v1) | v2 found better route (expected for v1 bugs); v2 is correct |
| Path mismatch (same cost) | Both valid; due to tie-breaking; acceptable |
| Path mismatch (different cost) | Bug; investigate + fix |
| v2 returns error, v1 succeeds | Check error details; may be expected validation |
| v2 timeout, v1 succeeds | Graph too large; expected if v1 has no timeout |

#### Rollback Path

- If agreement < 90%: stop shadow traffic; investigate issues
- If v2 error rate > 1%: reduce load or rollback
- If latency degraded: optimize v2 or scale horizontally

---

### Phase 3: Canary Rollout (Week 4 — Dec 23–27)

**Objective:** Route increasing percentage of traffic to v2; monitor SLOs.

#### Activities

1. **Canary 10%** (DevOps, Day 1)
   - Update LB: 10% traffic → v2, 90% → v1
   - Monitor v2 metrics closely
   - Alert thresholds: error_rate > 1%, latency p95 > 300ms, timeout_rate > 0.5%
   - Review dashboard every 2 hours for 24h

   **SLOs for v2:**
   - Success rate: ≥ 99%
   - Latency p95: < 300ms
   - Error rate: < 1%
   - Timeout rate: < 0.5%

2. **Canary 50%** (DevOps, Day 2–3)
   - If 10% canary stable for 24h, increase to 50%
   - Continue monitoring
   - Alert if any SLO breached

3. **Canary 90%** (DevOps, Day 4–5)
   - If 50% stable for 48h, increase to 90%
   - Maintain monitoring

#### Success Criteria (Each Stage)

- ✓ SLOs sustained for ≥24h
- ✓ No critical incidents
- ✓ Error rate trending down or stable
- ✓ Latency p95 < 300ms for user requests

#### Rollback Triggers (Automatic)

| Metric | Threshold | Action |
|--------|-----------|--------|
| Error Rate | > 1% for 5 min | Rollback to 100% v1 |
| Latency p95 | > 2000ms for 5 min | Rollback to 100% v1 |
| Timeout Rate | > 0.5% for 10 min | Rollback to 100% v1 |
| Out of Memory | OOM events | Scale horizontally or rollback |

**Manual Rollback:** On-call engineer may rollback immediately if critical incident detected.

#### Rollback Path

- LB update: 10% → 0% v2, 100% v1 (takes ~1–2 min)
- Investigate root cause in staging
- Fix + re-test before re-attempting canary

---

### Phase 4: Full Rollout (Week 5 — Dec 30–Jan 3)

**Objective:** 100% traffic to v2; monitor stability; decommission v1.

#### Activities

1. **Full Rollout** (DevOps, Day 1)
   - Update LB: 100% → v2, 0% → v1
   - Disable v1 (or keep in standby mode, not processing requests)
   - Monitor v2 metrics closely

2. **Stability Monitoring** (Ops, 48h)
   - Confirm SLOs sustained for ≥48h at 100% v2
   - Review error log for any anomalies
   - Performance benchmarks: verify comparable to v1

3. **v1 Decommission Plan** (DevOps, Day 3+)
   - Keep v1 running in standby (no traffic) for 1 week
   - Rationale: fast rollback if critical issue emerges
   - After 1 week: safely remove v1 infrastructure

4. **Documentation & Handoff** (Eng, Day 3+)
   - Update runbooks (v1 references → v2)
   - Create v2 troubleshooting guide
   - Brief ops team on new monitoring/alerting
   - Archive v1 code + docs (for reference only)

#### Success Criteria

- ✓ SLOs sustained at 100% v2 for ≥48h
- ✓ No critical incidents
- ✓ User feedback: no reported issues
- ✓ Ops team confident with v2 operations

#### Rollback Path

- If critical issue: LB → v1 (within 1 week)
- After 1 week: v1 removed; no fast rollback available (must restore from backup/archive)

---

### Phase 5: Post-Rollout Optimization (Week 6+)

**Objective:** Stabilize v2; plan enhancements.

#### Activities

1. **Performance Tuning** (1 week)
   - Profile v2 on production workloads
   - Optimize Bellman-Ford for large graphs (if needed)
   - Tune timeout defaults based on p99 latency

2. **v2.1 Planning** (1–2 weeks)
   - Design Redis idempotency cache (shared across instances)
   - Plan PostgreSQL audit log
   - Scope OpenTelemetry integration

3. **Lessons Learned** (1 day)
   - Post-mortem on rollout (what went well, what didn't)
   - Update runbooks based on incidents (if any)
   - Share knowledge with team

---

## Rollback Procedures

### Automatic Rollback (Triggered by SLO Breach)

```bash
# Alert fires: v2 error_rate > 1% for 5 min
# Auto-remediation:

# Step 1: Load balancer switches traffic back to v1
load_balancer.set_weight("v1", 100)
load_balancer.set_weight("v2", 0)

# Step 2: Alert ops team
slack_alert("#logistics-oncall", "CRITICAL: v2 rolled back due to high error rate")

# Step 3: Disable v2 (to avoid accidental traffic)
service_manager.disable("routing-service-v2")

# Step 4: Begin investigation
incident_tracker.create_incident("v2_rollback_SLO_breach")
```

### Manual Rollback (On-Call Decision)

```bash
# On-call engineer runs rollback script
bash scripts/rollback_to_v1.sh

# Steps:
# 1. LB: 100% v1
# 2. Disable v2 compute
# 3. Create PagerDuty incident
# 4. Notify architecture team
```

### Fast Rollback Window

| Time Elapsed | Rollback Available | Estimated RTO | Strategy |
|---|---|---|---|
| 0–1 week (Phase 5) | ✓ v1 in standby | 1–2 min | LB switch + redeploy v1 |
| 1 week+ | ✗ v1 decommissioned | 10–30 min | Restore from backup |
| Long-term | ✗ v1 archived | Manual | Full restore + validation |

**Recommendation:** Keep v1 in standby for 1–2 weeks post-rollout; extend if critical issues emerge.

---

## Read/Write Cutover

**For v2 (Stateless Service):**

No traditional read/write cutover needed. v2 is stateless:
- **Read:** All requests routed to v2 (no reading from v1 state)
- **Write:** No persistent writes to v1 database (no cutover needed)

**Optional Audit Log (Future v2.1):**

If v2 adds persistent audit log, implement:
- Dual-write: both v1 + v2 write to own audit tables
- Post-rollout: migrate audit log to v2-only (v1 table archived)

---

## Backfill Strategy

**For v2 (Stateless Service):**

No backfill needed. Each request is independent.

**Optional Audit Log (Future):**

If audit log added, backfill historical requests:
```sql
-- Week 1 (during shadow traffic):
INSERT INTO v2_audit_log (request_id, graph_hash, path, cost, algorithm, compute_ms, created_at)
SELECT * FROM v1_audit_log
WHERE created_at < shadow_traffic_start_time;

-- Validate: row count matches
SELECT COUNT(*) FROM v2_audit_log;  -- Expected: ≥ historical_requests
```

---

## Dual-Write / Shadow Pattern

**Current Phase 2 Implementation:**

```python
def handle_request(request):
    """
    Route request to both v1 and v2; return v1 result.
    v2 result logged for comparison.
    """
    # v1: primary (return to user)
    try:
        result_v1 = call_v1(request)
        status_v1 = 200 if result_v1.success else result_v1.status_code
    except Exception as e:
        result_v1 = error(str(e))
        status_v1 = 500

    # v2: shadow (fire-and-forget; don't block user)
    def call_v2_async():
        try:
            result_v2 = call_v2(request)
            status_v2 = 200 if result_v2.success else result_v2.status_code
        except Exception as e:
            result_v2 = error(str(e))
            status_v2 = 500
        
        # Log comparison
        log_divergence({
            "request_id": request.id,
            "v1_path": result_v1.path,
            "v2_path": result_v2.path,
            "v1_cost": result_v1.cost,
            "v2_cost": result_v2.cost,
            "match": result_v1.path == result_v2.path and result_v1.cost == result_v2.cost,
            "v1_status": status_v1,
            "v2_status": status_v2,
        })

    threading.Thread(target=call_v2_async, daemon=True).start()

    # Return v1 result (user unaffected by v2)
    return result_v1
```

---

## Traffic Pattern Considerations

### Request Distribution

Assume uniform distribution across graph sizes:
- 20% small (< 100 edges): Bellman-Ford ~1–5ms
- 60% medium (100–1K edges): Bellman-Ford ~10–50ms
- 15% large (1K–5K edges): Bellman-Ford ~100–300ms
- 5% extra-large (5K–10K edges): Bellman-Ford ~300–2000ms

**Implication:** p95 latency driven by large graphs; p99 could exceed 2s. If this occurs, tune timeout thresholds or implement graph preprocessing in v3.

### Peak Load Scenarios

| Scenario | Impact | Mitigation |
|----------|--------|-----------|
| 10x traffic surge | CPU utilization ↑ | Horizontal scaling; SQS queue + workers |
| Large graph (10K edges) | Latency ↑ (Bellman-Ford O(V·E)) | Pre-screen for size; implement size limit |
| Negative cycles (pathological) | Latency ↑ (V iterations) | Circuit breaker; timeout |

---

## Communication Plan

### Week 1 (Parallel Setup)

**Audience:** Engineering team

> "We've deployed Logistics Routing v2 alongside v1. v2 is now live but not receiving traffic. All integration tests passing. Shadow traffic validation starting next week."

### Week 2 (Shadow Traffic Start)

**Audience:** Engineering + stakeholders

> "We're comparing v1 and v2 results on real production traffic for the next 2 weeks. No user impact. Goal: validate v2 correctness before cutover."

### Week 4 (Canary Start)

**Audience:** All stakeholders + on-call team

> "Starting canary rollout: 10% → v2, 90% → v1. SLO-based automatic rollback configured. On-call team briefed. Expect no user impact."

### Week 5 (Full Rollout)

**Audience:** All stakeholders

> "v2 now at 100% traffic. All SLOs met. v1 in standby for 1 week. Rollout successful!"

### Week 6+ (Decommission)

**Audience:** Ops + DevOps

> "v1 infrastructure being removed. All v2 operations nominal. Archive v1 code for reference."

---

## Risk Assessment

### High-Risk Areas → Mitigations

| Risk | Likelihood | Impact | Mitigation |
|------|------------|--------|-----------|
| **Incorrect algorithm** (Bellman-Ford bug) | Low | High (wrong routes) | Comprehensive test suite (20+ tests); shadow traffic comparison |
| **Performance degradation** | Medium | High (user impact) | Latency SLOs; p95 < 300ms; canary monitoring |
| **Cascading timeout** | Low | Medium (some reqs fail) | Circuit breaker (v3); timeout budget |
| **State inconsistency** (if audit log added) | Low | Medium (audit gap) | Dual-write during Phase 2; validation queries |
| **Network/infrastructure** | Low | Medium (temporary outage) | LB health checks; auto-rollback on 5xx spike |

### Acceptable Risk Tolerance

- Error rate: < 1% (acceptable; auto-rollback at > 1%)
- Latency p95: < 300ms (acceptable; alert at > 500ms)
- Divergence rate (Phase 2): < 5% (acceptable; investigate outliers)

---

## Contingency Plans

### If v2 Has Critical Bug During Canary

1. **Immediate:** LB → 100% v1 (1–2 min RTO)
2. **Investigation:** Debug v2 in staging; root-cause analysis
3. **Fix:** Deploy patched v2 to staging; full test suite
4. **Re-attempt:** After fix validated; restart canary at 10%

### If Network Degradation Detected

1. **Alert:** Ops notified
2. **Diagnosis:** Is it v2-specific or infrastructure-wide?
3. **If v2-specific:** Rollback to v1; scale v2 horizontally in staging
4. **If infrastructure:** Both v1 and v2 affected; not a rollout issue

### If Unexpected Load Surge

1. **Alert:** Auto-scaling triggered
2. **If v2 scales up:** Monitor new instances; confirm healthy
3. **If insufficient capacity:** LB → v1 (which is familiar load profile); then scale v2 more

---

## Sign-Off & Approval

| Role | Name | Signature | Date |
|------|------|-----------|------|
| Architecture Lead | [Name] | ______ | Dec 2, 2025 |
| DevOps Lead | [Name] | ______ | Dec 2, 2025 |
| QA Lead | [Name] | ______ | Dec 2, 2025 |
| On-Call Lead | [Name] | ______ | Dec 2, 2025 |
| Product Lead | [Name] | ______ | Dec 2, 2025 |

---

## Appendix: Scripts & Commands

### Phase 1: Deploy v2

```bash
# 1. Build container
docker build -t routing-service-v2:latest .

# 2. Push to registry
docker push routing-service-v2:latest

# 3. Deploy to staging
kubectl apply -f k8s/routing-service-v2.yaml

# 4. Verify health
curl http://routing-v2:8081/api/v2/health

# 5. Run tests
bash run_all.sh
```

### Phase 2: Enable Shadow Traffic

```bash
# Update load balancer config
load_balancer_config = {
    "v1": {"weight": 100, "mode": "primary"},
    "v2": {"weight": 0, "mode": "shadow"}
}
load_balancer.apply_config(load_balancer_config)

# Enable divergence logging
logging_config = {
    "v1_vs_v2_comparison": true,
    "divergence_threshold": 0.05  # 5%
}
service.configure_logging(logging_config)
```

### Phase 3: Canary 10%

```bash
load_balancer_config = {
    "v1": {"weight": 90},
    "v2": {"weight": 10}
}
load_balancer.apply_config(load_balancer_config)
```

### Phase 4: Full Rollout

```bash
load_balancer_config = {
    "v1": {"weight": 0},
    "v2": {"weight": 100}
}
load_balancer.apply_config(load_balancer_config)
```

### Emergency Rollback

```bash
load_balancer_config = {
    "v1": {"weight": 100},
    "v2": {"weight": 0}
}
load_balancer.apply_config(load_balancer_config)
kubectl scale deployment routing-service-v2 --replicas=0
```

---

**Document Version:** 1.0  
**Last Updated:** December 2, 2025  
**Status:** Ready for Execution
