"""
Shared Redis connection.

Redis is our fast, shared, in-memory store (per spec §3: "Cache / Queue").
Right now it's used for two things in the auth module:
- temporarily storing OTP codes (they expire on their own after a few
  minutes, which Redis does natively via `ex=...`)
- rate limiting and refresh-token revocation

Using Redis for this (instead of an in-process Python dict) is what keeps
the backend stateless (spec §4.1) - any backend container can read/write
the same data, so it's safe to run multiple backend containers at once.
"""

import redis

from app.core.config import settings

redis_client = redis.Redis.from_url(settings.REDIS_URL, decode_responses=True)
