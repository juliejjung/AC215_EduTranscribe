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

`--workers` sets how many processes run OCR (in 8-page chunks) and rendering in parallel. The job also passes `--prune-runs`: after a successful run it deletes `runs/` output that the combined manifest no longer references.
Runs that started less than 6 hours ago are never pruned.


## Output files

### 'reports/agent_input_manifest.csv'

One row per student x instrument x cohort composition

Prepared cohorts may have source_files pointing to prepared student PDFs in the processed bucket. The OCR/model service should use rendered_page_paths to locate images and record_id to associate outputs with the correct composition.

### 'reports/quality_report.json'
This report summarizes the completed run.

## Page assignment

Page assignment applies only to cohorts with "prepare": true.

Each page is processed in this order:
1. OCR-based assignment. The pipeline crops the cohort-specific ID region, renders it at 300 DPI, and runs Tesseract. A page is accepted only when exactly one six-digit student ID is detected with confidence of at least 85.
2. Filename-based assignment. If OCR fails and the source is a single-page PDF with a filename such as 102032_OneDay_Back.pdf, the student ID and page side are taken from the filename. Filenames from multi-page class scans are not used because they identify only the first student in the scan.
3. Back-page assignment. An unlabeled page is treated as the back of the most recent labeled front page in the same PDF. It is saved as <student_id>_<instrument>_Back.pdf. If a page appears to contain a label but its ID is unreadable, the current assignment is reset to prevent later back pages from being attached to the wrong student.
4. Manual review. Pages that do not meet any of these rules are saved under prepared/review/.


## Running locally

cd src/data-processor

PYTHONPATH=.. uv run pytest -q

uv run python -m processor.main \
  --input <raw-input-directory> \
  --output <empty-output-directory> \
  --student-data <path-to-combined_data.xlsx> \
  --workers 4

Tesseract is required for OCR-based page assignment.