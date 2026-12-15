from collections import deque
from threading import Lock
from time import monotonic

from fastapi import Request

from app.core.errors import AppError

_hits: dict[tuple[str, str], deque[float]] = {}
_lock = Lock()
_last_cleanup = 0.0


def rate_limit(bucket: str, limit: int, seconds: int):
    def check(request: Request) -> None:
        global _last_cleanup
        origin = request.client.host if request.client else "unknown"
        now = monotonic()
        with _lock:
            if now - _last_cleanup > 60:
                for key, hits in list(_hits.items()):
                    if hits[-1] <= now - 900:
                        del _hits[key]
                _last_cleanup = now
            hits = _hits.setdefault((bucket, origin), deque())
            while hits and hits[0] <= now - seconds:
                hits.popleft()
            if len(hits) >= limit:
                raise AppError(429, "rate_limited", "Too many requests. Wait a few minutes and try again.")
            hits.append(now)
    return check
