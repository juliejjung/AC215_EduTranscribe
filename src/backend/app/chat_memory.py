"""Durable, document-scoped conversations for the shared teacher workspace."""
from datetime import datetime, timedelta, timezone
import hashlib
import json
import uuid
from contextlib import contextmanager

from sqlalchemy import MetaData, Table, Column, Text, Integer, UniqueConstraint, CheckConstraint, text
from app import database

metadata = MetaData()
Table('document_conversations', metadata,
      Column('conversation_id', Text, primary_key=True),
      Column('record_id', Text, nullable=False), Column('created_at', Text, nullable=False),
      Column('context_json', Text, nullable=False), Column('pending_request', Text),
      Column('lease_until', Text), Column('next_sequence', Integer, nullable=False))
Table('document_chat_turns', metadata,
      Column('conversation_id', Text, nullable=False), Column('request_id', Text, nullable=False),
      Column('sequence', Integer, nullable=False), Column('user_text', Text, nullable=False),
      Column('assistant_text', Text), Column('status', Text, nullable=False),
      Column('model', Text), Column('prompt_version', Text), Column('input_sha256', Text),
      Column('created_at', Text, nullable=False),
      UniqueConstraint('conversation_id', 'request_id'), UniqueConstraint('conversation_id', 'sequence'),
      CheckConstraint("status IN ('pending','completed','failed')"))


class ChatConflict(Exception):
    pass


class ChatNotFound(Exception):
    pass


@contextmanager
def connection():
    engine = database.get_sqlalchemy_engine()
    try:
        with engine.begin() as conn:
            yield conn
    finally:
        if engine.dialect.name == 'sqlite':
            engine.dispose()


def initialize_chat_storage():
    engine = database.get_sqlalchemy_engine()
    try:
        metadata.create_all(engine)
    finally:
        if engine.dialect.name == 'sqlite':
            engine.dispose()


def timestamp():
    return datetime.now(timezone.utc).isoformat(timespec='microseconds')


