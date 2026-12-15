"""Essay-scoped AI assistance with durable history and session-owned async replies."""
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from io import BytesIO
import uuid

import streamlit as st
from PIL import Image, ImageDraw

from core.api_client import APIClientError


def state_key(kind, record_id, conversation_id):
    return f'ai_{kind}_{record_id}_{conversation_id}'


def set_panel(key, value):
    st.session_state[key] = value


def collect_replies():
    """Only the Streamlit thread touches UI state; threads perform API calls only."""
    changed = False
    for key in list(st.session_state):
        if not key.startswith('ai_job_'):
            continue
        job = st.session_state[key]
        if not job['future'].done():
            continue
        pending = state_key('pending', job['record_id'], job['conversation_id'])
        error = state_key('error', job['record_id'], job['conversation_id'])
        try:
            job['future'].result()
        except Exception:
            st.session_state[error] = True
        else:
            st.session_state.pop(pending, None)
            st.session_state.pop(error, None)
        st.session_state.pop(key, None)
        changed = True
    return changed


def submit_question(client, record_id, conversation_id, request):
    key = state_key('job', record_id, conversation_id)
    if st.session_state.get(key):
        return
    st.session_state[state_key('pending', record_id, conversation_id)] = request
    st.session_state.pop(state_key('error', record_id, conversation_id), None)
    executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix='essay-assistant')
    future = executor.submit(client.send_document_question, record_id, conversation_id, **request)
    executor.shutdown(wait=False)
    st.session_state[key] = {'future': future, 'record_id': record_id, 'conversation_id': conversation_id}


@st.fragment(run_every='2s')
def reply_progress(client, record_id, conversation_id):
    if collect_replies():
        st.rerun(scope='app')
    if not st.session_state.get(state_key('job', record_id, conversation_id)):
        try:
            history = client.get_document_conversation(record_id, conversation_id)
            if not history.get('pending'):
                st.rerun(scope='app')
        except APIClientError:
            st.caption('Chat status unavailable. Try again.')
    st.caption('Replying…')


CHAT_STYLE = """
<style>
[class*="st-key-essay_chat_"] [data-testid="stChatMessage"] {
    padding:.75rem;gap:.75rem;border-radius:12px;
}
[class*="st-key-essay_chat_"] [data-testid="stChatMessageAvatarCustom"] {
    border:0;box-shadow:none;background:transparent;border-radius:50%;
}
[class*="st-key-essay_chat_"] [data-testid="stChatInput"] {
    border-radius:12px;background:#f5f5f5;
}
[class*="st-key-essay_chat_"] [data-testid="stChatInputSubmitButton"]:not(:disabled) {
    background:#061b40;color:white;border-radius:8px;
}
[class*="st-key-essay_chat_"] [data-testid="stChatInputSubmitButton"]:not(:disabled) svg {
    color:white;
}
[class*="st-key-essay_chat_"] [data-testid="stChatMessage"] p {
    line-height:1.65;
}
</style>
"""


@lru_cache(maxsize=2)
def chat_avatar(role):
    """Small original classroom icons, using the existing navy/mint/gold palette."""
    image = Image.new('RGBA', (96, 96))
    draw = ImageDraw.Draw(image)
    navy = '#061b40'
    if role == 'user':
        draw.ellipse((2, 2, 94, 94), fill='#e5f5f0')
        draw.ellipse((30, 34, 36, 42), fill=navy)
        draw.ellipse((60, 34, 66, 42), fill=navy)
        draw.arc((32, 39, 64, 66), 10, 170, fill=navy, width=4)
    else:
        draw.ellipse((2, 2, 94, 94), fill='#eff3f8')
        draw.rounded_rectangle((21, 28, 75, 73), radius=10, fill='white', outline=navy, width=3)
        draw.line((48, 33, 48, 47), fill='#a8dcd1', width=3)
        draw.ellipse((32, 47, 38, 54), fill=navy)
        draw.ellipse((58, 47, 64, 54), fill=navy)
        draw.arc((37, 50, 59, 66), 15, 165, fill=navy, width=3)
        draw.polygon([(73, 11), (76, 19), (84, 22), (76, 25), (73, 33), (70, 25), (62, 22), (70, 19)], fill='#e6b94d')
    output = BytesIO()
    image.save(output, format='PNG')
    return output.getvalue()


