
import json
import pandas as pd
from pathlib import Path
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

# local imports
from core.api_client import APIClientError
from core.navigation import DASHBOARD_PAGE, REVIEW_PAGE

APP_PATH = str(Path(__file__).resolve().parent.parent / "app.py")

# mock data order: the default Previous / Next order on the review page
FIRST_RECORD = "900001_BEAVER"
SECOND_RECORD = "900001_TEWL"
LAST_RECORD = "900005_WIAT"


# Start the app with mock mode (Landing Page is the default page)
def run_app(monkeypatch) -> AppTest:
    monkeypatch.delenv("API_BASE_URL", raising=False)
    at = AppTest.from_file(APP_PATH, default_timeout=30)
    at.run()
    return at


# Open the Writing Workspace explicitly
def run_dashboard(monkeypatch) -> AppTest:
    at = run_app(monkeypatch)
    at.switch_page(DASHBOARD_PAGE)
    at.run()
    return at


# Open the Writing Review page for one record
def open_review(at: AppTest, record_id: str) -> AppTest:
    at.session_state["selected_record_id"] = record_id
    at.switch_page(REVIEW_PAGE)
    at.run()
    return at


# Return the dashboard table as a DataFrame
def dashboard_table(at: AppTest):
    elements = at.get("bidi_component")
    if not elements:
        return pd.DataFrame(columns=["Student ID", "Transcription preview"])
    rows = json.loads(elements[0].proto.json)["rows"]
    return pd.DataFrame([
        {
            "Student ID": row["student"],
            "Transcription preview": row["preview"]
        }
        for row in rows
    ])


# ---------- Landing Page ----------


# Test that the app opens on the Landing Page
def test_app_opens_on_landing_page(monkeypatch):
    at = run_app(monkeypatch)

    assert not at.exception
    assert not any(
        title.value == "Writing Workspace"
        for title in at.title
    )


# ---------- Writing Workspace ----------


# Test that the Writing Workspace loads correctly
def test_dashboard_loads(monkeypatch):
    at = run_dashboard(monkeypatch)

    assert not at.exception
    assert at.title[0].value == "Writing Workspace"
    assert len(dashboard_table(at)) == 9


# Test searching by student ID
def test_search_by_student_id(monkeypatch):
    at = run_dashboard(monkeypatch)
    at.text_input(key="search").set_value("900002").run()

    assert set(dashboard_table(at)["Student ID"]) == {"900002"}
    assert len(dashboard_table(at)) == 2


# Test searching by AI transcription text (case-insensitive)
def test_search_by_transcription(monkeypatch):
    at = run_dashboard(monkeypatch)
    at.text_input(key="search").set_value("SNOMAN").run()

    assert list(dashboard_table(at)["Student ID"]) == ["900005"]


# Test the message shown when nothing matches the search
def test_search_no_results(monkeypatch):
    at = run_dashboard(monkeypatch)
    at.text_input(key="search").set_value("zzz").run()

    assert not at.exception
    assert len(at.dataframe) == 0
    assert "No writing samples match" in at.info[0].value


# Test that the table shows short transcription previews
def test_transcription_preview(monkeypatch):
    table = dashboard_table(run_dashboard(monkeypatch))
    previews = table.set_index("Student ID")["Transcription preview"]

    assert all(len(text) <= 91 for text in table["Transcription preview"])
    assert any(
        text.startswith("my favrit game")
        for text in previews["900002"]
    )
    assert "—" in table["Transcription preview"].values


# Test that thumbnails are disabled for dashboard performance
def test_thumbnails_disabled_for_dashboard_performance(monkeypatch):
    table = dashboard_table(run_dashboard(monkeypatch))

    assert not table.empty
    assert "Handwriting" not in table.columns


def test_dashboard_has_no_sidebar_navigation(monkeypatch):
    at = run_dashboard(monkeypatch)

    assert not at.exception
    assert not at.sidebar.get("page_link")


# ---------- Writing Review ----------


# Test that the review page shows the selected student and task, no dropdown
def test_review_shows_selected_sample(monkeypatch):
    at = open_review(run_app(monkeypatch), "900002_WIAT")

    assert not at.exception
    assert at.title[0].value == "Student 900002 · WIAT"
    assert [w.label for w in at.selectbox] == ["Handwriting page"]


# Test that saving updates the status and keeps the same sample open
def test_save_review_updates_status(monkeypatch):
    at = open_review(run_app(monkeypatch), "900002_WIAT")

    at.text_area(key="interpretation_900002_WIAT").set_value("Edited.")
    at.button(key="save_review").click().run()

    assert not at.exception
    assert at.title[0].value == "Student 900002 · WIAT"
    assert at.success[0].value.endswith("Status: Edited")
    assert any("Edited</span>" in m.value for m in at.markdown)


