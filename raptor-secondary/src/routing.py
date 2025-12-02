from __future__ import annotations

from typing import Dict, Iterable, Tuple, List, Optional
import math


class Graph:
    """Directed weighted graph using adjacency dict."""

    def __init__(self) -> None:
        self._adj: Dict[str, Dict[str, float]] = {}

    def add_edge(self, source: str, target: str, weight: float) -> None:
        if source not in self._adj:
            self._adj[source] = {}
        self._adj[source][target] = weight
        if target not in self._adj:
            self._adj[target] = {}

    def neighbors(self, node: str) -> Dict[str, float]:
        return self._adj.get(node, {})

    def nodes(self) -> Iterable[str]:
        return self._adj.keys()

    def edges(self) -> Iterable[Tuple[str, str, float]]:
        for src, nbrs in self._adj.items():
            for dst, w in nbrs.items():
                yield src, dst, w

    @staticmethod
    def from_edge_list(edges: Iterable[Tuple[str, str, float]]) -> "Graph":
        g = Graph()
        for src, dst, w in edges:
            g.add_edge(src, dst, w)
        return g

    @classmethod
    def from_json_file(cls, path: str) -> "Graph":
        import json
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        edges: List[Tuple[str, str, float]] = [
            (e["source"], e["target"], e["weight"]) for e in data["edges"]
        ]
        return cls.from_edge_list(edges)

    def has_negative_weights(self) -> bool:
        return any(w < 0 for _, _, w in self.edges())


class NegativeCycleError(ValueError):
    pass


def dijkstra_shortest_path(graph: Graph, start: str, goal: str) -> Tuple[List[str], float]:
    if graph.has_negative_weights():
        raise ValueError("Dijkstra cannot run on graphs with negative weights")

    dist: Dict[str, float] = {node: math.inf for node in graph.nodes()}
    prev: Dict[str, Optional[str]] = {node: None for node in graph.nodes()}
    dist[start] = 0.0

    import heapq

    heap: List[Tuple[float, str]] = [(0.0, start)]
    visited = set()

    while heap:
        cost, node = heapq.heappop(heap)
        if node in visited:
            continue
        visited.add(node)
        if node == goal:
            return _reconstruct_path(prev, goal), cost

        for neighbor, weight in graph.neighbors(node).items():
            alt = cost + weight
            if alt < dist[neighbor]:
                dist[neighbor] = alt
                prev[neighbor] = node
                heapq.heappush(heap, (alt, neighbor))

    raise ValueError(f"No path found from {start} to {goal}")


def bellman_ford_shortest_path(graph: Graph, start: str, goal: str) -> Tuple[List[str], float]:
    dist: Dict[str, float] = {node: math.inf for node in graph.nodes()}
    prev: Dict[str, Optional[str]] = {node: None for node in graph.nodes()}
    dist[start] = 0.0

    nodes = list(graph.nodes())
    for _ in range(len(nodes) - 1):
        updated = False
        for u, v, w in graph.edges():
            if dist[u] + w < dist[v]:
                dist[v] = dist[u] + w
                prev[v] = u
                updated = True
        if not updated:
            break

    # Detect negative cycles
    for u, v, w in graph.edges():
        if dist[u] + w < dist[v]:
            raise NegativeCycleError(f"Negative cycle detected involving edge {u}->{v}")

    if dist[goal] == math.inf:
        raise ValueError(f"No path found from {start} to {goal}")

    return _reconstruct_path(prev, goal), dist[goal]


def shortest_path(graph: Graph, start: str, goal: str, prefer: str = "auto") -> Tuple[List[str], float]:
    """
    Compute shortest path choosing appropriate algorithm.
    prefer: "dijkstra", "bellman-ford", or "auto" (default)
    """
    prefer = prefer.lower()
    if prefer == "dijkstra":
        return dijkstra_shortest_path(graph, start, goal)
    if prefer == "bellman-ford":
        return bellman_ford_shortest_path(graph, start, goal)
    # auto
    if graph.has_negative_weights():
        return bellman_ford_shortest_path(graph, start, goal)
    return dijkstra_shortest_path(graph, start, goal)


def _reconstruct_path(prev: Dict[str, Optional[str]], goal: str) -> List[str]:
    path: List[str] = []
    node: Optional[str] = goal
    while node is not None:
        path.append(node)
        node = prev.get(node)
    return list(reversed(path))
