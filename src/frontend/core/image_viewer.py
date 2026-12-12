"""Local image viewport; transformed clicks return original-image coordinates."""
import base64
from io import BytesIO
from pathlib import Path
import uuid

import streamlit as st

import streamlit.components.v2 as components

ASSETS = Path(__file__).with_name('image_viewer_assets')
_viewer = components.component(
    'handwriting_viewer', html='<div class="viewer"></div>',
    css=(ASSETS / 'viewer.css').read_text(), js=(ASSETS / 'viewer.js').read_text(),
)


def image_viewer(image, key, annotations=None, can_undo=False, pending=False, filename="handwriting-page.png", focus=None):
    namespace = st.session_state.setdefault("image_view_namespace", uuid.uuid4().hex)
    out = BytesIO()
    image.save(out, format='PNG')
    return _viewer(
        key=key, data={'view_id': f'{namespace}:{key}', 'annotations': annotations or [], 'can_undo': can_undo, 'pending': pending, 'filename': filename, 'focus': focus, 'src': 'data:image/png;base64,' + base64.b64encode(out.getvalue()).decode('ascii')},
        on_click_change=lambda: None,
    ).click
