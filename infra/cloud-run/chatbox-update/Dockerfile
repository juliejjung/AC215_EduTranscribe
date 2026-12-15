# Keep the exact landing image, including the team's new homepage and theme.
FROM us-east1-docker.pkg.dev/sturdy-sentry-513821-e4/cloud-run-source-deploy/ac215-frontend@sha256:71de1fa85871561bb3bb9418be42b7886294c61ba94b5202108f636bd9c6d794
USER root
COPY patch_review.py /tmp/ai-overlay/patch_review.py
COPY document_chat.py /tmp/ai-overlay/document_chat.py
COPY patch_viewer.py /tmp/ai-overlay/patch_viewer.py
COPY viewer.js /tmp/ai-overlay/viewer.js
RUN python /tmp/ai-overlay/patch_review.py /app/pages/writing_review.py /app/core/document_chat.py /tmp/ai-overlay/document_chat.py 327ef280ee8d03a9a64de97858cd23ca419bcd5897b857f8fab061161f718ce8 \
    && python /tmp/ai-overlay/patch_viewer.py /app/core/image_viewer_assets /tmp/ai-overlay/viewer.js \
    && chmod a+r /app/pages/writing_review.py /app/core/document_chat.py /app/core/image_viewer_assets/viewer.js /app/core/image_viewer_assets/viewer.css \
    && rm -rf /tmp/ai-overlay
USER appuser
