"""Shortest path algorithms with proper validation and error handling"""
from __future__ import annotations
from typing import Dict, List, Tuple, Optional, Protocol
import heapq
from abc import ABC, abstractmethod

from .models import Graph, GraphProperties
from .exceptions import NegativeCycleError, NoPathFoundError, ValidationError


class ShortestPathAlgorithm(Protocol):
    """Protocol for shortest path algorithms"""
    
    @abstractmethod
    def compute(self, graph: Graph, source: str, destination: str) -> Tuple[List[str], float]:
        """Compute shortest path and cost"""
        ...
    
    @abstractmethod
    def name(self) -> str:
        """Algorithm name"""
        ...


class DijkstraAlgorithm:
    """Dijkstra's algorithm - O(E log V) for non-negative weights"""
    
    def name(self) -> str:
        return "dijkstra"
    
    def compute(self, graph: Graph, source: str, destination: str) -> Tuple[List[str], float]:
        """
        Compute shortest path using Dijkstra's algorithm.
        
        FIXED ISSUES FROM V1:
        - Validates no negative weights before running
        - Marks nodes as visited only when finalized (popped from heap)
        - Proper stale entry handling
        """
        # CRITICAL: Validate preconditions
        if graph.has_negative_weights:
            raise ValidationError(
                "Dijkstra's algorithm requires non-negative edge weights",
                details={"algorithm": "dijkstra", "has_negative_weights": True}
            )
        
        # Validate source and destination exist
        node_ids = {node.id for node in graph.nodes}
        if source not in node_ids:
            raise ValidationError(f"Source node '{source}' not found in graph")
        if destination not in node_ids:
            raise ValidationError(f"Destination node '{destination}' not found in graph")
        
        # Build adjacency list
        adj = graph.adjacency_list
        
        # Distances and predecessors
        dist: Dict[str, float] = {source: 0.0}
        prev: Dict[str, Optional[str]] = {source: None}
        
        # Min-heap: (cost, node)
        heap: List[Tuple[float, str]] = [(0.0, source)]
        
        # FIXED: Only mark visited when popped (finalized), not on discovery
        visited = set()
        
        while heap:
            cost, node = heapq.heappop(heap)
            
            # If already finalized, skip (stale entry)
            if node in visited:
                continue
            
            # Mark as finalized NOW (not on discovery)
            visited.add(node)
            
            # Found destination
            if node == destination:
                return self._reconstruct_path(prev, destination), cost
            
            # Relax edges
            for neighbor, weight in adj.get(node, {}).items():
                if neighbor in visited:
                    continue  # Already finalized
                
                new_cost = cost + weight
                if new_cost < dist.get(neighbor, float('inf')):
                    dist[neighbor] = new_cost
                    prev[neighbor] = node
                    heapq.heappush(heap, (new_cost, neighbor))
        
        # No path found
        raise NoPathFoundError(
            f"No path from '{source}' to '{destination}'",
            source=source,
            destination=destination
        )
    
    def _reconstruct_path(self, prev: Dict[str, Optional[str]], destination: str) -> List[str]:
        """Reconstruct path from predecessor map"""
        path = []
        node = destination
        while node is not None:
            path.append(node)
            node = prev.get(node)
        return list(reversed(path))


