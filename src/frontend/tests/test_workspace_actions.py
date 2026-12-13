
"""Workflow regressions: clearing, return location, asynchronous OCR and drafts."""
from concurrent.futures import Future
import json
from unittest.mock import Mock

from core.api_client import APIClientError, HttpClient, OCRAlreadyRunning
from core.mock_client import MockClient
from core.schemas import AIStatus, ReviewStatus
from test_pages import dashboard_table, run_app, run_dashboard, open_review


def test_clear_filters_resets_visible_and_saved_state(monkeypatch):
    at = run_dashboard(monkeypatch)
    at.text_input(key='search').set_value('900001').run()
    at.multiselect(key='dashboard_statuses').set_value([ReviewStatus.APPROVED]).run()
    assert len(dashboard_table(at)) == 1
    at.button(key='clear_filters').click().run()
    assert len(dashboard_table(at)) == 9
    assert at.text_input(key='search').value == ''
    assert at.multiselect(key='dashboard_statuses').value == []
    at = open_review(at, '900001_TEWL')
    at.button(key='back').click().run()
    assert len(dashboard_table(at)) == 9



def test_return_keeps_anchor_until_browser_acknowledges(monkeypatch):
    at = run_dashboard(monkeypatch)

    anchor = {
        'record_id': '900002_WIAT',
        'visible': 25,
        'offset': 430,
        'scroll': 720,
    }

    at.session_state['dashboard_anchor'] = anchor

    at = open_review(at, '900002_WIAT')
    at.button(key='back').click().run()

    component_data = json.loads(
        at.get('bidi_component')[0].proto.json
    )

    restore = component_data['restore']

    assert restore is not None
    assert {
        k: v for k, v in restore.items() if k != 'token'
    } == anchor

    token = restore['token']

    at.run()

    assert at.session_state['dashboard_restore'] is True
    assert at.session_state['dashboard_anchor'] == anchor
    assert at.session_state['dashboard_restore_token'] == token




class FakeHttp(HttpClient):
    def __init__(self):
        super().__init__('http://synthetic')
        self.mock = MockClient()

    def list_submissions(self):
        return self.mock.list_submissions()

    def get_submission(self, rid):
        return self.mock.get_submission(rid)

    def get_page_image(self, *args):
        return self.mock.get_page_image(*args)

    def list_image_annotations(self, *args):
        return []


def test_ocr_failure_and_success_keep_draft_and_display_first_output(monkeypatch):
    client = FakeHttp()
    at = run_app(monkeypatch)
    rid = '900004_TEWL'
    at.session_state['client'] = client
    at.session_state[f'review_draft_{rid}'] = {
        'transcription': '',
        'interpretation': '',
        'notes': 'Keep my note',
        'flagged': False,
    }
    monkeypatch.setenv('ENABLE_OCR_ACTION', 'true')
    at = open_review(at, rid)
    failed = Future()
    at.session_state[f'ocr_job_{rid}'] = {'future': failed, 'started': 0}
    at.run()
    assert at.button(key=f'run_ocr_{rid}').disabled
    failed.set_exception(APIClientError('Synthetic timeout'))
    at.run()
    assert at.button(key=f'run_ocr_{rid}').label == 'Try again'
    assert at.session_state[f'review_draft_{rid}']['notes'] == 'Keep my note'
    assert any('Synthetic timeout' in error.value for error in at.error)
    successful = Future()
    at.session_state[f'ocr_job_{rid}'] = {'future': successful, 'started': 0}
    client.mock._submissions[rid] = client.mock._submissions[rid].model_copy(
        update={
            'ai_status': AIStatus.COMPLETED,
            'ai_transcription': 'Actual new OCR',
            'ai_interpretation': 'Readable new OCR',
        }
    )
    successful.set_result({'saved': True, 'run_id': 'synthetic'})
    at.run()
    assert at.text_area(key=f'transcription_{rid}').value == 'Actual new OCR'
    assert at.text_area(key=f'notes_{rid}').value == 'Keep my note'


def test_backend_conflict_has_specific_recovery(monkeypatch):
    response = Mock(status_code=409)
    client = HttpClient('http://synthetic')
    monkeypatch.setattr(client, '_request', Mock(return_value=response))
    import pytest
    with pytest.raises(OCRAlreadyRunning):
        client.transcribe_document('same')


def test_ocr_callback_does_not_repeat_on_rerun(monkeypatch):
    import threading
    client = FakeHttp()
    release = threading.Event()
    calls = []

    def transcribe(rid):
        calls.append(rid)
        release.wait(timeout=5)
        raise APIClientError('Synthetic controlled failure')

    client.transcribe_document = transcribe
    at = run_app(monkeypatch)
    at.session_state['client'] = client
    monkeypatch.setenv('ENABLE_OCR_ACTION', 'true')
    rid = '900004_TEWL'
    at = open_review(at, rid)
    try:
        at.button(key=f'run_ocr_{rid}').click().run()
        assert at.button(key=f'run_ocr_{rid}').disabled
        # Ordinary reruns while waiting must not submit the request again.
        at.run()
        assert calls == [rid]
    finally:
        release.set()
