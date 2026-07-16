"""
Simple Redis-backed rate limiter.

This implements a "fixed window" limiter: for a given key (e.g. a phone
number or IP address), allow at most `max_requests` within `window_seconds`,
then reject with HTTP 429 ("Too Many Requests") until the window resets.

Used for OTP requests and login attempts per spec §8 and the project's
non-negotiable security rules ("Rate-limit sensitive endpoints").
"""

from collections.abc import Callable

from fastapi import HTTPException, status

from app.core.redis_client import redis_client


def rate_limiter(key_prefix: str, max_requests: int, window_seconds: int) -> Callable[[str], None]:
    def check(key_suffix: str) -> None:
        key = f"ratelimit:{key_prefix}:{key_suffix}"
        current = redis_client.incr(key)
        if current == 1:
            redis_client.expire(key, window_seconds)
        if current > max_requests:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Too many requests. Please wait a bit before trying again.",
            )

    return check
