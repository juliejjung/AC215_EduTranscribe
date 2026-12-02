"""Exercise the team's actual Alembic chain against fresh and historical databases."""
from pathlib import Path
import json
import sqlite3
import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import inspect
from app import database, chat_memory, review_priority

ROOT = Path(__file__).resolve().parents[1]
HEAD = 'b3f1c2d4e5a6'


def config(path, monkeypatch):
    for key in ['DB_SCHEMA', 'INSTANCE_UNIX_SOCKET', 'DATABASE_URL']:
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv('DATABASE_PATH', str(path))
    monkeypatch.setattr(database, 'DB_PATH', path)
    cfg = Config(str(ROOT / 'alembic.ini'))
    cfg.set_main_option('script_location', str(ROOT / 'alembic'))
    return cfg


def seed(path):
    with sqlite3.connect(path) as c:
        c.execute("INSERT INTO ocr_runs (run_id,record_id,status,verbatim,adult_readable) VALUES ('old-run','old-record','completed','I lik dogs','I like dogs')")
        c.execute("INSERT INTO submissions (record_id,ai_status,ai_transcription,teacher_notes,review_status) VALUES ('old-record','completed','I lik dogs','keep my note','edited')")
        c.execute("INSERT INTO teacher_reviews (review_id,run_id,record_id,teacher_transcription,teacher_interpretation,teacher_notes,review_status) VALUES ('old-review','old-run','old-record','I lik dogs','I like dogs','keep historical note','edited')")


@pytest.mark.parametrize('previous', [None, '457801b6bab9', '5d679ba79862'])
def test_upgrade_preserves_historical_rows_and_supports_new_priority_chat(tmp_path, monkeypatch, previous):
    path=tmp_path/'migration.db';cfg=config(path,monkeypatch)
    if previous:
        command.upgrade(cfg,previous)
        seed(path)
        if previous=='5d679ba79862':
            with sqlite3.connect(path) as c:
                c.execute("UPDATE ocr_runs SET priority_score=.7,priority_flag=1,priority_model_version='old-four-feature'")
    command.upgrade(cfg,'head')
    command.upgrade(cfg,'head')  # Alembic versioning makes a second upgrade a no-op.
    engine=database.get_sqlalchemy_engine()
    try:
        assert 'submission_priorities' not in inspect(engine).get_table_names()
        assert 'uploaded_documents' in inspect(engine).get_table_names()
        assert {'priority_score','priority_flag','priority_model_version','priority_assessment_json'} <= {x['name'] for x in inspect(engine).get_columns('ocr_runs')}
    finally:engine.dispose()
    if previous:
        saved=database.get_saved_submission('old-record')
        assert saved['teacher_notes']=='keep my note'
        assert database.get_run_reviews('old-run')[0]['teacher_notes']=='keep historical note'
        assert database.get_submission_priority('old-record') is None
        if previous=='5d679ba79862':
            assert database.get_ocr_run('old-run')['priority_score']==.7
    raw={'verbatim':'I lik dogs','adult_readable':'I like dogs','needs_review':True,'uncertain_spans':[]}
    payload=review_priority.from_features(review_priority.extract_features(1,raw),raw['verbatim'],raw['adult_readable'],1)
    run=database.create_ocr_run('new-record')
    database.finalize_ocr_run(run,'new-record',raw['verbatim'],raw['adult_readable'],True,priority_assessment=payload)
    historical=database.get_ocr_run(run)
    assert historical['priority_score']==payload['score']
    assert historical['priority_model_version']=='ms4-v5-nine-feature-logistic'
    assert json.loads(historical['priority_assessment_json'])['run_id']==run
    assert database.get_submission_priority('new-record')['run_id']==run
    later=database.create_ocr_run('new-record')
    database.finalize_ocr_run(later,'new-record','new text','new text',False)
    assert database.get_submission_priority('new-record')['status']=='not_scored'
    assert database.get_ocr_run(run)['priority_score']==payload['score']
    chat_memory.initialize_chat_storage()  # Matches the schema created by Alembic.
    conversation=chat_memory.create_conversation('new-record',{'ai_transcription':'new text'})
    assert conversation


def test_downgrade_preserves_team_priority_columns_and_ocr_records(tmp_path, monkeypatch):
    path=tmp_path/'downgrade.db';cfg=config(path,monkeypatch)
    command.upgrade(cfg,'head');seed(path)
    command.downgrade(cfg,'5d679ba79862')
    with sqlite3.connect(path) as c:
        assert c.execute('SELECT COUNT(*) FROM teacher_reviews').fetchone()[0]==1
        columns={r[1] for r in c.execute('PRAGMA table_info(ocr_runs)')}
        assert 'priority_score' in columns and 'priority_assessment_json' not in columns
