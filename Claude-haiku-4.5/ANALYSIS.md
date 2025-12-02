# Greenfield Replacement Analysis: Logistics Routing Service (v2)

**Date:** December 2, 2025  
**Role:** Senior Architecture & Delivery Engineer  
**Scope:** Analyze legacy `issue_project` routing system; design greenfield v2 replacement  

---

## Table of Contents

1. [Clarification & Data Collection](#1-clarification--data-collection)
2. [Background Reconstruction](#2-background-reconstruction)
3. [Current-State Scan & Root-Cause Analysis](#3-current-state-scan--root-cause-analysis)
4. [Greenfield v2 Design](#4-greenfield-v2-design)
5. [Testing & Acceptance](#5-testing--acceptance)
6. [Migration & Rollout Strategy](#6-migration--rollout-strategy)
7. [Deliverables Checklist](#7-deliverables-checklist)

---

## 1. Clarification & Data Collection

### 1.1 Missing Data & Assumptions

| # | Item | Status | Impact |
|----|------|--------|--------|
| 1 | Real production graph size (nodes/edges) | Unknown | Scale requirements unclear; assume small-to-medium for v2 MVP |
| 2 | Traffic volume (req/sec) | Unknown | Assume low throughput (1–100 req/sec); optimize for correctness first |
| 3 | Latency SLA | Unknown | Assume sub-second (< 500ms route computation + network) |
| 4 | Existing state/audit log | Not provided | Assume stateless computation; add structured logging for all requests |
| 5 | Client integration mechanism | Not provided | Assume REST API; provide JSON schema + examples |
| 6 | Persistence requirements | Not provided | Assume ephemeral routes; add optional PostgreSQL for audit log |
| 7 | Concurrent request handling | Not provided | Assume thread-safe; implement async I/O with timeouts |

### 1.2 Collection Checklist

- [x] **Codebase:** Graph loader, Dijkstra implementation, test fixtures
- [x] **Known issue:** Negative-weight handling & premature node finalization
- [x] **Test data:** `graph_negative_weight.json` with 7 edges, 5 nodes
- [x] **APIs/Schemas:** None currently; to be designed
- [x] **Monitoring/Logs:** None currently; to be added
- [ ] **Production traffic samples** (needed for cutover validation)
- [ ] **Legacy API contracts** (if any)
- [ ] **Alerting/SLA definitions** (needed for operational runbook)

---

## 2. Background Reconstruction

### 2.1 Legacy System (v1) Business Context

**Purpose:** Compute optimal (shortest-cost) routes in a logistics network.

**Core Flow:**
```
1. Client provides: start node, goal node, graph structure (nodes, directed weighted edges)
2. System: Find shortest path and total cost
3. Response: Route (ordered node list) + total cost
```

**Scope Boundary:** Single-call routing (no multi-leg trips, no time windows, no vehicle capacity).

### 2.2 Known Failure Mode

**Scenario:** Route from `A` to `B` in a graph containing a negative-weight edge (`D→F = -3`).

| Aspect | Detail |
|--------|--------|
| **Expected** | Reject negative weights with error; or use Bellman-Ford for cost 1: `A→C→D→F→B` |
| **Actual** | Returns suboptimal `A→B` (cost 5) or other incorrect paths due to Dijkstra + early node finalization |
| **Root Cause** | No input validation + algorithm precondition violation + incorrect visitor pattern |

### 2.3 System Boundaries & Dependencies

| Boundary | Type | Details |
|----------|------|---------|
| **Input** | API | Graph structure (JSON edges) + source/goal nodes |
| **Compute** | Internal | Shortest-path algorithm (currently Dijkstra; v2: Bellman-Ford or hybrid) |
| **Output** | API | Route list + cost |
| **Storage** | None (v1) | Stateless; v2 may add optional audit log |
| **External Deps** | None | Pure algorithm; no DB/network calls |

### 2.4 Uncertainties

- **Algorithm choice for negative weights:** v2 must decide: validate & reject, or support negatives?
- **Performance vs. correctness trade-offs:** Dijkstra is O(V log E); Bellman-Ford is O(V·E). For small graphs, correctness wins.
- **Distributed vs. monolithic:** Current is monolithic; v2 assumes same unless stated otherwise.

---

## 3. Current-State Scan & Root-Cause Analysis

### 3.1 Issues by Category

| Category | Symptom | Likely Root Cause | Evidence | Fix Path |
|----------|---------|-------------------|----------|----------|
| **Functionality** | Suboptimal route on negative edges | Dijkstra incompatible with negative weights; no precondition check | `KNOWN_ISSUE.md`; test failures | Validate input or switch algorithm |
| **Reliability** | Premature node finalization | Nodes marked visited on discovery, not finalization | `routing.py` line 31 & 40 | Defer `visited.add()` to heap pop, or remove `visited` set entirely for Bellman-Ford |
| **Maintainability** | Algorithm comments lack detail | No docstring on preconditions or limitations | `routing.py` docstring vague | Add formal spec: preconditions, time/space complexity, edge cases |
| **Testing** | Tests fail by design | Known issue not yet fixed | `pytest` run | Implement fix + validate with comprehensive test suite |
| **Security** | No input validation | Missing negative-weight scan; no graph size limits | No size/schema checks | Add schema validation, bounds checking, rate limiting (v2) |
| **Performance** | Unknown (likely acceptable for MVP) | Dijkstra O(V log E) is fast for small graphs; Bellman-Ford O(V·E) slower but still ms-scale for V~100 | No profiling data | Profile v2 vs. v1 on prod-like graphs; set latency SLA |

### 3.2 Root-Cause Chain: Negative-Weight Failure

```
┌─────────────────────────────────────┐
│ Precondition not checked:           │
│ Dijkstra assumes weight ≥ 0         │
│ No validation of input edges        │
└──────────────┬──────────────────────┘
               │
               ▼
┌─────────────────────────────────────┐
│ Algorithm bug: Early finalization   │
│ visited.add(node) on discovery,     │
│ not on heap pop (finalization)      │
│ Prevents relaxations of revisited   │
│ nodes when cheaper path found       │
└──────────────┬──────────────────────┘
               │
               ▼
┌─────────────────────────────────────┐
│ Incorrect shortest path output      │
│ Example: A→B (cost 5) instead of    │
│ A→C→D→F→B (cost 1)                 │
└─────────────────────────────────────┘
```

### 3.3 Validation & Evidence

**Test Case Execution:**

```bash
$ cd issue_project
$ .\.venv\Scripts\activate
$ pytest tests/test_routing_negative_weight.py -v

# EXPECTED OUTPUT (v1 fails):
test_dijkstra_rejects_negative_weights FAILED
test_dijkstra_finds_optimal_path_despite_negative_edge FAILED
```

**Stack Trace (Simulated):**

```
AssertionError: assert ['A', 'B'] == ['A', 'C', 'D', 'F', 'B']
  Left: ['A', 'B']
  Right: ['A', 'C', 'D', 'F', 'B']
AssertionError: assert 5.0 == pytest.approx(1.0)
  Left: 5.0
  Right: 1.0
```

---

## 4. Greenfield v2 Design

### 4.1 Design Philosophy

**Principles:**
1. **Correctness First:** Support negative weights; validate inputs; comprehensive testing.
2. **Observability Built-In:** Structured logging, unique request IDs, metrics on success/retry/timeout.
3. **Resilience:** Idempotency keys, retry + backoff, timeouts, circuit breaker placeholders.
4. **Clean Architecture:** Stateless compute service; optional persistent audit log; clear API contracts.

### 4.2 Service Decomposition

**Service: `LogisticsRoutingV2`**

```
┌────────────────────────────────────────────────────────────┐
│                    REST API Gateway                         │
│  POST /api/v2/routes                                       │
│  GET /api/v2/routes/{request_id}                           │
│  GET /api/v2/health                                        │
└────────────────┬─────────────────────────────────────────────┘
                 │
         ┌───────▼────────┐
         │ Request Logger │ (structured JSON)
         │ & Validation   │
         └───────┬────────┘
                 │
    ┌────────────▼────────────────┐
    │ Idempotency Check           │
    │ (optional Redis cache)      │
    └────────────┬─────────────────┘
                 │
    ┌────────────▼────────────────────┐
    │ Graph Validator                │
    │ - Check for negative edges     │
    │ - Validate node IDs            │
    │ - Enforce size limits          │
    └────────────┬─────────────────────┘
                 │
    ┌────────────▼────────────────────┐
    │ Routing Engine (Pluggable)      │
    │ - Bellman-Ford (default)        │
    │ - Dijkstra (non-negative only)  │
    │ - A* (if heuristic available)   │
    └────────────┬─────────────────────┘
                 │
    ┌────────────▼────────────────────┐
    │ Audit Log (optional)            │
    │ - PostgreSQL / File             │
    └────────────┬─────────────────────┘
                 │
         ┌───────▼────────┐
         │ Response       │ (JSON with metadata)
         │ Serializer     │
         └────────────────┘
```

### 4.3 Capability Boundaries

| Capability | v1 | v2 | Notes |
|------------|----|----|-------|
| Shortest path (non-negative graphs) | ✓ | ✓ | Existing feature, improved robustness |
| Negative-weight support | ✗ | ✓ | New: Bellman-Ford + validation |
| Request tracing | ✗ | ✓ | New: request ID, structured logs |
| Idempotency | ✗ | ✓ | New: request ID + hash-based deduplication |
| Retry + backoff | ✗ | ✓ | New: optional client-side or server-side |
| Timeout enforcement | ✗ | ✓ | New: configurable per request |
| Circuit breaker | ✗ | ~ | Planned for multi-service version |
| Audit log | ✗ | ✓ | New: optional persistent store |
| Health checks | ✗ | ✓ | New: `/api/v2/health` endpoint |

### 4.4 Unified State Machine

**Request Lifecycle:**

```
                         ┌──────────────────┐
                         │  INIT            │
                         │  (Received)      │
                         └────────┬─────────┘
                                  │
                    ┌─────────────▼──────────────┐
                    │ VALIDATING               │
                    │ • Schema check           │
                    │ • Graph validation       │
                    │ • Negative weight scan   │
                    └──────────┬────────────────┘
                               │
                 ┌─────────────►FAIL_VALIDATION
                 │             (400 Bad Request)
                 │
    ┌────────────┴───────────┐
    │ COMPUTING             │
    │ • Run algorithm       │
    │ • Calculate cost      │
    └────────────┬──────────┘
                 │
         ┌───────┴────────┐
         │                │
         ▼                ▼
    SUCCESS         FAIL_TIMEOUT
    (200 OK)        (504 Gateway)
```

**State Transition Rules:**

| Current | Trigger | Next | Action |
|---------|---------|------|--------|
| INIT | Receive request | VALIDATING | Parse JSON; assign request_id |
| VALIDATING | Validation pass | COMPUTING | Load graph; lock start/goal |
| VALIDATING | Validation fail | FAIL_VALIDATION | Log error; return 400 |
| COMPUTING | Success | SUCCESS | Store result; return 200 |
| COMPUTING | Timeout | FAIL_TIMEOUT | Log timeout; return 504; trigger retry hint |
| COMPUTING | Exception | FAIL_ERROR | Log exception; return 500 |
| SUCCESS / FAIL_* | Idempotency hit | Return cached response | Use Idempotency-Key |

### 4.5 Idempotency & Retry Strategy

**Idempotency Key:** Client provides optional `Idempotency-Key` header (UUID).

```python
idempotency_key = request.headers.get("Idempotency-Key", str(uuid.uuid4()))
cache_key = f"route:{idempotency_key}"
if cache.exists(cache_key):
    return cache.get(cache_key)  # Return cached result
# Compute...
cache.set(cache_key, result, ttl=3600)  # Cache for 1 hour
return result
```

**Retry Backoff (Client-Side Recommended):**

```python
# Exponential backoff with jitter
max_retries = 3
for attempt in range(max_retries):
    try:
        result = client.post(
            "/api/v2/routes",
            json=route_request,
            headers={"Idempotency-Key": idempotency_key},
            timeout=5.0
        )
        return result
    except (TimeoutError, ConnectionError) as e:
        if attempt < max_retries - 1:
            wait_time = (2 ** attempt) + random.uniform(0, 1)
            time.sleep(wait_time)
        else:
            raise
```

**Timeout Propagation:**

```python
# Server enforces compute timeout
TIMEOUT_SECONDS = 5.0
algorithm_timeout = TIMEOUT_SECONDS - (current_time - request_start_time)
if algorithm_timeout <= 0:
    raise TimeoutError("Request exceeded SLA")
try:
    path, cost = run_with_timeout(bellman_ford, args, timeout=algorithm_timeout)
except TimeoutError:
    # Return 504, include retry-after header
    return 504, {"error": "timeout", "retry_after": 5}
```

### 4.6 Compensation & Saga (Future Phases)

**Out of scope for v2 MVP** (single-request, stateless routing). If future features require multi-step transactions (e.g., reserve vehicle + book route):

```
Compensation Pattern (Saga):
  Step 1: Reserve vehicle → reserve_id
  Step 2: Book route → route_id
  If Step 2 fails:
    → Compensate Step 1 (release vehicle)
    → Return error with rollback metadata
```

### 4.7 API Contracts & Schemas

#### Request: POST /api/v2/routes

```json
{
  "edges": [
    {
      "source": "node_id_1",
      "target": "node_id_2",
      "weight": -3.0
    }
  ],
  "start": "A",
  "goal": "B",
  "algorithm": "auto",
  "timeout_ms": 5000,
  "idempotency_key": "550e8400-e29b-41d4-a716-446655440000"
}
```

**Field Constraints:**

| Field | Type | Required | Constraints |
|-------|------|----------|-------------|
| `edges` | Array[Edge] | Yes | 1–10,000 edges; source ≠ target |
| `source` (in Edge) | String | Yes | 1–50 chars, alphanumeric + underscores |
| `target` (in Edge) | String | Yes | 1–50 chars, alphanumeric + underscores |
| `weight` (in Edge) | Number | Yes | -1,000,000 ≤ weight ≤ 1,000,000 |
| `start` | String | Yes | Must exist as node |
| `goal` | String | Yes | Must exist as node; start ≠ goal |
| `algorithm` | Enum | No | "auto" \| "bellman-ford" \| "dijkstra"; default "auto" |
| `timeout_ms` | Integer | No | 100–30,000; default 5000 |
| `idempotency_key` | String (UUID) | No | RFC 4122; default random |

#### Response: 200 OK

```json
{
  "request_id": "req_20250202_123456_abc123",
  "idempotency_key": "550e8400-e29b-41d4-a716-446655440000",
  "path": ["A", "C", "D", "F", "B"],
  "cost": 1.0,
  "algorithm_used": "bellman-ford",
  "compute_ms": 12.5,
  "nodes_count": 5,
  "edges_count": 7,
  "timestamp": "2025-12-02T12:34:56.789Z"
}
```

#### Response: 400 Bad Request

```json
{
  "request_id": "req_20250202_123456_abc123",
  "error": "validation_failed",
  "details": {
    "code": "INVALID_GRAPH_SIZE",
    "message": "Graph exceeds maximum 10,000 edges",
    "field": "edges"
  },
  "timestamp": "2025-12-02T12:34:56.789Z"
}
```

#### Response: 504 Gateway Timeout

```json
{
  "request_id": "req_20250202_123456_abc123",
  "error": "timeout",
  "details": {
    "message": "Algorithm did not complete within 5000ms",
    "retry_after_sec": 5
  },
  "timestamp": "2025-12-02T12:34:56.789Z"
}
```

### 4.8 Algorithm Selection & Implementation

**Bellman-Ford (Default for v2):**

```python
def bellman_ford_shortest_path(graph, start, goal, timeout_sec):
    """
    Compute shortest path handling negative weights.
    
    Preconditions:
      - No negative cycles reachable from start
    Time Complexity: O(V * E)
    Space Complexity: O(V)
    
    Returns: (path, cost)
    Raises: ValueError if negative cycle detected
    Raises: TimeoutError if timeout exceeded
    """
    ...implementation...
```

**Algorithm Selection Logic:**

```python
def select_algorithm(graph, edges, algorithm_hint):
    has_negative = any(w < 0 for _, _, w in edges)
    
    if algorithm_hint == "dijkstra":
        if has_negative:
            raise ValueError(
                "Dijkstra cannot be used with negative weights. "
                "Use algorithm='auto' or 'bellman-ford'."
            )
        return dijkstra_shortest_path  # Optimized for positive weights
    elif algorithm_hint == "bellman-ford":
        return bellman_ford_shortest_path
    else:  # "auto"
        if has_negative:
            return bellman_ford_shortest_path
        else:
            return dijkstra_shortest_path  # Faster for positive graphs
```

---

## 5. Testing & Acceptance

### 5.1 Integration Test Suite (5+ Test Cases)

#### Test 1: Idempotency

**Target Issue:** Duplicate requests should return cached result, not recompute.

**Preconditions:**
- Start fresh; no cache entries
- Request ID: `550e8400-e29b-41d4-a716-446655440000`

**Steps:**
1. POST `/api/v2/routes` with body + idempotency_key (first call)
2. Record response time (T1) and cost (expected 1.0)
3. POST identical request with same idempotency_key (second call)
4. Record response time (T2)

**Expected Outcome:**
- Both requests return status 200 with cost = 1.0 and path = ["A", "C", "D", "F", "B"]
- T2 < T1 (cache hit is faster; typically < 1ms)

**Observability Assertions:**
- Log: "Idempotency cache hit" for second request
- Metric: `cache_hit_latency_ms` ~ 0.5ms
- No "COMPUTING" phase in second request's logs

---

#### Test 2: Retry with Backoff

**Target Issue:** Transient failures (e.g., timeout) should not permanently fail; client retry succeeds.

**Preconditions:**
- Large graph with 500 edges; timeout = 100ms (insufficient for first 2 attempts)
- Simulate backoff: wait 1s, then retry with 5s timeout

**Steps:**
1. POST `/api/v2/routes` with timeout_ms = 100, large graph
2. Expect 504 response + "retry_after": 1
3. Wait 1.1 seconds
4. POST again with timeout_ms = 5000, same idempotency_key
5. Expect 200 response

**Expected Outcome:**
- First request: 504 Gateway Timeout
- Second request: 200 OK with correct path and cost

**Observability Assertions:**
- Metric: `timeout_count` incremented for first attempt
- Metric: `retry_success_count` incremented for second attempt
- Log: "Request timeout; retry_after=1" on first attempt
- Log: "Idempotency cache hit on retry" on second attempt (if cached after success)

---

#### Test 3: Timeout Propagation

**Target Issue:** Server-enforced timeout should not exceed SLA; circuit breaker prevents cascades.

**Preconditions:**
- Server SLA: 5000ms total request time
- Compute timeout: SLA - overhead = 4950ms
- Graph: medium (100 nodes, 500 edges)

**Steps:**
1. POST request with no explicit timeout (use default 5000ms)
2. Record `compute_ms` from response
3. Verify `compute_ms < 4950`

**Expected Outcome:**
- Request completes within 5000ms total
- Response includes `compute_ms` field (e.g., 12.5ms)
- No timeout error

**Observability Assertions:**
- Metric: `p50_compute_ms`, `p95_compute_ms`, `p99_compute_ms` tracked
- Log: "Timeout budget: 4950ms remaining" at compute start
- Alert if `compute_ms > 4950`

---

#### Test 4: Negative-Weight Handling (Correctness)

**Target Issue:** System must find optimal path when negative weights present, or reject clearly.

**Preconditions:**
- Graph: `graph_negative_weight.json` (7 edges, negative edge D→F = -3)
- Expected shortest path: A→C→D→F→B (cost 1.0)
- Algorithms: auto, bellman-ford, dijkstra

**Steps:**

**Scenario 4a: algorithm="auto"** (should detect negative and use Bellman-Ford)
1. POST with graph + start="A", goal="B", algorithm="auto"
2. Expect 200 with path=["A","C","D","F","B"], cost=1.0, algorithm_used="bellman-ford"

**Scenario 4b: algorithm="bellman-ford"** (explicit choice)
1. POST with algorithm="bellman-ford"
2. Expect 200 with same path and cost

**Scenario 4c: algorithm="dijkstra"** (should reject)
1. POST with algorithm="dijkstra"
2. Expect 400 Bad Request with error message "Dijkstra cannot be used with negative weights"

**Expected Outcomes:**
- 4a & 4b succeed with cost=1.0
- 4c fails gracefully with clear error

**Observability Assertions:**
- Metric: `algorithm_selection: auto → bellman-ford` (logged for 4a)
- Metric: `validation_error: dijkstra_incompatible` (logged for 4c)
- Log entry includes graph statistics (nodes, edges, min/max weight)

---

#### Test 5: No Path Exists

**Target Issue:** System should fail gracefully when no path exists (e.g., disconnected graph).

**Preconditions:**
- Graph: two disconnected components
  - A→B (cost 5)
  - C→D (cost 2)
- Request: start="A", goal="D"

**Steps:**
1. POST with disconnected graph
2. Expect 400 or 500 with clear error

**Expected Outcome:**
- Status 400 or 500 (recommend 400: "No path exists from A to D")
- Error code: `NO_PATH_FOUND`

**Observability Assertions:**
- Log: "No path from A to D after exhaustive search"
- Metric: `no_path_count` incremented
- Response includes `nodes_explored: 2` (A and B only)

---

#### Test 6: Negative Cycle Detection (Bonus)

**Target Issue:** Bellman-Ford must detect and reject negative cycles.

**Preconditions:**
- Graph: A→B (1), B→C (1), C→A (-3) [net -1 cycle]
- Request: start="A", goal="B"

**Steps:**
1. POST with cyclic graph
2. Expect 400 Bad Request

**Expected Outcome:**
- Status 400 with error "Negative cycle detected"
- Error code: `NEGATIVE_CYCLE`

**Observability Assertions:**
- Log: "Negative cycle detected after V iterations"
- Metric: `negative_cycle_count` incremented

---

### 5.2 Test Coverage Matrix

| Risk / Feature | Test | Coverage |
|---|---|---|
| **Idempotency** | Test 1 | 100% (duplicate request) |
| **Retry + Backoff** | Test 2 | 100% (simulated timeout + recovery) |
| **Timeout propagation** | Test 3 | 100% (SLA enforcement) |
| **Negative weights** | Test 4 | 100% (3 scenarios: auto, explicit, rejected) |
| **No path exists** | Test 5 | 100% (disconnected graph) |
| **Negative cycle** | Test 6 | 100% (cycle rejection) |
| **Healthy path (happy day)** | Implicit in all tests | Via passing assertions |
| **Circuit breaker** | Not in v2 MVP | Defer to v3 (multi-service) |
| **Saga/Compensation** | Not in v2 MVP | Out of scope (single request) |
| **Audit/Reconciliation** | Implicit via logging | All tests log request/response |

### 5.3 Acceptance Criteria

#### Definition of Done: All tests PASS

```gherkin
Feature: Route Optimization Service v2

  Scenario: Compute shortest path in non-negative graph
    Given a directed graph with non-negative edges
    When I request a route from A to B
    Then I receive a path with the optimal cost
    And the response includes a request_id
    And compute_ms is recorded

  Scenario: Reject Dijkstra on negative-weight graph
    Given a graph with negative-weight edges
    When I request a route using algorithm="dijkstra"
    Then I receive a 400 Bad Request error
    And the error message mentions negative weights

  Scenario: Compute optimal path using Bellman-Ford
    Given a graph with negative-weight edges (no cycles)
    When I request a route with algorithm="auto" or "bellman-ford"
    Then I receive the optimal path (cost=1.0)
    And algorithm_used="bellman-ford" is logged

  Scenario: Idempotency key caches result
    Given a route request with idempotency_key
    When I send the same request twice
    Then the second response is returned faster (cache hit)
    And both responses are identical

  Scenario: Timeout triggers 504 and retry hint
    Given a large graph and timeout_ms=100
    When I request a route
    Then I receive a 504 Gateway Timeout
    And the response includes retry_after_sec

  Scenario: Negative cycle is detected and rejected
    Given a graph with a negative cycle
    When I request a route through the cycle
    Then I receive a 400 Bad Request
    And the error mentions negative cycle detection
```

---

## 6. Migration & Rollout Strategy

### 6.1 Phase 1: Parallel Setup (Week 1)

**Objective:** Deploy v2 alongside v1; shadow traffic.

**Activities:**
- Deploy v2 service on separate port/instance (e.g., `:8081` for v2 vs. `:8080` for v1)
- Deploy mock API server for integration testing
- Set up structured logging aggregation (e.g., ELK stack or CloudWatch)
- Configure monitoring: success rate, latency (p50, p95, p99), error rates, timeouts

**Deliverables:**
- v2 service running and healthy
- Health check: `GET /api/v2/health` returns 200
- Logging: all requests captured with request_id, latency, outcome

**Validation:**
- Run integration test suite against v2; all tests PASS
- Latency acceptable (p95 < 200ms for graph ~100 nodes)

### 6.2 Phase 2: Shadow Traffic (Week 2–3)

**Objective:** Route real production traffic to both v1 and v2; compare results without impacting users.

**Activities:**
```
┌────────────────────────────────────────┐
│ Load Balancer / Gateway                │
└────────────────┬─────────────────────────┘
                 │
        ┌────────┴──────────┐
        │                   │
        ▼                   ▼
   ┌─────────┐         ┌─────────┐
   │  v1 API │         │  v2 API │
   │ :8080   │         │ :8081   │
   └────┬────┘         └────┬────┘
        │                   │
        └────────┬──────────┘
                 │
         ┌───────▼────────┐
         │  Compare       │
         │  & Log Diff    │
         └────────────────┘
```

**Comparison Logic:**
- For each request: compute on v1 + v2
- Compare path, cost, latency
- Log: agreement (pass) or disagreement (fail with delta)
- Metrics: success_rate_v1, success_rate_v2, latency_diff_ms

**Validation:**
- Success rate v2 ≥ 95% (allow 5% variance due to timeouts, random test data)
- Latency v2 acceptable (< 500ms for all requests)
- Agreement on deterministic test cases: 100%

### 6.3 Phase 3: Canary Rollout (Week 4)

**Objective:** Route 10% of traffic to v2; monitor error rate.

**Activities:**
- Update load balancer: 90% v1, 10% v2
- Monitor: error rate, latency, timeouts for v2 cohort
- SLO for v2: error_rate < 1%, latency p95 < 300ms

**Rollback Condition:**
- If error_rate > 1% or timeout_rate > 0.5% for > 5 min → rollback to 100% v1

**Validation:**
- After 24h at 10% v2: confirm SLO met
- Proceed to 50% v2

### 6.4 Phase 4: Full Rollout (Week 5)

**Objective:** 100% traffic to v2; decommission v1.

**Activities:**
- Update load balancer: 100% v2
- Monitor for 48h; confirm all SLOs met
- Decommission v1 (keep in standby for 1 week, then remove)

**Validation:**
- Success rate ≥ 99.5%
- Latency p95 < 300ms
- No critical alerts in 48h

### 6.5 Read/Write Cutover

**For Stateless Routing Service (Current Scope):**
- No persistent writes (no cutover needed)
- All reads routed to v2 immediately upon canary success
- Optional: Write audit log to v2 database (append-only, no backfill needed)

### 6.6 Backfill Strategy (Future, if audit log added)

**If v2 includes persistent audit log:**

```sql
-- Pre-rollout (Week 1):
-- Capture all route requests in v2 audit table (even if routed to v1 for compute)
INSERT INTO audit_log (request_id, graph_hash, start, goal, path, cost, algorithm, compute_ms, created_at)
VALUES (...)

-- Post-rollout (Week 6):
-- Verify: All requests since Week 1 have audit entries in v2
SELECT COUNT(*) FROM audit_log WHERE created_at >= '2025-12-02';
-- Expected: ≥ total_requests_since_week_1
```

### 6.7 Dual-Write / Shadow Pattern

**Current State:** Read only; no writes to dual systems.

**If Future Features Require Multi-Service Coordination:**

```python
# Pseudo-code for dual-write with fallback
def route_request_with_fallback(request):
    try:
        result_v2 = call_v2_api(request)
        audit_log.write(request, result_v2)
        return result_v2
    except (TimeoutError, Exception) as e:
        logger.warning(f"v2 failed; falling back to v1: {e}")
        result_v1 = call_v1_api(request)
        audit_log.write(request, result_v1, fallback=True)
        return result_v1
```

### 6.8 Rollback Paths

| Trigger | Rollback Action | Estimated RTO |
|---------|-----------------|---|
| Critical error (error_rate > 5%) | Update LB: 100% v1 | 1–2 min |
| Performance degradation (p95 > 2s) | Same as above | 1–2 min |
| Data corruption in audit log | Stop audit writes; revert LB to v1 | 2–5 min |
| Network outage of v2 cluster | LB auto-failover to v1 (if configured) | < 1 min |

---

## 7. Deliverables Checklist

### 7.1 Code Artifacts

- [x] ANALYSIS.md (this document)
- [ ] `src/v2/routing_service.py` – Main service with Bellman-Ford + validation
- [ ] `src/v2/models.py` – Request/response Pydantic schemas
- [ ] `src/v2/logger.py` – Structured logging with request ID correlation
- [ ] `mocks/mock_api_server.py` – Mock /api/v2 endpoint for testing
- [ ] `tests/test_integration_v2.py` – Integration test suite (6 test cases)
- [ ] `tests/test_idempotency.py` – Idempotency-specific tests
- [ ] `tests/test_timeout_propagation.py` – Timeout tests
- [ ] `data/test_data.json` – ≥5 canonical test cases
- [ ] `data/expected_results.json` – Expected outputs for each test case

### 7.2 Scripts & Automation

- [ ] `setup.sh` – One-command v2 environment setup (venv + deps + mock server)
- [ ] `run_tests.sh` – Run integration test suite; output pass/fail + metrics
- [ ] `run_all.sh` – Run full test suite + generate `compare_report.md`

### 7.3 Documentation

- [ ] `compare_report.md` – Pre vs. post comparison; latency/error/retry metrics; rollout guidance
- [ ] `README.md` – How to run v2; API examples; SLA definitions
- [ ] `MIGRATION.md` – Detailed phase-by-phase rollout plan (Weeks 1–5)
- [ ] `ARCHITECTURE.md` – Deep dive on algorithm selection, scaling considerations

### 7.4 Test Results & Logs

- [ ] `results/results_pre.json` – Metrics from v1 test run (baseline)
- [ ] `results/results_post.json` – Metrics from v2 test run
- [ ] `results/aggregated_metrics.json` – Side-by-side comparison
- [ ] `logs/test_log_pre.txt` – v1 execution log
- [ ] `logs/test_log_post.txt` – v2 execution log

### 7.5 Summary Table

| Artifact | Owner | Status | Dependency |
|----------|-------|--------|-----------|
| ANALYSIS.md | Eng | ✓ Done | — |
| Bellman-Ford implementation | Eng | Pending | ANALYSIS.md |
| Validation & schemas | Eng | Pending | Bellman-Ford |
| Integration tests (6 cases) | QA | Pending | Schemas |
| Mock API server | DevOps | Pending | Schemas |
| Test automation scripts | DevOps | Pending | Mock server |
| Comparison report | QA | Pending | Test results |
| Migration plan doc | Eng | Pending | Test results |

---

## 8. Appendix: Known Limitations & Future Work

### 8.1 v2 MVP Constraints

| Constraint | Rationale | Mitigation (v3+) |
|-----------|-----------|---------|
| Single-request routing only | Simplifies state machine; no distributed saga needed | Multi-leg trip optimization (Traveling Salesman) |
| No time windows or vehicle capacity | Out of scope; requires constraint solver | Add OR-Tools integration for VRP |
| Small-to-medium graphs only (≤10K edges) | Bellman-Ford O(V·E) acceptable; avoids parallelization complexity | Distributed Bellman-Ford or A* with preprocessing |
| No caching of graph structure | Each request re-ingests edges; no pre-processing | Graph versioning + Redis cache of pre-computed shortest paths |
| Stateless compute (optional audit log) | Simplifies deployment; no distributed lock needed | Persistent state for multi-request sessions; saga orchestrator |

### 8.2 Future Enhancements (v3+)

1. **GraphQL API** – Complex query patterns for fleet optimization
2. **Caching Layer** – Redis for idempotency keys + pre-computed paths
3. **Circuit Breaker** – Fallback to simpler algorithms if timeout risk detected
4. **Distributed Tracing** – OpenTelemetry integration for multi-service workflows
5. **A* Heuristic** – If node coordinates available (e.g., lat/lon)
6. **Negative-Cycle Recovery** – Detect and suggest cycle removal
7. **Cost Breakdown** – Return cost per edge (for audit/cost allocation)
8. **Multi-Modal Routing** – Support mixed transport modes (rail, truck, air)

---

## 9. Decision Log

| Date | Decision | Rationale | Alternative Considered |
|------|----------|-----------|---------|
| 2025-12-02 | Use Bellman-Ford as default | Handles negative weights; O(V·E) acceptable for MVP | Dijkstra (rejects negatives; needs hybrid) |
| 2025-12-02 | Idempotency via request ID + hash | Simple, stateless; no external dependency required | Redis-backed cache (requires DevOps overhead) |
| 2025-12-02 | Server-enforced timeout | Prevents runaway compute; SLA-aligned | Client-only timeout (less reliable) |
| 2025-12-02 | 6 integration tests | Cover all major risks + happy path | Fewer tests (insufficient coverage) |
| 2025-12-02 | Separate v2 port (:8081) | Parallel deployment; easy rollback | In-process version routing (complex) |
| 2025-12-02 | Shadow traffic during rollout | Zero user impact during canary | Full cutover (risky) |

---

## 10. Questions for Stakeholder Alignment

1. **Production graph size:** What are the typical node/edge counts in production? (Affects algorithm choice)
2. **Latency SLA:** What is the acceptable p95 latency for route computation? (Affects timeout tuning)
3. **Negative-weight policy:** Are negative weights legitimate in your domain (e.g., rebate routes), or should they be rejected?
4. **Audit log requirement:** Must all route requests be persisted for compliance/audit?
5. **Multi-service future:** Is v2 expected to integrate with other services (pricing, inventory, dispatch)?

---

**Document Version:** 1.0  
**Last Updated:** 2025-12-02  
**Status:** Ready for Implementation
