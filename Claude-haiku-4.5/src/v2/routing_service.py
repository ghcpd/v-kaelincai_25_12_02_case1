"""
Logistics Routing Service v2 - Greenfield Replacement

Core service implementing:
  - Bellman-Ford shortest path (supports negative weights)
  - Input validation (no negative cycles, graph size limits)
  - Structured logging with request ID correlation
  - Idempotency via request ID + hash-based deduplication
  - Timeout enforcement with SLA propagation
  - Response metadata (algorithm used, compute time, node/edge counts)
"""

from __future__ import annotations

import logging
import time
import hashlib
import uuid
from typing import Dict, List, Tuple, Optional, Any
from dataclasses import dataclass, asdict
from datetime import datetime, UTC
import json

# Configure structured logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s [%(request_id)s] %(levelname)s: %(message)s'
)
logger = logging.getLogger(__name__)


# ============================================================================
# Data Models
# ============================================================================

@dataclass
class Edge:
    """Directed weighted edge in the graph."""
    source: str
    target: str
    weight: float

    def validate(self) -> None:
        """Validate edge constraints."""
        if not isinstance(self.source, str) or len(self.source) == 0:
            raise ValueError(f"Invalid source: {self.source}")
        if not isinstance(self.target, str) or len(self.target) == 0:
            raise ValueError(f"Invalid target: {self.target}")
        if self.source == self.target:
            raise ValueError(f"Self-loop not allowed: {self.source}→{self.source}")
        if not isinstance(self.weight, (int, float)):
            raise ValueError(f"Invalid weight type: {type(self.weight)}")
        if not (-1_000_000 <= self.weight <= 1_000_000):
            raise ValueError(f"Weight out of range: {self.weight}")


@dataclass
class RouteRequest:
    """Incoming route request."""
    edges: List[Edge]
    start: str
    goal: str
    algorithm: str = "auto"  # auto | bellman-ford | dijkstra
    timeout_ms: int = 5000
    idempotency_key: str = None

    def __post_init__(self):
        if self.idempotency_key is None:
            self.idempotency_key = str(uuid.uuid4())
        self.request_id = f"req_{datetime.now(UTC).strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6]}"

    def validate(self) -> None:
        """Validate request constraints."""
        if not self.edges or len(self.edges) == 0:
            raise ValueError("No edges provided")
        if len(self.edges) > 10_000:
            raise ValueError(f"Too many edges: {len(self.edges)} > 10,000")

        for edge in self.edges:
            edge.validate()

        if not self.start or len(self.start) == 0:
            raise ValueError("Start node not specified")
        if not self.goal or len(self.goal) == 0:
            raise ValueError("Goal node not specified")
        if self.start == self.goal:
            raise ValueError("Start and goal are the same")

        if self.algorithm not in ("auto", "bellman-ford", "dijkstra"):
            raise ValueError(f"Unknown algorithm: {self.algorithm}")

        if not (100 <= self.timeout_ms <= 30_000):
            raise ValueError(f"Timeout out of range: {self.timeout_ms}ms")


@dataclass
class RouteResponse:
    """Response containing computed route and metadata."""
    request_id: str
    idempotency_key: str
    path: List[str]
    cost: float
    algorithm_used: str
    compute_ms: float
    nodes_count: int
    edges_count: int
    timestamp: str
    from_cache: bool = False

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class ErrorResponse:
    """Error response."""
    request_id: str
    error: str
    details: Dict[str, str]
    timestamp: str

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


# ============================================================================
# Graph Data Structure
# ============================================================================

class Graph:
    """Directed weighted graph using adjacency list."""

    def __init__(self) -> None:
        self._adj: Dict[str, Dict[str, float]] = {}
        self._all_nodes: set = set()

    def add_edge(self, source: str, target: str, weight: float) -> None:
        """Add directed edge source → target with given weight."""
        if source not in self._adj:
            self._adj[source] = {}
        self._adj[source][target] = weight
        self._all_nodes.add(source)
        self._all_nodes.add(target)

    def neighbors(self, node: str) -> Dict[str, float]:
        """Return adjacent nodes and edge weights for a given node."""
        return self._adj.get(node, {})

    def nodes(self) -> set:
        """Return all nodes in the graph."""
        return self._all_nodes.copy()

    def edges(self) -> List[Tuple[str, str, float]]:
        """Return all edges as (source, target, weight) tuples."""
        edges = []
        for source, targets in self._adj.items():
            for target, weight in targets.items():
                edges.append((source, target, weight))
        return edges

    def has_negative_weights(self) -> bool:
        """Check if graph contains any negative-weight edges."""
        for _, targets in self._adj.items():
            for weight in targets.values():
                if weight < 0:
                    return True
        return False

    @staticmethod
    def from_edge_list(edges: List[Edge]) -> Graph:
        """Construct graph from list of Edge objects."""
        g = Graph()
        for edge in edges:
            g.add_edge(edge.source, edge.target, edge.weight)
        return g


