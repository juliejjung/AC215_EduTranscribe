"""Update gesture logic; retain the deployed viewer's brand colors and styling."""
import hashlib
from pathlib import Path
import sys

EXPECTED_JS = '92566eb471ed7365a1734c02bca4403930d94ccd19742ac38a6fa39f25e60e8e'
MOVE_CSS = '\n/* Touch navigation is handled inside the page only in Move mode. */\n.viewport[data-tool="move"] {touch-action:none;}\n'


def prepare(assets, new_script):
    assets, new_script = Path(assets), Path(new_script)
    current = (assets / 'viewer.js').read_bytes()
    if hashlib.sha256(current).hexdigest() != EXPECTED_JS and current != new_script.read_bytes():
        raise ValueError('Deployed viewer logic differs from baseline. Stop without replacing it.')
    css = (assets / 'viewer.css').read_text()
    if MOVE_CSS.strip() not in css:
        css += MOVE_CSS
    return new_script.read_bytes(), css


def install(assets, new_script):
    assets = Path(assets)
    script, css = prepare(assets, new_script)
    (assets / 'viewer.js').write_bytes(script)
    (assets / 'viewer.css').write_text(css)
    print('Added Move gestures; existing viewer colors and styling retained.')


if __name__ == '__main__':
    install(*sys.argv[1:])
