# Compare Report: Legacy vs Greenfield (Appointments)

## 1. Clarifications & Assumptions
- **Domain mapping:** Legacy `routing` → appointment routing/scheduling service.
- **Traffic:** Assume low-to-medium (10–100 rps) with burst retries.
- **Latency SLO:** P50 ≤ 200 ms, P95 ≤ 1 s for booking API.
- **Data store:** Not specified; assume transactional store + event bus for outbox.
- **Security:** No PII beyond customer name/email; masking required in logs.
- **Idempotency window:** 24 h per `idempotency_key`.
- **Negative weights:** Represent incentives/time savings; negative cycles are invalid.

### Collection Checklist
| Artifact | Purpose |
| --- | --- |
| Code + tests | Reproduce behavior |
| Logs (structured) | Trace request IDs, retries, compensation |
| Traffic samples | Retry patterns, backoff behavior |
| DB snapshots | State reconciliation, idempotency cache |
| Metrics | Latency, error rates, CB opens, retries |
| Run recordings | Timeouts, crash points |

## 2. Background Reconstruction
- **Legacy flow:** `dijkstra_shortest_path` on graph with negative edge; marks nodes visited too early ⇒ suboptimal path.
- **Core dependencies:** `Graph` loader, Dijkstra; no negative-edge validation; tests expect rejection or optimal path.
- **Uncertainties:** Real business semantics, SLAs, data persistence, multitenancy.

## 3. Current-State Scan & Root Causes
| Category | Symptom | Likely Root Cause | Evidence / Needed |
| --- | --- | --- | --- |
| Functionality | Returns `A→B` cost 5 instead of optimal 1 | Dijkstra on negative edge; premature visited marking | Failing tests; `KNOWN_ISSUE.md` |
| Reliability | No idempotency/retries | Stateless function | No cache, no retry logic |
| Performance | N/A (toy) | — | Need metrics |
| Security | Logs not structured/masked | No logger | Add structured logging |
| Maintainability | Hard-coded algorithm; no state machine | Single function | Refactor to services/modules |
| Cost | Potential overcompute via incorrect paths | Wrong algorithm | Optimize with Bellman-Ford when needed |

High-priority hypotheses:
1. **Algorithm mismatch** ⇒ validate weights, auto-select Bellman-Ford; confirm via tests.
2. **Lack of lifecycle** ⇒ introduce unified state machine; validate via integration tests.
3. **No resilience** ⇒ add idempotency, retries, circuit breaker, compensation; validate via mock providers.

## 4. Target Architecture (Greenfield)
### 4.1 Capability Boundaries
- **Routing Engine:** Chooses algo (Dijkstra/Bellman-Ford), rejects negative cycles.
- **Booking Service:** Idempotent booking; retries with backoff; timeout + circuit breaker; compensation via outbox/Saga.
- **Outbox Dispatcher:** Emits events (`appointment.confirmed/compensated`).
- **Audit/Logging:** Structured JSON logs with request/appointment IDs; masked PII.

### 4.2 Lifecycle / State Machine
`init → in_progress → confirmed | failed → compensating → compensated`
- Crash points: provider timeout, circuit open, negative cycle detection.
- Idempotency key gates repeated requests.

### 4.3 ASCII Architecture
```
Client
  |  (HTTP gRPC)
  v
[API Gateway] --idempotency--> [Booking Service]
                             |--(routing)--->[Routing Engine]
                             |--(call)------>[Provider Adapter]
                             |                ^
                             |                |
                             |         [Circuit Breaker]
                             |                |
                             |--(events)---->[Outbox]
                                              |
                                              v
                                       [Event Bus/Dispatcher]
```

### 4.4 Reliability Patterns
- **Idempotency:** `Idempotency-Key` header stored with response snapshot.
- **Retries:** Exponential backoff (50 ms base); max 3 attempts; jitter optional.
- **Timeouts:** Thread join with deadline; propagate `TimeoutError`.
- **Circuit Breaker:** Threshold 2–3 failures; recovery timeout 5 s.
- **Compensation:** `compensate()` invoked on exhausted retries; outbox records event.
- **Saga/Outbox:** In-memory stub; replace with DB-backed outbox in prod.

