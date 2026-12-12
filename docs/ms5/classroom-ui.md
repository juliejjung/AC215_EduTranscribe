# Classroom workspace update

Builds on the loading fix against team commit
`755f962cf30a2d39a7839724640589b1d52e3651`.

## Teacher-facing changes

- White background, black text, neutral gray borders and black primary actions.
  Removed decorative banners, slogans, metric cards and essay cards.
- No sidebar or sidebar expansion control. Dashboard uses the full content area.
  Add scan opens Upload Scan from the top right; upload and review pages have an
  explicit Back to Dashboard action. All routes remain registered.
- Search, Writing task, Review status and Review priority filters. Options carry
  counts for the full class list. The duplicate five-option queue is removed.
  Priority is always visible after Review status in the table, including mobile.
- Compact semantic table with the existing small local paper icon, student ID,
  task, short transcription preview, pages, Text status, review status, priority and Open.
  No checkbox column, selection mode or internal table scrollbar. Open names the
  student and task for assistive technology and opens exactly one record.
- Initially renders 25 rows. IntersectionObserver adds batches of 25 as the page
  viewport approaches the bottom; Load more is a keyboard-accessible fallback.
  List metadata is still fetched/cached as one list, not server-paginated. Full
  page images are never downloaded by the dashboard. This is incremental DOM
  rendering, not a claim that offscreen metadata is never transferred.
- Small screens keep student, task, review status and Open; preview and other
  secondary columns are hidden to avoid horizontal scrolling. Full information
  remains in Writing Review. No remote fonts or illustration requests.
- Search/filter choices survive returning from Writing Review. The review queue
  includes all filtered records, including rows not yet displayed. Loaded row
  count and the opened row’s viewport position are restored on return. If the
  row no longer matches the filters, scroll falls back to the old page offset.
  Clear filters appears only while search or filters are active and also clears
  persisted filter choices and the return location.
- Editing prioritizes handwriting and review text. Priority is a compact label;
  model/score/threshold explanations are folded into details. It uses the current
  backend assessment, not an extra OCR-history request or a historical score.
- One review editor replaces the Edit/Compare mode switch. View changes appears
  only when transcription or readable text differs from the immutable AI output;
  comments and Flag alone do not reveal it. The read-only dialog shows changed
  passages with bounded context, strike-through removals and underlined additions.
  Transcription and Readable version have separate tabs; the edited field opens
  first. Unchanged text shows a
  short No text changes message. Closing retains draft and editing position.
  Comments, Flag and Save remain solely in the main editor. The duplicate Original
  AI Output foldout is removed; the stored original outputs are unchanged.
- Review status shows Unsaved changes immediately while typing, Saved after a
  successful save, or No unsaved changes for an untouched sample. Existing
  navigation confirmation remains; a browser unload warning covers drafts too.
- Handwriting has local zoom in/out, clockwise rotation and one Reset view action. Drag
  pans the zoomed page. View settings survive note dialogs and UI reruns; only
  numeric viewport settings are kept in bounded browser memory. Clicks are mapped
  back to original image coordinates, so rotations do not move saved notes. Reset
  view fits the page and restores rotation/scroll. Click instructions appear once.
- Multi-page work loads only the selected handwriting page. Note dialogs show a
  crop around the selected coordinate; Cancel makes no write. Save/update/delete
  keep confirmation for the next rerun. Coordinate storage format is unchanged.
- Dashboard/sample failures have retry controls. Sample refresh is disabled while
  edits are unsaved. Existing OCR, upload and review workflows are retained.

## Classifier guidance

Priority labels are High, Standard and Not assessed. Frontend assessment validates
current OCR hashes, model identity, all nine features and the reproduced score;
missing/invalid metadata stays Not assessed. Teacher edits do not affect it.
Standard is not a correctness guarantee. No synthetic mock result receives an
invented classifier score. Numeric scores are not OCR accuracy percentages.

Sort by Review priority keeps manually flagged Follow-up records first, then
unreviewed writing (High, Not assessed, Standard), with reviewed work last. Within
scored groups, higher scores come first. Student ID order is the default. The
Previous/Next queue follows the chosen filtered order, without hiding any work.

The old frontend ENABLE_PRIORITY_REVIEW visibility gate is removed. The backend
returns valid persisted current-run assessments even when new inference is opted
out. Compatible real transcription results now receive classification by default;
ENABLE_REVIEW_PRIORITY=false still explicitly disables NEW scoring. Existing
Cloud Run environment values remain unchanged: set it true if that deployment
currently opts out and new scores are required. Old results without metadata
remain Not assessed; this update does not invent historical scores or rerun OCR.

