
"""Review is the only editor; changes are an optional read-only inspection."""
from core.text_comparison import change_hunks
from test_pages import run_app, run_dashboard, open_review, FIRST_RECORD


def test_comments_and_flag_do_not_create_text_changes(monkeypatch):
    at = open_review(run_app(monkeypatch), FIRST_RECORD)
    assert not at.segmented_control
    assert not any(e.label == 'Original AI Output (Before Teacher Edits)' for e in at.expander)
    assert not any(b.key == 'view_changes' for b in at.button)
    at.text_area(key=f'notes_{FIRST_RECORD}').set_value('A comment').run()
    at.checkbox(key=f'flagged_{FIRST_RECORD}').check().run()
    assert not any(b.key == 'view_changes' for b in at.button)


def test_view_changes_keeps_draft_and_original_separate(monkeypatch):
    at = open_review(run_app(monkeypatch), FIRST_RECORD)
    original = at.session_state['client'].get_submission(FIRST_RECORD).ai_transcription
    revised = original.replace('dam', 'pond')
    at.text_area(key=f'transcription_{FIRST_RECORD}').set_value(revised).run()
    at.button(key='view_changes').click().run()
    assert not at.exception
    assert [tab.label for tab in at.tabs] == ['Transcription', 'Readable version']
    snippets = [m.value for m in at.markdown if 'change-snippet' in m.value]
    assert any('<del' in value and 'dam' in value and '<ins' in value and 'pond' in value for value in snippets)
    at.button(key='close_changes').click().run()
    assert at.text_area(key=f'transcription_{FIRST_RECORD}').value == revised
    assert at.session_state['client'].get_submission(FIRST_RECORD).ai_transcription == original


def test_changed_passages_bound_context_and_skip_unchanged_text():
    original = 'long context ' * 100 + 'cat' + ' ending context' * 100
    revised = original.replace('cat', 'car')
    hunks = change_hunks(original, revised)
    assert len(hunks) == 1 and hunks[0]['leading'] and hunks[0]['trailing']
    assert sum(len(s['original']) for s in hunks[0]['segments']) < 150
    assert change_hunks(original, original) == []


def test_priority_is_visible_without_frontend_feature_flag(monkeypatch):
    import json
    monkeypatch.delenv('ENABLE_PRIORITY_REVIEW', raising=False)
    at = run_dashboard(monkeypatch)
    assert at.multiselect(key='dashboard_priorities')
    rows = json.loads(at.get('bidi_component')[0].proto.json)['rows']
    assert all(row['priority'] == 'Not assessed' for row in rows)


def test_priority_order_separates_unknown_from_standard(monkeypatch):
    from types import SimpleNamespace
    from core import review_priority as p
    records = [SimpleNamespace(record_id=key, review_status=status) for key, status in
               [('standard','not_reviewed'), ('unknown','not_reviewed'), ('high','not_reviewed'),
                ('followup','flagged'), ('reviewed','approved')]]
    values = {'standard': p.Assessment(.1,p.STANDARD), 'unknown': p.Assessment(None,p.UNSCORED),
              'high': p.Assessment(.8,p.HIGH), 'followup': p.Assessment(.2,p.STANDARD),
              'reviewed': p.Assessment(.9,p.HIGH)}
    monkeypatch.setattr(p,'assess',lambda row: values[row.record_id])
    assert [row.record_id for row in p.prioritize(records)] == ['followup','high','unknown','standard','reviewed']
