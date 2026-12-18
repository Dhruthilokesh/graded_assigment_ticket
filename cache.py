"""Basic in-memory cache (plain dict) with time-based expiry, keyed per user."""
import copy
import os
import threading
import time
from typing import Any, Optional


class TTLCache:
    def __init__(self, ttl_seconds: int = 60):
        self.ttl = ttl_seconds
        self._store: dict[str, tuple[Any, float]] = {}
        self._lock = threading.Lock()

    def get(self, key: str) -> Optional[Any]:
        with self._lock:
            entry = self._store.get(key)
            if entry is None:
                return None
            value, expires_at = entry
            if time.time() >= expires_at:
                del self._store[key]
                return None
            return copy.deepcopy(value)

    def set(self, key: str, value: Any) -> None:
        with self._lock:
            self._store[key] = (copy.deepcopy(value), time.time() + self.ttl)

    def invalidate(self, key: str) -> None:
        with self._lock:
            self._store.pop(key, None)

    def clear(self) -> None:
        with self._lock:
            self._store.clear()


def tickets_key(user_id: int) -> str:
    """Per-user cache key so one user's data is never served to another."""
    return f"tickets:user:{user_id}"


ticket_cache = TTLCache(ttl_seconds=int(os.getenv("CACHE_TTL_SECONDS", "60")))
