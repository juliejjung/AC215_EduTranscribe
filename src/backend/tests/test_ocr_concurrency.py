"""Concurrent requests must not pay for two model calls for one document."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
import json
import threading
from unittest.mock import AsyncMock

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import text

from app import database as db, main


@pytest.fixture
def database(tmp_path, monkeypatch):
    for key in ('DATABASE_URL', 'INSTANCE_UNIX_SOCKET', 'DB_SCHEMA'):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setattr(db, 'DB_PATH', tmp_path / 'claim.sqlite')
    db.initialize_database()
    return tmp_path


def test_claim_is_atomic_and_failed_request_can_retry(database):
    barrier = threading.Barrier(2)
    def claim():
        barrier.wait()
        try:
            return db.create_ocr_run('same', exclusive=True)
        except db.OCRAlreadyRunning:
            return None
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: claim(), range(2)))
    assert sum(value is not None for value in results) == 1
    first = next(value for value in results if value)
    assert db.get_saved_submission('same')['ai_status'] == 'processing'
    db.fail_ocr_run(first, 'synthetic_failure')
    assert db.get_saved_submission('same')['ai_status'] == 'failed'
    assert db.create_ocr_run('same', exclusive=True) != first


def test_crashed_worker_lease_recovery_keeps_teacher_review(database):
    initial = db.create_ocr_run('same')
    db.finalize_ocr_run(initial, 'same', 'original', 'readable', False)
    db.save_teacher_review('same', 'teacher text', 'teacher meaning', 'teacher note', False)
    old = db.create_ocr_run('same', exclusive=True)
    engine = db.get_sqlalchemy_engine()
    with engine.begin() as conn:
        conn.execute(text('UPDATE ocr_runs SET started_at=:at WHERE run_id=:run'),
                     {'at': (datetime.now(timezone.utc)-timedelta(minutes=10)).strftime('%Y-%m-%d %H:%M:%S'), 'run': old})
    engine.dispose()
    assert db.create_ocr_run('same', exclusive=True) != old
    saved = db.get_saved_submission('same')
    assert saved['teacher_notes'] == 'teacher note'
    assert saved['ai_transcription'] == 'original'
    assert db.get_ocr_run(old)['status'] == 'failed'


def test_duplicate_api_request_never_calls_model(database, monkeypatch):
    (database/'page.png').write_bytes(b'synthetic page')
    row = {'record_id':'same','instrument':'BEAVER','student_id':'900001','rendered_page_paths':json.dumps(['page.png'])}
    monkeypatch.setattr(main, 'get_record', lambda _: row)
    monkeypatch.setattr(main, 'DATA_OUTPUT_DIR', database)
    model = AsyncMock()
    monkeypatch.setattr(main, 'call_composition_ocr', model)
    db.create_ocr_run('same', exclusive=True)
    with TestClient(main.app) as client:
        assert client.post('/documents/same/transcribe').status_code == 409
    model.assert_not_called()
