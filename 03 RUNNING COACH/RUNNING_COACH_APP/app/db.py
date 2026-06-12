"""
SQLite connection helper, migrations runner, row factory.
Usage:
    from app.db import get_db
    with get_db() as db:
        rows = db.execute("SELECT ...").fetchall()
"""
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Generator

_SCHEMA_PATH = Path(__file__).parent / "schema.sql"
_initialized = False


def _get_db_path() -> Path:
    """Always read from config at call time (allows runtime DATA_DIR override)."""
    from app.config import DB_PATH
    return DB_PATH


def _connect() -> sqlite3.Connection:
    conn = sqlite3.connect(str(_get_db_path()), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON;")
    conn.execute("PRAGMA journal_mode=WAL;")
    return conn


def apply_schema(conn: sqlite3.Connection) -> None:
    """Apply schema.sql idempotently."""
    sql = _SCHEMA_PATH.read_text()
    conn.executescript(sql)
    conn.commit()


def _ensure_initialized() -> None:
    """Lazy init: ensure DB and schema exist before first use."""
    global _initialized
    if _initialized:
        return
    import app.config as cfg
    cfg.ensure_data_dir()
    conn = _connect()
    try:
        apply_schema(conn)
        from app import seed
        seed.run(conn)
        conn.commit()
    finally:
        conn.close()
    _initialized = True


@contextmanager
def get_db() -> Generator[sqlite3.Connection, None, None]:
    """Context manager yielding a connection. Commits on clean exit, rolls back on exception."""
    _ensure_initialized()
    conn = _connect()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db() -> None:
    """Create DB, apply schema. Called once at startup."""
    global _initialized
    import app.config as cfg
    cfg.ensure_data_dir()
    conn = _connect()
    try:
        apply_schema(conn)
    finally:
        conn.close()
    _initialized = True
