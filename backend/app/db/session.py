"""SQLAlchemy 2.x engine, explicit dialect selection, Neon pooling, and session lifecycle."""

from __future__ import annotations

from collections.abc import Generator
from sqlalchemy import create_engine, event
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import NullPool

from app.config import normalize_db_url, settings


def _set_sqlite_pragma(dbapi_connection, _connection_record) -> None:
    """Enforce SQLite foreign keys on every connection."""
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.close()


def create_db_engine(database_url: str | None = None, *, for_migrations: bool = False) -> Engine:
    """Create a SQLAlchemy engine with explicit dialect handling (no silent fallback)."""
    url = normalize_db_url(database_url) if database_url else settings.database_url

    if url.startswith("sqlite"):
        eng = create_engine(url, connect_args={"check_same_thread": False}, future=True)
        event.listen(eng, "connect", _set_sqlite_pragma)
        return eng

    if url.startswith("postgresql"):
        connect_args = {
            "connect_timeout": 10,
            # Disable server-side prepared statements for Neon PgBouncer transaction pooling
            "prepare_threshold": None,
        }
        if for_migrations:
            return create_engine(url, poolclass=NullPool, connect_args=connect_args, future=True)

        return create_engine(
            url,
            pool_pre_ping=True,
            pool_size=5,
            max_overflow=5,
            pool_recycle=300,
            connect_args=connect_args,
            future=True,
        )

    raise ValueError(f"Unsupported database URL dialect (expected sqlite or postgresql).")


engine = create_db_engine()
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)


def init_db(target_engine: Engine | None = None) -> None:
    """Create tables for local/test SQLite runs; PostgreSQL schema is managed by Alembic."""
    from app.db import models  # noqa: F401
    from app.db.base import Base

    eng = target_engine or engine
    Base.metadata.create_all(bind=eng)


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency providing an isolated, rollback-safe DB session."""
    db = SessionLocal()
    try:
        yield db
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()
