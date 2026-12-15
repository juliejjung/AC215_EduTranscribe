# Chat box integration with the final deployment

**Release integration update:** the milestone4-based release candidate now
includes the landing source, compact chat, reply selection and gesture viewer
in canonical `src/frontend` and its standard Docker build. See the
[complete source audit](integration-audit.md). The table below records the
earlier overlay-only deployment decision and is retained as historical context.

Verified source: `final-integration`, commit
`30a3e06a148dee9ac6107babd34f4a61d21e90f3`.

| Area | Finding | Integration decision |
| --- | --- | --- |
| Cloud Run | Team deployment records frontend 00021-voq and backend 00012-qan, the same immutable bases used by the prepared update. | Retain the team configuration; inspect live traffic before creating candidates. |
| Frontend source | `src/frontend` is the older UI and lacks the live viewer/table/theme modules. | Use the pinned live frontend image as the build base; do not rebuild the older UI over the current homepage. |
| Chat APIs | Backend chat routes/storage and OCR chat service match the prepared feature. | Enable the existing feature flags on isolated candidates; no backend source replacement. |
| New features | Compact chat, multiple reply excerpts and Move gestures. | Add the new build directory only. Preserve existing teacher notes and require explicit confirmation/adoption and review save. |
| Public URL | The untagged demo and landing tag can point to different revisions. | Validate via a test tag and update the requested landing tag only. |

The code and deployment instructions are in
[the chatbox update directory](../../infra/cloud-run/chatbox-update/README.md).

This additive change does not overwrite the existing Cloud Run YAML/deployment
scripts, Kubernetes documentation, application files, backend or OCR source.
The Docker recipe explicitly depends on the pinned private Artifact Registry base;
access to that image is required to reproduce the live homepage. Synchronizing its
complete source into `src/frontend` is a separate follow-up; this directory does not
claim that the older checked-in app now fully reproduces the live base.