# Test Previous / Next buttons and their disabled state at the list ends
def test_previous_next(monkeypatch):
    at = open_review(run_app(monkeypatch), FIRST_RECORD)

    assert at.button(key="previous").disabled
    assert any(c.value == "Sample 1 of 9" for c in at.caption)

    at.button(key="next").click().run()
    assert at.title[0].value == "Student 900001 · TEWL"

    at.button(key="previous").click().run()
    assert at.title[0].value == "Student 900001 · Beaver"

    at = open_review(at, LAST_RECORD)
    assert at.button(key="next").disabled
    assert at.button(key="save_and_next").disabled


# Test that Previous / Next follow the dashboard's filtered list
def test_previous_next_follow_dashboard_list(monkeypatch):
    at = run_app(monkeypatch)
    at.session_state["review_queue"] = ["900002_WIAT", "900005_WIAT"]
    at = open_review(at, "900002_WIAT")

    assert any(c.value == "Sample 1 of 2" for c in at.caption)

    at.button(key="next").click().run()
    assert at.title[0].value == "Student 900005 · WIAT"


# Test that Save and Next saves the review and opens the next sample
def test_save_and_next(monkeypatch):
    at = open_review(run_app(monkeypatch), FIRST_RECORD)

    at.text_area(key=f"notes_{FIRST_RECORD}").set_value("Good work.")
    at.button(key="save_and_next").click().run()

    assert not at.exception
    assert at.title[0].value == "Student 900001 · TEWL"
    assert "Student 900001 · Beaver" in at.success[0].value

    saved = at.session_state["client"].get_submission(FIRST_RECORD)
    assert saved.teacher_notes == "Good work."


# Test that Next with unsaved edits asks first instead of discarding them
def test_unsaved_changes_block_navigation(monkeypatch):
    at = open_review(run_app(monkeypatch), FIRST_RECORD)

    at.text_area(key=f"notes_{FIRST_RECORD}").set_value("Draft note")
    at.button(key="next").click().run()

    # still on the same sample with the edit kept, and the dialog is open
    assert at.title[0].value == "Student 900001 · Beaver"
    assert at.text_area(key=f"notes_{FIRST_RECORD}").value == "Draft note"
    assert at.button(key="dialog_save")


# Test the dialog's "Save and continue" option
def test_unsaved_changes_save_and_continue(monkeypatch):
    at = open_review(run_app(monkeypatch), FIRST_RECORD)

    at.text_area(key=f"notes_{FIRST_RECORD}").set_value("Draft note")
    at.button(key="next").click().run()
    at.button(key="dialog_save").click().run()

    assert at.title[0].value == "Student 900001 · TEWL"
    saved = at.session_state["client"].get_submission(FIRST_RECORD)
    assert saved.teacher_notes == "Draft note"


# Test the dialog's "Stay on this page" option keeps the draft
def test_unsaved_changes_stay(monkeypatch):
    at = open_review(run_app(monkeypatch), FIRST_RECORD)

    at.text_area(key=f"notes_{FIRST_RECORD}").set_value("Draft note")
    at.button(key="next").click().run()
    at.button(key="dialog_stay").click().run()

    assert at.title[0].value == "Student 900001 · Beaver"
    assert at.text_area(key=f"notes_{FIRST_RECORD}").value == "Draft note"
    assert "leave_request" not in at.session_state


# Test the dialog's "Discard changes and continue" option
def test_unsaved_changes_discard(monkeypatch):
    at = open_review(run_app(monkeypatch), FIRST_RECORD)

    at.text_area(key=f"notes_{FIRST_RECORD}").set_value("Draft note")
    at.button(key="next").click().run()
    at.button(key="dialog_discard").click().run()

    assert at.title[0].value == "Student 900001 · TEWL"
    saved = at.session_state["client"].get_submission(FIRST_RECORD)
    assert saved.teacher_notes is None

    # going back shows the saved values, not the discarded draft
    at.button(key="previous").click().run()
    assert at.text_area(key=f"notes_{FIRST_RECORD}").value == ""


# Test that the back button returns to the dashboard, also after saving
def test_back_to_dashboard(monkeypatch):
    at = open_review(run_app(monkeypatch), FIRST_RECORD)

    at.button(key="save_review").click().run()
    at.button(key="back").click().run()

    assert not at.exception
    assert at.title[0].value == "Writing Workspace"


# Test that samples without AI output still allow Previous / Next
def test_review_without_ai_output(monkeypatch):
    at = open_review(run_app(monkeypatch), "900002_BEAVER")

    assert not at.exception
    assert len(at.text_area) == 0
    assert not at.button(key="next").disabled

    at.button(key="next").click().run()
    assert at.title[0].value == "Student 900003 · TEWL"