### 4.5 Interfaces / Schemas
**Booking Request**
```json
{
  "customer_name": "string (req)",
  "slot_id": "string (req)",
  "route_start": "string (opt)",
  "route_end": "string (opt)",
  "metadata": {"object": "opt"}
}
```
**Booking Response**
```json
{
  "request_id": "req-<epoch_ms>",
  "appointment_id": "appt-<n>",
  "state": "confirmed|failed|compensated",
  "route": {"path": ["A","C","D","F","B"], "cost": 1.0},
  "attempts": 1
}
```

### 4.6 Migration / Parallel Run
- **Read path:** Shadow traffic to new service; compare responses.
- **Write path:** Dual-write (legacy + new) gated by idempotency key.
- **Backfill:** Export legacy bookings, rehydrate idempotency cache/outbox.
- **Rollback:** Disable dual-write; rely on idempotency to prevent duplicates.

## 5. Testing & Acceptance
### 5.1 Integration Tests (>=5)
| # | Target Issue | Preconditions | Steps | Expected | Observability |
| - | --- | --- | --- | --- | --- |
| 1 | Healthy path | Provider immediate | Book once | `state=confirmed`, attempts=1 | Log `booking_confirmed`, outbox event |
| 2 | Idempotency | Cached response exists | Book twice same key | Same response, provider called once | Log `idempotency_hit` |
| 3 | Retry + backoff | Provider fails twice | Book | attempts=3, elapsed≥0.02s | Logs `booking_attempt_failed` per try |
| 4 | Timeout/CB | Provider slow/permanent fail | Book with CB threshold=2 | `state=compensated or failed`, CB opens | CB state=open, compensation event |
| 5 | Negative weights | Graph contains negative edge | Book with routing | Path via Bellman-Ford, cost=1 | Log includes route, no negative-cycle error |
| 6 | Compensation/Saga | All retries fail | Book | Outbox `appointment.compensated` | Outbox drained |
| 7 | Audit/Reconciliation | After runs | Drain logs/outbox | Counts match requests | Metrics snapshot |

### 5.2 Acceptance Criteria
- **Given** valid request **When** provider returns immediately **Then** response confirmed within 200 ms.
- **Given** idempotency key reused **When** booking retried **Then** same response (no extra provider call).
- **Given** transient failure **When** backoff retries complete **Then** confirmed within 3 attempts.
- **Given** provider failures **When** threshold exceeded **Then** CB opens and compensation attempted.
- **Given** negative edges **When** routing executes **Then** Bellman-Ford path cost=1 or error on negative cycle.

## 6. Metrics / Results (from `Shared/run_all.ps1` 2025-12-02)

| Suite | Exit Code | Passed | Duration (s) |
| --- | --- | --- | --- |
| Legacy (`issue_project`) | 1 | ❌ | 0.633 |
| Post-change (`raptor-secondary`) | 0 | ✅ | 0.803 |

- `Shared/results/results_pre.json`: `{"passed": false, "exit_code": 1, "duration_sec": 0.63299}`
- `Shared/results/results_post.json`: `{"passed": true, "exit_code": 0, "duration_sec": 0.80318}`
- `Shared/results/aggregated_metrics.json`: combined summary.

## 7. Rollout Guidance
- Stage shadow mode → dual-write → canary → full cutover.
- Monitor: retry counts, CB opens, outbox lag, p50/p95 latency.
- Backpressure via circuit breaker + queue depth metrics.

---
**Pointers**
- Scripts: `raptor-secondary/run_tests.sh|.ps1`, `Shared/run_all.sh|.ps1`.
- Logs: `raptor-secondary/logs/log_post.txt` (JSON lines).
