"""Full-page browser checks with local synthetic data and simulated OCR failure.

Requires frontend dependencies, pytest and Playwright; no backend/model is called.
"""
import os
from pathlib import Path
import socket
import shutil
import subprocess
import sys
import time

from playwright.sync_api import expect, sync_playwright
import requests


def test_return_position_clear_filters_and_ocr_retry(tmp_path):
    frontend = Path(__file__).resolve().parents[2] / 'src' / 'frontend'
    (tmp_path/'pages').symlink_to(frontend/'pages', target_is_directory=True)
    (tmp_path/'landing_page.py').symlink_to(frontend/'landing_page.py')
    (tmp_path/'assets').symlink_to(frontend/'assets', target_is_directory=True)
    shutil.copytree(frontend/'.streamlit', tmp_path/'.streamlit')
    harness = tmp_path/'app.py'
    harness.write_text('''
import time
from pathlib import Path
import streamlit as st
from core.api_client import HttpClient, APIClientError
from core.mock_client import MockClient
from core.schemas import AIStatus
class LocalClient(HttpClient):
    def __init__(self):
        super().__init__('http://synthetic')
        self.mock=MockClient();sample=self.mock.list_submissions()[0]
        self.mock._submissions={f'{900100+i}_BEAVER':sample.model_copy(update={'record_id':f'{900100+i}_BEAVER','student_id':str(900100+i)}) for i in range(200)}
        self.mock._submissions['900999_BEAVER']=sample.model_copy(update={'record_id':'900999_BEAVER','student_id':'900999','ai_status':AIStatus.PENDING,'ai_transcription':None,'ai_interpretation':None})
        self.attempts=0
    def list_submissions(self):return self.mock.list_submissions()
    def get_submission(self,*args):return self.mock.get_submission(*args)
    def get_page_image(self,*args):return self.mock.get_page_image(*args)
    def list_image_annotations(self,*args):return self.mock.list_image_annotations(*args)
    def create_image_annotation(self,**kwargs):return self.mock.create_image_annotation(**kwargs)
    def update_image_annotation(self,**kwargs):return self.mock.update_image_annotation(**kwargs)
    def delete_image_annotation(self,*args):return self.mock.delete_image_annotation(*args)
    def submit_review(self,*args):
        time.sleep(1.2)
        return self.mock.submit_review(*args)
    def transcribe_document(self,rid):
        self.attempts+=1;time.sleep(3)
        if self.attempts==1:raise APIClientError('Synthetic OCR timeout')
        self.mock._submissions[rid]=self.mock._submissions[rid].model_copy(update={'ai_status':AIStatus.COMPLETED,'ai_transcription':'A new synthetic transcription','ai_interpretation':'A readable synthetic transcription'})
        return {'saved':True,'run_id':'synthetic'}
if 'client' not in st.session_state:st.session_state.client=LocalClient()
exec(Path(os.environ['REAL_APP']).read_text())
'''.replace('import time\n','import time, os\n',1))
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0));port=sock.getsockname()[1]
    env=dict(os.environ, PYTHONPATH=str(frontend), REAL_APP=str(frontend/'app.py'), ENABLE_OCR_ACTION='true')
    with (tmp_path/'server.log').open('w') as log:
        process=subprocess.Popen([sys.executable,'-m','streamlit','run',str(harness),'--server.address=127.0.0.1',f'--server.port={port}','--server.headless=true','--browser.gatherUsageStats=false'],env=env,cwd=tmp_path,stdout=log,stderr=subprocess.STDOUT)
        try:
            url=f'http://127.0.0.1:{port}';deadline=time.monotonic()+20
            while time.monotonic()<deadline:
                try:
                    if requests.get(url+'/_stcore/health',timeout=1).ok:break
                except requests.RequestException:pass
                time.sleep(.1)
            with sync_playwright() as p:
                browser=p.chromium.launch(executable_path=os.environ.get('CHROMIUM_PATH'),headless=True,args=['--no-sandbox'])
                try:
                    page=browser.new_page(viewport={'width':1440,'height':900});page.goto(url+'/?start=1')
                    table=page.get_by_role('table',name='Writing samples')
                    expect(table).to_be_visible(timeout=20000)
                    main_box=page.locator('[data-testid=stMain]').bounding_box()
                    header_box=page.locator('[data-testid=stHeader]').bounding_box()
                    assert main_box['y']>=header_box['y']+header_box['height']-1
                    expect(page.get_by_role('combobox',name='Sort by',exact=True)).to_have_count(0)
                    assert table.locator('tbody td.student').first.evaluate('e=>parseFloat(getComputedStyle(e).fontSize)')>=16
                    page.get_by_text('25 of 201 essays',exact=True).scroll_into_view_if_needed()
                    expect(table.locator('tbody tr')).to_have_count(50)
                    target=page.get_by_role('button',name='Open Student 900130, Beaver',exact=True)
                    target.scroll_into_view_if_needed()
                    before=table.locator('tr[data-record-id="900130_BEAVER"]').bounding_box()['y']
                    target.click()
                    expect(page.get_by_role('heading',name='Student 900130 · Beaver',exact=True)).to_be_visible()
                    footer=page.locator('.st-key-review_pagination')
                    expect(footer.get_by_role('button',name='← Previous',exact=True)).to_have_count(1)
                    expect(footer.get_by_role('button',name='Next →',exact=True)).to_have_count(1)
                    assert footer.bounding_box()['y'] > page.get_by_role('button',name='Save review',exact=True).bounding_box()['y']
                    status=page.locator('.st-key-review_status_row')
                    refresh=status.get_by_role('button',name='Refresh sample',exact=True)
                    expect(refresh).to_be_visible()
                    badge=status.locator('.workspace-badge').first.bounding_box()
                    refresh_box=refresh.bounding_box()
                    assert abs(badge['y']+badge['height']/2-refresh_box['y']-refresh_box['height']/2)<4
                    assert refresh_box['x']+refresh_box['width'] > status.bounding_box()['x']+status.bounding_box()['width']-2
                    field=page.get_by_role('textbox',name='Transcription (what the student wrote)',exact=True)
                    field.fill('Teacher correction')
                    expect(page.get_by_text('Unsaved changes',exact=True)).to_be_visible()
                    field.press('Control+Enter')
                    page.get_by_role('button',name='View changes',exact=True).click()
                    changes=page.get_by_role('dialog',name='View changes',exact=True)
                    expect(changes).to_be_visible()
                    assert changes.get_by_role('textbox').count()==0
                    assert changes.get_by_role('button',name='Save review',exact=True).count()==0
                    changes.get_by_role('button',name='Close',exact=True).last.click()
                    expect(field).to_have_value('Teacher correction')
                    page.evaluate("""() => {
                        window.__staleSeen=0;window.__fadeSeen=0;
                        window.__fadeCheck=setInterval(()=>{
                            const stale=[...document.querySelectorAll('[data-stale="true"]')];
                            window.__staleSeen+=stale.length;
                            window.__fadeSeen+=stale.filter(el=>Number(getComputedStyle(el).opacity)<.99).length;
                        },20);
                    }""")
                    page.get_by_role('button',name='Save review',exact=True).click()
                    expect(page.get_by_text('Saved',exact=True)).to_be_visible()
                    assert page.evaluate('window.__staleSeen')>0
                    assert page.evaluate('window.__fadeSeen')==0
                    page.evaluate('clearInterval(window.__fadeCheck)')
                    canvas=page.locator('canvas[aria-label="Handwriting page with numbered note pins"]')
                    expect(canvas).to_be_visible()
                    assert canvas.evaluate('e => getComputedStyle(e).cursor') == 'pointer'
                    w,h=canvas.evaluate('(e)=>[e.width,e.height]');x,y=round(w*.27),round(h*.31)
                    def click_original(angle):
                        rx,ry={0:(x,y),90:(h-1-y,x),180:(w-1-x,h-1-y),270:(y,w-1-x)}[angle]
                        canvas.scroll_into_view_if_needed()
                        rect=canvas.bounding_box();cw,ch=canvas.evaluate('(e)=>[e.width,e.height]')
                        canvas.click(position={'x':rx/cw*rect['width'],'y':ry/ch*rect['height']})
                    click_original(0)
                    dialog=page.get_by_role('dialog',name='Add handwriting note',exact=True)
                    expect(dialog).to_be_visible()
                    dialog.get_by_role('textbox',name='Comment',exact=True).fill('Same original location')
                    dialog.get_by_role('button',name='Save note',exact=True).click()
                    expect(dialog).not_to_be_visible()
                    expect(page.get_by_role('button',name='Edit comment 1',exact=True)).to_contain_text('Same original location')
                    for angle in (90,180,270):
                        page.get_by_role('button',name='Rotate clockwise',exact=True).click()
                        expect(canvas).to_have_attribute('width',str(h if angle in (90,270) else w))
                        connection=canvas.evaluate("""e=>{const line=e.getRootNode().querySelector('.note-connectors line');return {x:Number(line.getAttribute('x1')),y:Number(line.getAttribute('y1')),scale:e.getBoundingClientRect().width/e.width};}""")
                        px,py={90:(h-1-y,x),180:(w-1-x,h-1-y),270:(y,w-1-x)}[angle]
                        assert abs(connection['x']-px*connection['scale'])<2
                        assert abs(connection['y']-py*connection['scale'])<2
                        click_original(angle)
                        note=page.get_by_role('dialog',name='Handwriting note',exact=True)
                        expect(note).to_be_visible()
                        expect(note.get_by_role('textbox',name='Comment',exact=True)).to_have_value('Same original location')
                        note.get_by_role('button',name='Close',exact=True).last.click()
                        expect(note).not_to_be_visible()
                    page.get_by_role('button',name='Zoom in',exact=True).click()
                    expect(page.get_by_text('125%',exact=True)).to_be_visible()
                    click_original(270)
                    note=page.get_by_role('dialog',name='Handwriting note',exact=True)
                    expect(note.get_by_role('textbox',name='Comment',exact=True)).to_have_value('Same original location')
                    note.get_by_role('button',name='Close',exact=True).last.click()
                    expect(note).not_to_be_visible()
                    page.get_by_role('button',name='Zoom out',exact=True).click()
                    expect(page.get_by_text('100%',exact=True)).to_be_visible()
                    page.get_by_role('button',name='Reset view',exact=True).click()
                    expect(canvas).to_have_attribute('width',str(w))
                    page.get_by_role('button',name='← Back to Writing Workspace',exact=True).click()
                    row=table.locator('tr[data-record-id="900130_BEAVER"]')
                    expect(row).to_be_visible()
                    # Reproduce a late navigation scroll reset after the table mounts.
                    page.evaluate("setTimeout(()=>{document.querySelector('[data-testid=stMain]').scrollTop=0},100)")
                    page.wait_for_timeout(1000)
                    expect(row).to_be_in_viewport()
                    assert abs(row.bounding_box()['y']-before)<12
                    status_filter=page.get_by_role('combobox',name='Review status',exact=True)
                    status_filter.fill('Not reviewed')
                    status_filter.press('ArrowDown')
                    status_filter.press('Enter')
                    status_filter.press('Escape')
                    # Wait for the filter's result, not just an idle instant
                    # before Streamlit has received the widget-change event.
                    # This reviewed row is present in the old unfiltered table.
                    expect(table.locator('tr[data-record-id="900130_BEAVER"]')).to_have_count(0)
                    expect(page.locator('[data-testid="stApp"]')).to_have_attribute('data-test-script-state','notRunning')
                    next_essay=page.get_by_role('button',name='Open Student 900140, Beaver',exact=True)
                    if not next_essay.count():
                        page.get_by_role('button',name='Load more',exact=True).click()
                    expect(next_essay).to_have_count(1)
                    next_essay.click()
                    page.get_by_role('textbox',name='Teacher notes (optional)',exact=True).fill('Reviewed row leaves the active filter')
                    page.get_by_role('button',name='Save review',exact=True).click()
                    expect(page.get_by_text('Saved',exact=True)).to_be_visible()
                    page.get_by_role('button',name='← Back to Writing Workspace',exact=True).click()
                    moved=table.locator('tr[data-record-id="900141_BEAVER"]')
                    expect(moved).to_be_visible()
                    page.wait_for_timeout(900)
                    expect(moved).to_be_in_viewport()
                    assert table.locator('tr[data-record-id="900140_BEAVER"]').count()==0
                    assert table.locator('tbody tr').count()>=40
                    page.get_by_role('textbox',name='Search',exact=True).fill('900999')
                    page.get_by_role('textbox',name='Search',exact=True).press('Enter')
                    expect(table.locator('tbody tr')).to_have_count(1)
                    page.get_by_role('button',name='Clear filters',exact=True).click()
                    expect(table.locator('tbody tr')).to_have_count(25)
                    search=page.get_by_role('textbox',name='Search',exact=True)
                    search.fill('900999');search.press('Enter')
                    page.get_by_role('button',name='Open Student 900999, Beaver',exact=True).click()
                    page.get_by_role('button',name='Transcribe writing',exact=True).click()
                    expect(page.get_by_role('button',name='Transcribing…',exact=True)).to_be_disabled()
                    if os.environ.get('UI_ARTIFACT_DIR'):
                        page.screenshot(path=str(Path(os.environ['UI_ARTIFACT_DIR'])/'ocr-waiting.png'),full_page=True)
                    expect(page.get_by_role('button',name='Try again',exact=True)).to_be_visible(timeout=12000)
                    expect(page.get_by_text('Transcription did not finish.',exact=False)).to_be_visible()
                    if os.environ.get('UI_ARTIFACT_DIR'):
                        page.screenshot(path=str(Path(os.environ['UI_ARTIFACT_DIR'])/'ocr-retry.png'),full_page=True)
                    page.get_by_role('button',name='Try again',exact=True).click()
                    expect(page.get_by_role('button',name='Transcribing…',exact=True)).to_be_disabled()
                    expect(page.get_by_role('textbox',name='Transcription (what the student wrote)',exact=True)).to_have_value('A new synthetic transcription',timeout=12000)
                    phone=browser.new_page(viewport={'width':390,'height':844})
                    phone.goto(url+'/?start=1')
                    expect(phone.get_by_role('heading',name='Writing Workspace',exact=True)).to_be_visible()
                    expect(phone.get_by_role('table',name='Writing samples')).to_be_visible()
                    body_box=phone.locator('[data-testid=stMain]').bounding_box()
                    toolbar_box=phone.locator('[data-testid=stHeader]').bounding_box()
                    assert body_box['y']>=toolbar_box['y']+toolbar_box['height']-1
                    for width in (1440, 1280, 1152, 960, 750, 600, 390):
                        phone.set_viewport_size({'width': width, 'height': 844})
                        phone.wait_for_timeout(100)
                        grid = phone.get_by_role('table', name='Writing samples')
                        # Statuses/actions must fit intact; only preview may truncate.
                        overflow = grid.evaluate("""table => [...table.querySelectorAll('th,td')]
                            .filter(e => e.getBoundingClientRect().width && !e.classList.contains('preview'))
                            .filter(e => e.scrollWidth > e.clientWidth + 1 || getComputedStyle(e).whiteSpace !== 'nowrap')
                            .map(e => e.textContent)""")
                        assert not overflow, (width, overflow)
                        assert grid.evaluate('t => t.parentElement.scrollHeight <= t.parentElement.clientHeight + 1')
                        assert phone.evaluate('document.documentElement.scrollWidth<=innerWidth')
                finally:
                    browser.close()
        finally:
            process.terminate();process.wait(timeout=10)
