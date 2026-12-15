
"""Alembic configuration for the AC215 backend."""

from logging.config import fileConfig

from alembic import context

from app.db_engine import create_database_engine
from app.models import metadata
from app.chat_memory import metadata as chat_metadata


config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# Our existing SQLAlchemy table definitions.
target_metadata = [metadata, chat_metadata]


def run_migrations_offline():
    """Generate SQL without connecting to the database."""

    engine = create_database_engine()

    try:
        context.configure(
            url=engine.url.render_as_string(
                hide_password=False
            ),
            target_metadata=target_metadata,
            literal_binds=True,
            dialect_opts={"paramstyle": "named"},
        )

        with context.begin_transaction():
            context.run_migrations()

    finally:
        engine.dispose()


def run_migrations_online():
    """Run migrations against the configured database."""

    engine = create_database_engine()

    try:
        with engine.connect() as connection:
            context.configure(
                connection=connection,
                target_metadata=target_metadata,
                compare_type=True,
            )

            with context.begin_transaction():
                context.run_migrations()

    finally:
        engine.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
