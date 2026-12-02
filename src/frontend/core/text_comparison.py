import difflib
import re


def compare_texts(original: str, revised: str) -> dict:
    """Compare two texts at the word level."""

    def tokenize(text):
        return re.findall(r"\w+|[^\w\s]|\s+", text)

    old_tokens = tokenize(original or "")
    new_tokens = tokenize(revised or "")

    matcher = difflib.SequenceMatcher(
        None, old_tokens, new_tokens, autojunk=False
    )

    segments = []
    counts = {"corrected": 0, "added": 0, "deleted": 0}

    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        old_part = old_tokens[i1:i2]
        new_part = new_tokens[j1:j2]

        if tag == "replace":
            old_words = sum(bool(re.fullmatch(r"\w+", t)) for t in old_part)
            new_words = sum(bool(re.fullmatch(r"\w+", t)) for t in new_part)
            counts["corrected"] += max(old_words, new_words)

        elif tag == "insert":
            counts["added"] += sum(
                bool(re.fullmatch(r"\w+", t)) for t in new_part
            )

        elif tag == "delete":
            counts["deleted"] += sum(
                bool(re.fullmatch(r"\w+", t)) for t in old_part
            )

        segments.append({
            "type": tag,
            "original": "".join(old_part),
            "revised": "".join(new_part),
        })

    return {"segments": segments, "counts": counts}