# ============================================================================
# Shortest Path Algorithms
# ============================================================================

class AlgorithmError(Exception):
    """Base exception for algorithm errors."""
    pass


class TimeoutError(AlgorithmError):
    """Raised when algorithm exceeds timeout."""
    pass


class NegativeCycleError(AlgorithmError):
    """Raised when negative cycle is detected."""
    pass


class NoPathError(AlgorithmError):
    """Raised when no path exists."""
    pass


def bellman_ford_shortest_path(
    graph: Graph,
    start: str,
    goal: str,
    timeout_sec: float = 5.0
) -> Tuple[List[str], float]:
    """
    Bellman-Ford shortest path algorithm.

    Supports graphs with negative-weight edges.
    Detects and rejects negative cycles.

    Preconditions:
      - start and goal nodes exist in graph
      - No negative cycles reachable from start
      - timeout_sec > 0

    Time Complexity: O(V * E)
    Space Complexity: O(V)

    Args:
      graph: Graph object
      start: Start node ID
      goal: Goal node ID
      timeout_sec: Maximum computation time

    Returns:
      (path, cost) tuple; path is list of node IDs

    Raises:
      NoPathError: If no path from start to goal
      NegativeCycleError: If negative cycle detected
      TimeoutError: If timeout exceeded
    """
    start_time = time.time()

    nodes = list(graph.nodes())
    edges = graph.edges()

    if start not in nodes or goal not in nodes:
        raise ValueError(f"Invalid start or goal node")

    # Initialize distances
    dist: Dict[str, float] = {node: float("inf") for node in nodes}
    dist[start] = 0.0
    prev: Dict[str, Optional[str]] = {node: None for node in nodes}

    # Relax edges |V| - 1 times
    for _ in range(len(nodes) - 1):
        if time.time() - start_time > timeout_sec:
            raise TimeoutError(f"Bellman-Ford exceeded timeout ({timeout_sec}s)")

        relaxed = False
        for source, target, weight in edges:
            if dist[source] != float("inf") and dist[source] + weight < dist[target]:
                dist[target] = dist[source] + weight
                prev[target] = source
                relaxed = True

        if not relaxed:
            break  # No changes in this iteration; optimal found

    # Check for negative cycles
    if time.time() - start_time > timeout_sec:
        raise TimeoutError(f"Bellman-Ford exceeded timeout ({timeout_sec}s)")

    for source, target, weight in edges:
        if dist[source] != float("inf") and dist[source] + weight < dist[target]:
            raise NegativeCycleError("Negative cycle detected in graph")

    # Reconstruct path
    if dist[goal] == float("inf"):
        raise NoPathError(f"No path from {start} to {goal}")

    path = []
    node = goal
    while node is not None:
        path.append(node)
        node = prev[node]
    path.reverse()

    return path, dist[goal]


