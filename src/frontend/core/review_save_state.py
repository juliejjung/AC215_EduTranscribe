"""Save state feedback, including typing before Streamlit commits a widget."""
import streamlit.components.v2 as components

_status = components.component(
    'review_save_state', html='<span role="status" aria-live="polite"></span>',
    css='span{font-family:inherit;font-size:16px;color:#525252;} .dirty{color:#171717;font-weight:650;}',
    js='''export default function({data,parentElement}) {
        const label=parentElement.querySelector('span');let dirty=!!data.dirty;
        function paint(){label.textContent=dirty?'Unsaved changes':data.label;label.className=dirty?'dirty':'';}
        paint();
        const fields=['Transcription (what the student wrote)','Interpretation (adult-readable meaning)','Teacher notes (optional)'];
        const onInput=e=>{if(fields.includes(e.target.getAttribute('aria-label')) || (e.target.type==='checkbox' && e.target.closest('[data-testid="stCheckbox"]')?.textContent.includes('Flag for follow-up'))){dirty=true;paint();}};
        const onLeave=e=>{if(dirty){e.preventDefault();e.returnValue='';}};
        document.addEventListener('input',onInput);window.addEventListener('beforeunload',onLeave);
        return ()=>{document.removeEventListener('input',onInput);window.removeEventListener('beforeunload',onLeave);};
    }''',
)


def review_save_state(record_id, dirty, reviewed):
    _status(key=f'save_state_{record_id}', data={'dirty': dirty, 'label': 'Saved' if reviewed else 'No unsaved changes'})
