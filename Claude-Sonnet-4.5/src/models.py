"""Data models for routing service v2"""
from __future__ import annotations
from typing import Dict, List, Optional, Literal
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum


class RequestState(Enum):
    """Request lifecycle states"""
    INIT = "init"
    VALIDATING = "validating"
    COMPUTING = "computing"
    SUCCESS = "success"
    FAILED = "failed"


class AlgorithmType(Enum):
    """Supported shortest path algorithms"""
    DIJKSTRA = "dijkstra"
    BELLMAN_FORD = "bellman-ford"
    A_STAR = "a-star"
    AUTO = "auto"


@dataclass
class GraphMetadata:
    """Graph metadata"""
    version: str
    created_at: datetime
    description: str = ""
    weight_unit: str = "distance_km"


@dataclass
class Node:
    """Graph node"""
    id: str
    label: str = ""
    coordinates: Optional[Dict[str, float]] = None


@dataclass
class Edge:
    """Graph edge with weight"""
    source: str
    target: str
    weight: float
    metadata: Dict = field(default_factory=dict)


@dataclass
class Graph:
    """Graph data structure"""
    graph_id: str
    metadata: GraphMetadata
    nodes: List[Node]
    edges: List[Edge]
    
    @property
    def adjacency_list(self) -> Dict[str, Dict[str, float]]:
        """Build adjacency list representation"""
        adj: Dict[str, Dict[str, float]] = {node.id: {} for node in self.nodes}
        for edge in self.edges:
            adj[edge.source][edge.target] = edge.weight
        return adj
    
    @property
    def has_negative_weights(self) -> bool:
        """Check if graph contains negative edge weights"""
        return any(edge.weight < 0 for edge in self.edges)
    
    def validate(self) -> List[str]:
        """Validate graph structure and return list of errors"""
        errors = []
        
        # Check node uniqueness
        node_ids = [node.id for node in self.nodes]
        if len(node_ids) != len(set(node_ids)):
            errors.append("Duplicate node IDs found")
        
        # Check edge references
        node_id_set = set(node_ids)
        for edge in self.edges:
            if edge.source not in node_id_set:
                errors.append(f"Edge source '{edge.source}' not in nodes")
            if edge.target not in node_id_set:
                errors.append(f"Edge target '{edge.target}' not in nodes")
        
        # Check graph size limits
        if len(self.nodes) > 100000:
            errors.append(f"Graph too large: {len(self.nodes)} nodes (max 100,000)")
        if len(self.edges) > 10000000:
            errors.append(f"Graph too large: {len(self.edges)} edges (max 10M)")
        
        return errors


@dataclass
class RoutingRequest:
    """Shortest path routing request"""
    graph_id: str
    source: str
    destination: str
    idempotency_key: str
    request_id: str
    algorithm: AlgorithmType = AlgorithmType.AUTO
    timeout_ms: int = 8000


@dataclass
class RoutingResult:
    """Shortest path routing result"""
    request_id: str
    status: Literal["success", "error"]
    path: Optional[List[str]] = None
    cost: Optional[float] = None
    algorithm_used: Optional[str] = None
    computation_time_ms: Optional[float] = None
    cache_hit: bool = False
    error_code: Optional[str] = None
    error_message: Optional[str] = None
    error_details: Optional[Dict] = None


@dataclass
class GraphProperties:
    """Computed graph properties for algorithm selection"""
    nodes: int
    edges: int
    has_negative_weights: bool
    has_negative_cycle: bool = False
    is_sparse: bool = True  # E < V log V
    
    @classmethod
    def from_graph(cls, graph: Graph) -> GraphProperties:
        """Compute properties from graph"""
        import math
        nodes = len(graph.nodes)
        edges = len(graph.edges)
        is_sparse = edges < nodes * math.log(nodes) if nodes > 1 else True
        
        return cls(
            nodes=nodes,
            edges=edges,
            has_negative_weights=graph.has_negative_weights,
            is_sparse=is_sparse
        )