The preview MockClient can simulate the button flow locally, explicitly labeled
as synthetic. It preserves its original scan rendering and leaves results
unscored. No external model call is made by the preview.

## Repeated reads

List reads retain the 15-second per-session cache from the performance fix.
Submission details, image bytes, annotations and document lists also have
15-second per-session read caching, bounded to 24 entries / 16 MiB. Larger values
and errors are not cached. Writes and explicit refresh clear cached reads.
Another user's changes may need refresh or a rerun after expiry. The cache is
never global or written to disk.

## OCR waiting and recovery

Transcribe writing starts a session-owned network future. A two-second Streamlit fragment
shows elapsed time and collects completion without blocking the whole page. The
action is disabled while that session's request is pending. Try again appears
after failure; Check progress refreshes the saved server state without another
POST. Drafts are not cleared on failure or successful completion. Empty text fields
receive the first OCR output while existing teacher edits/notes are retained.

The backend claims each active document OCR run in a short transaction, using
SQLite BEGIN IMMEDIATE or a PostgreSQL submission-row lock. Concurrent active
claims return HTTP 409 before calling the model. No connection is held across the
model call. Processing/failed state is saved, preserving previous OCR output and
teacher reviews. A crashed request can be superseded after a lease of
max(300, OCR_TIMEOUT_SECONDS + 60) seconds; the expired run is marked failed and
cannot later overwrite the replacement result. The UI exposes retry after five
minutes of observing a server-side run; a still-valid server claim remains 409.

The frontend HTTP timeout is 240 seconds (previously 180); the backend's configured
OCR timeout is unchanged. Use compatible Cloud Run/proxy/backend timeout settings
when deploying. These are session futures, not a durable job queue: browser session
loss or a frontend restart can lose local job tracking and unsaved drafts. A backend
request may still continue, so status must be checked before retrying. Sequential
intentional reruns after completion are still permitted by the API. This is an
active-request guard, not an exactly-once or request-id replay guarantee.

## Validation

- Frontend: 126 tests passed, covering filtering, option counts, exact-record
  navigation, queue membership, draft retention, cache behavior and selected-page
  image reads, Clear filters, return anchors, OCR failure/retry and draft preservation.
  AppTest inspects component data; it does not execute JavaScript.
- A separate Chromium regression passed with 1,470 synthetic records: 25 initial
  rows, 50 after scrolling, exact record opening, no table scrollbar/checkboxes,
  and student text rendered literally without interpreting HTML.
- A second Chromium regression passed with 201 synthetic records: scroll back to
  the opened row, immediate dirty/saved indicators, all four image orientations
  hitting the same pin, zoom/reset, Clear filters, a read-only View changes dialog, and a simulated delayed transcription
  failure followed by retry/success. No real OCR service was called.
- Manual scripted Chromium checks against the local synthetic app passed for
  filter counts, exact essay opening, return filters, View changes draft
  retention, upload navigation and 390px mobile layout. Screenshots use synthetic
  records only.
- Ruff 0.8.0 and whitespace checks pass. Backend: 104 tests passed, including
  simultaneous SQLite claims, failed-request retry, expired-claim recovery with
  teacher review preservation, and HTTP 409 preventing a second model call. The
  PostgreSQL locking path was not exercised against a live PostgreSQL server here.
- Existing container E2E browser navigation was updated for Add scan and the
  sidebar-free layout. The full Docker Compose stack was not rerun here.

To rerun the standalone table browser regression in an environment containing
frontend dependencies, pytest and Playwright:

```sh
python -m playwright install chromium
python -m pytest -q tests/ui
```

`CHROMIUM_PATH` can select an already installed Chromium executable.

## Deployment and limits

Deploy backend and frontend from the combined patch to the test environment.
The frontend Dockerfile copies `.streamlit/config.toml` and all `core/` assets,
including `essay_table_assets/` and `image_viewer_assets/`. Streamlit >= 1.66 is already required by the team
project; the table uses Components v2. No schema migration or model training is
needed. Keep this version's assets when packaging the frontend.

No real model calls, cloud deployments, repository pushes or production traffic
changes were made. The five-second target must still be measured on the deployed
app, separately from OCR generation time. Browsing a long list adds rows to the
DOM; this implementation does not recycle rows after scrolling past them.

For this workspace's owner-only preview, Streamlit is started with the preview
hostname as `browser.serverAddress` and port 443 as `browser.serverPort` so its
WebSocket origin is accepted. These are runtime flags for the preview; CORS and
XSRF checks remain enabled. They do not change production Cloud Run settings.
