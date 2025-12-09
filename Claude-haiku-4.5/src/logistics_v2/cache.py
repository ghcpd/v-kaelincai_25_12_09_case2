"""
Idempotency cache for route requests
"""

from typing import Optional, Tuple, Dict
import hashlib
import time


class IdempotencyCache:
    """Simple in-memory idempotency cache with TTL"""

    def __init__(self, ttl_seconds: int = 3600):
        self.cache: Dict[str, Tuple[str, float]] = {}  # key -> (result_json, timestamp)
        self.ttl_seconds = ttl_seconds

    def _make_key(self, graph_path: str, start: str, end: str) -> str:
        """Create cache key from request parameters"""
        key_str = f"{graph_path}:{start}:{end}"
        return hashlib.sha256(key_str.encode()).hexdigest()[:16]

    def get(self, graph_path: str, start: str, end: str) -> Optional[str]:
        """Get cached result if available and not expired"""
        key = self._make_key(graph_path, start, end)
        if key not in self.cache:
            return None

        result_json, timestamp = self.cache[key]
        if time.time() - timestamp > self.ttl_seconds:
            del self.cache[key]
            return None

        return result_json

    def put(self, graph_path: str, start: str, end: str, result_json: str) -> None:
        """Cache a result"""
        key = self._make_key(graph_path, start, end)
        self.cache[key] = (result_json, time.time())

    def clear(self) -> None:
        """Clear all cached entries"""
        self.cache.clear()

    def evict_expired(self) -> int:
        """Remove expired entries; return count removed"""
        now = time.time()
        expired = [
            k for k, (_, ts) in self.cache.items()
            if now - ts > self.ttl_seconds
        ]
        for k in expired:
            del self.cache[k]
        return len(expired)
