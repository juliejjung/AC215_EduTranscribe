import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace, ModuleType
import uuid
import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from app import database, main, chat_memory as store


@pytest.fixture
def chat_app(tmp_path, monkeypatch):
    monkeypatch.delenv('DATABASE_URL', raising=False)
    monkeypatch.delenv('INSTANCE_UNIX_SOCKET', raising=False)
    monkeypatch.setattr(database, 'DB_PATH', tmp_path/'chat.db')
    monkeypatch.setenv('ENABLE_CHAT_MEMORY', 'true')
    def record(key):
        if key not in ['doc-A', 'doc-B']:
            from fastapi import HTTPException
            raise HTTPException(404, 'Unknown document')
        return {'record_id': key, 'verbatim_text': 'HUMAN_REFERENCE_MUST_NOT_BE_SENT'}
    monkeypatch.setattr(main, 'get_record', record)
    with TestClient(main.app) as client:
        for key in ['doc-A','doc-B']:
            database.save_ocr_result(key, 'OCR_'+key, 'Readable_'+key, False, model_version='synthetic-ocr')
        yield client, tmp_path


def make_conversation(client, record='doc-A'):
    response=client.post(f'/submissions/{record}/chat/conversations')
    assert response.status_code==200,response.text
    return response.json()['conversation_id']


def reply(reservation, answer='SAVED_GPT_ANSWER'):
    return {'answer':answer,'model':'synthetic-chat-model','prompt_version':'document-chat-v1','input_sha256':reservation['input_sha256']}


def test_history_survives_process_and_new_conversation_preserves_old(chat_app):
    client,tmp=chat_app;key=make_conversation(client)
    request=str(uuid.uuid4());held=store.reserve_turn('doc-A',key,request,'Remember this question')
    store.finish_turn('doc-A',key,request,held['lease_token'],reply(held))
    environment={k:v for k,v in os.environ.items() if k not in ['DATABASE_URL','INSTANCE_UNIX_SOCKET']}
    environment['DATABASE_PATH']=str(tmp/'chat.db');environment['PYTHONPATH']=str(Path(__file__).resolve().parents[1])
    output=subprocess.check_output([sys.executable,'-c',f"import json;from app.chat_memory import get_conversation;print(json.dumps(get_conversation('doc-A','{key}')))"],env=environment,text=True)
    history=json.loads(output)
    assert history['messages']==[{'role':'user','content':'Remember this question'}, {'role':'assistant','content':'SAVED_GPT_ANSWER'}]
    assert history['turns'][0]['model']=='synthetic-chat-model'
    newer=make_conversation(client);assert newer!=key
    assert len(store.get_conversation('doc-A',key)['messages'])==2
    assert not store.get_conversation('doc-A',newer)['messages']
    assert client.get(f'/submissions/doc-B/chat/conversations/{key}').status_code==404
    assert client.post(f'/submissions/doc-B/chat/conversations/{key}/turns',json={'request_id':str(uuid.uuid4()),'message':'Wrong scope'}).status_code==404


def test_idempotency_concurrency_and_stale_completion(chat_app):
    client,_=chat_app;key=make_conversation(client);request=str(uuid.uuid4())
    held=store.reserve_turn('doc-A',key,request,'First')
    with pytest.raises(store.ChatConflict):store.reserve_turn('doc-A',key,str(uuid.uuid4()),'Concurrent')
    with store.connection() as conn:
        conn.execute(text("UPDATE document_conversations SET lease_until='2000-01-01' WHERE conversation_id=:id"),{'id':key})
    replacement=store.reserve_turn('doc-A',key,request,'First')
    with pytest.raises(store.ChatConflict):store.finish_turn('doc-A',key,request,held['lease_token'],reply(held,'STALE'))
    store.finish_turn('doc-A',key,request,replacement['lease_token'],reply(replacement,'CURRENT'))
    assert store.reserve_turn('doc-A',key,request,'First')['cached']['assistant_text']=='CURRENT'
    with pytest.raises(store.ChatConflict):store.reserve_turn('doc-A',key,request,'Different question')
    assert len(store.get_conversation('doc-A',key)['messages'])==2


