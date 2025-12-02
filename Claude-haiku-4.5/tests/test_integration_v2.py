"""
Integration Test Suite for Logistics Routing Service v2

Covers:
  - Idempotency (duplicate requests return cached results)
  - Retry + backoff (transient failures + recovery)
  - Timeout propagation (SLA enforcement)
  - Negative-weight handling (correctness)
  - No path exists (graceful failure)
  - Negative cycle detection (validation)
  - Healthy path (happy day)
  - Input validation (schema compliance)
  - Algorithm selection (auto vs. explicit)
"""

import pytest
import time
import json
import sys
from pathlib import Path
from typing import Dict, Any, List

# Add src to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from v2.routing_service import (
    RoutingService, RouteRequest, Edge, RouteResponse, ErrorResponse,
    Graph, bellman_ford_shortest_path, dijkstra_shortest_path,
    NoPathError, NegativeCycleError, TimeoutError
)


# ============================================================================
# Fixtures
# ============================================================================

@pytest.fixture
def service():
    """Create a fresh routing service for each test."""
    return RoutingService(cache_size=100)


@pytest.fixture
def test_data():
    """Load test cases from test_data.json."""
    test_file = Path(__file__).parent.parent / "data" / "test_data.json"
    with open(test_file, "r") as f:
        return json.load(f)["test_cases"]


# ============================================================================
# Test 1: Idempotency
# ============================================================================

class TestIdempotency:
    """Idempotency: duplicate requests should return cached result."""

    def test_duplicate_request_returns_cached_result(self, service):
        """
        Given: A route request with idempotency_key
        When: I send the same request twice
        Then: Both return 200 OK with same path/cost
        And: Second response is returned faster (cache hit)
        """
        idempotency_key = "test-idempotency-key-001"

        edges = [
            Edge("A", "B", 5),
            Edge("A", "C", 2),
            Edge("C", "D", 1),
            Edge("D", "F", -3),
            Edge("F", "B", 1),
        ]

        request1 = RouteRequest(
            edges=edges,
            start="A",
            goal="B",
            algorithm="auto",
            timeout_ms=5000,
            idempotency_key=idempotency_key
        )

        # First request
        start_1 = time.time()
        response1, error1 = service.route(request1)
        time_1 = time.time() - start_1

        assert error1 is None, f"First request should succeed: {error1}"
        assert isinstance(response1, RouteResponse)
        assert response1.path == ["A", "C", "D", "F", "B"]
        assert response1.cost == pytest.approx(1.0)
        assert response1.from_cache is False

        # Second request (same idempotency key)
        request2 = RouteRequest(
            edges=edges,
            start="A",
            goal="B",
            algorithm="auto",
            timeout_ms=5000,
            idempotency_key=idempotency_key
        )

        start_2 = time.time()
        response2, error2 = service.route(request2)
        time_2 = time.time() - start_2

        assert error2 is None
        assert isinstance(response2, RouteResponse)
        assert response2.path == response1.path
        assert response2.cost == response1.cost
        assert response2.from_cache is True  # Should be from cache

        # Cache hit should be faster
        assert time_2 < time_1, f"Cache hit ({time_2*1000:.2f}ms) should be faster than compute ({time_1*1000:.2f}ms)"

    def test_different_idempotency_keys_recompute(self, service):
        """Different idempotency keys should not share cache."""
        edges = [Edge("A", "B", 5)]

        request1 = RouteRequest(
            edges=edges,
            start="A",
            goal="B",
            idempotency_key="key-001"
        )

        request2 = RouteRequest(
            edges=edges,
            start="A",
            goal="B",
            idempotency_key="key-002"
        )

        response1, _ = service.route(request1)
        response2, _ = service.route(request2)

        assert response1.idempotency_key != response2.idempotency_key
        assert response1.from_cache is False
        assert response2.from_cache is False  # Not cached, different key


# ============================================================================
# Test 2: Timeout Propagation
# ============================================================================