def dijkstra_shortest_path(
    graph: Graph,
    start: str,
    goal: str,
    timeout_sec: float = 5.0
) -> Tuple[List[str], float]:
    """
    Dijkstra shortest path algorithm.

    PRECONDITION: Graph must not contain negative-weight edges.

    Time Complexity: O((V + E) log V) with binary heap
    Space Complexity: O(V)

    Args:
      graph: Graph object
      start: Start node ID
      goal: Goal node ID
      timeout_sec: Maximum computation time

    Returns:
      (path, cost) tuple

    Raises:
      ValueError: If negative weights detected
      TimeoutError: If timeout exceeded
      NoPathError: If no path from start to goal
    """
    import heapq

    start_time = time.time()

    if graph.has_negative_weights():
        raise ValueError(
            "Dijkstra does not support negative-weight edges. "
            "Use algorithm='auto' or 'bellman-ford'."
        )

    nodes = list(graph.nodes())
    if start not in nodes or goal not in nodes:
        raise ValueError(f"Invalid start or goal node")

    dist: Dict[str, float] = {node: float("inf") for node in nodes}
    dist[start] = 0.0
    prev: Dict[str, Optional[str]] = {node: None for node in nodes}

    heap: List[Tuple[float, str]] = [(0.0, start)]
    visited = set()

    while heap:
        if time.time() - start_time > timeout_sec:
            raise TimeoutError(f"Dijkstra exceeded timeout ({timeout_sec}s)")

        cost, node = heapq.heappop(heap)

        if node in visited:
            continue

        visited.add(node)

        if node == goal:
            return _reconstruct_path(prev, goal), cost

        if cost > dist[node]:
            continue

        for neighbor, weight in graph.neighbors(node).items():
            new_cost = cost + weight
            if new_cost < dist[neighbor]:
                dist[neighbor] = new_cost
                prev[neighbor] = node
                heapq.heappush(heap, (new_cost, neighbor))

    raise NoPathError(f"No path from {start} to {goal}")


def _reconstruct_path(prev: Dict[str, Optional[str]], goal: str) -> List[str]:
    """Reconstruct path from predecessor map."""
    path = []
    node = goal
    while node is not None:
        path.append(node)
        node = prev.get(node)
    return list(reversed(path))


# ============================================================================
# Algorithm Selector & Validator
# ============================================================================

def select_algorithm(request: RouteRequest) -> str:
    """
    Select appropriate algorithm based on graph properties and user hint.

    Returns:
      Algorithm name: "bellman-ford" or "dijkstra"

    Raises:
      ValueError: If selection conflicts with preconditions
    """
    graph = Graph.from_edge_list(request.edges)
    has_negative = graph.has_negative_weights()

    if request.algorithm == "dijkstra":
        if has_negative:
            raise ValueError(
                "Dijkstra cannot be used with negative-weight edges. "
                "Use algorithm='auto' or 'bellman-ford'."
            )
        return "dijkstra"
    elif request.algorithm == "bellman-ford":
        return "bellman-ford"
    else:  # "auto"
        return "bellman-ford" if has_negative else "dijkstra"


# ============================================================================
# Main Routing Service
# ============================================================================

