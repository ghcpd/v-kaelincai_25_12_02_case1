#!/usr/bin/env python3
"""Direct test of RoutingService without HTTP server"""

import sys
from pathlib import Path

# Add src to path
sys.path.insert(0, str(Path(__file__).parent / "src"))

from v2.routing_service import RoutingService, RouteRequest, Edge

print("=" * 60)
print("ROUTING SERVICE DIRECT TEST")
print("=" * 60)

# Initialize service
print("\n[1/4] Initializing RoutingService...")
try:
    service = RoutingService(cache_size=100)
    print("[OK] Service initialized successfully")
except Exception as e:
    print(f"[FAIL] Failed to initialize: {e}")
    exit(1)

# Test 1: Simple positive-weight path
print("\n[2/4] Testing simple positive-weight path...")
try:
    edges = [
        Edge("A", "B", 5),
        Edge("A", "C", 2),
        Edge("C", "B", 2)
    ]
    request = RouteRequest(
        edges=edges,
        start="A",
        goal="B",
        algorithm="auto",
        timeout_ms=5000
    )
    response, error_code = service.route(request)
    if error_code is None:
        print(f"  Path: {response.path}")
        print(f"  Cost: {response.cost}")
        print(f"  Algorithm: {response.algorithm_used}")
        print("[OK] Simple path works correctly")
    else:
        print(f"[FAIL] Failed: {error_code}")
        exit(1)
except Exception as e:
    print(f"[FAIL] Error: {e}")
    exit(1)

# Test 2: Negative weights (should use Bellman-Ford)
print("\n[3/4] Testing negative-weight path (Bellman-Ford)...")
try:
    edges = [
        Edge("A", "B", 5),
        Edge("A", "C", 2),
        Edge("C", "D", 1),
        Edge("D", "B", -3)
    ]
    request = RouteRequest(
        edges=edges,
        start="A",
        goal="B",
        algorithm="auto",
        timeout_ms=5000
    )
    response, error_code = service.route(request)
    if error_code is None:
        print(f"  Path: {response.path}")
        print(f"  Cost: {response.cost}")
        print(f"  Algorithm: {response.algorithm_used}")
        if response.algorithm_used == "bellman-ford":
            print("[OK] Negative weights handled correctly with Bellman-Ford")
        else:
            print(f"[FAIL] Wrong algorithm: expected bellman-ford, got {response.algorithm_used}")
            exit(1)
    else:
        print(f"[FAIL] Failed: {error_code}")
        exit(1)
except Exception as e:
    print(f"[FAIL] Error: {e}")
    exit(1)

# Test 3: Idempotency
print("\n[4/4] Testing idempotency...")
try:
    edges = [
        Edge("X", "Y", 10),
        Edge("X", "Z", 5),
        Edge("Z", "Y", 3)
    ]
    idempotency_key = "test-idempotency-12345"
    request = RouteRequest(
        edges=edges,
        start="X",
        goal="Y",
        algorithm="auto",
        timeout_ms=5000,
        idempotency_key=idempotency_key
    )
    
    # First request
    response1, error_code1 = service.route(request)
    if error_code1 is not None:
        print(f"[FAIL] First request failed: {error_code1}")
        exit(1)
    
    # Second request with same idempotency key (should hit cache)
    request2 = RouteRequest(
        edges=edges,
        start="X",
        goal="Y",
        algorithm="auto",
        timeout_ms=5000,
        idempotency_key=idempotency_key
    )
    response2, error_code2 = service.route(request2)
    
    if error_code2 is not None:
        print(f"[FAIL] Second request failed: {error_code2}")
        exit(1)
    
    if response1.path == response2.path and response1.cost == response2.cost:
        print(f"  First request path: {response1.path}")
        print(f"  Cached response path: {response2.path}")
        print("[OK] Idempotency working correctly")
    else:
        print("[FAIL] Cached response differs from original")
        exit(1)
except Exception as e:
    print(f"[FAIL] Error: {e}")
    exit(1)

print("\n" + "=" * 60)
print("[OK] ALL DIRECT SERVICE TESTS PASSED!")
print("=" * 60)
