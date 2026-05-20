"""Exact-key in-process caches.

This module only does *exact* key lookups (string/tuple equality) with a TTL
and bounded size. There is no semantic cache, no embedding lookup, no fuzzy
match — by design. Misses just call the underlying function.

Why in-process and not Redis? Single-replica deployment at this scale
(~50 calls/day, dashboard polled by a handful of operators) does not justify
the extra moving part. Switching to Redis later is a drop-in replacement —
the `Cache` wrapper is the only surface API the rest of the code touches.

Usage:
    from .cache import candidate_cache

    candidate_cache.set(candidate_id, row)
    row = candidate_cache.get(candidate_id)        # exact match or None
    candidate_cache.invalidate(candidate_id)
"""

from __future__ import annotations

import threading
from typing import Any, Callable, Generic, Hashable, TypeVar

from cachetools import TTLCache


K = TypeVar("K", bound=Hashable)
V = TypeVar("V")


class Cache(Generic[K, V]):
    """Thread-safe TTL cache with exact-key lookups."""

    __slots__ = ("_store", "_lock", "name")

    def __init__(self, name: str, *, maxsize: int, ttl_seconds: float) -> None:
        self.name = name
        self._store: TTLCache[K, V] = TTLCache(maxsize=maxsize, ttl=ttl_seconds)
        self._lock = threading.RLock()

    def get(self, key: K) -> V | None:
        with self._lock:
            return self._store.get(key)

    def set(self, key: K, value: V) -> None:
        if value is None:
            return
        with self._lock:
            self._store[key] = value

    def get_or_set(self, key: K, factory: Callable[[], V]) -> V:
        with self._lock:
            hit = self._store.get(key)
            if hit is not None:
                return hit
        value = factory()
        if value is not None:
            with self._lock:
                self._store[key] = value
        return value

    def invalidate(self, key: K) -> None:
        with self._lock:
            self._store.pop(key, None)

    def clear(self) -> None:
        with self._lock:
            self._store.clear()

    def __len__(self) -> int:
        with self._lock:
            return len(self._store)

    def stats(self) -> dict[str, Any]:
        with self._lock:
            return {
                "name": self.name,
                "size": len(self._store),
                "maxsize": self._store.maxsize,
                "ttl_seconds": self._store.ttl,
            }


# ── Concrete caches used across the app ─────────────────────────────────
# Keep TTLs short — the dashboard polls every 15s, and call rows change
# during a live call. Bigger TTLs would surface stale state.

candidate_cache: Cache[str, dict[str, Any]] = Cache(
    "candidate", maxsize=2048, ttl_seconds=60
)
candidate_phone_cache: Cache[str, dict[str, Any]] = Cache(
    "candidate_phone", maxsize=2048, ttl_seconds=60
)
call_cache: Cache[str, dict[str, Any]] = Cache(
    "call", maxsize=1024, ttl_seconds=30
)
analytics_cache: Cache[str, Any] = Cache(
    "analytics", maxsize=32, ttl_seconds=20
)


def all_stats() -> list[dict[str, Any]]:
    return [
        c.stats()
        for c in (candidate_cache, candidate_phone_cache, call_cache, analytics_cache)
    ]
