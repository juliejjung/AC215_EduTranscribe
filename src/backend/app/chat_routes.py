"""Chat routes share the document review app's access scope, not a personal inbox."""
import os
import uuid
import httpx
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from app import chat_memory as store


class TurnRequest(BaseModel):
    request_id: uuid.UUID
    message: str = Field(min_length=1, max_length=4000)


def build_chat_router(get_record, get_saved, service_url, auth_headers):
    router = APIRouter(prefix='/submissions/{record_id}/chat')

    def check(record_id):
        if os.getenv('ENABLE_CHAT_MEMORY', 'false').lower() != 'true':
            raise HTTPException(503, 'Document chat is not enabled.')
        get_record(record_id)

    @router.get('/conversations')
    def conversations(record_id: str):
        check(record_id)
        return {'items': store.list_conversations(record_id), 'scope': 'shared_document_workspace'}

    @router.post('/conversations')
    def create(record_id: str):
        check(record_id)
        saved = get_saved(record_id)
        if not saved or saved.get('ai_status') != 'completed' or saved.get('is_mock'):
            raise HTTPException(409, 'Complete a real OCR run before starting a conversation.')
        key = store.create_conversation(record_id, store.snapshot(saved))
        return store.get_conversation(record_id, key)

    @router.get('/conversations/{conversation_id}')
    def history(record_id: str, conversation_id: uuid.UUID):
        check(record_id)
        try:
            return store.get_conversation(record_id, str(conversation_id))
        except store.ChatNotFound:
            raise HTTPException(404, 'Conversation not found for this document.') from None

    @router.post('/conversations/{conversation_id}/turns')
    async def turn(record_id: str, conversation_id: uuid.UUID, body: TurnRequest):
        check(record_id)
        if not body.message.strip():
            raise HTTPException(422, 'Question cannot be blank.')
        key, request = str(conversation_id), str(body.request_id)
        try:
            reservation = store.reserve_turn(record_id, key, request, body.message)
        except store.ChatNotFound:
            raise HTTPException(404, 'Conversation not found for this document.') from None
        except store.ChatConflict as exc:
            raise HTTPException(409, str(exc)) from None
        if 'cached' in reservation:
            return {'answer': reservation['cached']['assistant_text'], 'model': reservation['cached']['model'],
                    'request_id': request, 'reused_completed_request': True}
        try:
            base = service_url().rstrip('/')
            if not base:
                raise ValueError('Model service not configured')
            async with httpx.AsyncClient(timeout=180) as client:
                response = await client.post(base+'/document-chat', headers=await auth_headers(), json={
                    'document_context': reservation['context'], 'messages': reservation['messages']})
                response.raise_for_status()
                reply = response.json()
            if (not isinstance(reply.get('answer'), str) or not reply['answer'].strip()
                    or len(reply['answer']) > 16000
                    or not isinstance(reply.get('model'), str) or not reply['model']
                    or reply.get('prompt_version') != 'document-chat-v1'
                    or reply.get('input_sha256') != reservation['input_sha256']):
                raise ValueError('Invalid reply or chat context receipt')
            store.finish_turn(record_id, key, request, reservation['lease_token'], reply)
        except Exception:
            try:
                store.finish_turn(record_id, key, request, reservation['lease_token'])
            except store.ChatConflict:
                pass
            raise HTTPException(502, 'Chat reply could not be saved. Retry the same question; completed history is preserved.') from None
        return {**reply, 'request_id': request, 'history_messages_sent': len(reservation['messages']),
                'reused_completed_request': False}

    return router
