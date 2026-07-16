"""
Refresh token revocation ("logout").

Access tokens and refresh tokens are stateless JWTs - the server doesn't
normally need to remember them. But that makes a real "logout" impossible
by default (the token stays valid until it expires on its own, even if the
user clicked "logout"). To fix that, every issued token carries a unique
`jti` (JWT ID). Revoking a token just means recording its `jti` in Redis
until the token's original expiry time - after that the token would have
expired anyway, so there's no need to remember it forever.

`POST /auth/refresh` also uses this: each time a refresh token is used, the
old one is revoked and a new one issued ("rotation"), so a stolen, already-used
refresh token can't be replayed.
"""

from datetime import datetime, timezone

from app.core.redis_client import redis_client


def _denylist_key(jti: str) -> str:
    return f"revoked_token:{jti}"


def revoke_token(jti: str, exp: int) -> None:
    ttl_seconds = max(int(exp) - int(datetime.now(timezone.utc).timestamp()), 1)
    redis_client.set(_denylist_key(jti), "1", ex=ttl_seconds)


def is_token_revoked(jti: str) -> bool:
    return bool(redis_client.exists(_denylist_key(jti)))
