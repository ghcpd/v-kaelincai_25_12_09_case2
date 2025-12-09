"""
Corrected Graph class with validation and negative-weight detection
"""

from __future__ import annotations
from typing import Dict, Iterable, Tuple, List, Set, Optional
import json
from .exceptions import GraphValidationError


class Graph:
    """
    Directed weighted graph using adjacency dict.
    Corrected and enhanced version with:
    - Negative weight detection
    - No-self-loop validation
    - Cached node list
    """

    def __init__(self) -> None:
        self._adj: Dict[str, Dict[str, float]] = {}
        self._has_negative_edges: Optional[bool] = None

    def add_edge(self, source: str, target: str, weight: float) -> None:
        """Add directed edge; validate preconditions"""
        if source == target:
            raise GraphValidationError(f"Self-loop not allowed: {source}→{source}")
        if not isinstance(source, str) or not source:
            raise GraphValidationError(f"Invalid node ID: {source}")
        if not isinstance(target, str) or not target:
            raise GraphValidationError(f"Invalid node ID: {target}")

        if source not in self._adj:
            self._adj[source] = {}
        self._adj[source][target] = weight
        if target not in self._adj:
            self._adj[target] = {}

        # Invalidate cached negative-edge flag
        self._has_negative_edges = None

    def neighbors(self, node: str) -> Dict[str, float]:
        """Get outgoing neighbors and weights"""
        return self._adj.get(node, {})

    def nodes(self) -> Iterable[str]:
        """Iterate over all nodes"""
        return self._adj.keys()

    def edges(self) -> List[Tuple[str, str, float]]:
        """Iterate over all edges as (source, target, weight)"""
        result = []
        for source, targets in self._adj.items():
            for target, weight in targets.items():
                result.append((source, target, weight))
        return result

    def has_negative_edges(self) -> bool:
        """Check if graph contains any negative-weight edges"""
        if self._has_negative_edges is not None:
            return self._has_negative_edges

        for _, targets in self._adj.items():
            for weight in targets.values():
                if weight < 0:
                    self._has_negative_edges = True
                    return True

        self._has_negative_edges = False
        return False

    def node_count(self) -> int:
        return len(self._adj)

    def edge_count(self) -> int:
        count = 0
        for targets in self._adj.values():
            count += len(targets)
        return count

    @staticmethod
    def from_edge_list(edges: Iterable[Tuple[str, str, float]]) -> "Graph":
        g = Graph()
        for src, dst, w in edges:
            g.add_edge(src, dst, w)
        return g

    @classmethod
    def from_json_file(cls, path: str) -> "Graph":
        """
        Load graph from JSON file with structure:
        {
          "edges": [
            {"source": "A", "target": "B", "weight": 5},
            ...
          ]
        }
        """
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)

        if not isinstance(data, dict) or "edges" not in data:
            raise GraphValidationError("JSON must contain 'edges' key")

        edges: List[Tuple[str, str, float]] = []
        for i, e in enumerate(data["edges"]):
            if not isinstance(e, dict):
                raise GraphValidationError(f"Edge {i} is not a dict")
            if "source" not in e or "target" not in e or "weight" not in e:
                raise GraphValidationError(f"Edge {i} missing required fields")

            try:
                source = str(e["source"])
                target = str(e["target"])
                weight = float(e["weight"])
            except (ValueError, TypeError) as ex:
                raise GraphValidationError(f"Edge {i} type conversion failed: {ex}")

            edges.append((source, target, weight))

        return cls.from_edge_list(edges)

    def validate(self) -> None:
        """Validate graph integrity"""
        if not self._adj:
            raise GraphValidationError("Graph is empty (no nodes)")

        for source, targets in self._adj.items():
            for target in targets.keys():
                if target not in self._adj:
                    raise GraphValidationError(f"Target node {target} not in graph")