class BellmanFordAlgorithm:
    """Bellman-Ford algorithm - O(VE) supports negative weights and detects cycles"""
    
    def name(self) -> str:
        return "bellman-ford"
    
    def compute(self, graph: Graph, source: str, destination: str) -> Tuple[List[str], float]:
        """
        Compute shortest path using Bellman-Ford algorithm.
        
        FEATURES:
        - Supports negative edge weights
        - Detects negative cycles (raises NegativeCycleError)
        - Returns correct shortest path for graphs with negative weights
        """
        # Validate source and destination exist
        node_ids = {node.id for node in graph.nodes}
        if source not in node_ids:
            raise ValidationError(f"Source node '{source}' not found in graph")
        if destination not in node_ids:
            raise ValidationError(f"Destination node '{destination}' not found in graph")
        
        # Initialize distances
        dist: Dict[str, float] = {node.id: float('inf') for node in graph.nodes}
        prev: Dict[str, Optional[str]] = {node.id: None for node in graph.nodes}
        dist[source] = 0.0
        
        # Relax edges V-1 times
        V = len(graph.nodes)
        for _ in range(V - 1):
            for edge in graph.edges:
                if dist[edge.source] + edge.weight < dist[edge.target]:
                    dist[edge.target] = dist[edge.source] + edge.weight
                    prev[edge.target] = edge.source
        
        # Check for negative cycles (V-th iteration)
        negative_cycle_edges = []
        for edge in graph.edges:
            if dist[edge.source] + edge.weight < dist[edge.target]:
                negative_cycle_edges.append(edge)
        
        if negative_cycle_edges:
            # Detect cycle nodes
            cycle_nodes = self._find_cycle(negative_cycle_edges[0].target, prev)
            cycle_cost = self._calculate_cycle_cost(cycle_nodes, graph)
            raise NegativeCycleError(
                "Graph contains a negative cycle, shortest path is undefined",
                cycle_nodes=cycle_nodes,
                cycle_cost=cycle_cost
            )
        
        # Check if destination is reachable
        if dist[destination] == float('inf'):
            raise NoPathFoundError(
                f"No path from '{source}' to '{destination}'",
                source=source,
                destination=destination
            )
        
        # Reconstruct path
        path = self._reconstruct_path(prev, destination)
        return path, dist[destination]
    
    def _reconstruct_path(self, prev: Dict[str, Optional[str]], destination: str) -> List[str]:
        """Reconstruct path from predecessor map"""
        path = []
        node = destination
        visited = set()
        while node is not None:
            if node in visited:
                break  # Cycle detected in path reconstruction
            path.append(node)
            visited.add(node)
            node = prev.get(node)
        return list(reversed(path))
    
    def _find_cycle(self, start_node: str, prev: Dict[str, Optional[str]]) -> List[str]:
        """Find cycle nodes starting from a node in the cycle"""
        visited = set()
        node = start_node
        
        # Traverse predecessors to find cycle
        while node not in visited:
            visited.add(node)
            node = prev.get(node)
            if node is None:
                break
        
        # Extract cycle
        if node is None:
            return [start_node]
        
        cycle = [node]
        current = prev.get(node)
        while current != node and current is not None:
            cycle.append(current)
            current = prev.get(current)
        
        return cycle
    
    def _calculate_cycle_cost(self, cycle_nodes: List[str], graph: Graph) -> float:
        """Calculate total cost of a cycle"""
        if len(cycle_nodes) < 2:
            return 0.0
        
        edge_map = {(e.source, e.target): e.weight for e in graph.edges}
        total_cost = 0.0
        
        for i in range(len(cycle_nodes)):
            current = cycle_nodes[i]
            next_node = cycle_nodes[(i + 1) % len(cycle_nodes)]
            weight = edge_map.get((current, next_node), 0.0)
            total_cost += weight
        
        return total_cost


class AlgorithmSelector:
    """Select optimal algorithm based on graph properties"""
    
    def __init__(self):
        self.dijkstra = DijkstraAlgorithm()
        self.bellman_ford = BellmanFordAlgorithm()
    
    def select(self, graph: Graph, properties: GraphProperties) -> ShortestPathAlgorithm:
        """
        Select algorithm based on graph properties.
        
        Strategy:
        - If negative weights: Bellman-Ford (required)
        - Else: Dijkstra (faster O(E log V) vs O(VE))
        """
        if properties.has_negative_weights:
            return self.bellman_ford
        else:
            return self.dijkstra
    
    def get_algorithm_by_name(self, name: str) -> ShortestPathAlgorithm:
        """Get algorithm by name"""
        algorithms = {
            "dijkstra": self.dijkstra,
            "bellman-ford": self.bellman_ford
        }
        if name not in algorithms:
            raise ValidationError(f"Unknown algorithm: {name}")
        return algorithms[name]
