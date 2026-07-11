"""
Database module for the Interview Trainer Agent.

Provides SQLAlchemy engine, session factory, declarative Base,
database initialisation, and a dependency-injection generator for FastAPI.
"""

import logging
from typing import Generator

from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker, declarative_base, Session

from backend.config import get_settings, ensure_directories

logger = logging.getLogger(__name__)

# ── Settings ─────────────────────────────────────────────────────────────────
settings = get_settings()

# ── Engine ───────────────────────────────────────────────────────────────────
# ``check_same_thread=False`` is required for SQLite when used with FastAPI's
# threaded request handling.
engine = create_engine(
    settings.DATABASE_URL,
    connect_args={"check_same_thread": False},
    echo=settings.DEBUG,
    pool_pre_ping=True,
)


# Enable SQLite WAL mode and foreign-key enforcement on every connection.
@event.listens_for(engine, "connect")
def _set_sqlite_pragmas(dbapi_connection, connection_record):  # noqa: ANN001
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA journal_mode=WAL;")
    cursor.execute("PRAGMA foreign_keys=ON;")
    cursor.close()


# ── Session Factory ──────────────────────────────────────────────────────────
SessionLocal = sessionmaker(
    autocommit=False,
    autoflush=False,
    bind=engine,
)

# ── Declarative Base ─────────────────────────────────────────────────────────
Base = declarative_base()


# ── Initialisation ───────────────────────────────────────────────────────────
def init_db() -> None:
    """
    Create all tables defined by ORM models that inherit from ``Base``.

    This function also ensures that the required filesystem directories
    (database, uploads, reports, etc.) exist before any database operations.
    """
    ensure_directories()

    # Import models so that ``Base.metadata`` is fully populated before
    # ``create_all`` is called.  The import is intentionally placed here to
    # avoid circular-import issues at module level.
    import backend.models  # noqa: F401

    Base.metadata.create_all(bind=engine)
    logger.info("Database tables created / verified successfully.")


# ── Dependency ───────────────────────────────────────────────────────────────
def get_db() -> Generator[Session, None, None]:
    """
    FastAPI dependency that yields a database session and guarantees cleanup.

    Usage::

        @app.get("/items")
        def read_items(db: Session = Depends(get_db)):
            ...
    """
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
