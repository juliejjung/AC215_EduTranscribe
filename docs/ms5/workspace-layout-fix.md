# Writing Workspace layout follow-up

- Rename the main page to Writing Workspace and update Back labels; keep route
  files and URLs unchanged.
- Keep the Sort by label visible at the far right of the table toolbar, aligned
  with the table edge. Show Priority first as the teacher-facing sort choice,
  distinct from the Review priority filter above it.
- Set the native theme base to 18px, table body to 16px (14px on narrow screens),
  and enlarge table headings/image controls/status text without remote fonts.
- Position the actual scroll viewport below the fixed Streamlit header, not just
  the first heading. Return-anchor clamping now respects that viewport's top.
- Keep the small scan icon and remove its narrow, wrapping visual header label;
  assistive technology still receives the Writing scan column label.

126 frontend tests and the existing two browser regressions passed. The extended
workspace regression also runs with the real theme configuration and checks
header clearance and mobile overflow. Separate Chromium sweeps at 390, 960 and
1440 pixels verified the right-aligned sort control and unobscured scroll area.

Frontend only; combine with the preceding return-position/no-fade fix when
updating the v6 test deployment. No backend, database or production changes.

Table spacing follow-up: center the compact Writing samples count in the toolbar
and remove its heading padding. Keep short headers, statuses, and Open on one
line, with fixed minimum space for those columns and a flexible, ellipsized
transcription preview. At narrow widths, use a horizontal table viewport instead
of breaking words; it has no fixed height or internal vertical scrollbar. The
browser regression checks cell clipping and wrapping at 390, 600, 750, 960, 1152,
1280 and 1440 pixels.
