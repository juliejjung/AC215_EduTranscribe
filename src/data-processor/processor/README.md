# Data Processor - MILESTONE 2

This preprocesses early-grade student handwriting PDFs and creates a structured handoff file for the downstream OCR and agentic-analysis.

The service:
1. Finds student composition PDFs stored in Google Drive.
2. Groups files by student ID and instrument.
3. Combines front/back or numbered PDF files into one composition.
4. Converts PDF pages into PNG images.
5. Matches each composition to student metadata in an Excel workbook.
6. Produces a manifest containing image paths, writing-quality scores, verbatim
   text, and adult-readable translations.

## Data privacy

Student PDFs, PNGs, Excel files, manifests, and reports are stored in a
restricted Google Drive folder, NOT IN GITHUB. GitHub contains only the preprocessing code, configuration files, and
documentation.



# Data Processor - MILESTONE 3 CHANGES

Preprocesses scanned student handwriting PDFs into page images and a manifest that the OCR agent and backend use. It runs as a Cloud Run job that reads from a raw bucket and writes to a processed bucket.


## Data privacy

Student PDFs, PNGs, manifests, reports, and student metadata live only in the restricted Cloud Storage buckets. Both buckets are mounted into the job with Cloud Storage FUSE.
Raw bucket read-only at '/mnt/raw'
Processed bucket at '/mnt/processed'


## Pipeline

For each cohort listed in `COHORTS` in `processor/main.py`, the pipeline:

1. **Prepares pages** for `Kindergarten_cohort_Grade_1` and `G2_cohort_Grade_3`. It uses OCR to read printed student IDs and regroups class scans into student-level PDFs.
2. **Groups PDFs** by `<student_id>_<instrument>`. Front pages precede back pages, followed by numbered pages such as `_1`, `_2`, and so on. Files that do not match a supported filename pattern are skipped with a warning.
3. **Renders pages** at 200 DPI, applies the transformations in `shared.image_preprocessing` and writes PNG images.
4. **Matches metadata** by student ID and instrument after filtering the workbook to the cohort's grade and cohort.
5. **Writes manifests and reports** for the selected cohorts.

The combined files in `reports/` are written to temporary files and replaced only after every selected cohort completes successfully. If a run fails, the previous combined manifest and quality report remain unchanged.

**Partial reruns**

Set COHORTS to run only selected cohorts: COHORTS="G2_cohort_Grade_3"
src/data-processor/deploy_job.sh --execute

COHORTS="Kindergarten_cohort_Grade_1 G2_cohort_Grade_3"
src/data-processor/deploy_job.sh --execute

COHORTS:
G2_cohort_Grade_2
Kindergarten_cohort_Grade_1
G2_cohort_Grade_3

When a partial rerun is requested, the existing combined manifest is retained for cohorts that were not selected. The rerun creates new output only for the selected cohorts; images from the other cohorts remain in their previous runs/ directories.

COHORTS affects only that deployment/execution. The saved Cloud Run Job configuration still contains the complete cohort configuration.

**Job settings** (each can be overridden with an env var of the same name):

| Setting | Default | Notes |
|---|---|---|
| `CPU` | 8 | also passed as `--workers=8` |
| `MEMORY` | 8Gi | only needs to cover rendering, since PDFs stream from FUSE |
| `TASK_TIMEOUT` | 240m (4h) | |
| retries | 0 | a failed run doesn't retry automatically |
| `REGION` | us-central1 | |
| `RAW_BUCKET` / `PROCESSED_BUCKET` | `<PROJECT_ID>-handwriting-raw` / `-processed` | |
| `METADATA_FILE` | combined_data.xlsx | path within the raw bucket |
| `PAGE_OVERRIDES_FILE` | page_overrides.csv | path within the raw bucket; optional, skipped if missing |
| `PRUNE_RUNS` | true | `false` keeps earlier `runs/` output, e.g. to keep a previous version's images |

`--workers` sets how many processes run OCR (in 8-page chunks) and rendering in parallel. The job also passes `--prune-runs`: after a successful run it deletes `runs/` output that the combined manifest no longer references.
Runs that started less than 6 hours ago are never pruned.


## Output files

### 'reports/agent_input_manifest.csv'

One row per student x instrument x cohort composition

Prepared cohorts may have source_files pointing to prepared student PDFs in the processed bucket. The OCR/model service should use rendered_page_paths to locate images and record_id to associate outputs with the correct composition.

Each record also has `page_quality`, a JSON list with one flag per source page: `ok`, `blank`, `mostly_dark` (large black region, e.g. a damaged scan), or `render_failed` (no PNG was written for that page).

`page_handwriting_ink` gives, per page, the share of the page covered by handwriting (ink that is not part of long printed form lines). `duplicate_page_pairs` lists `[page, page]` pairs that are the same scan (thumbnail correlation of at least 0.8; blank and damaged pages are ignored).

