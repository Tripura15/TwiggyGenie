from __future__ import annotations

from collections.abc import Generator

from sqlalchemy import create_engine, event
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from backend.app.config import get_settings


class Base(DeclarativeBase):
    """SQLAlchemy declarative base for all Twiggy Genie models."""


def normalize_database_url(url: str) -> str:
    """Normalize Neon/cloud PostgreSQL URLs for SQLAlchemy + psycopg v3 while preserving SQLite."""
    cleaned = (url or "").strip()
    if cleaned.startswith("postgres://"):
        return "postgresql+psycopg://" + cleaned[len("postgres://") :]
    if cleaned.startswith("postgresql://") and not cleaned.startswith("postgresql+"):
        return "postgresql+psycopg://" + cleaned[len("postgresql://") :]
    return cleaned


def _is_sqlite(url: str) -> bool:
    return url.startswith("sqlite:")


def create_db_engine(database_url: str | None = None) -> Engine:
    url = normalize_database_url(database_url or get_settings().database_url)
    connect_args = {"check_same_thread": False} if _is_sqlite(url) else {}
    db_engine = create_engine(
        url,
        connect_args=connect_args,
        pool_pre_ping=not _is_sqlite(url),
        future=True,
    )

    if _is_sqlite(url):
        @event.listens_for(db_engine, "connect")
        def _set_sqlite_pragma(dbapi_connection, _connection_record):  # type: ignore[no-untyped-def]
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()

    return db_engine


engine = create_db_engine()
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)


def init_db(target_engine: Engine | None = None) -> None:
    """Create all database tables if they do not already exist."""
    # Import models so metadata is populated before create_all.
    from backend.app.db import models  # noqa: F401

    Base.metadata.create_all(bind=target_engine or engine)


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency yielding a scoped SQLAlchemy session."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
