"""Versioned drawing payloads in the existing annotation-note text field.

Ordinary comments and emoji remain plain text. Unknown/malformed payloads render
as ordinary comments, preserving older notes. No database or API change is needed.
"""
import json
import math

PREFIX = 'EduTranscribe/mark-v1:'
STICKERS = {'⭐', '✓', '❓', '💯', '🙂', '👏'}
MAX_POINTS = 256


def mark_note(kind, points, width, height):
    if kind not in {'pen', 'box'} or not isinstance(points, list):
        raise ValueError('Choose a drawing tool.')
    if not 2 <= len(points) <= MAX_POINTS or (kind == 'box' and len(points) != 2):
        raise ValueError('This mark is too long or incomplete. Try a shorter mark.')
    clean = []
    for point in points:
        if not isinstance(point, (list, tuple)) or len(point) != 2:
            raise ValueError('Invalid mark coordinates.')
        x, y = point
        if any(isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) for v in point):
            raise ValueError('Invalid mark coordinates.')
        if not (0 <= x < width and 0 <= y < height):
            raise ValueError('Mark must stay on the writing page.')
        clean.append([min(width - 1, round(x)), min(height - 1, round(y))])
    return PREFIX + json.dumps({'kind': kind, 'points': clean}, separators=(',', ':'))


def display_annotation(annotation, width, height):
    """Return bounded, display-only annotation data; never interpret HTML."""
    note = str(annotation.get('note') or '')
    result = {key: annotation[key] for key in ('annotation_id', 'x', 'y')}
    result.update(kind='sticker' if note in STICKERS else 'comment', note=note)
    if note.startswith(PREFIX) and len(note) < 16000:
        try:
            payload = json.loads(note[len(PREFIX):])
            # Reuse the same bounds for both reads and writes.
            valid = json.loads(mark_note(payload['kind'], payload['points'], width, height)[len(PREFIX):])
            result.update(kind=valid['kind'], points=valid['points'], note='Drawing' if valid['kind'] == 'pen' else 'Box')
        except (ValueError, KeyError, TypeError):
            pass
    return result