def input_hash(context, messages):
    return hashlib.sha256(json.dumps({'document_context': context, 'messages': messages},
                                    ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def snapshot(saved):
    """Only saved OCR/review fields; never manifest ground-truth columns."""
    value = {key: saved.get(key) for key in ('ai_transcription', 'ai_interpretation', 'model_version')}
    if saved.get('review_status') in ('approved', 'edited'):
        value.update({key: saved.get(key) for key in (
            'teacher_transcription', 'teacher_interpretation', 'teacher_notes')})
    return value


def create_conversation(record_id, context):
    key = str(uuid.uuid4())
    with connection() as conn:
        conn.execute(text('''INSERT INTO document_conversations
            (conversation_id,record_id,created_at,context_json,next_sequence)
            VALUES (:id,:record,:now,:context,1)'''),
            {'id': key, 'record': record_id, 'now': timestamp(),
             'context': json.dumps(context, ensure_ascii=False)})
    return key


def list_conversations(record_id):
    with connection() as conn:
        return [dict(row) for row in conn.execute(text('''SELECT conversation_id,created_at
            FROM document_conversations WHERE record_id=:record
            ORDER BY created_at DESC,conversation_id DESC'''), {'record': record_id}).mappings()]


def scoped(conn, record_id, conversation_id):
    row = conn.execute(text('''SELECT * FROM document_conversations
        WHERE record_id=:record AND conversation_id=:id'''),
        {'record': record_id, 'id': conversation_id}).mappings().first()
    if row is None:
        raise ChatNotFound()
    return dict(row)


def completed_turns(conn, conversation_id):
    return [dict(r) for r in conn.execute(text('''SELECT * FROM document_chat_turns
        WHERE conversation_id=:id AND status='completed' ORDER BY sequence'''),
        {'id': conversation_id}).mappings()]


def messages_from(turns):
    return [message for turn in turns for message in (
        {'role': 'user', 'content': turn['user_text']},
        {'role': 'assistant', 'content': turn['assistant_text']})]


def get_conversation(record_id, conversation_id):
    with connection() as conn:
        row = scoped(conn, record_id, conversation_id)
        turns = completed_turns(conn, conversation_id)
        return {'conversation_id': conversation_id, 'record_id': record_id,
                'created_at': row['created_at'], 'document_context': json.loads(row['context_json']),
                'turns': [{k: v for k, v in turn.items() if k != 'conversation_id'} for turn in turns],
                'messages': messages_from(turns), 'pending': row['pending_request'] is not None and row['lease_until'] > timestamp(),
                'scope': 'shared_document_workspace'}


def reserve_turn(record_id, conversation_id, request_id, message):
    now = timestamp()
    lease_token = request_id + ':' + uuid.uuid4().hex
    with connection() as conn:
        row = scoped(conn, record_id, conversation_id)
        prior = conn.execute(text('''SELECT * FROM document_chat_turns
            WHERE conversation_id=:id AND request_id=:request'''),
            {'id': conversation_id, 'request': request_id}).mappings().first()
        if prior:
            if prior['user_text'] != message:
                raise ChatConflict('This request ID was already used for a different question.')
            if prior['status'] == 'completed':
                return {'cached': dict(prior)}
        acquired = conn.execute(text('''UPDATE document_conversations
            SET pending_request=:request,lease_until=:until
            WHERE conversation_id=:id AND record_id=:record
              AND (pending_request IS NULL OR lease_until<:now)'''),
            {'id': conversation_id, 'record': record_id, 'request': lease_token, 'now': now,
             'until': (datetime.now(timezone.utc)+timedelta(minutes=5)).isoformat(timespec='microseconds')})
        if acquired.rowcount != 1:
            raise ChatConflict('A reply is already being generated. Reload the conversation before retrying.')
        row = scoped(conn, record_id, conversation_id)
        prior = conn.execute(text('SELECT * FROM document_chat_turns WHERE conversation_id=:id AND request_id=:request'),
                             {'id': conversation_id, 'request': request_id}).mappings().first()
        if prior and prior['status'] == 'completed':
            conn.execute(text('UPDATE document_conversations SET pending_request=NULL,lease_until=NULL WHERE conversation_id=:id AND pending_request=:lease'),
                         {'id': conversation_id, 'lease': lease_token})
            return {'cached': dict(prior)}
        turns = completed_turns(conn, conversation_id)
        messages = messages_from(turns) + [{'role': 'user', 'content': message}]
        context = json.loads(row['context_json'])
        if len(turns) >= 40 or len(json.dumps(context, ensure_ascii=False))+sum(len(m['content']) for m in messages) > 80000:
            raise ChatConflict('This conversation is full. Start a new conversation; the existing history is preserved.')
        # The lease serializes writers across processes; failed/expired requests are never fed to the model.
        conn.execute(text('''UPDATE document_chat_turns SET status='failed'
            WHERE conversation_id=:id AND status='pending' '''), {'id': conversation_id})
        if prior:
            conn.execute(text('''UPDATE document_chat_turns SET status='pending',sequence=:seq
                WHERE conversation_id=:id AND request_id=:request'''), {'id': conversation_id, 'request': request_id, 'seq': row['next_sequence']})
        else:
            conn.execute(text('''INSERT INTO document_chat_turns
                (conversation_id,request_id,sequence,user_text,status,created_at)
                VALUES (:id,:request,:seq,:message,'pending',:now)'''),
                {'id': conversation_id, 'request': request_id, 'seq': row['next_sequence'], 'message': message, 'now': now})
        conn.execute(text('''UPDATE document_conversations SET next_sequence=next_sequence+1
            WHERE conversation_id=:id'''), {'id': conversation_id})
    return {'context': context, 'messages': messages, 'input_sha256': input_hash(context, messages), 'lease_token': lease_token}


def finish_turn(record_id, conversation_id, request_id, lease_token, reply=None):
    with connection() as conn:
        owned = conn.execute(text('''UPDATE document_conversations
            SET pending_request=NULL,lease_until=NULL
            WHERE record_id=:record AND conversation_id=:id AND pending_request=:lease'''),
            {'record': record_id, 'id': conversation_id, 'lease': lease_token})
        if owned.rowcount != 1:
            raise ChatConflict('The request expired. Reload the conversation.')
        if reply is None:
            conn.execute(text('''UPDATE document_chat_turns SET status='failed'
                WHERE conversation_id=:id AND request_id=:request'''), {'id': conversation_id, 'request': request_id})
        else:
            conn.execute(text('''UPDATE document_chat_turns SET status='completed',assistant_text=:answer,
                model=:model,prompt_version=:prompt,input_sha256=:hash
                WHERE conversation_id=:id AND request_id=:request'''),
                {'id': conversation_id, 'request': request_id, 'answer': reply['answer'],
                 'model': reply['model'], 'prompt': reply['prompt_version'], 'hash': reply['input_sha256']})