### 'reports/quality_report.json'
This report summarizes the completed run, including `records_needing_review`.

### 'reports/review_records.csv'
One row per manifest record that needs a person to check it, with `reasons` separated by `;`:
- `student_data_missing` / `student_data_ambiguous`: no workbook row, or several rows with different ratings or texts. Several identical rows count as one match.
- `back_pages_only`: every source file is a back page, so the front is probably still in `review_pages.csv`.
- `damaged_pages:<flags>`: at least one page is not `ok` in `page_quality`.
- `multiple_class_scans`: the composition's front was found in more than one class scan; one copy was kept (see `prepared/multiple_copies.csv`).
- `duplicate_pages:<a>=<b>`: pages a and b of the record are the same scan.

### 'reports/review_pages.csv'
Every page that could not be assigned to a student, with its OCR text and the path of its single-page PDF in the processed bucket. Assign these with the page overrides file.

### 'reports/ocr_training_manifest.csv'
The records to use for training and evaluating the OCR model. Same columns as `agent_input_manifest.csv`, keeping only records that:
- are matched to the student data (`student_data_match_status` is `matched`);
- have both `verbatim_text` and `adult_translation_text`;
- have only `ok` pages in `page_quality`;
- have no reason in `review_records.csv` (back pages only, more than one class scan, duplicate pages);
- are not in `review_missing_content.csv`.

It is rebuilt on every run, so records fixed with page overrides or workbook corrections join it automatically. `quality_report.json` gives `ocr_training_records` and `ocr_training_excluded`.

### 'reports/ocr_training_excluded.csv'
Every record left out of the training manifest, with `reasons` separated by `;`: the review reasons above, `missing_verbatim_text`, `missing_adult_translation_text`, and `possible_missing_content`.

### 'reports/review_missing_content.csv'
Up to 50 matched records whose pages hold much less handwriting than their reference text suggests: handwriting ink per character of `verbatim_text` below half the median of the same cohort and instrument (texts under 40 characters are skipped). A page may be missing, damaged, or duplicated. This is a ranked list to check by eye, not a verdict: faint pencil also scores low, especially in Kindergarten.

## Page assignment

Page assignment applies only to cohorts with "prepare": true.

Each page is processed in this order:
1. OCR-based assignment. The pipeline crops the cohort-specific ID region, renders it at 300 DPI, and runs Tesseract. A page is accepted only when exactly one six-digit student ID is detected with confidence of at least 85.
   The ID is then checked against the student IDs in the workbook for the cohort's grade and cohort:
   - an ID in the workbook is kept;
   - a misread ID is corrected when exactly one workbook ID fits it. Tesseract often reads the leading `1` as `4` (401001 for 101001), so a leading `4` is tried as `1` (status `accepted_corrected`). A low-confidence read that is exactly a workbook ID is accepted (`accepted_known_id`);
   - any other ID goes to review (`review_unknown_id`).
   - an unlabeled page whose ID is handwritten with "back" (e.g. `102032 Back`) is that student's back side (`accepted_marked_back`), not a new front.
2. Filename-based assignment. If OCR fails and the source is a single-page PDF with a filename such as 102032_OneDay_Back.pdf, the student ID and page side are taken from the filename. Filenames from multi-page class scans are not used because they identify only the first student in the scan.
3. Back-page assignment. An unlabeled page is treated as the back of the most recent labeled front page in the same PDF. It is saved as <student_id>_<instrument>_Back.pdf. If a page appears to contain a label but its ID is unreadable, the current assignment is reset to prevent later back pages from being attached to the wrong student.
4. Manual review. Pages that do not meet any of these rules are saved under prepared/review/.

Page overrides (`page_overrides.csv` in the raw bucket) are applied before these rules. Columns: `cohort`, `source_pdf` (relative to the cohort folder, as in `prepared/page_manifest.csv`), `source_page` (1-based), `student_id`, and `side` (`front`, `back`, or `skip`). Example:

```
cohort,source_pdf,source_page,student_id,side
Kindergarten_cohort_Grade_1,One Day/102130_OneDay(1).pdf,1,,skip
G2_cohort_Grade_3,TEWL_KIT/3rd_Golson_Green_TEWL_LS.pdf,5,101030,front
```

**Duplicate copies.** A composition can appear in a class scan, in the combined "ALL Students" scan, and in separate files. Each source PDF's pages for a student form one copy. The copy with the fewest damaged pages is kept; on a tie, a class scan is preferred over the combined scan. A side (front, back, page n) that only another copy has is taken from that copy. Skipped pages have status `skipped_duplicate` in `prepared/page_manifest.csv`.


## Running locally

cd src/data-processor

PYTHONPATH=.. uv run pytest -q

uv run python -m processor.main \
  --input <raw-input-directory> \
  --output <empty-output-directory> \
  --student-data <path-to-combined_data.xlsx> \
  --workers 4

Tesseract is required for OCR-based page assignment.