"""Database engine, session management, and integrity checks."""

from __future__ import annotations

from collections.abc import Generator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from sqlalchemy import Engine, create_engine, event, text
from sqlalchemy.orm import Session, sessionmaker

from config.settings import get_settings
from src.utilities.logger import get_logger

logger = get_logger(__name__)

_ENGINE_CACHE: dict[str, Engine] = {}


def _enable_sqlite_foreign_keys(dbapi_connection: Any, connection_record: Any) -> None:
    """Enforce SQLite foreign key constraints on every new connection."""
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.execute("PRAGMA journal_mode=WAL")
    cursor.close()


def get_engine(database_url: str | None = None) -> Engine:
    """Return a cached SQLAlchemy Engine for the given or configured URL."""
    url = database_url or get_settings().database_url
    if url in _ENGINE_CACHE:
        return _ENGINE_CACHE[url]

    if url.startswith("sqlite:///"):
        raw_path = url[len("sqlite:///") :]
        if raw_path != ":memory:":
            Path(raw_path).parent.mkdir(parents=True, exist_ok=True)
        engine = create_engine(
            url,
            connect_args={"check_same_thread": False},
            echo=False,
            future=True,
        )
        event.listen(engine, "connect", _enable_sqlite_foreign_keys)
    else:
        engine = create_engine(url, echo=False, future=True)

    _ENGINE_CACHE[url] = engine
    return engine


def reset_engine_cache() -> None:
    """Dispose and clear cached engines (primarily for test isolation)."""
    for eng in _ENGINE_CACHE.values():
        eng.dispose()
    _ENGINE_CACHE.clear()


@contextmanager
def get_session(database_url: str | None = None) -> Generator[Session, None, None]:
    """Provide a transactional SQLAlchemy session with safe commit/rollback."""
    engine = get_engine(database_url)
    session_factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    session = session_factory()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def check_database_integrity(database_url: str | None = None) -> dict[str, Any]:
    """Run SQLite PRAGMA integrity and foreign-key checks and return status."""
    engine = get_engine(database_url)
    result: dict[str, Any] = {
        "integrity_ok": False,
        "foreign_keys_ok": False,
        "details": [],
    }
    try:
        with engine.connect() as conn:
            integrity_rows = conn.execute(text("PRAGMA integrity_check")).fetchall()
            fk_rows = conn.execute(text("PRAGMA foreign_key_check")).fetchall()
            integrity_vals = [r[0] for r in integrity_rows]
            result["integrity_ok"] = integrity_vals == ["ok"]
            result["foreign_keys_ok"] = len(fk_rows) == 0
            result["details"] = {
                "integrity_check": integrity_vals,
                "foreign_key_violations": len(fk_rows),
            }
    except Exception as exc:
        logger.exception("Database integrity check failed: %s", exc)
        result["details"] = {"error": str(exc)}
    return result