# Test the message shown when the review page is opened with no selection
def test_review_without_selection(monkeypatch):
    at = run_app(monkeypatch)
    at.switch_page(REVIEW_PAGE)
    at.run()

    assert not at.exception
    assert len(at.info) == 1


# ---------- API Save Failure Handling ----------


# Simulate a backend failure when saving a teacher review
def fail_review_save(*args, **kwargs):
    raise APIClientError(
        "Unable to connect to the server. Please try again later."
    )


# Test that Save review failure preserves the draft
def test_save_failure_preserves_edits(monkeypatch):
    at = open_review(run_app(monkeypatch), FIRST_RECORD)

    draft = "Important teacher note"
    at.text_area(key=f"notes_{FIRST_RECORD}").set_value(draft)

    with patch.object(
        type(at.session_state["client"]),
        "submit_review",
        fail_review_save,
    ):
        at.button(key="save_review").click().run()

    assert not at.exception
    assert at.title[0].value == "Student 900001 · Beaver"
    assert at.text_area(key=f"notes_{FIRST_RECORD}").value == draft
    assert any("Review was not saved" in e.value for e in at.error)


# Test that Save and Next failure does not navigate
def test_save_and_next_failure_stays_on_sample(monkeypatch):
    at = open_review(run_app(monkeypatch), FIRST_RECORD)

    draft = "Unsaved note"
    at.text_area(key=f"notes_{FIRST_RECORD}").set_value(draft)

    with patch.object(
        type(at.session_state["client"]),
        "submit_review",
        fail_review_save,
    ):
        at.button(key="save_and_next").click().run()

    assert not at.exception
    assert at.title[0].value == "Student 900001 · Beaver"
    assert at.text_area(key=f"notes_{FIRST_RECORD}").value == draft
    assert any("Review was not saved" in e.value for e in at.error)


# Test that Save and continue failure does not navigate
def test_dialog_save_failure_stays_on_sample(monkeypatch):
    at = open_review(run_app(monkeypatch), FIRST_RECORD)

    draft = "Draft note"
    at.text_area(key=f"notes_{FIRST_RECORD}").set_value(draft)
    at.button(key="next").click().run()

    with patch.object(
        type(at.session_state["client"]),
        "submit_review",
        fail_review_save,
    ):
        at.button(key="dialog_save").click().run()

    assert not at.exception
    assert at.title[0].value == "Student 900001 · Beaver"
    assert at.text_area(key=f"notes_{FIRST_RECORD}").value == draft
    assert any("Review was not saved" in e.value for e in at.error)


# ---------- Dashboard Component ----------


def test_open_essay_button_opens_exact_record_and_preserves_queue(monkeypatch):
    at = run_dashboard(monkeypatch)
    assert not at.dataframe

    at.session_state["essay_table"] = {
        "open": {"record_id": "900002_WIAT", "visible": 25}
    }
    at.run()

    assert not at.exception
    assert at.title[0].value == "Student 900002 · WIAT"
    assert at.session_state["selected_record_id"] == "900002_WIAT"
    assert len(at.session_state["review_queue"]) == 9


def test_table_passes_compact_metadata_and_initial_render_limit(monkeypatch):
    from core.mock_client import MockClient

    sample = MockClient().list_submissions()[0]
    rows = [
        sample.model_copy(
            update={
                "record_id": f"{900100+i}_BEAVER",
                "student_id": str(900100+i),
            }
        )
        for i in range(100)
    ]

    monkeypatch.setattr(MockClient, "list_submissions", lambda self: rows)

    at = run_dashboard(monkeypatch)
    data = json.loads(at.get("bidi_component")[0].proto.json)

    assert len(data["rows"]) == 100
    assert data["initial_visible"] == 25
    assert not at.selectbox
    assert not at.metric
    assert not any("ai_interpretation" in row for row in data["rows"])


def test_review_status_counts_and_no_duplicate_queue(monkeypatch):
    from core.schemas import ReviewStatus

    at = run_dashboard(monkeypatch)
    statuses = at.multiselect(key="dashboard_statuses")

    assert "Not reviewed (6)" in statuses.options
    assert "Approved (1)" in statuses.options
    assert not at.segmented_control

    statuses.set_value([ReviewStatus.APPROVED]).run()
    assert len(dashboard_table(at)) == 1


def test_component_cannot_open_record_outside_filtered_list(monkeypatch):
    at = run_dashboard(monkeypatch)

    at.text_input(key="search").set_value("900001").run()

    at.session_state["essay_table"] = {
        "open": {"record_id": "900002_WIAT", "visible": 25}
    }
    at.run()

    assert at.title[0].value == "Writing Workspace"
