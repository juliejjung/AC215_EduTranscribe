"""Run real Alembic upgrades in disposable schemas on a dedicated test database.

Set TEST_DATABASE_URL to a PostgreSQL database whose name ends in ``_test``.
The same test can target a local PostgreSQL service or a dedicated Cloud SQL
test database through an authenticated proxy. Neither is implied by a skip.
"""

import os
from pathlib import Path
import sys
import uuid

import pytest
from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.engine import make_url

BACKEND = Path(__file__).resolve().parents[2] / "src" / "backend"
sys.path.insert(0, str(BACKEND))

from app import chat_memory, database  # noqa: E402


@pytest.fixture
def migration_database(monkeypatch):
    url = os.environ.get("TEST_DATABASE_URL")
    if not url:
        pytest.skip("TEST_DATABASE_URL not set; PostgreSQL migration not exercised")
    parsed = make_url(url)
    if parsed.get_backend_name() != "postgresql" or not (parsed.database or "").endswith("_test"):
        pytest.fail("Use a dedicated PostgreSQL database with a name ending in _test")

    schema = f"ms5mig_{uuid.uuid4().hex}"
    admin = create_engine(url, pool_pre_ping=True)
    with admin.begin() as conn:
        conn.execute(text(f'CREATE SCHEMA "{schema}"'))
    monkeypatch.setenv("DATABASE_URL", url)
    monkeypatch.setenv("DB_SCHEMA", schema)
    monkeypatch.delenv("INSTANCE_UNIX_SOCKET", raising=False)
    cfg = Config(str(BACKEND / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND / "alembic"))
    try:
        yield cfg
    finally:
        database.get_sqlalchemy_engine().dispose()
        database.get_cached_postgres_engine.cache_clear()
        with admin.begin() as conn:
            conn.execute(text(f'DROP SCHEMA "{schema}" CASCADE'))
        admin.dispose()


def seed_historical_rows():
    with database.get_sqlalchemy_engine().begin() as conn:
        conn.execute(text("""INSERT INTO ocr_runs
            (run_id,record_id,status,verbatim,adult_readable)
            VALUES ('old-run','synthetic-old','completed','I lik dogs','I like dogs')"""))
        conn.execute(text("""INSERT INTO submissions
            (record_id,ai_status,ai_transcription,teacher_notes,review_status)
            VALUES ('synthetic-old','completed','I lik dogs','keep my note','edited')"""))
        conn.execute(text("""INSERT INTO teacher_reviews
            (review_id,run_id,record_id,teacher_transcription,
             teacher_interpretation,teacher_notes,review_status)
            VALUES ('old-review','old-run','synthetic-old','I lik dogs',
             'I like dogs','keep historical note','edited')"""))


@pytest.mark.parametrize("previous", [None, "457801b6bab9", "5d679ba79862"])
def test_postgres_upgrade_preserves_history_and_supports_reviews_and_chat(migration_database, previous):
    cfg = migration_database
    if previous:
        command.upgrade(cfg, previous)
        seed_historical_rows()
    command.upgrade(cfg, "head")
    command.upgrade(cfg, "head")  # A second upgrade must be a no-op.
    engine = database.get_sqlalchemy_engine()
    with engine.connect() as conn:
        assert conn.execute(text("SELECT version_num FROM alembic_version")).scalar_one() == ScriptDirectory.from_config(cfg).get_current_head()
    assert {"image_annotations", "uploaded_documents", "document_chat_turns"} <= set(inspect(engine).get_table_names())
    if previous:
        assert database.get_saved_submission("synthetic-old")["teacher_notes"] == "keep my note"
        assert database.get_run_reviews("old-run")[0]["teacher_notes"] == "keep historical note"

    run_id = database.create_ocr_run("synthetic-new")
    database.finalize_ocr_run(run_id, "synthetic-new", "I lik dogs", "I like dogs", False)
    review = database.save_run_review(run_id, "synthetic-new", "I lik dogs", "I like dogs", "synthetic migration check")
    assert database.get_run_reviews(run_id)[0]["review_id"] == review["review_id"]
    conversation = chat_memory.create_conversation("synthetic-new", {"ai_transcription": "I lik dogs"})
    assert chat_memory.list_conversations("synthetic-new")[0]["conversation_id"] == conversation
