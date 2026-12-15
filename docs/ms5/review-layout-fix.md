# Review page layout follow-up

Keep only Back to Writing Workspace above the essay title. Move Previous, the
sample position, and Next below both the image and review editor (and optional
chat). Render the footer for pending, processing and failed transcription states
too. The existing queue order, end-of-list disabled buttons, Save and Next, and
unsaved-edit confirmation remain in use.

Place Refresh sample at the far right of the status row. Keep its protection
against refreshing over unsaved edits. Narrow screens can wrap this row without
forcing the page wider than the window.

Use the standard arrow cursor over the writing image. Show a grabbing cursor only
while dragging an image that overflows its viewport, and restore the arrow after
release, cancellation, or lost pointer capture. Clicking still adds or opens notes.

Validation uses synthetic submissions, without backend or model calls. The 126
frontend checks cover review navigation, unsaved edits, failed saves, transcription
states and retries. Browser checks cover the footer placement, status/refresh
alignment, annotation coordinates, return position and narrow-screen overflow.
Frontend only; no database or backend deployment required.
