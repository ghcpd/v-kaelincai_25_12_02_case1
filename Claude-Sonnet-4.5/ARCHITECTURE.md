# Routing Service V2 - Architecture Diagrams

## System Architecture Overview

```
┌─────────────────────────────────────────────────────────────────────┐
│                           CLIENT LAYER                              │
│  (Mobile App, Web UI, Microservices, Batch Jobs)                    │
└────────────────────────────────┬────────────────────────────────────┘
                                 │
                                 │ HTTP POST /v2/routing/shortest-path
                                 │ Headers: X-Idempotency-Key, X-Request-ID
                                 │ Body: {graph_id, source, destination}
                                 │
┌────────────────────────────────▼────────────────────────────────────┐
│                      API GATEWAY / ROUTING SERVICE                  │
├─────────────────────────────────────────────────────────────────────┤
│  [1] REQUEST VALIDATION                                             │
│      • JSON schema validation                                       │
│      • Rate limiting (100 req/s per client)                         │
│      • Authentication (JWT token)                                   │
│                                                                     │
│  [2] IDEMPOTENCY CHECK                                              │
│      • Redis lookup: idempotency:{key}                              │
│      • If cache hit: return cached result (< 10ms)                  │
│      • If cache miss: proceed to computation                        │
│                                                                     │
│  [3] GRAPH LOADING (with Circuit Breaker)                           │
│      • Circuit Breaker: 5 failures → OPEN (60s timeout)             │
│      • Graph cache: Redis (TTL: 1 hour)                             │
│      • Validate graph structure (nodes, edges, size limits)         │
│                                                                     │
│  [4] ALGORITHM SELECTION                                            │
│      • Detect negative weights → Bellman-Ford                       │
│      • All positive weights → Dijkstra                              │
│      • User override: manual algorithm selection                    │
│                                                                     │
│  [5] SHORTEST PATH COMPUTATION (with Timeout)                       │
│      • Timeout: 8 seconds (configurable)                            │
│      • Dijkstra: O(E log V) for positive weights                    │
│      • Bellman-Ford: O(VE) for negative weights + cycle detection   │
│                                                                     │
│  [6] RESULT CACHING                                                 │
│      • Store result in idempotency cache (TTL: 1 hour)              │
│      • Error results cached with shorter TTL (60 seconds)           │
│                                                                     │
│  [7] STRUCTURED LOGGING                                             │
│      • JSON logs with request_id, timing, path metadata             │
│      • Sensitive fields masked (coordinates, customer_id)           │
│      • Full request lifecycle traceability                          │
└─────────────────────────────────────────────────────────────────────┘
                                 │
                    ┌────────────┼────────────┐
                    │            │            │
┌───────────────────▼──┐  ┌──────▼──────┐  ┌─▼─────────────┐
│  GRAPH CACHE         │  │ IDEMPOTENCY │  │   METRICS     │
│  (Redis)             │  │ STORE       │  │  (Prometheus) │
│  • TTL: 3600s        │  │ (Redis)     │  │  • Latency    │
│  • Graph data        │  │ • TTL: 3600s│  │  • Error rate │
│  • Version tracking  │  │ • Results   │  │  • Cache hits │
└──────────────────────┘  └─────────────┘  └───────────────┘
```

---

## Request Lifecycle State Machine

```
     ┌──────────────┐
     │     INIT     │ ◄─── Request arrives
     │              │      (Log: request_received)
     └──────┬───────┘
            │
            │ Validate request
            │ Check idempotency cache
            ▼
     ┌──────────────┐
     │  VALIDATING  │ ◄─── Load graph, validate nodes
     │              │      (Log: graph_loaded)
     └──┬───────────┘
        │       │
    ✓   │       │ ✗ (Validation error)
        │       └──────────────────┐
        │                          │
        ▼                          │
     ┌──────────────┐              │
     │  COMPUTING   │ ◄─── Select algorithm         │
     │              │      Run shortest path        │
     │              │      (Log: algorithm_selected)│
     └──┬───────────┘                               │
        │       │                                   │
    ✓   │       │ ✗ (Timeout, negative cycle,      │
        │       │    no path, error)                │
        │       │                                   │
        ▼       ▼                                   ▼
     ┌──────────────┐                        ┌──────────────┐
     │   SUCCESS    │                        │    FAILED    │
     │              │                        │              │
     │ • Cache      │                        │ • Log error  │
     │ • Log result │                        │ • Cache err  │
     │ • Return 200 │                        │ • Return 4xx │
     └──────────────┘                        └──────────────┘

Crash Points & Mitigations:
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
① Negative cycle infinite loop  → V-th iteration check (Bellman-Ford)
② Timeout on dense graph        → 8s timeout handler
③ Uncaught exception            → Try-catch with structured error
④ Missing idempotency           → Redis cache with TTL
⑤ Repeated graph load failures  → Circuit breaker (5 failures → OPEN)
```

