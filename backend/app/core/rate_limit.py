"""Lightweight in-memory per-client rate limiter.

No external dependency; suitable for a single worker process. For multi-worker
deployments put this behind a shared store (Redis) — documented in the README.
"""
from __future__ import annotations

import time
from collections import defaultdict, deque

from app.core.config import settings

_hits: dict[str, deque] = defaultdict(deque)


def allow(key: str) -> bool:
    """Return True if this client is within the limit (and record the hit)."""
    now = time.monotonic()
    window = settings.rate_limit_window
    limit = settings.rate_limit_count
    q = _hits[key]
    while q and now - q[0] > window:
        q.popleft()
    if limit > 0 and len(q) >= limit:
        return False
    q.append(now)
    return True


def reset() -> None:
    """Clear all recorded hits (used by tests)."""
    _hits.clear()
