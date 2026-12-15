"""
Small cache + rate-limit layer with an optional Redis backend.

- REDIS_URL set and reachable -> Redis (shared by every worker / serverless instance, so limits hold
  across processes); otherwise an in-process memory backend with the same behaviour.
- Values are stored as JSON (Decimal / date become strings), never pickled: a value read back from a
  shared Redis can never execute code.
- Any Redis error falls back to memory for the rest of the process; caching must never break a page.

Used for: the admin dashboard / report aggregates (invalidated whenever an order changes) and the
fixed-window rate limits of the REST API and the support chat.
"""
from __future__ import annotations

import json
import threading
import time
from typing import Any, Callable

from app.core.config import settings
from app.core.logging_config import logger


class MemoryBackend:
    name = "memory"

    def __init__(self) -> None:
        self._data: dict[str, tuple[float, str]] = {}
        self._lock = threading.Lock()

    def get(self, key: str) -> str | None:
        with self._lock:
            item = self._data.get(key)
            if item is None:
                return None
            if item[0] < time.monotonic():
                self._data.pop(key, None)
                return None
            return item[1]

    def set(self, key: str, value: str, ttl: int) -> None:
        with self._lock:
            if len(self._data) > 5000:  # keep memory bounded: drop expired, then the oldest
                now = time.monotonic()
                for k in [k for k, (exp, _v) in self._data.items() if exp < now] or list(self._data)[:1000]:
                    self._data.pop(k, None)
            self._data[key] = (time.monotonic() + ttl, value)

    def incr(self, key: str, window: int) -> tuple[int, int]:
        with self._lock:
            now = time.monotonic()
            exp, raw = self._data.get(key, (0.0, "0"))
            if exp < now:
                exp, raw = now + window, "0"
            count = int(raw) + 1
            self._data[key] = (exp, str(count))
            return count, max(1, int(exp - now))

    def delete_prefix(self, prefix: str) -> None:
        with self._lock:
            for k in [k for k in self._data if k.startswith(prefix)]:
                self._data.pop(k, None)

    def clear(self) -> None:
        with self._lock:
            self._data.clear()


class RedisBackend:
    name = "redis"

    def __init__(self, url: str) -> None:
        import redis  # optional dependency

        self.client = redis.Redis.from_url(url, socket_timeout=0.5, socket_connect_timeout=0.5, decode_responses=True)
        self.client.ping()

    def get(self, key: str) -> str | None:
        return self.client.get(key)

    def set(self, key: str, value: str, ttl: int) -> None:
        self.client.setex(key, ttl, value)

    def incr(self, key: str, window: int) -> tuple[int, int]:
        pipe = self.client.pipeline()
        pipe.incr(key)
        pipe.expire(key, window, nx=True)
        pipe.ttl(key)
        count, _set, ttl = pipe.execute()
        return int(count), max(1, int(ttl if ttl and ttl > 0 else window))

    def delete_prefix(self, prefix: str) -> None:
        for k in self.client.scan_iter(match=prefix + "*", count=200):
            self.client.delete(k)

    def clear(self) -> None:
        self.delete_prefix("shoex:")


_backend: Any = None
_memory = MemoryBackend()
_lock = threading.Lock()
PREFIX = "shoex:"


def backend():
    global _backend
    if _backend is None:
        with _lock:
            if _backend is None:
                _backend = _memory
                if settings.REDIS_URL:
                    try:
                        _backend = RedisBackend(settings.REDIS_URL)
                        logger.info("Cache: using Redis backend")
                    except Exception as exc:  # no package / unreachable: memory works the same
                        logger.warning("Cache: Redis unavailable (%s), using in-process memory", type(exc).__name__)
    return _backend


def _fallback(exc: Exception) -> None:
    global _backend
    logger.warning("Cache: Redis error (%s), switching to in-process memory", type(exc).__name__)
    _backend = _memory


def get_json(key: str) -> Any:
    try:
        raw = backend().get(PREFIX + key)
    except Exception as exc:
        _fallback(exc)
        raw = _memory.get(PREFIX + key)
    return None if raw is None else json.loads(raw)


def set_json(key: str, value: Any, ttl: int) -> None:
    data = json.dumps(value, default=str, ensure_ascii=False)
    try:
        backend().set(PREFIX + key, data, ttl)
    except Exception as exc:
        _fallback(exc)
        _memory.set(PREFIX + key, data, ttl)


def cached(key: str, ttl: int, producer: Callable[[], Any]) -> Any:
    """Return the cached JSON value for key, computing and storing it on a miss."""
    value = get_json(key)
    if value is None:
        value = json.loads(json.dumps(producer(), default=str, ensure_ascii=False))  # same shape on hit and miss
        set_json(key, value, ttl)
    return value


def invalidate(prefix: str) -> None:
    try:
        backend().delete_prefix(PREFIX + prefix)
    except Exception as exc:
        _fallback(exc)
    _memory.delete_prefix(PREFIX + prefix)


def hit(key: str, limit: int, window: int) -> tuple[bool, int, int]:
    """Fixed-window rate limit. Returns (allowed, remaining, seconds until the window resets)."""
    try:
        count, reset = backend().incr(PREFIX + "rl:" + key, window)
    except Exception as exc:
        _fallback(exc)
        count, reset = _memory.incr(PREFIX + "rl:" + key, window)
    return count <= limit, max(0, limit - count), reset


def reset() -> None:
    """Clear everything (tests)."""
    try:
        backend().clear()
    except Exception:
        pass
    _memory.clear()


def db_scope(db) -> str:
    """Cache namespace for a database: in-memory SQLite engines (tests) get one each."""
    bind = db.get_bind()
    url = bind.url
    if url.get_backend_name() == "sqlite" and url.database in (None, "", ":memory:"):
        return f"sqlite-mem-{id(bind)}"
    return f"{url.get_backend_name()}:{url.host or ''}:{url.database or ''}"
