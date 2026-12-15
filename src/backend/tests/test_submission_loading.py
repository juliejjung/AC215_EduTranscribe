"""Guard against per-composition SQL and stale/wrong OCR scores in list reads."""
import math

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event

from app import database as db, main, review_priority


@pytest.fixture
def records(tmp_path, monkeypatch):
    for key in ("DATABASE_URL", "INSTANCE_UNIX_SOCKET", "DB_SCHEMA"):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "loading.sqlite")
    monkeypatch.setattr(main, "UPLOAD_DIR", None)
    monkeypatch.setenv("ENABLE_REVIEW_PRIORITY", "true")
    db.initialize_database()
    rows = [dict(record_id=f"synthetic-{i}", student_id="900001", instrument="PETS",
                 rendered_page_paths='["page.png"]', student_data_match_status="matched")
            for i in range(1470)]
    monkeypatch.setattr(main, "load_manifest", lambda: rows)
    monkeypatch.setattr(main, "get_record", lambda rid: next(r for r in rows if r["record_id"] == rid))
    return rows


def test_large_list_has_bounded_queries_and_pending_rows(records, monkeypatch):
    engine = db.get_sqlalchemy_engine()
    monkeypatch.setattr(db, "get_sqlalchemy_engine", lambda: engine)
    queries = []
    event.listen(engine, "before_cursor_execute", lambda *args: queries.append(args[2]))
    with TestClient(main.app) as client:
        queries.clear()
        response = client.get("/submissions")
    assert response.status_code == 200
    assert len(response.json()) == 1470
    assert len(queries) == math.ceil(1470 / 500)
    assert all(item["ai_status"] == "pending" for item in response.json())
    assert all(item["priority_assessment"]["status"] == "not_scored" for item in response.json())


def test_list_matches_detail_and_fresh_review(records):
    rid = records[0]["record_id"]
    literal, adult = "I lik dogs", "I like dogs"
    features = review_priority.extract_features(1, dict(verbatim=literal, adult_readable=adult,
                                                       uncertain_spans=[], needs_review=False))
    receipt = review_priority.from_features(features, literal, adult, 1)
    run_id = db.create_ocr_run(rid, model_version="gpt-6.1-terra")
    db.finalize_ocr_run(run_id, rid, literal, adult, False, priority_assessment=receipt)
    db.save_teacher_review(rid, "Teacher verbatim", "Teacher adult", "note", False)
    with TestClient(main.app) as client:
        listed = client.get("/submissions").json()[0]
        detail = client.get(f"/submissions/{rid}").json()
        assert listed == detail
        assert listed["teacher_transcription"] == "Teacher verbatim"
        assert listed["priority_assessment"]["status"] == "scored"
        # A newer unfinished run must not make the join pick an arbitrary score.
        newer = db.create_ocr_run(rid)
        db.complete_ocr_run(newer, "other", "other", False)
        assert client.get("/submissions").json()[0] == detail


def test_priority_disabled_does_not_read_runs(records, monkeypatch):
    monkeypatch.setenv("ENABLE_REVIEW_PRIORITY", "false")
    engine = db.get_sqlalchemy_engine()
    monkeypatch.setattr(db, "get_sqlalchemy_engine", lambda: engine)
    queries = []
    event.listen(engine, "before_cursor_execute", lambda *args: queries.append(args[2]))
    assert db.get_submission_states([r["record_id"] for r in records]) == {}
    assert len(queries) == 3
    assert not any("ocr_runs" in q for q in queries)


def test_empty_list_has_no_database_lookup(records, monkeypatch):
    monkeypatch.setattr(main, "load_manifest", lambda: [])
    monkeypatch.setattr(db, "get_sqlalchemy_engine", lambda: pytest.fail("unexpected connection"))
    assert main.list_submissions() == []


def test_saved_priority_visible_when_new_scoring_is_disabled(records, monkeypatch):
    rid = records[0]['record_id']
    literal, adult = 'I lik dogs', 'I like dogs'
    features = review_priority.extract_features(1, dict(verbatim=literal, adult_readable=adult,
                                                       uncertain_spans=[], needs_review=False))
    receipt = review_priority.from_features(features, literal, adult, 1)
    run = db.create_ocr_run(rid)
    db.finalize_ocr_run(run, rid, literal, adult, False, priority_assessment=receipt)
    monkeypatch.setenv('ENABLE_REVIEW_PRIORITY', 'false')
    with TestClient(main.app) as client:
        detail = client.get(f'/submissions/{rid}').json()
        listed = client.get('/submissions').json()[0]
    assert detail['priority_assessment']['status'] == 'scored'
    assert listed['priority_assessment'] == detail['priority_assessment']