---

## Algorithm Selection Flow

```
                    Routing Request
                          │
                          ▼
              ┌───────────────────────┐
              │ Load Graph Properties │
              │  • Nodes count        │
              │  • Edges count        │
              │  • Has negative?      │
              └───────────┬───────────┘
                          │
                          ▼
              ┌───────────────────────┐
              │ User Specified        │
              │ Algorithm?            │
              └───────┬───────────────┘
                      │
            ┌─────────┼─────────┐
            │ YES               │ NO (AUTO)
            │                   │
            ▼                   ▼
    ┌───────────────┐   ┌───────────────────┐
    │ Use Specified │   │ Has Negative      │
    │ Algorithm:    │   │ Weights?          │
    │ • dijkstra    │   └────┬──────────┬───┘
    │ • bellman-ford│        │ YES      │ NO
    └───────┬───────┘        │          │
            │                ▼          ▼
            │     ┌──────────────────────────────┐
            │     │ Bellman-Ford (O(VE))        │
            │     │ • Supports negative weights  │
            │     │ • Detects negative cycles    │
            │     │ • Returns correct shortest   │
            │     └──────────┬───────────────────┘
            │                │
            │     ┌──────────────────────────────┐
            └────►│ Dijkstra (O(E log V))        │
                  │ • Faster for positive graphs │
                  │ • Optimal for sparse graphs  │
                  └──────────┬───────────────────┘
                             │
                             ▼
                    Compute Shortest Path
```

---

## Circuit Breaker State Transitions

```
    ┌─────────────────────────────────────────────────────┐
    │            CIRCUIT BREAKER STATES                   │
    └─────────────────────────────────────────────────────┘

           ┌─────────────────┐
           │     CLOSED      │ ◄─── Normal operation
           │ (Allow traffic) │      All requests pass through
           └────────┬────────┘
                    │
                    │ Failure count < 5
                    │ (Success: reset count)
                    │
                    │ Failure count ≥ 5
                    ▼
           ┌─────────────────┐
           │      OPEN       │ ◄─── Circuit tripped
           │  (Fail fast)    │      Return 503 immediately
           └────────┬────────┘      No graph load attempt
                    │
                    │ Wait 60 seconds
                    │ (Recovery timeout)
                    │
                    ▼
           ┌─────────────────┐
           │   HALF-OPEN     │ ◄─── Testing recovery
           │  (Test one)     │      Allow one test request
           └────┬──────┬─────┘
                │      │
        Success │      │ Failure
                │      │
                ▼      ▼
           CLOSED    OPEN (60s more)


States Explained:
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
• CLOSED:     Normal operation, track failures
• OPEN:       Fail fast (503), no backend calls, wait 60s
• HALF-OPEN:  Test one request, success→CLOSED, fail→OPEN
```

---

## Data Flow: Successful Request (Happy Path)

```
┌──────────────────────────────────────────────────────────────────┐
│ Timeline: Request → Response (Typical: 50ms)                     │
└──────────────────────────────────────────────────────────────────┘

t=0ms     Client sends request
          POST /v2/routing/shortest-path
          {graph_id: "us-warehouse", source: "SF", destination: "LA"}
              │
              ▼
t=1ms     [API Gateway] Validate request
          ✓ JSON schema valid
          ✓ Rate limit OK (50/100 req/s)
          ✓ Auth token valid
              │
              ▼
t=2ms     [Idempotency] Check Redis cache
          Key: idempotency:550e8400-e29b-41d4-a716-446655440000
          Result: MISS (first request)
              │
              ▼
t=5ms     [Graph Loader] Load graph
          Key: graph:us-warehouse
          Result: CACHE HIT (Redis)
          Graph: 150 nodes, 580 edges
              │
              ▼
t=6ms     [Validation] Validate request
          ✓ Source "SF" exists
          ✓ Destination "LA" exists
          ✓ Graph size within limits
              │
              ▼
t=7ms     [Algorithm Selector] Detect properties
          has_negative_weights: false
          is_sparse: true
          → Selected: Dijkstra (O(E log V))
              │
              ▼
t=10ms    [Dijkstra] Start computation
          Heap: [(0, "SF")]
          Visited: {}
              │
              ▼
t=45ms    [Dijkstra] Found destination
          Path: ["SF", "Bakersfield", "LA"]
          Cost: 342.5
          (35ms computation)
              │
              ▼
t=46ms    [Idempotency] Cache result
          Key: idempotency:550e8400-...
          Value: {status: "success", path: [...], cost: 342.5}
          TTL: 3600s
              │
              ▼
t=47ms    [Logger] Structured log
          {
            "timestamp": "2025-12-02T10:15:30.123Z",
            "event": "shortest_path_computed",
            "request_id": "a7b3c2d1-...",
            "path": ["SF", "Bakersfield", "LA"],
            "cost": 342.5,
            "algorithm": "dijkstra",
            "computation_time_ms": 35.2,
            "cache_hit": false
          }
              │
              ▼
t=50ms    [Response] Return to client
          HTTP 200 OK
          {
            "request_id": "a7b3c2d1-...",
            "status": "success",
            "data": {
              "path": ["SF", "Bakersfield", "LA"],
              "cost": 342.5,
              "algorithm_used": "dijkstra",
              "computation_time_ms": 35.2
            }
          }

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
Total Latency: 50ms
  • API validation: 1ms
  • Idempotency check: 1ms
  • Graph load (cache hit): 3ms
  • Validation: 1ms
  • Algorithm selection: 1ms
  • Dijkstra computation: 35ms ◄─── Main work
  • Caching: 1ms
  • Logging: 1ms
  • Response serialization: 1ms
  • Network overhead: ~5ms
```

