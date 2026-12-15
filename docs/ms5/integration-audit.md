# Release source inclusion audit

Baseline requested by the team: **milestone4**, `755f962cf30a2d39a7839724640589b1d52e3651`,
which is the same snapshot as `integration/full-pipeline`. The candidate extends that baseline with subsequent updates.

**All 22 PR head commits and all 28 remote branch heads in this snapshot are ancestors of the release candidate.**
This is a recorded-source audit, not a promise about commits pushed after the snapshot.
PR #23 subsequently merged with a merge commit at `aeba17f`; the source-inclusion
job passed in [main push run 49588533999](https://github.com/juliejjung/AC215_EduTranscribe/actions/runs/49588533999).
PR states and branch heads in the tables below retain their values at audit time.

## Integration choices

- Latest landing source includes the earlier loading, workspace, page controls, annotation, branding, compare-mode and upload-checklist updates.
- Cloud Run/GKE configuration from final-integration and README/CI evidence from PR #22 are retained.
- PR #21 originally added an image overlay only. Its reviewed compact chat module and gesture viewer were applied to canonical src/frontend, preserving the homepage, colors, and document tools.
- README and the MS4 testing index conflicts use the newer PR #22 evidence structure; historical screenshots/design documents remain available.
- The legacy ms3_jj cleanup deletes two files already absent from the newer source; its merge changes no current preprocessing implementation.
- Old chat UI tests were updated for direct first-message conversation creation and continuing the same essay conversation. Added a behavioral check for multi-select, editing, cancellation and explicit adoption.
- Browser harnesses now include the landing assets and use the workspace entry route on desktop, second sessions and mobile. Tests wait for Streamlit component replacement rather than clicking transient stale copies.

## PRs

| PR | Title | State at audit | Head | Included |
| --- | --- | --- | --- | --- |
| [#1](https://github.com/juliejjung/AC215_EduTranscribe/pull/1) | Add containerized LLM OCR and evaluation pipeline | merged | `667520b` | yes |
| [#2](https://github.com/juliejjung/AC215_EduTranscribe/pull/2) | Feature/backend api: Implement FastAPI Backend and Integrate End-to-End Application | merged | `08a694e` | yes |
| [#3](https://github.com/juliejjung/AC215_EduTranscribe/pull/3) | Add FastAPI OCR service and backend integration | merged | `f51a526` | yes |
| [#4](https://github.com/juliejjung/AC215_EduTranscribe/pull/4) | Add live OCR evaluation and API usage tracking | merged | `26f8204` | yes |
| [#5](https://github.com/juliejjung/AC215_EduTranscribe/pull/5) | Add Milestone 2 application mock-up | merged | `8039431` | yes |
| [#6](https://github.com/juliejjung/AC215_EduTranscribe/pull/6) | Add DVC tracking for preprocessing inputs | merged | `a929d5c` | yes |
| [#7](https://github.com/juliejjung/AC215_EduTranscribe/pull/7) | Improve OCR transcription prompt for MS3 | merged | `44cd7f9` | yes |
| [#8](https://github.com/juliejjung/AC215_EduTranscribe/pull/8) | Feature/ocr teacher context | open | `470ca62` | yes |
| [#9](https://github.com/juliejjung/AC215_EduTranscribe/pull/9) | Integration/full pipeline | open | `755f962` | yes |
| [#10](https://github.com/juliejjung/AC215_EduTranscribe/pull/10) | MS4: Integrate V5 OCR, document chat memory and review priority | closed | `623a9cf` | yes |
| [#11](https://github.com/juliejjung/AC215_EduTranscribe/pull/11) | MS4: Combine V5 OCR, nine-feature priority, chat memory and preprocessing updates | merged | `ac1b673` | yes |
| [#12](https://github.com/juliejjung/AC215_EduTranscribe/pull/12) | Upload Scan page with content checks, saved uploads, linting and e2e tests | merged | `a3e4001` | yes |
| [#13](https://github.com/juliejjung/AC215_EduTranscribe/pull/13) | Add AI Output Comparison and Persistent Handwriting Annotations | open | `1fa28f0` | yes |
| [#14](https://github.com/juliejjung/AC215_EduTranscribe/pull/14) | docs: document MS4 OCR, review priority and memory | merged | `0c3c571` | yes |
| [#15](https://github.com/juliejjung/AC215_EduTranscribe/pull/15) | fix: include final handwriting image width adjustment | merged | `968a2cc` | yes |
| [#16](https://github.com/juliejjung/AC215_EduTranscribe/pull/16) | ms5 - loading time problem and UI fixed | open | `8d840ad` | yes |
| [#17](https://github.com/juliejjung/AC215_EduTranscribe/pull/17) | Fix/ms5 review layout | open | `b4a12ee` | yes |
| [#18](https://github.com/juliejjung/AC215_EduTranscribe/pull/18) | Fix/ms5 workspace layout | open | `a1e05d7` | yes |
| [#19](https://github.com/juliejjung/AC215_EduTranscribe/pull/19) | MS5 frontend: review workflow, layout, annotations, branding | open | `afd6eca` | yes |
| [#20](https://github.com/juliejjung/AC215_EduTranscribe/pull/20) | Add EduTranscribe Landing Page | open | `f63d809` | yes |
| [#21](https://github.com/juliejjung/AC215_EduTranscribe/pull/21) | Add chatbox history, reply selection and touch zoom | open | `7246f63` | yes |
| [#22](https://github.com/juliejjung/AC215_EduTranscribe/pull/22) | Complete MS5 documentation and CI evidence checks | open | `4c9b166` | yes |

## Branches

| Branch | Recorded head | Included |
| --- | --- | --- |
| `data-versioning` | `a929d5c` | yes |
| `docs/ms2-wireframe` | `8039431` | yes |
| `docs/ms4-judy-readme` | `0c3c571` | yes |
| `docs/ms5-delivery-evidence` | `4c9b166` | yes |
| `feature/backend-api` | `0352508` | yes |
| `feature/llm-ocr` | `26f8204` | yes |
| `feature/ms5-landing-page` | `f63d809` | yes |
| `feature/ocr-teacher-context` | `470ca62` | yes |
| `feature/streamlit-frontend` | `c573319` | yes |
| `final-integration` | `30a3e06` | yes |
| `fix/frontend-instruments` | `4096f38` | yes |
| `fix/ms5-chatbox-memory` | `7246f63` | yes |
| `fix/ms5-focused-review` | `8d840ad` | yes |
| `fix/ms5-review-layout` | `b4a12ee` | yes |
| `fix/ms5-visible-comments` | `afd6eca` | yes |
| `fix/ms5-workspace-layout` | `a1e05d7` | yes |
| `integration/full-pipeline` | `755f962` | yes |
| `main` | `2a0e05c` | yes |
| `milestone2` | `58fb260` | yes |
| `milestone3` | `4e0d781` | yes |
| `milestone4` | `755f962` | yes |
| `ms3_jj` | `dc4e0e5` | yes |
| `ms4-combined` | `ac1b673` | yes |
| `ms4-comparison` | `1abbc84` | yes |
| `ms4-image-notes` | `1fa28f0` | yes |
| `ms4-integration` | `623a9cf` | yes |
| `ms4_jj` | `a3e4001` | yes |
| `ms5_jj` | `afd6eca` | yes |

Machine-readable sources: [PR heads](evidence/pr-heads.json), [branch heads](evidence/branch-heads.json).

Run from the repository root with full history:

```bash
python3 scripts/check_release_sources.py
```

The CI source-audit job checks these recorded commits against the candidate/merged main history. It does not deploy services or access student data.
Remote main is not updated merely by preparing this candidate. Publish the release branch, verify its CI, merge its PR into main, and check the exact merged-main push run.
