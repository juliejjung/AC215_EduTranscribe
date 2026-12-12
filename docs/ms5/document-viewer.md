# Scan pages, viewing and downloads

The image header always identifies the task and page (for example WIAT · Page 1
of 2, including Page 1 of 1 for a one-page sample). Multi-page selection still
fetches only the selected page during ordinary review. All pages opens a gallery
with previews and a button to return to review on that page, preserving text drafts.

All pages prepares a scan PDF and thumbnails only after the user asks. The PDF is
assembled from the scan images rather than the original uploaded container file;
annotations remain saved separately. PDF construction uses a temporary directory
and one decoded page at a time, closes those images, and deletes temporary files.
One export bundle is cached per browser session, with a 32 MiB PDF limit. Refresh
sample invalidates that bundle. The gallery reads through the existing private,
authenticated page-image client, without generating public storage URLs.

Open PDF in new tab and Download PDF use browser Blob URLs. Open image and the
image download control use the full current PNG. Full page uses the browser's
fullscreen view; Escape or Full page again returns to the editor. A comment in
fullscreen exits that view before opening its existing editing dialog. Browser
support for fullscreen may vary; Open image provides the separate viewer tab.

The annotation toolbar stays on one line, directly above the image viewport,
outside the image. It uses icons on narrow screens with accessible tool names,
selected states and mode hints below the page. Stickers use a temporary chooser
above the toolbar. Undo erase appears only when available.

Final Workspace layout: remove the Sort by control; keep Review priority as a
filter and keep priority in the table. The list uses stable Student ID/task order.
Enlarge Writing Workspace and Writing samples, with Refresh at the far right of
the results heading row. This supersedes the earlier sorting-toolbar layout.

Validation includes frontend checks and three local Chromium regressions with
synthetic data: decoding both gallery previews, changing pages while preserving a
review draft, opening actual Blob viewer tabs, downloading valid PDF/PNG files,
entering/exiting fullscreen, persistence/erase/undo of annotations, rotated note
coordinates, pending-action containment, filtered return anchors, and OCR retry.
No authenticated Cloud Run timing or deployment was performed for this update.
