from core.text_comparison import compare_texts


def test_identical_text():
    result = compare_texts("I like dogs.", "I like dogs.")
    assert result["counts"] == {
        "corrected": 0,
        "added": 0,
        "deleted": 0,
    }


def test_word_replacement():
    result = compare_texts("I like dogs.", "I like cats.")
    assert result["counts"]["corrected"] == 1


def test_added_word():
    result = compare_texts("I like dogs.", "I really like dogs.")
    assert result["counts"]["added"] == 1


def test_deleted_word():
    result = compare_texts("I really like dogs.", "I like dogs.")
    assert result["counts"]["deleted"] == 1


def test_empty_original():
    result = compare_texts("", "I like dogs.")
    assert result["counts"]["added"] == 3


def test_empty_revision():
    result = compare_texts("I like dogs.", "")
    assert result["counts"]["deleted"] == 3
