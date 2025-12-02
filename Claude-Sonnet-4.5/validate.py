"""Manual validation script to test V2 service functionality"""
import sys
from pathlib import Path

# Add src to path
sys.path.insert(0, str(Path(__file__).parent))

from src.service import RoutingService, create_routing_request

print("="*70)
print("ROUTING SERVICE V2 - MANUAL VALIDATION")
print("="*70)
print()

# Initialize service
service = RoutingService(data_dir="data", environment="test")

# Test 1: Simple positive weight graph
print("[TEST 1] Simple Graph (Positive Weights)")
print("-" * 70)
request = create_routing_request(
    graph_id="test-graph-simple",
    source="A",
    destination="B",
    algorithm="auto"
)
result = service.compute_shortest_path(request)
print(f"Status: {result.status}")
print(f"Path: {result.path}")
print(f"Cost: {result.cost}")
print(f"Algorithm: {result.algorithm_used}")
print(f"Expected: ['A', 'C', 'B'], cost=3.0, algorithm=dijkstra")
print(f"✓ PASS" if result.path == ["A", "C", "B"] and result.cost == 3.0 else "✗ FAIL")
print()

# Test 2: Negative weight graph (THE BUG FIX)
print("[TEST 2] Negative Weight Graph (Critical Bug Fix)")
print("-" * 70)
request = create_routing_request(
    graph_id="test-graph-negative-weight",
    source="A",
    destination="B",
    algorithm="auto"
)
result = service.compute_shortest_path(request)
print(f"Status: {result.status}")
print(f"Path: {result.path}")
print(f"Cost: {result.cost}")
print(f"Algorithm: {result.algorithm_used}")
print(f"Expected: ['A', 'C', 'D', 'F', 'B'], cost=1.0, algorithm=bellman-ford")
print(f"V1 Buggy Result: ['A', 'B'], cost=5.0 (WRONG)")
print(f"✓ PASS - BUG FIXED!" if result.path == ["A", "C", "D", "F", "B"] and result.cost == 1.0 else "✗ FAIL")
print()

# Test 3: Negative cycle detection
print("[TEST 3] Negative Cycle Detection")
print("-" * 70)
request = create_routing_request(
    graph_id="test-graph-negative-cycle",
    source="A",
    destination="B",
    algorithm="auto"
)
result = service.compute_shortest_path(request)
print(f"Status: {result.status}")
print(f"Error Code: {result.error_code}")
print(f"Error Message: {result.error_message}")
if result.error_details:
    print(f"Cycle Nodes: {result.error_details.get('cycle_nodes')}")
    print(f"Cycle Cost: {result.error_details.get('cycle_cost')}")
print(f"Expected: error_code=NEGATIVE_CYCLE_DETECTED")
print(f"✓ PASS" if result.error_code == "NEGATIVE_CYCLE_DETECTED" else "✗ FAIL")
print()

# Test 4: No path found
print("[TEST 4] No Path Found (Disconnected Graph)")
print("-" * 70)
request = create_routing_request(
    graph_id="test-graph-disconnected",
    source="A",
    destination="D",
    algorithm="auto"
)
result = service.compute_shortest_path(request)
print(f"Status: {result.status}")
print(f"Error Code: {result.error_code}")
print(f"Error Message: {result.error_message}")
print(f"Expected: error_code=NO_PATH_FOUND")
print(f"✓ PASS" if result.error_code == "NO_PATH_FOUND" else "✗ FAIL")
print()

# Test 5: Idempotency
print("[TEST 5] Idempotency (Cache Hit)")
print("-" * 70)
import time
request1 = create_routing_request(
    graph_id="test-graph-simple",
    source="A",
    destination="B",
    idempotency_key="manual-test-idem-001",
    algorithm="auto"
)
start = time.time()
result1 = service.compute_shortest_path(request1)
latency1 = (time.time() - start) * 1000

request2 = create_routing_request(
    graph_id="test-graph-simple",
    source="A",
    destination="B",
    idempotency_key="manual-test-idem-001",  # Same key
    algorithm="auto"
)
start = time.time()
result2 = service.compute_shortest_path(request2)
latency2 = (time.time() - start) * 1000

print(f"First Request: {latency1:.2f}ms")
print(f"Second Request (cached): {latency2:.2f}ms")
print(f"Results Match: {result1.path == result2.path and result1.cost == result2.cost}")
print(f"Cache Hit Faster: {latency2 < latency1}")
print(f"Expected: Second request much faster (<10ms)")
print(f"✓ PASS" if result1.path == result2.path and latency2 < 10 else "✗ FAIL")
print()

print("="*70)
print("VALIDATION COMPLETE")
print("="*70)
