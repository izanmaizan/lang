"""Rate limit in-memory per IP. Cukup untuk satu user lokal."""
import os
import time
from collections import defaultdict, deque

from .errors import RateLimited

WINDOW_S = 60
_hits: dict[str, deque] = defaultdict(deque)


def per_minute() -> int:
    return int(os.getenv("RATE_LIMIT_PER_MIN", "20"))


def reset() -> None:
    _hits.clear()


def check(key: str) -> None:
    limit = per_minute()
    if limit <= 0:
        return
    now = time.monotonic()
    bucket = _hits[key]
    while bucket and now - bucket[0] > WINDOW_S:
        bucket.popleft()
    if len(bucket) >= limit:
        raise RateLimited(f"Terlalu banyak request. Batas {limit}/menit.")
    bucket.append(now)
