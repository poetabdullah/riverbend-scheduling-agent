"""Alembic environment: runs against the connection the application hands in."""

from alembic import context
from sqlalchemy import create_engine

from riverbend.storage.models import Base

target_metadata = Base.metadata


def run_migrations_online() -> None:
    connection = context.config.attributes.get("connection")
    if connection is None:  # the `alembic` command line: use the URL from alembic.ini
        engine = create_engine(context.config.get_main_option("sqlalchemy.url") or "")
        with engine.connect() as new_connection:
            _run(new_connection)
        return
    _run(connection)


def _run(connection) -> None:  # type: ignore[no-untyped-def]  # alembic passes a plain Connection
    context.configure(connection=connection, target_metadata=target_metadata)
    with context.begin_transaction():
        context.run_migrations()


run_migrations_online()
