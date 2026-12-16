"""Lightweight Redis list queue with safe local/DB fallback."""

from __future__ import annotations

QUEUE_KEY = "mosaic:runs:queue"


def _get_redis_client(redis_url: str):
    if not redis_url.startswith("redis://"):
        return None
    try:
        import redis  # type: ignore[import-not-found]

        return redis.Redis.from_url(redis_url, decode_responses=True, socket_timeout=2.0)
    except Exception:
        return None


def enqueue_run_id(run_id: str, redis_url: str) -> bool:
    """Push run_id to Redis queue if configured and reachable; return True if pushed."""
    client = _get_redis_client(redis_url)
    if client is None:
        return False
    try:
        client.lpush(QUEUE_KEY, run_id)
        return True
    except Exception:
        return False


def dequeue_run_id(redis_url: str, timeout_seconds: int = 1) -> str | None:
    """Pop next run_id from Redis queue if configured and reachable."""
    client = _get_redis_client(redis_url)
    if client is None:
        return None
    try:
        item = client.brpop(QUEUE_KEY, timeout=timeout_seconds)
        if item and len(item) == 2:
            return str(item[1])
        return None
    except Exception:
        return None
