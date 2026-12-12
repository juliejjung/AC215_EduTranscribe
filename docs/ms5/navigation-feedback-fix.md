# Return position and stable colors after v6

Frontend-only follow-up to the deployed v6 image tagged `ms5-8d840ad951ca`.

- Keep the return anchor pending until the browser acknowledges settled scrolling,
  instead of consuming it before a single animation frame.
- Capture the actual scroll container and nearby records on Open. On return,
  render enough rows to include the current position of that record. If it was
  removed by the active filter, prefer a surviving adjacent record.
- Recheck during a bounded settling interval to handle late navigation resets and
  changed row heights. Stop on user input without interrupting that interaction.
  Persist the expanded row count so later reruns retain the returned position.
- Override Streamlit stale-content opacity only. Modal backdrops and actual
  disabled controls remain intact. Transcribing stays black but disabled, with
  its progress label and elapsed time; no full-page dimming is needed.

Synthetic Chromium regression: a delayed scroll reset after table mounting,
Save moving a row beyond the original 50 rows under priority ordering, and real
stale-content elements during a deliberately delayed save with zero fading.
No real student records, model calls or cloud changes were used.

This does not speed up OCR, restore a session lost to browser refresh/login, or
keep a filtered-out essay in results. At list boundaries scroll is clamped, so
that row may be visible without exactly matching its old pixel offset.

Deploy only a new frontend test image after applying. No backend, database,
classifier or production traffic changes are required.
