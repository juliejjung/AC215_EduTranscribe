from unittest.mock import Mock
import pytest
from core.api_client import APIClientError, HttpClient


def test_chat_client_keeps_request_identity_and_handles_invalid_response(monkeypatch):
    client=HttpClient('https://synthetic-backend.example')
    response=Mock();response.json.return_value={'answer':'Saved reply'}
    request=Mock(return_value=response);monkeypatch.setattr(client,'_request',request)
    body={'request_id':'same-id-on-retry','message':'Question'}
    assert client.send_document_question('record-A','conversation-A',**body)['answer']=='Saved reply'
    assert request.call_args.kwargs['json']==body
    assert request.call_args.args[:2]==('POST','/submissions/record-A/chat/conversations/conversation-A/turns')
    response.json.return_value=[]
    with pytest.raises(APIClientError):client.get_document_conversation('record-A','conversation-A')
