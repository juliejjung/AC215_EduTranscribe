"""An isolated memory demo must never fall back to the public tables."""
from types import SimpleNamespace

import pytest

from app import db_engine


@pytest.mark.parametrize("schema", ["public", "pg_catalog", "pg_temp", "a,public", "a;drop schema public"])
def test_reject_unsafe_schema_names(monkeypatch, schema):
    monkeypatch.setenv("DB_SCHEMA", schema)
    with pytest.raises(ValueError):
        db_engine.create_database_engine("postgresql+psycopg://localhost/test")


def test_schema_connection_has_no_public_fallback(monkeypatch):
    monkeypatch.setenv("DB_SCHEMA", "ms4_memory_demo")
    captured = {}

    def fake_engine(url, **options):
        captured.update(options)
        return SimpleNamespace(dialect=SimpleNamespace(name="postgresql"))

    monkeypatch.setattr(db_engine, "create_engine", fake_engine)
    db_engine.create_database_engine("postgresql+psycopg://localhost/test")
    assert captured["connect_args"] == {"options": "-csearch_path=ms4_memory_demo"}


def test_schema_cannot_silently_fall_back_to_sqlite(monkeypatch):
    monkeypatch.setenv("DB_SCHEMA", "ms4_memory_demo")
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("INSTANCE_UNIX_SOCKET", raising=False)
    with pytest.raises(ValueError):
        db_engine.create_database_engine()
