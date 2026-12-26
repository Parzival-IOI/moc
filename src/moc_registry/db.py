"""PostgreSQL connection helper and schema initialization."""

from __future__ import annotations

from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator

import psycopg
from psycopg.rows import dict_row

from moc_registry.config import settings

SCHEMA_PATH = Path(__file__).resolve().parent / "schema.sql"


def connect(**kwargs: Any) -> psycopg.Connection:
    """Open a new connection to the configured database."""
    return psycopg.connect(
        host=settings.db_host,
        port=settings.db_port,
        dbname=settings.db_name,
        user=settings.db_name,
        password=settings.db_password,
        connect_timeout=10,
        **kwargs,
    )


def init_db() -> None:
    """Create all tables/indexes if they don't exist yet. The database itself
    must already exist (see ../postgres/create-db.sh)."""
    with get_connection() as conn:
        conn.execute(SCHEMA_PATH.read_text())


@contextmanager
def get_connection() -> Iterator[psycopg.Connection]:
    """Yield a connection with row access by column name. Commits on clean
    exit, rolls back on error."""
    # psycopg's own context manager does the commit/rollback and close.
    with connect(row_factory=dict_row) as conn:
        yield conn


if __name__ == "__main__":
    init_db()
    print(f"Initialized database {settings.db_name} at {settings.db_host}:{settings.db_port}")
