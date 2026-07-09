"""A tiny async-safe TTL + LRU cache. No external dependencies."""

import asyncio
import time
from collections import OrderedDict
from typing import Any, Hashable


class TTLCache:
    """Async-safe cache with per-entry TTL and an LRU size cap.

    Values are stored with a monotonic expiry; expired entries are evicted lazily
    on read. When the size cap is exceeded, the least-recently-used entry is dropped.
    """

    def __init__(self, ttl: float, max_size: int) -> None:
        self.ttl = ttl
        self.max_size = max_size
        self._store: "OrderedDict[Hashable, tuple[float, Any]]" = OrderedDict()
        self._lock = asyncio.Lock()

    async def get(self, key: Hashable) -> Any | None:
        """Return the cached value, or None if missing/expired."""
        async with self._lock:
            item = self._store.get(key)
            if item is None:
                return None
            expiry, value = item
            if expiry < time.monotonic():
                self._store.pop(key, None)
                return None
            self._store.move_to_end(key)
            return value

    async def set(self, key: Hashable, value: Any) -> None:
        async with self._lock:
            self._store[key] = (time.monotonic() + self.ttl, value)
            self._store.move_to_end(key)
            while len(self._store) > self.max_size:
                self._store.popitem(last=False)

    async def clear(self) -> None:
        async with self._lock:
            self._store.clear()
