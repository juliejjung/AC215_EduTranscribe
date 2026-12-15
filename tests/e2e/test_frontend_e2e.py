"""End-to-end tests of the Streamlit frontend in a real browser.

Playwright drives Chromium against the running frontend container, which
calls the backend and OCR agent containers.
"""

import re

import pytest
from playwright.sync_api import Page, expect

from scans import STUDENT_ID, blank_scan, labeled_scan

# Streamlit reruns the script on each action; OCR and checks take a moment
STEP_TIMEOUT = 60_000



@pytest.fixture()
def app(page: Page, frontend_url) -> Page:
    page.set_default_timeout(STEP_TIMEOUT)
    page.goto(frontend_url)

    # Navigate from the landing page to the Writing Workspace.
    get_started = page.get_by_role(
        "link", name=re.compile("Get Started")
    )
    expect(get_started).to_be_visible()
    get_started.click()

    # Wait until the Writing Workspace is loaded.
    expect(
        page.get_by_text("Writing Workspace").first
    ).to_be_visible()

    return page



def open_upload_page(page: Page) -> None:
    page.get_by_role("button", name="＋ Add scan", exact=True).click()
    expect(page.get_by_role("heading", name=re.compile("Upload Scan"))).to_be_visible()


def fill_upload_form(page: Page, filename: str, content: bytes, mime: str) -> None:
    student_id = page.get_by_role("textbox", name="Student ID", exact=True)
    student_id.fill(STUDENT_ID)
    student_id.press("Enter")

    page.get_by_role("combobox", name="Writing task").click()
    page.get_by_role("option", name="One Day").click()

    page.locator("input[type=file]").set_input_files(
        {"name": filename, "mimeType": mime, "buffer": content}
    )


def test_dashboard_has_no_sidebar_and_prominent_upload(app: Page):
    sidebar = app.locator('[data-testid="stSidebar"]')
    expect(sidebar).not_to_be_visible()
    expect(app.locator('[data-testid="stSidebarCollapsedControl"]')).not_to_be_visible()
    expect(app.get_by_role("button", name="＋ Add scan", exact=True)).to_be_visible()
    expect(app.locator('[data-testid="stMetric"]')).to_have_count(0)
    expect(app.get_by_role("checkbox")).to_have_count(0)


def test_upload_a_scan_then_transcribe_and_review_it(app: Page):
    open_upload_page(app)
    fill_upload_form(app, "scan.pdf", labeled_scan(), "application/pdf")

    app.get_by_role("button", name="Check and save").click()

    # the checklist shows every check, and the scan is saved
    # Locator timeouts do not apply to expect(); allow the existing step
    # budget for PDF checks and persistence before inspecting the result.
    expect(app.get_by_role("heading", name="Scan saved")).to_be_visible(
        timeout=STEP_TIMEOUT
    )
    expect(app.get_by_text("The scan passed every check.")).to_be_visible()
    for label in ("No damaged pages", "No blank pages", "No duplicate pages",
                  "Readable resolution", "Student ID matches"):
        expect(app.get_by_text(label)).to_be_visible()

    # open it in Writing Review and run OCR
    app.get_by_role("button", name="Open in Writing Review").click()
    expect(app.get_by_role("heading", name=re.compile("Writing Review|Student"))
           .first).to_be_visible()
    app.get_by_role("button", name="Transcribe writing", exact=True).click()

    transcription = app.get_by_role("textbox", name="Transcription (what the student wrote)")
    expect(transcription).to_be_visible()
    expect(transcription).not_to_have_value("")

    # Viewing changes must preserve the editor draft.
    edited = transcription.input_value() + " draft review"
    transcription.fill(edited)
    transcription.press("Control+Enter")
    app.get_by_role("button", name="View changes", exact=True).click()
    expect(app.get_by_role("tab", name="Transcription", exact=True)).to_be_visible()
    app.get_by_role("button", name="Close", exact=True).last.click()
    expect(transcription).to_have_value(edited)

    # the teacher adds a note and saves the review
    notes = app.get_by_role("textbox", name="Teacher notes (optional)")
    notes.fill("e2e browser review")
    notes.press("Control+Enter")
    app.get_by_role("button", name="Save review").click()

    expect(app.get_by_text(re.compile(f"Review saved for Student {STUDENT_ID}"))) \
        .to_be_visible()


def test_blank_scan_shows_failed_checklist(app: Page):
    open_upload_page(app)
    fill_upload_form(app, "blank.png", blank_scan(), "image/png")

    app.get_by_role("button", name="Check and save").click()

    expect(app.get_by_role("heading", name="The scan did not pass the checks")) \
        .to_be_visible(timeout=STEP_TIMEOUT)
    expect(app.get_by_text("Every page is blank").first).to_be_visible()
    expect(app.get_by_role("button", name="Save anyway")).to_be_visible()
