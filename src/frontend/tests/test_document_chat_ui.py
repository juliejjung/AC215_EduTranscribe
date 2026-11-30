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
    first.button[0].click().run();assert not first.exception
    first.chat_input[0].set_value('FIRST_QUESTION_A').run();assert not first.exception
    assert len(module.client.turn_requests)==1
    # New browser session has no previous session_state, but reloads stored answers.
    refreshed=page('doc-A').run();assert not refreshed.exception
    assert [m.value for m in refreshed.markdown if m.value=='SAVED_REPLY_A']==['SAVED_REPLY_A']
    other=page('doc-B').run();assert not other.exception
    assert not other.chat_message
    assert all(m.value!='SAVED_REPLY_A' for m in other.markdown)
    refreshed.button[0].click().run();assert not refreshed.exception
    assert len(module.client.documents['doc-A'])==2
    assert any(messages for messages in module.client.documents['doc-A'].values())
