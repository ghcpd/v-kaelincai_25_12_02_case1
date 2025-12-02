"""Graph loader with caching and validation"""
from __future__ import annotations
import json
from pathlib import Path
from typing import Dict, Optional
from datetime import datetime

from .models import Graph, GraphMetadata, Node, Edge
from .exceptions import GraphLoadError, ValidationError


class GraphLoader:
    """Load and validate graphs from JSON files"""
    
    def __init__(self, data_dir: str = "data"):
        self.data_dir = Path(data_dir)
        self._cache: Dict[str, Graph] = {}
    
    def load(self, graph_id: str, use_cache: bool = True) -> Graph:
        """Load graph from file or cache"""
        if use_cache and graph_id in self._cache:
            return self._cache[graph_id]
        
        graph = self._load_from_file(graph_id)
        
        # Validate graph
        errors = graph.validate()
        if errors:
            raise ValidationError(
                f"Graph validation failed: {', '.join(errors)}",
                details={"graph_id": graph_id, "errors": errors}
            )
        
        # Cache the graph
        self._cache[graph_id] = graph
        return graph
    
    def _load_from_file(self, graph_id: str) -> Graph:
        """Load graph from JSON file"""
        # Try multiple file patterns
        possible_paths = [
            self.data_dir / f"{graph_id}.json",
            self.data_dir / graph_id / "graph.json",
        ]
        
        for path in possible_paths:
            if path.exists():
                try:
                    return self._parse_json_file(path, graph_id)
                except Exception as e:
                    raise GraphLoadError(
                        f"Failed to parse graph file: {path}",
                        details={"graph_id": graph_id, "path": str(path), "error": str(e)}
                    )
        
        raise GraphLoadError(
            f"Graph file not found: {graph_id}",
            details={"graph_id": graph_id, "searched_paths": [str(p) for p in possible_paths]}
        )
    
    def _parse_json_file(self, path: Path, graph_id: str) -> Graph:
        """Parse JSON file into Graph object"""
        with open(path, 'r', encoding='utf-8') as f:
            data = json.load(f)
        
        # Parse metadata (optional)
        metadata_data = data.get("metadata", {})
        metadata = GraphMetadata(
            version=metadata_data.get("version", "1.0"),
            created_at=datetime.fromisoformat(metadata_data["created_at"]) 
                if "created_at" in metadata_data 
                else datetime.now(),
            description=metadata_data.get("description", ""),
            weight_unit=metadata_data.get("weight_unit", "distance_km")
        )
        
        # Parse nodes (optional, can be inferred from edges)
        nodes_data = data.get("nodes", [])
        if nodes_data:
            nodes = [
                Node(
                    id=n["id"],
                    label=n.get("label", n["id"]),
                    coordinates=n.get("coordinates")
                )
                for n in nodes_data
            ]
        else:
            # Infer nodes from edges
            node_ids = set()
            for edge_data in data.get("edges", []):
                node_ids.add(edge_data["source"])
                node_ids.add(edge_data["target"])
            nodes = [Node(id=node_id) for node_id in sorted(node_ids)]
        
        # Parse edges
        edges = [
            Edge(
                source=e["source"],
                target=e["target"],
                weight=float(e["weight"]),
                metadata=e.get("metadata", {})
            )
            for e in data.get("edges", [])
        ]
        
        return Graph(
            graph_id=graph_id,
            metadata=metadata,
            nodes=nodes,
            edges=edges
        )
    
    def clear_cache(self):
        """Clear graph cache"""
        self._cache.clear()
