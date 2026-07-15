"""
FastAPI application entry point.

This is intentionally minimal right now - just enough to start the server
and prove the container/setup works end to end. Real routers (auth, bills,
purchase, ...) will be added and included here one module at a time in
later steps.
"""

from fastapi import FastAPI

from app.core.config import settings

app = FastAPI(title=settings.APP_NAME)


@app.get("/health")
def health_check() -> dict[str, str]:
    """Simple liveness check used to verify the backend container is up."""
    return {"status": "ok"}
