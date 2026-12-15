# MS4: V5 OCR, Review Priority, and Document Chat Memory

This document describes Judy's MS4 contributions: OCR prompt development and evaluation, the nine-feature review-priority model, and teacher-feedback/document-chat memory behavior. These features extend the team's existing application. Application-wide setup, architecture, uploads, CI, and testing remain documented in the [project README](../../README.md), [application design](application_design.md), and [testing guide](testing.md).

## 1. Selected OCR behavior

The application selects the original **V5** prompt and the evaluated model configuration, `gpt-6.1-terra`. One composition request sends all page images in order and produces two separate texts:

| Output | Purpose |
| --- | --- |
| `verbatim` | Transcribe the student's visible writing, preserving spelling, spacing, and punctuation rather than silently correcting it. Clearly erased or crossed-out writing should be omitted. |
| `adult_readable` | Provide a readable interpretation with standard spelling while retaining the student's intended meaning. |

The response also contains `description`, `uncertain_spans`, `notes`, and `needs_review`. The original AI output remains separate from teacher corrections. Experiments with later prompt variants do not change the selected V5 application prompt.

### Development evidence

In the paired **20-composition development pilot**, MS3 and V5 used the same images, model, and scoring policy. Each output was compared with its corresponding human reference: verbatim against human verbatim, and adult-readable against human adult-readable. Scores below are per-composition macro averages, lowercased with Unicode punctuation removed; whitespace is retained for these CER/WER results.

| Metric | MS3 baseline | V5 |
| --- | ---: | ---: |
| Verbatim CER | 6.40% | 6.25% |
| Verbatim WER | 23.35% | 22.37% |
| Adult-readable CER | 10.20% | 6.48% |
| Adult-readable WER | 14.85% | 12.99% |

These results support the development choice; they are not final held-out accuracy estimates. Individual compositions still regressed, and the verbatim improvement was small. Supplemental whitespace-insensitive CER and boundary-tolerant word-error diagnostics are kept distinct from standard CER/WER. Aggregate evidence is recorded in [the results summary](ocr-priority-memory-evidence.md).

## 2. Nine-feature review-priority classifier

The classifier estimates which OCR outputs should be checked first. Its training target is **whitespace-insensitive reference CER >= 15%**, after lowercasing and removing Unicode punctuation. This is a transcription-error proxy, not a grade, a judgment of student ability, or a teacher's final priority decision. Human references are used to construct training labels, not as inference inputs.

The selected logistic classifier was trained through a **Vertex AI training job**. The app loads a numeric JSON model and runs inference in the backend; an app prediction does not require a Vertex AI prediction endpoint or a new training job.

| Feature | Definition from the original OCR result |
| --- | --- |
| `page_count` | Number of composition pages |
| `ocr_character_count` | Length of `verbatim` |
| `uncertain_span_count` | Number of uncertainty spans |
| `ocr_needs_review` | OCR agent's existing Boolean review flag |
| `ocr_word_count` | Whitespace-delimited verbatim word count |
| `uncertainty_per_100_characters` | `100 * uncertain_span_count / max(ocr_character_count, 1)` |
| `unclear_marker_count` | Case-insensitive count of `[unclear]` in verbatim |
| `adult_character_count` | Length of `adult_readable` |
| `adult_to_verbatim_length_ratio` | `adult_character_count / max(ocr_character_count, 1)` |

### Development validation

Training used **350 compositions from 210 students**; development validation used **105 compositions from 51 different students**, including 12 positive cases. Model selection used student-grouped, five-fold training out-of-fold average precision. The selected app threshold is **0.5**. Validation labels were not used to select the model or tune thresholds.

The four-feature comparator below was fitted in the same MS4 comparison. It is not the historical MS3 140-train/60-validation result.

| On the same 105 validation compositions | Four-feature logistic | Selected nine-feature logistic |
| --- | ---: | ---: |
| Flagged at threshold 0.5 | 76 | 38 |
| Positive cases found | 12 / 12 | 11 / 12 |
| Positive cases missed | 0 | 1 |
| False positives | 64 | 27 |
| Precision | 15.79% | 28.95% |
| Recall | 100.00% | 91.67% |
| Positive cases found when reviewing the top 32 | 5 / 12 | 10 / 12 |

The selected model improved ranking and reduced the suggested workload, with a missed-case tradeoff at 0.5. It remains a development candidate. The validation set is from the Kindergarten cohort and does not establish performance across all grades or newly uploaded scans. Final held-out evaluation is not claimed here.

### Application integration

After composition OCR succeeds, the backend extracts these features and stores the assessment with that OCR run in the team's existing `ocr_runs` structure. Scores, flags, model identity, feature/provenance metadata, and the latest-run association are preserved with the original prediction. The assessment supports priority display, filtering, and ordering in the teacher interface.

Only compatible original V5 outputs are scored. Mock output, missing features, incompatible model/prompt metadata, or cross-document-feedback-enabled results remain **unscored**. Teacher edits do not become classifier inputs. A priority suggestion does not overwrite the OCR agent's review flag, teacher review status, or teacher decisions; all compositions remain available for review.

## 3. Teacher reviews and memory

Three separate behaviors are intentionally distinguished:

| Behavior | What is saved or reused | Selected policy |
| --- | --- | --- |
| Teacher review storage | Corrected verbatim, corrected adult-readable text, notes, and review status/history | Preserve the existing review workflow and original AI output |
| Document-scoped chat memory | A saved OCR/review snapshot and ordered conversation turns for that document | Available when chat is explicitly enabled |
| Cross-document OCR retrieval | Relevant corrections from other compositions sent as context for a new OCR request | Disabled by default |

