# Workspace and handwriting tools

The opening action reserves enough space for Opening… at desktop, tablet and
phone widths. Its pending state stays inside its cell. Refresh is bottom-aligned
with the Sort by value; the Writing samples title is raised within its toolbar.

The handwriting toolbox groups labeled Move, Comment, Draw, Box, Sticker and Erase
tools with a clear selected state and mode-specific cursor/hint. Move pans the
zoomed image; comments retain the existing crop-and-comment dialog. Six preset
stickers, freehand paths and boxes save through the existing annotation endpoints.
Eraser hit-testing uses original-image geometry at the current zoom/rotation and
Undo erase restores the last erased mark. An eraser never changes the source scan.

Comments and stickers remain plain annotation notes. Drawing geometry uses a
versioned, bounded JSON envelope in the existing annotation note text column, so
this release needs no backend schema migration. The reader accepts only pen/box
paths with at most 256 finite, in-bounds coordinate pairs; malformed/unknown values
remain ordinary text. Display rendering never evaluates HTML. Legacy text notes
remain editable. Original scan bytes are kept separate from the rendered marks.

On ambiguous save responses, Retry compares the original page's annotation IDs and
mark content with the fresh list before creating a replacement. Failed marks stay
in the session for Retry/Discard without clearing review drafts. New mark tools
lock while that recovery is pending. Undo erase is page-scoped and session-local.

Validation: 135 frontend tests; existing image-coordinate/rotation/navigation/OCR
browser regressions; a new browser regression for persistent tools, erasing/undo,
move mode, and a lost-response-after-write retry without duplicates. Desktop and
narrow viewport sweeps check pending action containment at seven widths. No model
calls or live service changes. The wider table may require horizontal scrolling
on genuinely narrow windows; it has no internal vertical scroll region.
