import sys
from types import ModuleType
import uuid
from streamlit.testing.v1 import AppTest


def test_chat_reload_and_document_boundaries(monkeypatch):
    module=ModuleType('synthetic_chat_store')
    class Client:
        def __init__(self):self.documents={};self.turn_requests=[]
        def list_document_conversations(self,record):return {'items':[{'conversation_id':key,'created_at':str(i)} for i,key in enumerate(self.documents.get(record,{}))]}
        def create_document_conversation(self,record):
            key=str(uuid.uuid4());self.documents.setdefault(record,{})[key]=[];return {'conversation_id':key}
        def get_document_conversation(self,record,key):return {'messages':self.documents[record][key],'pending':False}
        def send_document_question(self,record,key,**body):
            self.turn_requests.append(body['request_id'])
            self.documents[record][key]+=[{'role':'user','content':body['message']},{'role':'assistant','content':'SAVED_REPLY_A'}]
            return {'answer':'SAVED_REPLY_A'}
    module.client=Client();monkeypatch.setitem(sys.modules,'synthetic_chat_store',module)
    def page(record):
        return AppTest.from_string(f"from core.document_chat import render_document_chat\nfrom synthetic_chat_store import client\nrender_document_chat(client, '{record}')",default_timeout=20)
    first=page('doc-A').run();assert not first.exception
    first.chat_input[0].set_value('FIRST_QUESTION_A').run();assert not first.exception
    assert len(module.client.turn_requests)==1
    # New browser session has no previous session_state, but reloads stored answers.
    refreshed=page('doc-A').run();assert not refreshed.exception
    assert [m.value for m in refreshed.markdown if m.value=='SAVED_REPLY_A']==['SAVED_REPLY_A']
    other=page('doc-B').run();assert not other.exception
    assert not other.chat_message
    assert all(m.value!='SAVED_REPLY_A' for m in other.markdown)
    refreshed.chat_input[0].set_value('FOLLOW_UP_A').run();assert not refreshed.exception
    assert len(module.client.turn_requests)==2
    assert len(module.client.documents['doc-A'])==1
    assert any(messages for messages in module.client.documents['doc-A'].values())


def test_teacher_can_select_multiple_replies_edit_and_cancel_before_adoption(monkeypatch):
    module = ModuleType('synthetic_chat_picker')

    class Client:
        def list_document_conversations(self, record):
            return {'items': [{'conversation_id': 'saved-conversation'}]}

        def get_document_conversation(self, record, key):
            return {'messages': [
                {'role': 'user', 'content': 'Help me write feedback.'},
                {'role': 'assistant', 'content': 'First feedback suggestion.'},
                {'role': 'user', 'content': 'One more idea?'},
                {'role': 'assistant', 'content': 'Second feedback suggestion.'},
            ], 'pending': False}

    module.client = Client()
    monkeypatch.setitem(sys.modules, 'synthetic_chat_picker', module)
    at = AppTest.from_string('''
import streamlit as st
from core.document_chat import render_document_chat
from synthetic_chat_picker import client
selected = render_document_chat(client, 'synthetic-essay')
if selected:
    st.session_state['adopted_excerpt'] = selected
''', default_timeout=20).run()

    def button(label):
        return next(b for b in at.button if b.label == label)

    button('Add to teacher notes').click().run()
    assert not at.exception
    at.multiselect[0].set_value([0, 1]).run()
    assert 'First feedback suggestion.' in at.text_area[0].value
    assert 'Second feedback suggestion.' in at.text_area[0].value
    button('Cancel').click().run()
    assert 'adopted_excerpt' not in at.session_state

    button('Add to teacher notes').click().run()
    at.multiselect[0].set_value([0, 1]).run()
    at.text_area[0].set_value('Only this teacher-edited excerpt.').run()
    button('Add').click().run()
    assert not at.exception
    assert at.session_state['adopted_excerpt'] == 'Only this teacher-edited excerpt.'
