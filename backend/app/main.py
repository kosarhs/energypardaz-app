"""
FastAPI application entry point.

Real routers are added and included here one module at a time. So far:
- `auth` (§7): SMS OTP + username/password login, tokens, password reset.
"""

import logging

from fastapi import FastAPI

from app.core.config import settings
from app.modules.auth.router import router as auth_router

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

app = FastAPI(title=settings.APP_NAME)

app.include_router(auth_router)


@app.get("/health")
def health_check() -> dict[str, str]:
    """Simple liveness check used to verify the backend container is up."""
    return {"status": "ok"}
