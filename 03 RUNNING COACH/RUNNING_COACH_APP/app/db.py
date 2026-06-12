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

from app.config import DB_PATH

_SCHEMA_PATH = Path(__file__).parent / "schema.sql"


def _connect() -> sqlite3.Connection:
    conn = sqlite3.connect(str(DB_PATH), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON;")
    conn.execute("PRAGMA journal_mode=WAL;")
    return conn


def apply_schema(conn: sqlite3.Connection) -> None:
    """Apply schema.sql idempotently."""
    sql = _SCHEMA_PATH.read_text()
    conn.executescript(sql)
    conn.commit()


@contextmanager
def get_db() -> Generator[sqlite3.Connection, None, None]:
    """Context manager yielding a connection. Commits on clean exit, rolls back on exception."""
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
    from app.config import ensure_data_dir
    ensure_data_dir()
    with get_db() as conn:
        apply_schema(conn)
