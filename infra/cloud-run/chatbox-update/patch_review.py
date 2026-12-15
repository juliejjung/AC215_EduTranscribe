"""Attach essay chat beside teacher notes, preserving landing and other routes."""
import ast
import hashlib
from pathlib import Path
import sys

MARKER = '# Essay-scoped AI assistant beside Teacher notes (lazy on open).'


def patch_review(source):
    if MARKER in source:
        return source
    tree = ast.parse(source)
    notes = [node for node in ast.walk(tree) if isinstance(node, ast.Expr)
             and isinstance(node.value, ast.Call) and isinstance(node.value.func, ast.Attribute)
             and node.value.func.attr == 'text_area' and node.value.args
             and isinstance(node.value.args[0], ast.Constant)
             and node.value.args[0].value == 'Teacher notes (optional)']
    old_chat = [node for node in tree.body if isinstance(node, ast.If)
                and any(isinstance(n, ast.Call) and isinstance(n.func, ast.Name)
                        and n.func.id == 'render_document_chat' for n in ast.walk(node))]
    current = [node for node in tree.body if isinstance(node, ast.Assign)
               and any(isinstance(t, ast.Name) and t.id == 'current' for t in node.targets)]
    if len(notes) != 1 or len(old_chat) != 1 or len(current) != 1:
        raise ValueError('Review structure differs; no files were changed.')
    note = notes[0]
    indent = ' ' * note.col_offset
    new = '''# Essay-scoped AI assistant beside Teacher notes (lazy on open).
chat_enabled = isinstance(client, HttpClient) and os.getenv("ENABLE_CHAT_MEMORY", "false").lower() == "true"
panel_key = f"review_ai_open_{record_id}"
assistant_open = chat_enabled and st.session_state.get(panel_key, False)
if chat_enabled:
    from core.document_chat import set_panel
    notes_title, assistant_toggle = st.columns([2, 1], vertical_alignment="center")
    notes_title.markdown("Teacher notes (optional)")
    assistant_toggle.button("Close chat" if assistant_open else "Chat box", key=f"assistant_toggle_{record_id}",
                            width="stretch", on_click=set_panel, args=(panel_key, not assistant_open),
                            help="Chat about saved writing. History is shared for this essay.")
st.text_area("Teacher notes (optional)", value=current["notes"], key=field_key("notes"),
             label_visibility="collapsed" if chat_enabled else "visible")
if assistant_open:
    from core.document_chat import render_document_chat
    with st.container(key=f"essay_chat_{record_id}"):
        selected_answer = render_document_chat(client, record_id, has_unsaved_changes)
    if selected_answer:
        st.session_state[f"ai_notes_to_append_{record_id}"] = selected_answer
        st.rerun()
'''
    new = ''.join(indent + line if line.strip() else line for line in new.splitlines(keepends=True))
    append = '''# Consume explicit AI suggestions before creating the Teacher notes widget.
selected_answer = st.session_state.pop(f"ai_notes_to_append_{record_id}", None)
if selected_answer:
    previous_notes = st.session_state.get(field_key("notes"), draft["notes"]).rstrip()
    answer = selected_answer.strip()
    notes = previous_notes if previous_notes.endswith(answer) else (previous_notes + "\\n\\n" + answer).strip()
    draft = {**draft, "notes": notes}
    st.session_state[field_key("notes")] = notes

'''
    lines = source.splitlines(keepends=True)
    replacements = [(note.lineno - 1, note.end_lineno, new),
                    (old_chat[0].lineno - 1, old_chat[0].end_lineno, ''),
                    (current[0].lineno - 1, current[0].lineno - 1, append)]
    for start, end, replacement in sorted(replacements, reverse=True):
        lines[start:end] = [replacement]
    result = ''.join(lines)
    ast.parse(result)
    return result


def install(review_path, chat_path, new_chat_path, expected_chat_sha=None):
    review_path, chat_path, new_chat_path = map(Path, (review_path, chat_path, new_chat_path))
    patched = patch_review(review_path.read_text())
    new_chat = new_chat_path.read_bytes()
    ast.parse(new_chat.decode())
    if expected_chat_sha and hashlib.sha256(chat_path.read_bytes()).hexdigest() != expected_chat_sha:
        raise ValueError('Deployed chat module differs from baseline. Build stopped without replacing it.')
    review_path.write_text(patched)
    chat_path.write_bytes(new_chat)
    print('Updated Teacher notes/chat only; landing page and assets unchanged.')


if __name__ == '__main__':
    install(*sys.argv[1:])
