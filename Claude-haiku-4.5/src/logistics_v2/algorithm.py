"""
Algorithm selection logic based on graph properties
"""

from .graph import Graph


class AlgorithmSelector:
    """Select optimal algorithm based on graph properties"""

    @staticmethod
    def select(graph: Graph) -> str:
        """
        Analyze graph and select best algorithm.

        Returns:
            "dijkstra" for graphs with all non-negative weights (O(E log V))
            "bellman_ford" for graphs with negative weights (O(VE))
        """
        if graph.has_negative_edges():
            return "bellman_ford"
        return "dijkstra"

    @staticmethod
    def explain(algorithm: str, graph: Graph) -> str:
        """Provide reasoning for algorithm choice"""
        has_neg = graph.has_negative_edges()
        if algorithm == "dijkstra":
            return f"No negative edges detected (has_negative={has_neg}); using Dijkstra O(E log V)"
        else:
            return f"Negative edges detected (has_negative={has_neg}); using Bellman-Ford O(VE)"
