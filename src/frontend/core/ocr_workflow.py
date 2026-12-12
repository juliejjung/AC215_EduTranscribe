"""One session-owned foreground OCR job; the backend arbitrates across sessions."""
from concurrent.futures import ThreadPoolExecutor
import time

import streamlit as st

from core.api_client import APIClientError, OCRAlreadyRunning


def job_key(record_id):
    return f'ocr_job_{record_id}'


def start_ocr(client, record_id):
    # The callback runs before the UI rerun, so the action is disabled at once.
    if st.session_state.get(job_key(record_id)):
        return
    executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix='session-ocr')
    future = executor.submit(client.transcribe_document, record_id)
    executor.shutdown(wait=False)
    st.session_state[job_key(record_id)] = {'future': future, 'started': time.monotonic()}
    st.session_state.pop(f'ocr_error_{record_id}', None)
    st.session_state.pop(f'ocr_watching_{record_id}', None)
    st.session_state.pop(f'ocr_retry_allowed_{record_id}', None)


def collect_ocr(client, record_id):
    """Apply finished network results on the Streamlit thread; never erase drafts."""
    job = st.session_state.get(job_key(record_id))
    if not job or not job['future'].done():
        return False
    try:
        st.session_state[f'ocr_receipt_{record_id}'] = job['future'].result()
        st.session_state.pop(f'ocr_error_{record_id}', None)
    except OCRAlreadyRunning:
        st.session_state[f'ocr_watching_{record_id}'] = time.monotonic()
        st.session_state.pop(f'ocr_retry_allowed_{record_id}', None)
    except APIClientError as exc:
        st.session_state[f'ocr_error_{record_id}'] = str(exc)
    except Exception:
        st.session_state[f'ocr_error_{record_id}'] = 'Transcription could not finish. Your edits have been kept. Check status before retrying.'
    finally:
        st.session_state.pop(job_key(record_id), None)
        client.invalidate_submissions()
    return True


@st.fragment(run_every='2s')
def show_ocr_progress(client, record_id, server_processing=False):
    job = st.session_state.get(job_key(record_id))
    if job:
        if collect_ocr(client, record_id):
            st.rerun(scope='app')
        elapsed = int(time.monotonic() - job['started'])
        st.info(f'Transcribing handwriting… {elapsed}s elapsed. You can leave this page and return; do not submit again.')
    elif server_processing or st.session_state.get(f'ocr_watching_{record_id}'):
        started = st.session_state.setdefault(f'ocr_watching_{record_id}', time.monotonic())
        if time.monotonic() - started >= 300 and not st.session_state.get(f'ocr_retry_allowed_{record_id}'):
            st.session_state[f'ocr_retry_allowed_{record_id}'] = True
            st.rerun(scope='app')
        st.info('Transcription is in progress on the server. Checking for its result…')
        if st.session_state.get(f'ocr_retry_allowed_{record_id}'):
            st.caption('This is taking longer than expected. Try again is available; the server will prevent overlapping requests.')
        try:
            client.invalidate_submissions()
            fresh = client.get_submission(record_id)
            if fresh.ai_status != 'processing':
                st.session_state.pop(f'ocr_watching_{record_id}', None)
                st.rerun(scope='app')
        except APIClientError:
            st.caption('Status check unavailable. Use Check progress to try again.')