---

## Error Handling: Negative Cycle Detection

```
┌──────────────────────────────────────────────────────────────────┐
│ Timeline: Negative Cycle Request → Error Response               │
└──────────────────────────────────────────────────────────────────┘

t=0ms     Client sends request
          {graph_id: "test-negative-cycle", source: "A", dest: "B"}
              │
              ▼
t=5ms     [Graph Loader] Load graph
          Graph: A→B (1), B→C (-2), C→A (-1)
          Cycle: A→B→C→A = -2 (negative)
              │
              ▼
t=7ms     [Algorithm Selector] Detect properties
          has_negative_weights: true
          → Selected: Bellman-Ford
              │
              ▼
t=10ms    [Bellman-Ford] Start computation
          V-1 iterations (relaxation)
              │
              ▼
t=20ms    [Bellman-Ford] V-th iteration (cycle check)
          ✗ Distance still decreasing!
          → Negative cycle detected
          Cycle: [A, B, C, A], cost: -2
              │
              ▼
t=21ms    [Exception] Raise NegativeCycleError
          code: "NEGATIVE_CYCLE_DETECTED"
          message: "Graph contains negative cycle"
          details: {cycle_nodes: [A,B,C], cost: -2}
              │
              ▼
t=22ms    [Logger] Log error
          {
            "level": "ERROR",
            "event": "error_occurred",
            "error": {
              "code": "NEGATIVE_CYCLE_DETECTED",
              "message": "Graph contains negative cycle",
              "cycle_nodes": ["A", "B", "C", "A"],
              "cycle_cost": -2
            }
          }
              │
              ▼
t=23ms    [Response] Return error
          HTTP 409 Conflict
          {
            "request_id": "...",
            "status": "error",
            "error": {
              "code": "NEGATIVE_CYCLE_DETECTED",
              "message": "Graph contains negative cycle",
              "details": {
                "cycle_nodes": ["A", "B", "C", "A"],
                "cycle_cost": -2
              }
            }
          }

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
Total Latency: 23ms
Result: Client receives structured error with cycle details
Action: Client does NOT retry (4xx error is not retriable)
```

---

## Resilience Patterns Summary

```
┌────────────────────────────────────────────────────────────────┐
│                    RESILIENCE LAYER                            │
├────────────────────────────────────────────────────────────────┤
│                                                                │
│  [Idempotency]                                                 │
│  ✓ Redis cache: idempotency:{key} → result                    │
│  ✓ TTL: 3600s (success), 60s (error)                          │
│  ✓ Prevents duplicate computation on retries                  │
│                                                                │
│  [Timeout]                                                     │
│  ✓ Default: 8 seconds                                          │
│  ✓ Threading-based (Windows compatible)                       │
│  ✓ Aborts long-running queries                                │
│                                                                │
│  [Circuit Breaker]                                             │
│  ✓ Threshold: 5 failures                                       │
│  ✓ Recovery: 60 seconds                                        │
│  ✓ Fail fast when dependency down                             │
│                                                                │
│  [Retry (Client-Side)]                                         │
│  ✓ Exponential backoff: 1s, 2s, 4s                            │
│  ✓ Max attempts: 3                                             │
│  ✓ Retry on: 503 (timeout), 500 (server error)                │
│  ✓ NO retry on: 400 (bad request), 404 (no path), 409 (cycle) │
│                                                                │
│  [Structured Logging]                                          │
│  ✓ JSON format with request_id                                │
│  ✓ Full lifecycle: init → validating → computing → success    │
│  ✓ Sensitive fields masked: coordinates, customer_id          │
│                                                                │
└────────────────────────────────────────────────────────────────┘
```

---

**Architecture Version:** 2.0.0  
**Last Updated:** December 2, 2025