Document chat is a persistent, shared document workspace within the application's access scope. It is not a separate private inbox for each teacher. Starting a conversation requires a completed, non-mock OCR result. Reopening a conversation restores its saved snapshot and history; later review edits do not silently replace that snapshot. Chat answers do not automatically become teacher corrections or feed another composition's OCR. This feature does not fine-tune the OCR model.

### Why cross-document OCR feedback stays off

A real-model paired pilot used **10 development compositions**, with one inference per composition in each condition (20 predictions total), to compare original V5 with and without exported teacher feedback. Mean verbatim CER changed from **3.41% to 3.56%**, while adult-readable CER changed from **2.56% to 2.07%**. Effects were mixed across compositions and metrics, so this pilot did not establish a consistent benefit for verbatim transcription.

The selected policy therefore keeps `ENABLE_OCR_RETRIEVAL=false`, while preserving teacher review storage and document-scoped chat. This was a small feedback-conditioning experiment, not proof of a working production memory deployment or a general accuracy improvement.

## 4. Configuration and code locations

Use the team's setup and deployment instructions. Relevant flags are:

| Setting | Service | Purpose |
| --- | --- | --- |
| `OCR_MODE=live` | OCR agent | Call the external model; `mock` returns labeled synthetic output |
| `OCR_MODEL=gpt-6.1-terra` | OCR agent | Match the selected inference profile |
| `ENABLE_OCR_ACTION=true` | Frontend | Show OCR actions |
| `ENABLE_REVIEW_PRIORITY=true` | Backend | Assess compatible new OCR results |
| `ENABLE_PRIORITY_REVIEW=true` | Frontend | Enable priority review presentation |
| `ENABLE_CHAT_MEMORY=true` | Backend, OCR agent, frontend | Enable document chat across its three components |
| `ENABLE_OCR_RETRIEVAL=false` | Backend | Keep other compositions' feedback out of OCR |

Live OCR also requires the model API key and the team's service authentication configuration. Defaults and feature flags must be checked for the actual deployment; this table does not assert that every flag is enabled there.

| Implementation | Files |
| --- | --- |
| Frozen prompt and request construction | [V5 template](../../src/ocr-agent/app/prompt_templates/v5.txt), [prompts](../../src/ocr-agent/app/prompts.py), [OCR agent](../../src/ocr-agent/app/ocr_agent.py), [OCR API](../../src/ocr-agent/app/api.py) |
| Evaluation | [CER/WER](../../src/ocr-agent/app/evaluate.py), [spacing diagnostics](../../src/ocr-agent/app/spacing_metrics.py), [rescore existing outputs](../../src/ocr-agent/app/rescore_experiment.py) |
| Backend assessment and model | [review priority](../../src/backend/app/review_priority.py), [model JSON](../../src/backend/app/priority_data/model.json) |
| Priority presentation | [frontend priority adapter](../../src/frontend/core/review_priority.py), [Dashboard](../../src/frontend/pages/class_dashboard.py), [Writing Review](../../src/frontend/pages/writing_review.py) |
| Persistent document chat | [storage](../../src/backend/app/chat_memory.py), [routes](../../src/backend/app/chat_routes.py), [model service](../../src/ocr-agent/app/chat_service.py), [frontend client](../../src/frontend/core/document_chat.py) |

The combined implementation uses the team's CI, Alembic migrations, and OCR-run persistence. Upload checks, preprocessing, authentication, comparison UI, and image annotations are covered by the corresponding team components and documentation.

## 5. Verification and remaining live check

Focused tests cover frozen prompt identity, structured single/multi-page requests, classifier feature/model checks, incompatible and stale assessments, review preservation, document boundaries, persistent history, and repeated chat requests. Run the relevant tests from the repository root:

```bash
(cd src/ocr-agent && uv run --group dev pytest tests/test_composition.py tests/test_app_prompt_version.py tests/test_api_mock.py tests/test_remote_ocr.py)
(cd src/backend && PYTHONPATH=. uv run --group dev pytest tests/test_review_priority.py tests/test_document_chat.py tests/test_selected_memory_policy.py tests/test_teacher_memory.py)
(cd src/frontend && uv run --group dev pytest tests/test_review_priority.py tests/test_document_chat_client.py tests/test_document_chat_ui.py)
```

These checks use synthetic inputs and mocked model/network responses. Application-wide counts, coverage, CI, and end-to-end commands belong in the [team testing guide](testing.md).

**Live verification status, December 3, 2026:** a fresh OCR request in the deployed test application returned a server error. Its cause remains unresolved without runtime logs. The code and development results above do not establish that the current live OCR-to-priority workflow has passed acceptance. After resolving that error, verify a fresh OCR result and its assessment, save/reload a review, and reopen a document conversation. Student scans, reference text, teacher exports, conversations, and credentials remain outside this documentation package.

### Additional live application evidence

The screenshot below shows a completed WIAT OCR result and a review-priority score of 0.243 from `ms4-v5-nine-feature-logistic`. Cross-document teacher-feedback retrieval was off for this request. This confirms successful transcription and scoring for this sample; review persistence and document chat require separate verification.

![Completed OCR and nine-feature review-priority scoring](screenshots/ms4-ocr-priority-success.png)
