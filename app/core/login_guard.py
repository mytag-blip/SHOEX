"""
Login brute-force protection (in-memory, per process).

- LOGIN_MAX_FAILURES wrong passwords for the same (IP, email) within LOGIN_LOCK_MINUTES lock that pair.
- 4x that many failures from one IP (any emails) lock the IP, which stops password spraying.
- A successful login clears the (IP, email) counter.
Locking by (IP, email) rather than by email alone avoids letting an attacker lock real customers out.
For several server instances, move this state to Redis or the database.
"""
from __future__ import annotations

import threading
import time
from collections import defaultdict, deque

from app.core.config import settings

_lock = threading.Lock()
_failures: dict[str, deque[float]] = defaultdict(deque)


def _window() -> float:
    return settings.LOGIN_LOCK_MINUTES * 60.0


def _prune(key: str, now: float) -> deque[float]:
    q = _failures[key]
    while q and now - q[0] > _window():
        q.popleft()
    return q


def _keys(ip: str, email: str) -> tuple[str, str]:
    return f"pair:{ip}|{email.strip().lower()}", f"ip:{ip}"


def seconds_locked(ip: str, email: str) -> int:
    """0 when the login may proceed, otherwise how many seconds until it may."""
    now = time.time()
    pair_key, ip_key = _keys(ip, email)
    with _lock:
        waits = []
        for key, limit in ((pair_key, settings.LOGIN_MAX_FAILURES), (ip_key, settings.LOGIN_MAX_FAILURES * 4)):
            q = _prune(key, now)
            if len(q) >= limit:
                waits.append(int(_window() - (now - q[-limit])) + 1)
        return max(waits, default=0)


def record_failure(ip: str, email: str) -> None:
    now = time.time()
    with _lock:
        for key in _keys(ip, email):
            _prune(key, now).append(now)


def record_success(ip: str, email: str) -> None:
    pair_key, _ip_key = _keys(ip, email)
    with _lock:
        _failures.pop(pair_key, None)


def reset() -> None:
    """Clear all counters (used by tests)."""
    with _lock:
        _failures.clear()
