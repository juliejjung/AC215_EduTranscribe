"""Persistent mark tools and responsive pending buttons, using synthetic pages."""
import os
from pathlib import Path
import re
import shutil
import socket
import subprocess
import sys
import time

from playwright.sync_api import expect, sync_playwright
import requests


def test_mark_tools_persist_and_erase_can_be_undone(tmp_path):
    frontend = Path(__file__).resolve().parents[2] / 'src' / 'frontend'
    (tmp_path/'pages').symlink_to(frontend/'pages', target_is_directory=True)
    (tmp_path/'landing_page.py').symlink_to(frontend/'landing_page.py')
    (tmp_path/'assets').symlink_to(frontend/'assets', target_is_directory=True)
    shutil.copytree(frontend/'.streamlit', tmp_path/'.streamlit')
    (tmp_path/'app.py').write_text('''
from pathlib import Path
import os
import streamlit as st
from core.api_client import APIClientError
from core.mock_client import MockClient
class ToolsClient(MockClient):
    fail_once=True
    def create_image_annotation(self, **kwargs):
        saved=super().create_image_annotation(**kwargs)
        if self.fail_once and '"kind":"pen"' in kwargs['note']:
            self.fail_once=False
            raise APIClientError('Synthetic lost response after save')
        return saved
@st.cache_resource
def stored_client(): return ToolsClient()
if 'client' not in st.session_state: st.session_state.client=stored_client()
exec(Path(os.environ['REAL_APP']).read_text())
''')
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0));port=sock.getsockname()[1]
    env=dict(os.environ, PYTHONPATH=str(frontend), REAL_APP=str(frontend/'app.py'))
    with (tmp_path/'server.log').open('w') as log:
        process=subprocess.Popen([sys.executable,'-m','streamlit','run',str(tmp_path/'app.py'),'--server.address=127.0.0.1',f'--server.port={port}','--server.headless=true','--browser.gatherUsageStats=false'],env=env,cwd=tmp_path,stdout=log,stderr=subprocess.STDOUT)
        try:
            url=f'http://127.0.0.1:{port}'
            for _ in range(100):
                try:
                    if requests.get(url+'/_stcore/health',timeout=1).ok:break
                except requests.RequestException:pass
                time.sleep(.1)
            with sync_playwright() as p:
                browser=p.chromium.launch(executable_path=os.environ.get('CHROMIUM_PATH'),headless=True,args=['--no-sandbox'])
                try:
                    page=browser.new_page(viewport={'width':1440,'height':1100});page.goto(url+'/?start=1')
                    open_button=page.get_by_role('button',name='Open Student 900001, Beaver',exact=True)
                    expect(open_button).to_be_visible()
                    pending=open_button.evaluate('''e=>{e.click();const r=e.getBoundingClientRect(),cell=e.parentElement.getBoundingClientRect();return {text:e.textContent,right:r.right,edge:cell.right,width:e.scrollWidth,client:e.clientWidth};}''')
                    assert pending['text']=='Opening…'
                    assert pending['right']<=pending['edge'] and pending['width']<=pending['client']
                    canvas=page.locator('canvas[aria-label="Handwriting page with numbered note pins"]')
                    expect(canvas).to_be_visible()
                    def click_tool(name):
                        control=page.get_by_role('button',name=name+' tool',exact=True)
                        # Streamlit briefly retains the old component while replacing it.
                        expect(control).to_have_count(1)
                        expect(control).to_be_enabled()
                        control.click()
                    def point(x,y):
                        canvas.scroll_into_view_if_needed()
                        rect=canvas.bounding_box()
                        return rect['x']+rect['width']*x,rect['y']+rect['height']*y
                    def draw(tool, a, b):
                        click_tool(tool)
                        x,y=point(*a);x2,y2=point(*b)
                        page.mouse.move(x,y);page.mouse.down();page.mouse.move(x2,y2,steps=12);page.mouse.up()
                    draw('Box',(.1,.1),(.3,.18))
                    expect(page.get_by_text('Page 1 notes (1)',exact=True)).to_be_visible()
                    draw('Draw',(.1,.25),(.3,.28))
                    expect(page.get_by_text('This mark was not saved.',exact=False)).to_be_visible()
                    page.get_by_role('button',name='Retry mark',exact=True).click()
                    expect(page.get_by_text('Page 1 notes (2)',exact=True)).to_be_visible()
                    expect(page.get_by_role('button',name='Retry mark',exact=True)).to_have_count(0)
                    click_tool('Comment')
                    assert canvas.evaluate('e=>getComputedStyle(e).cursor')=='pointer'
                    x,y=point(.55,.25);page.mouse.click(x,y)
                    dialog=page.get_by_role('dialog',name='Add handwriting note',exact=True)
                    dialog.get_by_role('textbox',name='Comment',exact=True).fill('Add one more detail here.')
                    dialog.get_by_role('button',name='Save note',exact=True).click()
                    expect(page.get_by_text('Page 1 notes (3)',exact=True)).to_be_visible()
                    expect(page.get_by_role('button',name='Edit comment 1',exact=True)).to_contain_text('Add one more detail here.')
                    click_tool('Sticker')
                    page.get_by_role('button',name='Applause sticker',exact=True).click()
                    x,y=point(.7,.45);page.mouse.click(x,y)
                    expect(page.get_by_text('Page 1 notes (4)',exact=True)).to_be_visible()
                    click_tool('Erase')
                    x,y=point(.7,.45);page.mouse.click(x,y)
                    expect(page.get_by_text('Page 1 notes (3)',exact=True)).to_be_visible()
                    page.get_by_role('button',name='Undo last erased mark',exact=True).click()
                    expect(page.get_by_text('Page 1 notes (4)',exact=True)).to_be_visible()
                    click_tool('Move')
                    page.get_by_role('button',name='Zoom in',exact=True).click()
                    assert canvas.evaluate('e=>getComputedStyle(e).cursor')=='grab'
                    rect=canvas.bounding_box();x,y=rect['x']+150,max(rect['y'],100)+150
                    page.mouse.move(x,y);page.mouse.down();page.mouse.move(x-25,y-25,steps=3)
                    assert canvas.evaluate('e=>getComputedStyle(e).cursor')=='grabbing'
                    page.mouse.up()
                    assert canvas.evaluate('e=>getComputedStyle(e).cursor')=='grab'
                    expect(page.get_by_role('dialog')).to_have_count(0)
                    page.get_by_role('button',name='← Back to Writing Workspace',exact=True).click()
                    page.get_by_role('button',name='Open Student 900001, Beaver',exact=True).click()
                    expect(page.get_by_text('Page 1 notes (4)',exact=True)).to_be_visible()
                    for width in (960,600,390):
                        page.set_viewport_size({'width':width,'height':1000})
                        page.wait_for_timeout(100)
                        assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
                        geometry=canvas.evaluate("""e=>{const r=e.getRootNode(),tools=r.querySelector('.toolbox').getBoundingClientRect(),v=r.querySelector('.viewport').getBoundingClientRect();return {height:tools.height,gap:v.top-tools.bottom,ys:[...r.querySelectorAll('[data-tool]')].filter(e=>e.tagName==='BUTTON').map(e=>e.getBoundingClientRect().y)};}""")
                        assert geometry['height']<60
                        assert 0<=geometry['gap']<=1
                        assert max(geometry['ys'])-min(geometry['ys'])<1
                    page.set_viewport_size({'width':1440,'height':1100})
                    page.get_by_role('button',name='← Back to Writing Workspace',exact=True).click()
                    page.get_by_role('button',name='Open Student 900002, WIAT',exact=True).click()
                    expect(page.get_by_role('combobox',name='Handwriting page',exact=True)).to_have_value('WIAT · Page 1 of 2')
                    draft=page.get_by_role('textbox',name='Teacher notes (optional)',exact=True)
                    draft.fill('Keep this draft while viewing pages.');draft.press('Control+Enter')
                    page.get_by_role('button',name='All pages',exact=True).click()
                    all_pages=page.get_by_role('dialog',name='All pages',exact=True)
                    expect(all_pages.get_by_text('Page 2 of 2',exact=True)).to_be_visible()
                    expect(all_pages.locator('img')).to_have_count(2)
                    page.wait_for_function("[...document.querySelectorAll('[role=dialog] img')].every(i=>i.complete && i.naturalWidth>0)")
                    with page.expect_popup() as opened:
                        all_pages.get_by_role('link',name='Open PDF in new tab',exact=True).click()
                    pdf_tab=opened.value
                    # Headless Chromium may download the PDF instead of loading
                    # an inline PDF viewer in the popup. Verify the actual file
                    # in the opener, independently of that built-in viewer.
                    pdf_link=all_pages.get_by_role('link',name='Open PDF in new tab',exact=True)
                    expect(pdf_link).to_have_attribute('href',re.compile(r'^blob:'))
                    assert pdf_link.get_attribute('target')=='_blank'
                    pdf_payload=pdf_link.evaluate('''async link => {
                        const response=await fetch(link.href);
                        const blob=await response.blob();
                        return {mime:blob.type,header:await blob.slice(0,5).text()};
                    }''')
                    assert pdf_payload=={'mime':'application/pdf','header':'%PDF-'}
                    if not pdf_tab.is_closed():
                        pdf_tab.close()
                    with page.expect_download() as downloading:
                        all_pages.get_by_role('link',name='Download PDF',exact=True).click()
                    download=downloading.value
                    download.save_as(tmp_path/'scan.pdf')
                    assert (tmp_path/'scan.pdf').read_bytes().startswith(b'%PDF-')
                    all_pages.get_by_role('button',name='Review this page',exact=True).click()
                    expect(all_pages).not_to_be_visible()
                    expect(page.get_by_role('combobox',name='Handwriting page',exact=True)).to_have_value('WIAT · Page 2 of 2')
                    expect(draft).to_have_value('Keep this draft while viewing pages.')
                    with page.expect_popup() as opened:
                        page.get_by_role('link',name='Open original image in new tab',exact=True).click()
                    image_tab=opened.value
                    image_tab.wait_for_url('blob:**')
                    image_tab.close()
                    with page.expect_download() as downloading:
                        page.get_by_role('link',name='Download original image',exact=True).click()
                    download=downloading.value;download.save_as(tmp_path/'page.png')
                    assert (tmp_path/'page.png').read_bytes().startswith(b'\x89PNG')
                    page.get_by_role('button',name='View full page',exact=True).click()
                    page.wait_for_function("""()=>[...document.querySelectorAll('*')].some(e=>e.shadowRoot?.querySelector('.viewer:fullscreen'))""")
                    page.get_by_role('button',name='View full page',exact=True).click()
                    # A different session reads persisted annotations, not UI-local notes.
                    another=browser.new_page(viewport={'width':1440,'height':1100})
                    another.goto(url+'/?start=1')
                    another.get_by_role('button',name='Open Student 900001, Beaver',exact=True).click()
                    card=another.get_by_role('button',name='Edit comment 1',exact=True)
                    expect(card).to_contain_text('Add one more detail here.')
                    another.get_by_text('Page 1 notes (4)',exact=True).click()
                    another.get_by_role('button',name='Comment 1 · Add one more detail here.',exact=True).click()
                    expect(card).to_be_focused()
                    expect(card).to_be_in_viewport()
                    assert another.get_by_text('Pin 1',exact=False).count()==0
                    card.click()
                    edit=another.get_by_role('dialog',name='Handwriting note',exact=True)
                    expect(edit.get_by_role('textbox',name='Comment',exact=True)).to_have_value('Add one more detail here.')
                    edit.get_by_role('textbox',name='Comment',exact=True).fill('Updated feedback stays attached.')
                    edit.get_by_role('button',name='Save changes',exact=True).click()
                    expect(card).to_contain_text('Updated feedback stays attached.')
                    another.close()
                finally:
                    browser.close()
        finally:
            process.terminate();process.wait(timeout=10)
