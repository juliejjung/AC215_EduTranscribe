# Comments attached to their writing

Saved text comments now render as readable white cards linked to numbered marks
on the current writing page. Cards load from the existing annotation API, including
legacy text notes; teachers do not need to hover, reopen a dialog, or interpret
pixel coordinates to read them. Clicking a card opens its existing edit dialog.
Erase also works directly on a card, with the existing Undo erase behavior.

The browser projects each stored original-image point through the same rotation
and zoom as the scan. Cards stay upright at a readable size and move with the
page during pan/scroll. Layout clamps them to the page and tries nearby positions
to avoid covering the anchors or other cards. Extremely dense annotations may
still overlap; long comments have a bounded, scrollable card and can be read in
full in the editor. Each connector keeps its original-image anchor.

The collapsed notes index uses comment content instead of coordinates. Selecting
an entry scrolls its card into the image viewport, highlights it and gives it
keyboard focus. Card elements are reused during resize so that focus is not lost.
Text is inserted through textContent; teacher content is never evaluated as HTML.

Only the presentation changed. The saved note text, annotation IDs, original
positions, authentication and backend storage stay on their existing paths. No
migration or model call is needed, and scan PDF/PNG exports still use the scans.

Verification: 137 frontend tests plus local browser checks of legacy comment
hydration, readable cards, a separate browser session reading and editing the same
saved data, index-to-card focus, and connector alignment through 90/180/270 degree
rotation. Existing drawing/erase/undo, page/gallery/export, draft protection and
navigation checks also passed. Synthetic data only; no Cloud Run deployment.
