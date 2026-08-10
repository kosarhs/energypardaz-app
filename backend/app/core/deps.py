"""
Shared FastAPI dependencies.

`get_current_user` is not used by any of the 7 auth endpoints themselves
(they are all public - that's the point of a login flow), but every future
module (starting with `users/me`) will depend on it to know who is making
the request. It is added now because it's core JWT-verification plumbing,
per spec §4.1 ("every request authenticates via JWT").
"""

import uuid

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jwt import PyJWTError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import TokenType, decode_token
from app.db.session import get_db
from app.modules.users.models import User, UserRole

bearer_scheme = HTTPBearer(auto_error=False)


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    if credentials is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Not authenticated.")

    try:
        payload = decode_token(credentials.credentials)
    except PyJWTError:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired token.")

    if payload.get("type") != TokenType.access.value:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token type.")

    user = db.get(User, uuid.UUID(payload["sub"]))
    if user is None or not user.is_active:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found or inactive.")

    return user


def require_role(*allowed_roles: UserRole):
    """
    RBAC dependency factory - spec §4.6 ("RBAC enforced server-side ...
    every endpoint declares required role(s)") and §10 (role table). Usage:
    `current_user: User = Depends(require_role(UserRole.dept_admin, UserRole.super_admin))`.
    """

    def _check_role(current_user: User = Depends(get_current_user)) -> User:
        if current_user.role not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You do not have permission to perform this action.",
            )
        return current_user

    return _check_role


def block_mock_payment_endpoint() -> None:
    """
    SECURITY: guards the DEV/TEST-ONLY `mock-confirm-payment` /
    mock-callback` endpoints (`purchase`/`wallet` routers), which let an
    authenticated user resolve one of their OWN pending payments to
    "paid"/"success" WITHOUT any real payment gateway involvement at all.
    Found during a security review to have NO environment gate whatsoever -
    any customer could have called it directly (not just through the UI)
    to fraudulently credit their own wallet or mark their own order paid
    without ever paying.

    Blocks the endpoint (404, not 403, so its existence isn't revealed)
    whenever EITHER a real payment gateway is configured (`PAYMENT_GATEWAY`
    set to anything other than empty/mock - at that point these endpoints
    have no legitimate purpose left) OR `ENV=production`, as two
    independent guards so neither being misconfigured alone leaves this
    open. Tests keep working because `conftest.py` forces `PAYMENT_GATEWAY`
    empty by default.
    """
    if settings.ENV == "production" or settings.PAYMENT_GATEWAY:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not found.")
