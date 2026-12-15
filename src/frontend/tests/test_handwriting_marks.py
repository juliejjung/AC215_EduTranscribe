import pytest

from core.handwriting_marks import PREFIX, display_annotation, mark_note


def row(note):
    return {'annotation_id': 'a', 'x': 5, 'y': 10, 'note': note}


def test_old_comments_and_stickers_remain_readable():
    assert display_annotation(row('Great detail!'), 100, 200)['note'] == 'Great detail!'
    assert display_annotation(row('⭐'), 100, 200)['kind'] == 'sticker'


def test_drawing_round_trip_and_invalid_stored_payload():
    saved = mark_note('box', [[0, 10], [99, 199]], 100, 200)
    decoded = display_annotation(row(saved), 100, 200)
    assert decoded['points'] == [[0, 10], [99, 199]]
    assert decoded['kind'] == 'box'
    for invalid in [PREFIX+'[]', PREFIX+'{bad', PREFIX+'{"kind":"pen","points":[[1,2],[1000,2]]}']:
        assert display_annotation(row(invalid), 100, 200)['kind'] == 'comment'


@pytest.mark.parametrize('points', [[], [[1, 2]], [[1, 2]]*257, [[-1, 2], [1, 2]], [[1, float('nan')], [1, 2]], [[True, 2], [1, 2]], [[1, 2, 3], [1, 2]]])
def test_reject_unbounded_or_invalid_drawing(points):
    with pytest.raises(ValueError):
        mark_note('pen', points, 100, 200)
