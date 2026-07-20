"""PostGIS (mapping database) connectivity via SQLAlchemy."""
from collections.abc import Iterator

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.core.config import settings


class Base(DeclarativeBase):
    """Declarative base for all PostGIS-backed models."""


engine = create_engine(
    settings.postgis_url,
    pool_pre_ping=True,
    future=True,
)

SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def get_session() -> Iterator[Session]:
    """FastAPI dependency: yields a PostGIS session and always closes it."""
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()
