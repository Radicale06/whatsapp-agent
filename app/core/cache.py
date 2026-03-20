# app/core/cache.py - In-memory TTL cache

import time
import threading
from typing import Any, Optional
from dataclasses import dataclass

from app.config import settings


@dataclass
class CacheEntry:
    """A single cache entry with value and expiration time."""
    value: Any
    expires_at: float


class TTLCache:
    """Thread-safe in-memory cache with TTL support."""

    def __init__(self, ttl_seconds: int = None):
        self._cache: dict[str, CacheEntry] = {}
        self._lock = threading.RLock()
        self._ttl = ttl_seconds or settings.CACHE_TTL_SECONDS

    def get(self, key: str) -> Optional[Any]:
        """Get a value from cache. Returns None if not found or expired."""
        with self._lock:
            entry = self._cache.get(key)
            if entry is None:
                return None
            if time.time() > entry.expires_at:
                del self._cache[key]
                return None
            return entry.value

    def set(self, key: str, value: Any, ttl_seconds: int = None) -> None:
        """Set a value in cache with optional custom TTL."""
        ttl = ttl_seconds or self._ttl
        expires_at = time.time() + ttl
        with self._lock:
            self._cache[key] = CacheEntry(value=value, expires_at=expires_at)

    def delete(self, key: str) -> bool:
        """Delete a value from cache. Returns True if key existed."""
        with self._lock:
            if key in self._cache:
                del self._cache[key]
                return True
            return False

    def clear(self) -> None:
        """Clear all cache entries."""
        with self._lock:
            self._cache.clear()

    def cleanup_expired(self) -> int:
        """Remove all expired entries. Returns count of removed entries."""
        now = time.time()
        removed = 0
        with self._lock:
            expired_keys = [
                key for key, entry in self._cache.items()
                if now > entry.expires_at
            ]
            for key in expired_keys:
                del self._cache[key]
                removed += 1
        return removed

    def size(self) -> int:
        """Get the number of entries in cache."""
        with self._lock:
            return len(self._cache)


# Global cache instance for WhatsApp credentials
credentials_cache = TTLCache()