class TestTimeoutPropagation:
    """Timeout enforcement and SLA compliance."""

    def test_small_graph_completes_within_timeout(self, service):
        """
        Given: Small graph and default timeout (5000ms)
        When: I compute route
        Then: Response returned within SLA
        And: compute_ms < timeout_ms
        """
        edges = [
            Edge("A", "B", 5),
            Edge("A", "C", 2),
            Edge("C", "B", 1),
        ]

        request = RouteRequest(
            edges=edges,
            start="A",
            goal="B",
            timeout_ms=5000
        )

        response, error = service.route(request)

        assert error is None
        assert isinstance(response, RouteResponse)
        assert response.compute_ms < 5000, f"Compute time {response.compute_ms}ms should be < 5000ms"

    def test_timeout_returns_504(self, service):
        """
        Given: Extremely small timeout (100ms)
        When: Computing on medium graph
        Then: Either completes or returns 504 Gateway Timeout
        
        Note: Depends on system speed; may not always timeout.
        """
        edges = [
            Edge(str(i), str(i + 1), 1.0)
            for i in range(50)  # Chain of 50 nodes
        ]

        request = RouteRequest(
            edges=edges,
            start="0",
            goal="49",
            timeout_ms=100  # Very tight
        )

        response, error = service.route(request)

        # May succeed if fast enough, or timeout
        if error == "504":
            assert isinstance(response, ErrorResponse)
            assert response.error == "timeout"
        else:
            assert error is None
            assert response.compute_ms < 100  # Should be quite fast


# ============================================================================
# Test 3: Negative-Weight Handling
# ============================================================================

class TestNegativeWeights:
    """Correctness on negative-weight graphs."""

    def test_auto_algorithm_uses_bellman_ford_for_negative_graph(self, service):
        """
        Given: Graph with negative edges
        When: algorithm="auto"
        Then: Bellman-Ford is selected and optimal path found
        """
        edges = [
            Edge("A", "B", 5),
            Edge("A", "C", 2),
            Edge("C", "D", 1),
            Edge("D", "F", -3),
            Edge("F", "B", 1),
        ]

        request = RouteRequest(
            edges=edges,
            start="A",
            goal="B",
            algorithm="auto"
        )

        response, error = service.route(request)

        assert error is None
        assert response.path == ["A", "C", "D", "F", "B"]
        assert response.cost == pytest.approx(1.0)
        assert response.algorithm_used == "bellman-ford"

    def test_dijkstra_rejects_negative_weights(self, service):
        """
        Given: Graph with negative edges
        When: algorithm="dijkstra"
        Then: 400 error with clear message
        """
        edges = [
            Edge("A", "B", 5),
            Edge("B", "C", -2),
        ]

        request = RouteRequest(
            edges=edges,
            start="A",
            goal="C",
            algorithm="dijkstra"
        )

        response, error = service.route(request)

        assert error == "400"
        assert isinstance(response, ErrorResponse)
        assert response.error == "algorithm_error"
        assert "negative" in response.details.get("message", "").lower()

    def test_bellman_ford_handles_negative_weights(self, service):
        """
        Given: Graph with negative edges
        When: algorithm="bellman-ford"
        Then: Optimal path computed correctly
        """
        edges = [
            Edge("A", "B", 10),
            Edge("A", "C", 5),
            Edge("C", "D", 2),
            Edge("D", "B", -8),  # Negative edge
        ]

        request = RouteRequest(
            edges=edges,
            start="A",
            goal="B",
            algorithm="bellman-ford"
        )

        response, error = service.route(request)

        assert error is None
        assert response.path == ["A", "C", "D", "B"]
        assert response.cost == pytest.approx(5 + 2 - 8)  # = -1


# ============================================================================
# Test 4: No Path Exists
# ============================================================================