def test_failed_turn_and_context_limits(chat_app):
    client,_=chat_app;key=make_conversation(client)
    request=str(uuid.uuid4());held=store.reserve_turn('doc-A',key,request,'FAILED_QUESTION')
    store.finish_turn('doc-A',key,request,held['lease_token'])
    next_id=str(uuid.uuid4());held=store.reserve_turn('doc-A',key,next_id,'Current question')
    assert held['messages']==[{'role':'user','content':'Current question'}]
    store.finish_turn('doc-A',key,next_id,held['lease_token'],reply(held,'A'*79000))
    with pytest.raises(store.ChatConflict):store.reserve_turn('doc-A',key,str(uuid.uuid4()),'B'*3000)
    assert len(store.get_conversation('doc-A',key)['messages'][1]['content'])==79000
    assert not store.get_conversation('doc-A',key)['pending']


def test_two_rounds_reach_actual_model_with_isolated_history(chat_app,monkeypatch):
    client,_=chat_app;captured=[];fake=ModuleType('openai')
    class FakeOpenAI:
        def __init__(self,**kwargs):self.responses=self
        def __enter__(self):return self
        def __exit__(self,*args):pass
        def create(self,**kwargs):
            captured.append(kwargs)
            return SimpleNamespace(output_text='FIRST_GPT_REPLY' if len(captured)==1 else 'SECOND_GPT_REPLY',model='actual-synthetic-model')
    fake.OpenAI=FakeOpenAI;monkeypatch.setitem(sys.modules,'openai',fake)
    ocr_root=Path(__file__).resolve().parents[2]/'ocr-agent/app'
    spec=importlib.util.spec_from_file_location('synthetic_chat_service',ocr_root/'chat_service.py')
    service=importlib.util.module_from_spec(spec);monkeypatch.setitem(sys.modules,'synthetic_chat_service',service);spec.loader.exec_module(service)
    from fastapi import FastAPI
    target=FastAPI()
    @target.post('/document-chat')
    async def call(body:service.DocumentChatRequest):return service.answer_document_question(body)
    original=httpx.AsyncClient
    monkeypatch.setattr(httpx,'AsyncClient',lambda *a,**kw:original(*a,**{**kw,'transport':httpx.ASGITransport(app=target)}))
    monkeypatch.setattr(main,'OCR_SERVICE_URL','http://synthetic-ocr')
    async def headers():return {}
    monkeypatch.setattr(main,'get_ocr_auth_headers',headers)
    key=make_conversation(client);make_conversation(client,'doc-B')
    first={'request_id':str(uuid.uuid4()),'message':'FIRST_USER_QUESTION'}
    url=f'/submissions/doc-A/chat/conversations/{key}/turns'
    assert client.post(url,json=first).status_code==200
    assert client.post(url,json=first).json()['reused_completed_request'] is True
    second=client.post(url,json={'request_id':str(uuid.uuid4()),'message':'SECOND_USER_QUESTION'})
    assert second.status_code==200,second.text
    assert len(captured)==2
    actual=captured[1]['input']
    assert actual[1:]==[{'role':'user','content':'FIRST_USER_QUESTION'}, {'role':'assistant','content':'FIRST_GPT_REPLY'}, {'role':'user','content':'SECOND_USER_QUESTION'}]
    serialized=json.dumps(actual)
    assert 'OCR_doc-A' in serialized and 'OCR_doc-B' not in serialized
    assert 'HUMAN_REFERENCE_MUST_NOT_BE_SENT' not in serialized
    assert captured[1]['store'] is False
    assert second.json()['history_messages_sent']==3
    assert store.get_conversation('doc-A',key)['turns'][-1]['model']=='actual-synthetic-model'
    monkeypatch.setenv('ENABLE_CHAT_MEMORY','false')
    assert client.get('/submissions/doc-A/chat/conversations').status_code==503
