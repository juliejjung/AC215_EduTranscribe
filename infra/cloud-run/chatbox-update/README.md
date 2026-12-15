# Chat box and handwriting gestures

## Canonical source integration note

The release integration also places these features in `src/frontend`, including
the latest homepage/assets and the standard frontend Dockerfile. This directory
retains the earlier pinned-image overlay/deployment procedure for reproducibility;
it is not the only implementation of chat/touch features in the integrated tree.
See [the source audit](../../../docs/ms5/integration-audit.md) and confirm live
traffic/configuration before using the deployment commands below.

This is an additive update for `final-integration` at
`30a3e06a148dee9ac6107babd34f4a61d21e90f3`.

The team's December 13 Cloud Run record points to frontend `00021-voq`
(image `71de1fa85871561bb3bb9418be42b7886294c61ba94b5202108f636bd9c6d794`)
and backend `00012-qan`. This is the same frontend baseline as the landing
version used to prepare this feature. However, the checked-in `src/frontend`
still contains the earlier dashboard, image-coordinate viewer and review page.
Rebuilding that directory alone would not reproduce the recorded live frontend.

This directory builds FROM the exact recorded frontend image and applies guarded,
small updates inside it. The existing homepage, logo, theme and routes come from
that immutable base. Existing `infra/cloud-run/*.yaml`, service authentication,
Cloud SQL/storage settings and Kubernetes configuration are not replaced.

## Behavior

- A compact Chat box opens beside Teacher notes. It restores this essay's saved
  conversation and supports continuous follow-ups. No chat API reads while closed.
- `Add to teacher notes` opens a dialog to select multiple assistant replies.
  Edit their combined text to retain specific sentences, then confirm Add.
  Only that text is appended to draft notes. Questions and unselected replies are
  excluded. Cancel/X changes no notes, and a review still needs Save review.
- Original small navy/mint/gold icons replace the generic chat avatars.
- In Move, a trackpad pinch or Ctrl/Command + scroll zooms around the pointer.
  Ordinary trackpad scrolling pans. Touch screens support two-finger pinch and
  one-finger drag. Existing 100–400% limits, reset and annotation coordinates remain.
- Document chat is enabled independently on the frontend/backend/OCR candidates.
  Cross-document OCR retrieval remains false.

The database-backed chat routes, storage code and OCR chat service in the
integration branch match the implementation used to build this feature.
No backend source or database schema migration is included here.

## GitHub first

Commit this new directory and `docs/ms5/chatbox-integration.md` on a branch based
on `origin/final-integration`. The existing application and deployment files are
unchanged. This directory contains the actual new chat module, gesture script,
review patch and Docker recipe, so the feature can be reviewed in GitHub.

## Cloud Shell after the push

In a checkout containing this commit, run each step separately:

```bash
cd infra/cloud-run/chatbox-update
python3 deploy.py inspect
python3 deploy.py build
```

Build submission is asynchronous: repeat `python3 deploy.py build` until it reports
SUCCESS; it reuses the recorded build. A changed source fingerprint cannot silently
reuse a previously built image. The base chat source/viewer script are hash checked;
an unexpected source or editor structure stops the build.

Then run, checking each result before the next:

```bash
python3 deploy.py ocr
python3 deploy.py backend
python3 deploy.py frontend
python3 deploy.py verify
```

`inspect` reads the actual current Cloud Run traffic rather than assuming that
untagged production is still revision 00007. This accommodates the team's switch
of public frontend traffic to 00021. New candidate tags keep the existing routes.
The public-access configuration is retained; this update does not change IAM/IAP.
Candidates reuse the existing accounts, secrets, database and storage connections.
Backend startup initializes its existing chat tables if they are not yet present.

Open the printed `ms5-ai-test` link, check two follow-up questions and reload,
select/edit multiple replies into notes, and verify Move on a trackpad and phone.
The scripted flag/history checks make no model calls; real chat questions do.

Finally update the originally requested landing tag:

```bash
python3 deploy.py activate
```

Target: https://landing---ac215-frontend-ckp7xgvqsa-ue.a.run.app/

The public untagged demo URL and the landing tag are separate traffic targets.
The script updates landing only; it does not shift the demo's percentage traffic.
The existing YAML files document the baseline image. Do not re-apply their old
image after this release if you intend to retain the feature. Capture/review the
new release configuration before changing the public demo target.

Configuration snapshots and rollout state are saved locally under
`$HOME/ms5-ai-assistant-state` with restricted permissions; do not commit them.
If a prior build/rollout exists or a version guard stops, inspect its status before
continuing. Do not bypass the guard or reset rollout state blindly.

## Validation

140 frontend checks passed on the feature implementation, including multi-reply
selection, edited excerpts, cancellation, restored history and draft preservation.
Headless Chromium verified desktop/mobile chat dialogs, two-finger pinch, one-finger
pan, focal anchoring and no annotation writes from gestures. Existing annotation,
erase/undo and workspace interaction regressions passed. Safari's gesture handler
has a simulated event check; physical Mac/iPhone testing remains a live-device step.
Five overlay/rollout checks passed, including preserving the deployed brand CSS.
No live model request, GitHub push or Cloud Run update was made while preparing this
integration. The existing team files are byte-for-byte unchanged.
