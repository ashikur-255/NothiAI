"""Database engine/session management. Supports PostgreSQL (production) and SQLite (dev/tests)."""
from __future__ import annotations

from contextlib import contextmanager
from typing import Iterator

from sqlalchemy import create_engine, event
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.core.config import settings


class Base(DeclarativeBase):
    pass


def _build_engine(url: str) -> Engine:
    if url.startswith("sqlite"):
        engine = create_engine(
            url,
            echo=settings.DB_ECHO,
            connect_args={"check_same_thread": False, "timeout": 30},
            future=True,
        )

        @event.listens_for(engine, "connect")
        def _sqlite_pragmas(dbapi_conn, _record):  # pragma: no cover - trivial
            cur = dbapi_conn.cursor()
            cur.execute("PRAGMA foreign_keys=ON")
            cur.execute("PRAGMA journal_mode=WAL")
            cur.execute("PRAGMA busy_timeout=30000")
            cur.close()

        return engine
    return create_engine(
        url,
        echo=settings.DB_ECHO,
        pool_pre_ping=True,
        pool_size=10,
        max_overflow=20,
        future=True,
    )


engine = _build_engine(settings.DATABASE_URL)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False, class_=Session)


def get_db() -> Iterator[Session]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


@contextmanager
def session_scope() -> Iterator[Session]:
    """Transactional scope for workers/scripts: commit on success, rollback on error."""
    db = SessionLocal()
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def detect_and_init_pgvector(conn) -> bool:
    """Detect whether the PostgreSQL `vector` extension is available and enable it if so."""
    from app.database.types import set_pgvector_available

    if conn.dialect.name != "postgresql":
        set_pgvector_available(False)
        return False
    if settings.USE_PGVECTOR == "false":
        set_pgvector_available(False)
        return False
    row = conn.exec_driver_sql("SELECT 1 FROM pg_available_extensions WHERE name = 'vector'").first()
    if row is not None:
        conn.exec_driver_sql("CREATE EXTENSION IF NOT EXISTS vector")
        set_pgvector_available(True)
        return True
    set_pgvector_available(False)
    return False


def init_db() -> None:
    """Create tables (dev/test convenience) and detect pgvector capability."""
    import app.models  # noqa: F401  ensure models are registered

    if engine.dialect.name == "postgresql":
        with engine.begin() as conn:
            detect_and_init_pgvector(conn)
    if settings.AUTO_CREATE_TABLES:
        Base.metadata.create_all(bind=engine)