def close_note_picker():
    for key in list(st.session_state):
        if key.startswith('chat_note_picker_'):
            st.session_state[key] = False


@st.dialog('Add to teacher notes', on_dismiss=close_note_picker)
def choose_note_excerpt(record_id, conversation_id, answers):
    prefix = f'chat_excerpt_{record_id}_{conversation_id}'
    choices = st.multiselect('Replies', range(len(answers)), default=[len(answers)-1],
                             format_func=lambda i: f'{i+1} · {answers[i][:45].replace(chr(10), " ")}',
                             key=prefix + '_replies')
    selected = sorted(choices)
    initial = '\n\n'.join(answers[i] for i in selected)
    excerpt = st.text_area('Text to add', value=initial, height=200,
                           key=f'{prefix}_text_{"_".join(map(str,selected))}')
    st.caption('Keep only the text you want.')
    cancel, add = st.columns(2)
    if cancel.button('Cancel', width='stretch'):
        close_note_picker()
        st.rerun(scope='app')
    if add.button('Add', type='primary', width='stretch', disabled=not excerpt.strip() or not selected):
        st.session_state[f'chat_note_selection_{record_id}'] = excerpt.strip()
        close_note_picker()
        st.rerun(scope='app')


def render_document_chat(client, record_id, has_unsaved_changes=False):
    """Return a teacher-selected answer for notes, or None; never save a review."""
    collect_replies()
    selected = st.session_state.pop(f'chat_note_selection_{record_id}', None)
    if selected:
        return selected
    st.markdown(CHAT_STYLE, unsafe_allow_html=True)
    choice_key = f'chat_choice_{record_id}'
    try:
        items = client.list_document_conversations(record_id)['items']
        ids = [item['conversation_id'] for item in items]
        if st.session_state.get(choice_key) not in ids:
            st.session_state[choice_key] = ids[0] if ids else None
        conversation = st.session_state[choice_key]
        history = client.get_document_conversation(record_id, conversation) if conversation else {'messages': [], 'pending': False}
        pending_key = state_key('pending', record_id, conversation)
        pending = st.session_state.get(pending_key) if conversation else None
        # A saved receipt can resolve a lost HTTP response without another question.
        if pending and any(turn.get('request_id') == pending['request_id'] for turn in history.get('turns', [])):
            st.session_state.pop(pending_key, None)
            st.session_state.pop(state_key('job', record_id, conversation), None)
            st.session_state.pop(state_key('error', record_id, conversation), None)
            pending = None
        running = bool(conversation and st.session_state.get(state_key('job', record_id, conversation)))
        server_pending = bool(history.get('pending'))
        locked = running or server_pending or bool(pending)
        blocked_new = not conversation and has_unsaved_changes
        answers = []
        if history['messages']:
            with st.container(height=280, border=True, key=f'chat_messages_{record_id}'):
                for message in history['messages']:
                    avatar = chat_avatar(message['role'])
                    with st.chat_message(message['role'], avatar=avatar):
                        st.write(message['content'])
                    if message['role'] == 'assistant':
                        answers.append(message['content'])
        if pending and not running and not server_pending:
            st.warning('Reply not confirmed. Try again.')
            if st.button('Retry question', key=f'retry_chat_{record_id}'):
                submit_question(client, record_id, conversation, pending)
                st.rerun()
        if running or server_pending:
            reply_progress(client, record_id, conversation)
        question = st.chat_input('Save review to start a chat' if blocked_new else 'Message…', key=f'chat_input_{record_id}', max_chars=4000,
                                 disabled=locked or blocked_new)
        if question and question.strip():
            if not conversation:
                created = client.create_document_conversation(record_id)
                conversation = created['conversation_id']
                st.session_state[choice_key] = conversation
            submit_question(client, record_id, conversation, {'request_id': str(uuid.uuid4()), 'message': question.strip()})
            st.rerun()
        if answers and not running and not server_pending:
            if st.button('Add to teacher notes', key=f'use_ai_notes_{record_id}'):
                st.session_state[f'chat_note_picker_{record_id}'] = True
            if st.session_state.get(f'chat_note_picker_{record_id}'):
                choose_note_excerpt(record_id, conversation, answers)
    except APIClientError:
        st.error('Chat is unavailable. Try again shortly.')
        if st.button('Reload chat', key=f'reload_chat_{record_id}'):
            st.rerun()
    return None
