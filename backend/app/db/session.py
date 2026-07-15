"""
Database engine and session setup.

`SessionLocal` is a factory for database sessions. `get_db` is a FastAPI
dependency that later endpoints will use (e.g. `db: Session = Depends(get_db)`)
to get a session that is automatically closed after the request finishes.

No tables are created here — that is Alembic's job (see backend/alembic/).
"""

from collections.abc import Generator

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import settings

engine = create_engine(settings.DATABASE_URL, pool_pre_ping=True, future=True)

SessionLocal = sessionmaker(bind=engine, autocommit=False, autoflush=False, future=True)


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
