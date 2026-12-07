"""Engine setup for SQLite: WAL, foreign keys, and explicit BEGIN IMMEDIATE for write units."""

from __future__ import annotations

import threading
from pathlib import Path
from typing import Any

from alembic import command
from alembic.config import Config
from sqlalchemy import Connection, Engine, create_engine, event
from sqlalchemy.engine import make_url
from sqlalchemy.pool import NullPool, StaticPool

MIGRATIONS_DIR = Path(__file__).parent / "migrations"
MEMORY_URL = "sqlite://"
# Alembic keeps its environment in module-level state, so migrations must not overlap.
_MIGRATION_LOCK = threading.Lock()


def file_url(path: Path) -> str:
    return f"sqlite:///{path}"


def make_engine(url: str) -> Engine:
    in_memory = make_url(url).database in (None, "", ":memory:")
    options: dict[str, Any] = {}
    if in_memory:
        # One shared connection keeps the in-memory database alive across threads (tests only).
        options = {"connect_args": {"check_same_thread": False}, "poolclass": StaticPool}
    else:
        # No pooling: each unit of work opens and closes its own connection, so none is left to GC.
        options = {"connect_args": {"timeout": 10}, "poolclass": NullPool}
    engine = create_engine(url, **options)

    @event.listens_for(engine, "connect")
    def _on_connect(dbapi_connection: Any, _record: object) -> None:
        # Take over transaction control from pysqlite so BEGIN IMMEDIATE is ours to issue.
        dbapi_connection.isolation_level = None
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        if not in_memory:
            cursor.execute("PRAGMA journal_mode=WAL")
        cursor.close()

    @event.listens_for(engine, "begin")
    def _on_begin(conn: Connection) -> None:
        mode = conn.get_execution_options().get("sqlite_begin", "DEFERRED")
        conn.exec_driver_sql(f"BEGIN {mode}")

    return engine


def migrate(engine: Engine) -> None:
    """Bring the schema to the latest Alembic revision (the same path for file and memory DBs)."""
    config = Config()
    config.set_main_option("script_location", str(MIGRATIONS_DIR))
    with _MIGRATION_LOCK, engine.begin() as connection:
        config.attributes["connection"] = connection
        command.upgrade(config, "head")
