
"""Database engine configuration for SQLite and PostgreSQL."""

import os
from pathlib import Path

from sqlalchemy import create_engine, event
from sqlalchemy.engine import URL


def create_database_engine(database_url: str | None = None):
    """
    Create a SQLAlchemy engine.

    SQLite is used locally by default.
    PostgreSQL is selected with DATABASE_URL.
    """

    if database_url is None:
        database_url = os.getenv("DATABASE_URL")

    if database_url:
        # PostgreSQL or explicitly supplied SQLAlchemy URL.
        engine = create_engine(
            database_url,
            pool_pre_ping=True,
            pool_size=2,
            max_overflow=1,
            pool_timeout=30,
            pool_recycle=1800,
        )

    else:
        # Local SQLite fallback.
        db_path = Path(
            os.getenv(
                "DATABASE_PATH",
                "./data/assessment.db",
            )
        ).resolve()

        db_path.parent.mkdir(
            parents=True,
            exist_ok=True,
        )

        engine = create_engine(
            URL.create(
                "sqlite",
                database=str(db_path),
            ),
            connect_args={"timeout": 30},
        )

    # SQLite needs foreign key enforcement enabled explicitly.
    if engine.dialect.name == "sqlite":

        @event.listens_for(engine, "connect")
        def enable_foreign_keys(dbapi_connection, connection_record):
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()

    return engine
