"""Document chat histories reload from database, not only Streamlit session state."""
import uuid
import streamlit as st
from core.api_client import APIClientError


def render_document_chat(client, record_id, has_unsaved_changes=False):
    st.subheader('Ask about this writing')
    st.caption('History is saved with this writing and shared in the review workspace. '
               'This conversation uses the saved OCR and review text from when it started; it does not change your review.')
    try:
        items = client.list_document_conversations(record_id)['items']
        if st.button('Start new conversation' if items else 'Start a conversation', key=f'new_chat_{record_id}', disabled=has_unsaved_changes):
            created = client.create_document_conversation(record_id)
            st.session_state[f'chat_choice_{record_id}'] = created['conversation_id']
            st.rerun()
        if has_unsaved_changes:
            st.caption('Save your edits before starting a new conversation with that text.')
        if not items:
            return
        ids = [item['conversation_id'] for item in items]
        labels = {item['conversation_id']: item['created_at'] for item in items}
        choice = f'chat_choice_{record_id}'
        if st.session_state.get(choice) not in ids:
            st.session_state[choice] = ids[0]
        conversation = st.selectbox('Conversation', ids, format_func=lambda key: labels[key], key=choice)
        history = client.get_document_conversation(record_id, conversation)
        for message in history['messages']:
            with st.chat_message(message['role']): st.write(message['content'])
        pending_key = f'pending_chat_{record_id}_{conversation}'
        pending = st.session_state.get(pending_key)
        if history.get('pending'):
            st.info('A reply is being generated. Refresh the conversation to load it.')
            if st.button('Refresh conversation', key=f'refresh_chat_{record_id}'): st.rerun()
        if pending and not history.get('pending'):
            st.caption('Retry an interrupted request without creating a new question.')
            if st.button('Retry last question', key=f'retry_chat_{record_id}'):
                client.send_document_question(record_id, conversation, **pending)
                st.session_state.pop(pending_key, None)
                st.rerun()
        question = st.chat_input('Ask a follow-up about this writing', key=f'chat_input_{record_id}_{conversation}', max_chars=4000, disabled=bool(history.get('pending') or pending))
        if question:
            request = {'request_id': str(uuid.uuid4()), 'message': question}
            st.session_state[pending_key] = request
            with st.spinner('Answering with this conversation history...'):
                client.send_document_question(record_id, conversation, **request)
            st.session_state.pop(pending_key, None)
            st.rerun()
    except APIClientError as exc:
        st.error(f'Conversation could not be updated. {exc}')
