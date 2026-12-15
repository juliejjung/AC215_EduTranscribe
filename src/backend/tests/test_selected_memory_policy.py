"""Disabling cross-document OCR feedback must preserve review and per-document chat."""
import hashlib
import json
import uuid
import httpx
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from PIL import Image
from app import database, main


@pytest.mark.parametrize('retrieval_setting', [None, 'false'])
def test_review_and_document_chat_work_with_ocr_retrieval_off(tmp_path, monkeypatch, retrieval_setting):
    for name in ['DATABASE_URL', 'INSTANCE_UNIX_SOCKET', 'DB_SCHEMA']:
        monkeypatch.delenv(name, raising=False)
    if retrieval_setting is None:
        monkeypatch.delenv('ENABLE_OCR_RETRIEVAL', raising=False)
    else:
        monkeypatch.setenv('ENABLE_OCR_RETRIEVAL', retrieval_setting)
    monkeypatch.setenv('ENABLE_CHAT_MEMORY', 'true')
    monkeypatch.setattr(database, 'DB_PATH', tmp_path/'selected-policy.sqlite')
    Image.new('RGB', (16, 16), 'white').save(tmp_path/'page.png')
    records = {key: {'record_id': key, 'student_id': key, 'cohort': 'same-cohort',
        'instrument': 'PETS', 'student_data_match_status': 'matched',
        'rendered_page_paths': '["page.png"]', 'verbatim_text': 'REFERENCE_NOT_FOR_MODEL'}
        for key in ['source', 'target']}
    monkeypatch.setattr(main, 'DATA_OUTPUT_DIR', tmp_path)
    monkeypatch.setattr(main, 'load_manifest', lambda: list(records.values()))
    monkeypatch.setattr(main, 'get_record', lambda key: records[key])
    monkeypatch.setattr(main, 'OCR_SERVICE_URL', 'http://synthetic-ocr')
    captured_ocr = []
    async def ocr(images, retrieved_context=None):
        captured_ocr.append(retrieved_context)
        return {'verbatim': 'I lik cats', 'adult_readable': 'I like cats',
                'needs_review': False, 'is_mock': False}
    monkeypatch.setattr(main, 'call_composition_ocr', ocr)
    def forbidden_retrieval(*args, **kwargs):
        raise AssertionError('Cross-document feedback retrieval must remain off')
    monkeypatch.setattr(main, 'get_relevant_teacher_reviews', forbidden_retrieval)
    target = FastAPI()
    captured_chat = []
    @target.post('/document-chat')
    async def chat(body: dict):
        captured_chat.append(body)
        digest = hashlib.sha256(json.dumps(body, ensure_ascii=False, sort_keys=True).encode()).hexdigest()
        return {'answer': 'saved answer '+str(len(captured_chat)), 'model': 'synthetic-chat',
                'prompt_version': 'document-chat-v1', 'input_sha256': digest}
    async def headers(): return {}
    monkeypatch.setattr(main, 'get_ocr_auth_headers', headers)
    original = httpx.AsyncClient
    monkeypatch.setattr(httpx, 'AsyncClient', lambda *a, **kw:
        original(*a, **{**kw, 'transport': httpx.ASGITransport(app=target)}))
    with TestClient(main.app) as client:
        for key in records:
            run = database.create_ocr_run(key)
            database.finalize_ocr_run(run, key, 'I lik dog', 'I like dog', False,
                                      is_mock=False, model_version='synthetic-ocr')
        saved = client.post('/submissions/source/review', json={
            'transcription': 'I lik dog', 'interpretation': 'I like dog',
            'notes': 'SOURCE_NOTE_MUST_NOT_REACH_TARGET', 'flagged': False})
        assert saved.status_code == 200
        before = database.get_saved_submission('source')
        response = client.post('/documents/target/transcribe')
        assert response.status_code == 200, response.text
        assert captured_ocr == [None]
        assert response.json()['memory'] == {'enabled': False, 'retrieved_review_count': 0,
                                            'source_review_ids': [], 'context_sha256': None}
        created = client.post('/submissions/target/chat/conversations')
        assert created.status_code == 200, created.text
        conversation = created.json()['conversation_id']
        url = f'/submissions/target/chat/conversations/{conversation}/turns'
        for question in ['first question', 'follow-up question']:
            reply = client.post(url, json={'request_id': str(uuid.uuid4()), 'message': question})
            assert reply.status_code == 200, reply.text
        assert captured_chat[1]['messages'] == [
            {'role': 'user', 'content': 'first question'},
            {'role': 'assistant', 'content': 'saved answer 1'},
            {'role': 'user', 'content': 'follow-up question'}]
        assert 'SOURCE_NOTE_MUST_NOT_REACH_TARGET' not in json.dumps(captured_chat)
        assert 'REFERENCE_NOT_FOR_MODEL' not in json.dumps(captured_chat)
        assert database.get_saved_submission('source') == before
    # Re-open the application, dropping the old UI session while retaining its database.
    with TestClient(main.app) as client:
        history = client.get(f'/submissions/target/chat/conversations/{conversation}')
        assert history.status_code == 200
        assert len(history.json()['messages']) == 4
        assert database.get_saved_submission('source') == before