class RoutingService:
    """Stateless routing service with v2 capabilities."""

    def __init__(self, cache_size: int = 1000):
        """
        Initialize service.

        Args:
          cache_size: Maximum number of cached results (idempotency)
        """
        self._cache: Dict[str, Tuple[RouteResponse, float]] = {}  # idempotency_key → (response, timestamp)
        self._cache_size = cache_size
        self._cache_ttl_sec = 3600  # 1 hour

    def route(self, request: RouteRequest) -> Tuple[RouteResponse, Optional[str]]:
        """
        Compute shortest route.

        Args:
          request: RouteRequest object

        Returns:
          (RouteResponse, error_message) tuple
          - If error_message is None: response is valid
          - If error_message is not None: response is error response; error_message is HTTP status

        Side Effects:
          - Logs all steps with request_id
          - Caches result via idempotency_key
        """
        # Bind request ID to logger
        class_logger = logging.LoggerAdapter(
            logger,
            {"request_id": request.request_id}
        )

        class_logger.info(f"Route request: {request.start} → {request.goal}")

        # Step 1: Check idempotency cache
        cache_key = request.idempotency_key
        cached_response, cached_time = self._get_cached(cache_key)
        if cached_response:
            class_logger.info("Idempotency cache hit; returning cached result")
            cached_response.from_cache = True
            return cached_response, None

        # Step 2: Validate request
        try:
            request.validate()
            class_logger.info(f"Validation passed; {len(request.edges)} edges, {len(set(e.source for e in request.edges) | set(e.target for e in request.edges))} nodes")
        except ValueError as e:
            class_logger.warning(f"Validation failed: {e}")
            error_response = ErrorResponse(
                request_id=request.request_id,
                error="validation_failed",
                details={"message": str(e)},
                timestamp=datetime.utcnow().isoformat() + "Z"
            )
            return error_response, "400"

        # Step 3: Select algorithm
        try:
            algorithm = select_algorithm(request)
            class_logger.info(f"Algorithm selected: {algorithm}")
        except ValueError as e:
            class_logger.warning(f"Algorithm selection failed: {e}")
            error_response = ErrorResponse(
                request_id=request.request_id,
                error="algorithm_error",
                details={"message": str(e)},
                timestamp=datetime.utcnow().isoformat() + "Z"
            )
            return error_response, "400"

        # Step 4: Run shortest path algorithm with timeout
        compute_start = time.time()
        timeout_sec = request.timeout_ms / 1000.0
        graph = Graph.from_edge_list(request.edges)

        try:
            if algorithm == "bellman-ford":
                path, cost = bellman_ford_shortest_path(graph, request.start, request.goal, timeout_sec)
            else:  # dijkstra
                path, cost = dijkstra_shortest_path(graph, request.start, request.goal, timeout_sec)

            compute_ms = (time.time() - compute_start) * 1000.0

            response = RouteResponse(
                request_id=request.request_id,
                idempotency_key=request.idempotency_key,
                path=path,
                cost=cost,
                algorithm_used=algorithm,
                compute_ms=compute_ms,
                nodes_count=len(graph.nodes()),
                edges_count=len(request.edges),
                timestamp=datetime.utcnow().isoformat() + "Z",
                from_cache=False
            )

            # Cache result
            self._cache_put(cache_key, response)

            class_logger.info(f"Route computed successfully: {path} (cost={cost:.2f}, algorithm={algorithm}, compute_ms={compute_ms:.2f})")
            return response, None

        except TimeoutError as e:
            class_logger.warning(f"Timeout during computation: {e}")
            error_response = ErrorResponse(
                request_id=request.request_id,
                error="timeout",
                details={"message": str(e), "retry_after_sec": 5},
                timestamp=datetime.utcnow().isoformat() + "Z"
            )
            return error_response, "504"

        except NegativeCycleError as e:
            class_logger.warning(f"Negative cycle detected: {e}")
            error_response = ErrorResponse(
                request_id=request.request_id,
                error="negative_cycle",
                details={"message": str(e)},
                timestamp=datetime.utcnow().isoformat() + "Z"
            )
            return error_response, "400"

        except NoPathError as e:
            class_logger.warning(f"No path exists: {e}")
            error_response = ErrorResponse(
                request_id=request.request_id,
                error="no_path_found",
                details={"message": str(e)},
                timestamp=datetime.utcnow().isoformat() + "Z"
            )
            return error_response, "400"

        except Exception as e:
            class_logger.error(f"Unexpected error: {e}", exc_info=True)
            error_response = ErrorResponse(
                request_id=request.request_id,
                error="internal_error",
                details={"message": str(e)},
                timestamp=datetime.utcnow().isoformat() + "Z"
            )
            return error_response, "500"

    def _get_cached(self, key: str) -> Tuple[Optional[RouteResponse], Optional[float]]:
        """Retrieve cached response if fresh; return (response, timestamp) or (None, None)."""
        if key not in self._cache:
            return None, None
        response, timestamp = self._cache[key]
        age_sec = time.time() - timestamp
        if age_sec > self._cache_ttl_sec:
            del self._cache[key]
            return None, None
        return response, timestamp

    def _cache_put(self, key: str, response: RouteResponse) -> None:
        """Store response in cache; evict oldest if cache full."""
        if len(self._cache) >= self._cache_size:
            oldest_key = min(self._cache.keys(), key=lambda k: self._cache[k][1])
            del self._cache[oldest_key]
        self._cache[key] = (response, time.time())


# ============================================================================
# Main Entry Point
# ============================================================================

if __name__ == "__main__":
    # Example usage
    service = RoutingService()

    # Create a simple test request
    edges = [
        Edge("A", "B", 5),
        Edge("A", "C", 2),
        Edge("C", "D", 1),
        Edge("D", "F", -3),
        Edge("F", "B", 1),
        Edge("A", "E", 1),
        Edge("E", "B", 6),
    ]

    request = RouteRequest(
        edges=edges,
        start="A",
        goal="B",
        algorithm="auto",
        timeout_ms=5000
    )

    response, error_code = service.route(request)
    print(f"Response: {response.to_dict() if hasattr(response, 'to_dict') else response}")
    print(f"Error Code: {error_code}")