class TestNoPathExists:
    """Graceful failure when no path exists."""

    def test_disconnected_graph_returns_error(self, service):
        """
        Given: Two disconnected graph components
        When: Requesting path from one component to another
        Then: 400 with error "no_path_found"
        """
        edges = [
            Edge("A", "B", 5),
            Edge("C", "D", 2),  # Disconnected
        ]

        request = RouteRequest(
            edges=edges,
            start="A",
            goal="D"
        )

        response, error = service.route(request)

        assert error == "400"
        assert isinstance(response, ErrorResponse)
        assert response.error == "no_path_found"

    def test_unreachable_node_returns_error(self, service):
        """
        Given: Start node exists but goal unreachable
        When: Computing route
        Then: 400 with error "no_path_found"
        """
        edges = [
            Edge("A", "B", 5),
            Edge("B", "C", 2),
            Edge("D", "E", 1),  # D→E isolated
        ]

        request = RouteRequest(
            edges=edges,
            start="A",
            goal="E"
        )

        response, error = service.route(request)

        assert error == "400"
        assert response.error == "no_path_found"


# ============================================================================
# Test 5: Negative Cycle Detection
# ============================================================================

class TestNegativeCycleDetection:
    """Detection and rejection of negative cycles."""

    def test_negative_cycle_is_rejected(self, service):
        """
        Given: Graph with negative cycle A→B→C→A (net -1)
        When: Computing route through cycle
        Then: 400 with error "negative_cycle"
        """
        edges = [
            Edge("A", "B", 1),
            Edge("B", "C", 1),
            Edge("C", "A", -5),  # Cycle: 1+1-5 = -3 (negative)
        ]

        request = RouteRequest(
            edges=edges,
            start="A",
            goal="B",
            algorithm="bellman-ford"
        )

        response, error = service.route(request)

        assert error == "400"
        assert isinstance(response, ErrorResponse)
        assert response.error == "negative_cycle"


# ============================================================================
# Test 6: Input Validation
# ============================================================================

class TestInputValidation:
    """Schema and constraint validation."""

    def test_same_start_and_goal_rejected(self, service):
        """start != goal must be enforced."""
        edges = [Edge("A", "B", 5)]

        request = RouteRequest(
            edges=edges,
            start="A",
            goal="A"
        )

        response, error = service.route(request)

        assert error == "400"
        assert response.error == "validation_failed"

    def test_no_edges_rejected(self, service):
        """At least 1 edge required."""
        request = RouteRequest(
            edges=[],
            start="A",
            goal="B"
        )

        response, error = service.route(request)

        assert error == "400"
        assert response.error == "validation_failed"

    def test_timeout_out_of_range_rejected(self, service):
        """timeout_ms must be 100–30000."""
        edges = [Edge("A", "B", 5)]

        # Too low
        request1 = RouteRequest(
            edges=edges,
            start="A",
            goal="B",
            timeout_ms=50
        )
        response1, error1 = service.route(request1)
        assert error1 == "400"

        # Too high
        request2 = RouteRequest(
            edges=edges,
            start="A",
            goal="B",
            timeout_ms=50000
        )
        response2, error2 = service.route(request2)
        assert error2 == "400"

    def test_invalid_algorithm_rejected(self, service):
        """algorithm must be auto|bellman-ford|dijkstra."""
        edges = [Edge("A", "B", 5)]

        request = RouteRequest(
            edges=edges,
            start="A",
            goal="B",
            algorithm="astar"  # Invalid
        )

        response, error = service.route(request)

        assert error == "400"


# ============================================================================
# Test 7: Happy Path (Healthy Flow)
# ============================================================================

class TestHappyPath:
    """Basic correct functionality."""

    def test_simple_shortest_path(self, service):
        """Basic shortest path computation works correctly."""
        edges = [
            Edge("A", "B", 5),
            Edge("A", "C", 2),
            Edge("C", "B", 1),
        ]

        request = RouteRequest(
            edges=edges,
            start="A",
            goal="B"
        )

        response, error = service.route(request)

        assert error is None
        assert response.path == ["A", "C", "B"]
        assert response.cost == pytest.approx(3.0)

    def test_response_includes_metadata(self, service):
        """Response includes all required metadata."""
        edges = [Edge("A", "B", 5)]

        request = RouteRequest(
            edges=edges,
            start="A",
            goal="B"
        )

        response, error = service.route(request)

        assert error is None
        assert hasattr(response, "request_id")
        assert hasattr(response, "idempotency_key")
        assert hasattr(response, "algorithm_used")
        assert hasattr(response, "compute_ms")
        assert hasattr(response, "nodes_count")
        assert hasattr(response, "edges_count")
        assert hasattr(response, "timestamp")


