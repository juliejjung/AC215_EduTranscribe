"""Page-scrolling essay table. Student content is rendered as text, never HTML."""
from pathlib import Path

import streamlit.components.v2 as components

from core.display import AI_STATUS_LABELS, INSTRUMENT_LABELS, REVIEW_STATUS_LABELS, truncate
from core.review_priority import display_priority
from core.theme import BADGE_TONES, paper_placeholder

# table priority values use short labels; colour them like the badges
TABLE_TONES = {**BADGE_TONES, "High": "attention"}

ASSETS = Path(__file__).with_name("essay_table_assets")
_table = components.component(
    "essay_table",
    html='<div class="essay-table-root"></div>',
    css=(ASSETS / "table.css").read_text(),
    js=(ASSETS / "table.js").read_text(),
)


def table_rows(submissions, priority_enabled=True):
    return [dict(
        record_id=s.record_id, student=s.student_id,
        task=INSTRUMENT_LABELS[s.instrument], preview=truncate(s.ai_transcription, 90),
        pages=s.num_pages, transcription=AI_STATUS_LABELS[s.ai_status],
        review=REVIEW_STATUS_LABELS[s.review_status],
        **({"priority": display_priority(s)} if priority_enabled else {}),
    ) for s in submissions]


def essay_table(rows, initial_visible=25, restore=None):
    return _table(
        key="essay_table", data=dict(rows=rows, paper=paper_placeholder(), tones=TABLE_TONES, initial_visible=initial_visible, restore=restore),
        on_open_change=lambda: None, on_restored_change=lambda: None,
    )
