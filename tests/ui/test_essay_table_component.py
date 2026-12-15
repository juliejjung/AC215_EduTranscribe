"""Browser regression for page scrolling and safe text rendering, without an API.

Run with frontend dependencies, pytest and Playwright installed. CHROMIUM_PATH selects an
existing Chromium binary; otherwise Playwright uses its installed browser.
"""
import os
from pathlib import Path
import socket
import subprocess
import sys
import time

from playwright.sync_api import expect, sync_playwright
import requests


def test_table_loads_visible_batches_and_opens_exact_record(tmp_path):
    frontend = Path(__file__).resolve().parents[2] / "src" / "frontend"
    harness = tmp_path / "app.py"
    harness.write_text('''
import streamlit as st
from core.essay_table import essay_table
rows = [dict(record_id=f"row-{i}",student=str(900000+i),task="Beaver",
             preview='<img src=x onerror="window.bad=true">' if i==0 else "Example writing",
             pages=1,transcription="Transcribed",review="Not reviewed") for i in range(1470)]
st.title("Table browser check")
result = essay_table(rows)
if result.open:
    st.write("Opened " + result.open["record_id"])
''')
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    env = dict(os.environ, PYTHONPATH=str(frontend))
    with (tmp_path / "server.log").open("w") as log:
        process = subprocess.Popen(
            [sys.executable, "-m", "streamlit", "run", str(harness),
             "--server.address=127.0.0.1", f"--server.port={port}",
             "--server.headless=true", "--browser.gatherUsageStats=false"],
            env=env, cwd=tmp_path, stdout=log, stderr=subprocess.STDOUT,
        )
        try:
            url = f"http://127.0.0.1:{port}"
            deadline = time.monotonic() + 20
            while time.monotonic() < deadline:
                try:
                    if requests.get(url + "/_stcore/health", timeout=1).ok:
                        break
                except requests.RequestException:
                    pass
                time.sleep(.1)
            else:
                raise AssertionError("Component test server did not start")
            with sync_playwright() as p:
                browser = p.chromium.launch(
                    executable_path=os.environ.get("CHROMIUM_PATH"), headless=True,
                    args=["--no-sandbox"],
                )
                try:
                    page = browser.new_page(viewport={"width": 1440, "height": 900})
                    page.goto(url)
                    table = page.get_by_role("table", name="Writing samples")
                    rows = table.locator("tbody tr")
                    expect(rows).to_have_count(25, timeout=20000)
                    expect(rows.first.locator("td.preview")).to_have_text('<img src=x onerror="window.bad=true">')
                    assert not page.evaluate("window.bad === true")
                    assert not table.locator("td.preview img").count()
                    # The table has no fixed-height scroll area of its own.
                    assert table.evaluate("el => el.scrollHeight <= el.clientHeight + 1")
                    page.get_by_text("25 of 1470 essays", exact=True).scroll_into_view_if_needed()
                    expect(rows).to_have_count(50)
                    assert page.get_by_role("checkbox").count() == 0
                    page.get_by_role("button", name="Open Student 900030, Beaver", exact=True).click()
                    expect(page.get_by_text("Opened row-30", exact=True)).to_be_visible()
                finally:
                    browser.close()
        finally:
            process.terminate()
            process.wait(timeout=10)