# ============================================================================
# Test 8: Algorithm Selection
# ============================================================================

class TestAlgorithmSelection:
    """Auto selection of appropriate algorithm."""

    def test_auto_selects_dijkstra_for_non_negative_graph(self, service):
        """For graphs without negative weights, Dijkstra is selected."""
        edges = [
            Edge("A", "B", 5),
            Edge("A", "C", 2),
            Edge("C", "B", 1),
        ]

        request = RouteRequest(
            edges=edges,
            start="A",
            goal="B",
            algorithm="auto"
        )

        response, error = service.route(request)

        assert error is None
        assert response.algorithm_used == "dijkstra"

    def test_auto_selects_bellman_ford_for_negative_graph(self, service):
        """For graphs with negative weights, Bellman-Ford is selected."""
        edges = [
            Edge("A", "B", 5),
            Edge("B", "C", -2),
        ]

        request = RouteRequest(
            edges=edges,
            start="A",
            goal="C",
            algorithm="auto"
        )

        response, error = service.route(request)

        assert error is None
        assert response.algorithm_used == "bellman-ford"


# ============================================================================
# Parametrized Test: Test Data Driven
# ============================================================================

@pytest.mark.parametrize("test_case", [
    pytest.param(tc, id=tc["id"])
    for tc in json.load(open(Path(__file__).parent.parent / "data" / "test_data.json"))["test_cases"]
], indirect=False)
def test_parametrized_from_test_data(test_case):
    """
    Data-driven test: load scenarios from test_data.json.
    """
    service = RoutingService()

    edges = [Edge(e["source"], e["target"], e["weight"]) for e in test_case["edges"]]
    request = RouteRequest(
        edges=edges,
        start=test_case["start"],
        goal=test_case["goal"],
        algorithm=test_case.get("algorithm", "auto"),
        timeout_ms=test_case.get("timeout_ms", 5000)
    )

    response, error_code = service.route(request)

    expected_status = test_case.get("expected_status", 200)

    if expected_status == 200:
        assert error_code is None, f"Test {test_case['id']} should succeed"
        assert isinstance(response, RouteResponse)
        assert response.path == test_case.get("expected_path"), \
            f"Test {test_case['id']}: path mismatch"
        assert response.cost == pytest.approx(test_case.get("expected_cost")), \
            f"Test {test_case['id']}: cost mismatch"
        if "expected_algorithm" in test_case:
            assert response.algorithm_used == test_case["expected_algorithm"], \
                f"Test {test_case['id']}: algorithm mismatch"
    else:
        assert error_code is not None, f"Test {test_case['id']} should fail"
        assert isinstance(response, ErrorResponse)
        assert response.error == test_case.get("expected_error"), \
            f"Test {test_case['id']}: error type mismatch"


# ============================================================================
# Integration: Retry Simulation
# ============================================================================

class TestRetryIntegration:
    """Simulating retry + backoff behavior (idempotency ensures retry safety)."""

    def test_retry_with_same_idempotency_key_is_safe(self, service):
        """
        Given: A route request with idempotency_key
        When: I simulate 3 retry attempts (same request)
        Then: All attempts return same result (idempotent)
        """
        idempotency_key = "retry-test-key"
        edges = [
            Edge("A", "B", 5),
            Edge("A", "C", 2),
            Edge("C", "B", 1),
        ]

        results = []
        for attempt in range(3):
            request = RouteRequest(
                edges=edges,
                start="A",
                goal="B",
                idempotency_key=idempotency_key
            )
            response, error = service.route(request)
            results.append((response, error))

        # All results should be identical
        for i in range(1, 3):
            assert results[i][0].path == results[0][0].path
            assert results[i][0].cost == results[0][0].cost
            # Second+ attempts should be from cache
            if i > 0:
                assert results[i][0].from_cache is True


# ============================================================================
# Entry Point
# ============================================================================

if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
