
"""Database engine configuration for SQLite and PostgreSQL."""

import os
import re
from pathlib import Path

from sqlalchemy import create_engine, event
from sqlalchemy.engine import URL, make_url


def create_database_engine(database_url=None):
    """Create an engine for local or cloud databases."""

    if database_url is None:
        database_url = os.getenv("DATABASE_URL")

    socket_path = os.getenv("INSTANCE_UNIX_SOCKET")
    schema = os.getenv("DB_SCHEMA", "")
    if schema and (not re.fullmatch(r"[a-z][a-z0-9_]{0,62}", schema)
                   or schema.startswith("pg_") or schema == "public"):
        raise ValueError("DB_SCHEMA must name a non-system PostgreSQL schema")
    postgres_options = {"options": f"-csearch_path={schema}"} if schema else {}

    if database_url:
        if schema and make_url(database_url).get_backend_name() != "postgresql":
            raise ValueError("DB_SCHEMA is supported only for PostgreSQL")
        # Local PostgreSQL or another explicit database URL.
        engine = create_engine(
            database_url,
            pool_pre_ping=True,
            pool_size=2,
            max_overflow=1,
            pool_timeout=30,
            pool_recycle=1800,
            connect_args=postgres_options,
        )

    elif socket_path:
        # Cloud Run -> Cloud SQL through Unix socket.
        db_user = os.getenv("DB_USER")
        db_password = os.getenv("DB_PASSWORD")
        db_name = os.getenv("DB_NAME")

        if not all([db_user, db_password, db_name]):
            raise ValueError(
                "Cloud SQL requires DB_USER, "
                "DB_PASSWORD, and DB_NAME"
            )

        cloud_sql_url = URL.create(
            drivername="postgresql+psycopg",
            username=db_user,
            password=db_password,
            database=db_name,
            query={"host": socket_path},
        )

        engine = create_engine(
            cloud_sql_url,
            pool_pre_ping=True,
            pool_size=2,
            max_overflow=1,
            pool_timeout=30,
            pool_recycle=1800,
            connect_args=postgres_options,
        )

    else:
        if schema:
            raise ValueError("DB_SCHEMA requires a configured PostgreSQL connection")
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

    if engine.dialect.name == "sqlite":

        @event.listens_for(engine, "connect")
        def enable_foreign_keys(
            dbapi_connection,
            connection_record,
        ):
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()

    return engine
