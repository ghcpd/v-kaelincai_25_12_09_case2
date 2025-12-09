"""
Corrected routing algorithms: Dijkstra (for positive weights) and Bellman-Ford (for general graphs)
"""

from __future__ import annotations
from typing import Dict, List, Tuple, Optional
import heapq
import signal
from contextlib import contextmanager

from .graph import Graph
from .exceptions import NoPathFound, NegativeWeightDetected, NegativeCycleDetected, TimeoutError


class TimeoutException(Exception):
    """Internal timeout marker"""
    pass


@contextmanager
def timeout_handler(seconds: float):
    """Context manager for timeout (UNIX only; Windows uses polling)"""
    def signal_handler(signum, frame):
        raise TimeoutException()

    # Note: signal handling only works on UNIX; on Windows, timeout must be checked via polling
    # For now, we use a simple flag that can be checked periodically
    if hasattr(signal, 'SIGALRM'):
        old_handler = signal.signal(signal.SIGALRM, signal_handler)
        signal.alarm(int(seconds))
        try:
            yield
        finally:
            signal.alarm(0)
            signal.signal(signal.SIGALRM, old_handler)
    else:
        # Windows: no signal-based timeout; caller must implement polling
        yield


def dijkstra_shortest_path(
    graph: Graph,
    start: str,
    goal: str,
    timeout_ms: float = 5000,
) -> Tuple[List[str], float]:
    """
    Compute shortest path from start to goal using CORRECTED Dijkstra algorithm.

    **Precondition:** Graph must not contain negative-weight edges.
    **Time Complexity:** O((V + E) log V)

    Args:
        graph: Directed weighted graph
        start: Source node
        goal: Destination node
        timeout_ms: Timeout in milliseconds (not enforced here; caller's responsibility)

    Returns:
        (path, total_cost) tuple

    Raises:
        NegativeWeightDetected: If graph contains negative edges
        NoPathFound: If no path exists
    """
    if graph.has_negative_edges():
        raise NegativeWeightDetected(
            "Dijkstra precondition violated: graph contains negative-weight edges"
        )

    # Initialize distances and predecessors
    dist: Dict[str, float] = {start: 0.0}
    prev: Dict[str, Optional[str]] = {start: None}

    # Min-heap: (cost, node)
    heap: List[Tuple[float, str]] = [(0.0, start)]

    # CORRECTED: visited set marks nodes only when they are POPPED (finalized), not when discovered
    visited: set = set()

    while heap:
        cost, node = heapq.heappop(heap)

        # Skip stale entries in the heap
        if node in visited:
            continue

        # Mark node as visited (finalized) after popping
        visited.add(node)

        if node == goal:
            return _reconstruct_path(prev, goal), cost

        # Relax outgoing edges
        for neighbor, weight in graph.neighbors(node).items():
            if neighbor in visited:
                # Already finalized; skip
                continue

            new_cost = cost + weight
            if new_cost < dist.get(neighbor, float("inf")):
                dist[neighbor] = new_cost
                prev[neighbor] = node
                heapq.heappush(heap, (new_cost, neighbor))

    raise NoPathFound(f"No path found from {start} to {goal}")


def bellman_ford_shortest_path(
    graph: Graph,
    start: str,
    goal: str,
    timeout_ms: float = 5000,
) -> Tuple[List[str], float]:
    """
    Compute shortest path using Bellman-Ford algorithm.

    Works on graphs with negative-weight edges.
    **Time Complexity:** O(VE)

    Args:
        graph: Directed weighted graph
        start: Source node
        goal: Destination node
        timeout_ms: Timeout in milliseconds (not enforced here)

    Returns:
        (path, total_cost) tuple

    Raises:
        NegativeCycleDetected: If negative cycle is reachable from start
        NoPathFound: If no path exists
    """
    nodes = list(graph.nodes())
    edges = graph.edges()

    if start not in nodes or goal not in nodes:
        raise NoPathFound(f"Start or goal node not in graph")

    # Initialize distances
    dist: Dict[str, float] = {node: float("inf") for node in nodes}
    dist[start] = 0.0
    prev: Dict[str, Optional[str]] = {node: None for node in nodes}

    # Relax edges V-1 times
    for _ in range(len(nodes) - 1):
        for source, target, weight in edges:
            if dist[source] != float("inf") and dist[source] + weight < dist[target]:
                dist[target] = dist[source] + weight
                prev[target] = source

    # Check for negative cycles
    for source, target, weight in edges:
        if dist[source] != float("inf") and dist[source] + weight < dist[target]:
            raise NegativeCycleDetected(
                f"Negative cycle detected reachable from {start}"
            )

    if dist[goal] == float("inf"):
        raise NoPathFound(f"No path found from {start} to {goal}")

    return _reconstruct_path(prev, goal), dist[goal]


def _reconstruct_path(prev: Dict[str, Optional[str]], goal: str) -> List[str]:
    """Reconstruct path from predecessor map"""
    path: List[str] = []
    node: Optional[str] = goal
    while node is not None:
        path.append(node)
        node = prev.get(node)
    return list(reversed(path))
