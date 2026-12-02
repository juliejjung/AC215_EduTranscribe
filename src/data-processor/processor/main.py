from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
import pandas as pd

from functools import partial

from .parallel import default_workers, parallel_map
from .page_quality import OK, duplicate_pages
from .pdf_processing import (
    Composition,
    find_compositions,
    parse_filename,
    render_composition,
)
from .prepare_student_pdfs import load_page_overrides, prepare_student_pdfs
from .student_data import attach_student_data, known_student_ids


PREPROCESSING_VERSION = "multi-cohort-v2.1"

# folder names are relative to the input directory
COHORTS = [
    {
        "folder": "G2 cohort_Grade 2",
        "name": "G2_cohort_Grade_2",
        "grade": "G2",
        "cohort": "G2",
        "prepare": False,
    },
    {
        "folder": "Kindergarten cohort_Grade 1",
        "name": "Kindergarten_cohort_Grade_1",
        "grade": "G1",
        "cohort": "K",
        "prepare": True,
        # printed student ID label is at the top of the page
        # (left, top, right, bottom as fractions of the page)
        "id_box": (0.0, 0.0, 1.0, 0.15),
        "ocr_psm": 6,
        # instrument key -> folder name in the raw data
        "instrument_folders": {
            "TEWL": "TEWL_SKA",
            "OneDay": "One Day",
            "Pets": "Pets",
        },
    },
    {
        "folder": "G2 cohort_Grade 3",
        "name": "G2_cohort_Grade_3",
        "grade": "G3",
        "cohort": "G2",
        "prepare": True,
        # printed student ID label is in the bottom-left corner on a
        # halftone background; sparse-text OCR (psm 11) reads it reliably
        "id_box": (0.0, 0.85, 0.5, 1.0),
        "ocr_psm": 11,
        # instrument key -> folder name in the raw data
        "instrument_folders": {
            "TEWL": "TEWL_KIT",
            "Beaver": "Beaver",
            "WIAT": "WIAT",
        },
    },
]


# Render one composition and build its manifest record
# job - (1-based index, composition) pair
# total - number of compositions, for progress output
# return - manifest record dict
def process_composition(
    job: tuple[int, Composition],
    input_dir: Path,
    output_dir: Path,
    source_uri_prefix: str | None,
    total: int,
) -> dict:
    index, composition = job
    record_id = (
        f"{composition.student_id}_"
        f"{composition.instrument}"
    )

    print(
        f"[{index}/{total}] "
        f"Processing {record_id}",
        flush=True,
    )

    # read each source PDF once for both hashing and rendering
    source_bytes = [path.read_bytes() for path in composition.files]

    page_measures = []
    rendered_pages = render_composition(
        composition=composition,
        output_dir=output_dir,
        source_bytes=source_bytes,
        page_measures=page_measures,
    )
    quality_flags = [flag for flag, _, _ in page_measures]

    source_file_names = []

    # collect source file names for manifest
    for path in composition.files:
        relative_path = path.relative_to(
            input_dir
        ).as_posix()

        if source_uri_prefix is not None:
            source_file_names.append(
                f"{source_uri_prefix.rstrip('/')}/"
                f"{relative_path}"
            )
        else:
            source_file_names.append(
                str(path)
            )

    return {
        "record_id": record_id,
        "student_id": composition.student_id,
        "instrument": composition.instrument,
        "source_files": json.dumps(
            source_file_names
        ),
        "source_file_hashes": json.dumps(
            [
                hashlib.sha256(data).hexdigest()
                for data in source_bytes
            ]
        ),
        "number_of_source_pdfs": len(
            composition.files
        ),
        "number_of_rendered_pages": len(
            rendered_pages
        ),
        "rendered_page_paths": json.dumps(
            [
                str(
                    path.relative_to(
                        output_dir
                    )
                )
                for path in rendered_pages
            ]
        ),
        # one flag per source page: ok, blank, mostly_dark, render_failed
        "page_quality": json.dumps(quality_flags),
        # share of each page covered by handwriting (not printed lines)
        "page_handwriting_ink": json.dumps(
            [round(ink, 5) for _, ink, _ in page_measures]
        ),
        # [page, page] pairs that are the same scan; damaged pages ignored
        "duplicate_page_pairs": json.dumps(
            duplicate_pages(
                [
                    thumb if flag == OK else None
                    for flag, _, thumb in page_measures
                ]
            )
        ),
        "preprocessing_version": PREPROCESSING_VERSION,
    }


# Process one cohort of PDFs
# input_dir - directory containing cohort's PDFs
# output_dir - directory for processed PDFs, images, reports
# student_data_path - path to Excel file with student data
# source_uri_prefix - optional prefix for source file URIs in manifest
# grade_filter - optional filter for student grade in manifest
# cohort_filter - optional filter for student cohort in manifest
# workers - number of processes rendering compositions in parallel
def run_pipeline(
    input_dir: Path,
    output_dir: Path,
    student_data_path: Path,
    source_uri_prefix: str | None = None,
    grade_filter: str | None = None,
    cohort_filter: str | None = None,
    workers: int = 1,
) -> None:
    compositions = find_compositions(input_dir)

    # render compositions (in parallel when workers > 1); records keep
    # the compositions' order
    records = parallel_map(
        partial(
            process_composition,
            input_dir=input_dir,
            output_dir=output_dir,
            source_uri_prefix=source_uri_prefix,
            total=len(compositions),
        ),
        enumerate(compositions, start=1),
        workers=workers,
    )

    # attach student data to manifest records
    records = attach_student_data(
        records=records,
        student_data_path=student_data_path,
        grade_filter=grade_filter,
        cohort_filter=cohort_filter,
    )

    manifest = pd.DataFrame(records)

    # create reports directory and save manifest and quality report
    report_dir = output_dir / "reports"
    report_dir.mkdir(
        parents=True,
        exist_ok=True,
    )

    # save manifest to CSV file
    manifest.to_csv(
        report_dir / "agent_input_manifest.csv",
        index=False,
    )

    # generate quality report with summary stats
    quality_report = {
        "number_of_compositions": len(
            compositions
        ),
        "number_of_rendered_pages": int(
            manifest[
                "number_of_rendered_pages"
            ].sum()
        )
        if not manifest.empty
        else 0,
        "number_of_front_back_pairs": sum(
            len(composition.files) > 1
            for composition in compositions
        ),
        "preprocessing_version": PREPROCESSING_VERSION,
    }

    with (
        report_dir / "quality_report.json"
    ).open(
        "w",
        encoding="utf-8",
    ) as file:
        json.dump(
            quality_report,
            file,
            indent=2,
        )

    print(
        json.dumps(
            quality_report,
            indent=2,
        )
    )


# Process all configured cohorts of PDFs
# input_dir - parent directory containing cohort folders
# output_dir - directory for processed PDFs, images, reports
# student_data_path - path to Excel file with student data
# source_uri_prefix - optional URI that input_dir corresponds to
#   (e.g. gs://raw-bucket/), used for source file URIs in the manifest
# Pick which configured cohorts to run
# names - cohort names to run, or None for all of them
# return - list of cohort configs in COHORTS order
def select_cohorts(names: list[str] | None) -> list[dict]:
    if not names:
        return list(COHORTS)

    known = {cohort["name"] for cohort in COHORTS}
    unknown = sorted(set(names) - known)

    if unknown:
        raise ValueError(
            f"Unknown cohort(s): {unknown}. "
            f"Choose from: {sorted(known)}"
        )

    return [cohort for cohort in COHORTS if cohort["name"] in names]


# Run directory each cohort's rows in a combined manifest came from
# manifest - combined manifest with cohort and rendered_page_paths
# return - dict mapping cohort name to its runs/<run> directory
def cohort_run_directories(manifest: pd.DataFrame) -> dict[str, str]:
    directories = {}

    for cohort_name, rows in manifest.groupby("cohort"):
        first_path = json.loads(rows["rendered_page_paths"].iloc[0])[0]
        directories[str(cohort_name)] = "/".join(
            Path(first_path).parts[:2]
        )

    return directories


# Delete a directory tree, treating entries that vanish mid-delete as gone
# (Cloud Storage FUSE directories are implicit, so a folder disappears as
# soon as its last object is deleted and the final rmdir finds nothing)
def remove_tree(path: Path) -> None:
    def ignore_missing(function, failed_path, error):
        if not isinstance(error, FileNotFoundError):
            raise error

    shutil.rmtree(path, onexc=ignore_missing)


# Reasons a manifest record needs a person to check it
# row - combined manifest row
# multiple_copies - (cohort, student ID, instrument) found in more than one
#   class scan
# return - list of reason strings (empty if the record looks fine)
def review_reasons(
    row: pd.Series,
    multiple_copies: set[tuple[str, str, str]],
) -> list[str]:
    reasons = []
    status = row.get("student_data_match_status")

    if status != "matched":
        reasons.append(f"student_data_{status}")

    sides = []

    for uri in json.loads(row["source_files"]):
        parsed = parse_filename(Path(uri).name)
        sides.append((parsed or {}).get("side"))

    if sides and all(
        side is not None and side.lower() == "back" for side in sides
    ):
        reasons.append("back_pages_only")

    quality = row.get("page_quality")
    flags = json.loads(quality) if isinstance(quality, str) else []
    damaged = sorted({flag for flag in flags if flag != OK})

    if damaged:
        reasons.append("damaged_pages:" + "+".join(damaged))

    key = (
        str(row["cohort"]),
        str(row["student_id"]),
        str(row["instrument"]).upper(),
    )

    if key in multiple_copies:
        reasons.append("multiple_class_scans")

    pairs = row.get("duplicate_page_pairs")

    if isinstance(pairs, str) and json.loads(pairs):
        reasons.append(
            "duplicate_pages:"
            + "+".join(f"{a}={b}" for a, b in json.loads(pairs))
        )

    return reasons


# how many records the missing-content list shows at most
MISSING_CONTENT_LIMIT = 50

# records whose handwriting per character of reference text is below this
# share of their peers' (same cohort and instrument) are listed
MISSING_CONTENT_RATIO = 0.5

# reference texts shorter than this are too short to compare
MISSING_CONTENT_MIN_CHARS = 40


# Rank records whose pages hold much less handwriting than their reference
# text suggests (a page may be missing, damaged, or a duplicate)
# combined - combined manifest
# return - DataFrame of candidate records, most suspicious first
def missing_content_candidates(combined: pd.DataFrame) -> pd.DataFrame:
    columns = [
        "cohort", "record_id", "student_id", "instrument",
        "verbatim_chars", "number_of_rendered_pages", "handwriting_ink",
        "ratio_to_peers", "rendered_page_paths",
    ]

    # rows kept from manifests older than this check have no ink column
    if "page_handwriting_ink" not in combined:
        return pd.DataFrame(columns=columns)

    rows = combined[
        (combined["student_data_match_status"] == "matched")
        & combined["page_handwriting_ink"].notna()
    ].copy()

    rows["verbatim_chars"] = (
        rows["verbatim_text"].fillna("").astype(str).str.strip().str.len()
    )
    rows = rows[rows["verbatim_chars"] >= MISSING_CONTENT_MIN_CHARS]

    if rows.empty:
        return pd.DataFrame(columns=columns)

    rows["handwriting_ink"] = rows["page_handwriting_ink"].map(
        lambda value: sum(json.loads(value))
    )
    ink_per_char = rows["handwriting_ink"] / rows["verbatim_chars"]
    peers = ink_per_char.groupby(
        [rows["cohort"], rows["instrument"]]
    ).transform("median")
    rows["ratio_to_peers"] = (ink_per_char / peers).round(3)
    rows["handwriting_ink"] = rows["handwriting_ink"].round(5)

    candidates = rows[rows["ratio_to_peers"] < MISSING_CONTENT_RATIO]
    return candidates.sort_values("ratio_to_peers").head(
        MISSING_CONTENT_LIMIT
    )[columns]


# Reasons a record is left out of the OCR training manifest
# row - combined manifest row
# review - reasons from review_reasons for this row
# possibly_missing - True if the row is on the missing-content list
# return - list of reason strings (empty if the record is clean and complete)
def training_exclusion_reasons(
    row: pd.Series,
    review: list[str],
    possibly_missing: bool,
) -> list[str]:
    reasons = list(review)

    for column in ("verbatim_text", "adult_translation_text"):
        value = row.get(column)

        if not isinstance(value, str) or not value.strip():
            reasons.append(f"missing_{column}")

    if possibly_missing:
        reasons.append("possible_missing_content")

    return reasons


# Write the OCR training manifest and the list of records left out of it
# combined - combined manifest
# report_dir - output_dir/reports
# exclusions - record_id -> reasons from training_exclusion_reasons
# return - (records kept, records excluded)
#
# ocr_training_manifest.csv has the same columns as the combined manifest,
# with only records that are matched to the student data, have both the
# verbatim and the adult translation text, have only ok pages, and have no
# review reason or possible missing content. ocr_training_excluded.csv lists
# every other record with its reasons.
def write_training_manifest(
    combined: pd.DataFrame,
    report_dir: Path,
    exclusions: dict[str, list[str]],
) -> tuple[int, int]:
    excluded = combined["record_id"].isin(
        [record for record, reasons in exclusions.items() if reasons]
    )
    training = combined[~excluded]
    excluded_rows = [
        {
            "cohort": row["cohort"],
            "record_id": row["record_id"],
            "student_id": row["student_id"],
            "instrument": row["instrument"],
            "reasons": ";".join(exclusions[row["record_id"]]),
        }
        for _, row in combined[excluded].iterrows()
    ]

    for name, frame in (
        ("ocr_training_manifest.csv", training),
        (
            "ocr_training_excluded.csv",
            pd.DataFrame(
                excluded_rows,
                columns=["cohort", "record_id", "student_id",
                         "instrument", "reasons"],
            ),
        ),
    ):
        temporary = report_dir / f"{name}.tmp"
        frame.to_csv(temporary, index=False)
        temporary.replace(report_dir / name)

    return len(training), len(excluded_rows)


# Write review lists for records and pages that need a person, and the OCR
# training manifest built from the same checks
# combined - combined manifest
# output_dir - pipeline output directory
# report_dir - output_dir/reports
# return - counts for the quality report: records_needing_review,
#   ocr_training_records, ocr_training_excluded
#
# review_records.csv has one row per manifest record with a problem.
# review_pages.csv has every page that OCR could not assign to a student,
# with the path of its single-page PDF. review_missing_content.csv ranks
# records that may be missing part of their response.
def write_review_report(
    combined: pd.DataFrame,
    output_dir: Path,
    report_dir: Path,
) -> dict[str, int]:
    multiple_copies = set()
    page_rows = []

    # prepared cohorts keep page logs next to their split PDFs
    for cohort_name, run_directory in cohort_run_directories(combined).items():
        prepared = output_dir / run_directory / cohort_name / "prepared"
        copies_path = prepared / "multiple_copies.csv"
        pages_path = prepared / "page_manifest.csv"

        if copies_path.is_file():
            copies = pd.read_csv(copies_path, dtype="string")

            for _, copy in copies.iterrows():
                multiple_copies.add(
                    (
                        cohort_name,
                        str(copy["student_id"]),
                        str(copy["instrument"]).upper(),
                    )
                )

        if pages_path.is_file():
            pages = pd.read_csv(pages_path, dtype="string").fillna("")
            pages = pages[pages["status"].str.startswith("review")]

            for _, page in pages.iterrows():
                page_rows.append(
                    {
                        "cohort": cohort_name,
                        "source_pdf": page["source_pdf"],
                        "source_page": page["source_page"],
                        "instrument": page["instrument"],
                        "status": page["status"],
                        "page_quality": page.get("page_quality", ""),
                        "ocr_text": page["ocr_text"],
                        "review_pdf": (
                            Path(run_directory)
                            / cohort_name
                            / "prepared"
                            / page["output_pdf"]
                        ).as_posix(),
                    }
                )

    record_rows = []
    exclusions = {}
    missing = missing_content_candidates(combined)
    possibly_missing = set(missing["record_id"])

    for _, row in combined.iterrows():
        reasons = review_reasons(row, multiple_copies)
        exclusions[row["record_id"]] = training_exclusion_reasons(
            row, reasons, row["record_id"] in possibly_missing
        )

        if reasons:
            record_rows.append(
                {
                    "cohort": row["cohort"],
                    "record_id": row["record_id"],
                    "student_id": row["student_id"],
                    "instrument": row["instrument"],
                    "reasons": ";".join(reasons),
                    "source_files": row["source_files"],
                }
            )

    temporary = report_dir / "review_missing_content.csv.tmp"
    missing.to_csv(temporary, index=False)
    temporary.replace(report_dir / "review_missing_content.csv")

    for name, rows, columns in (
        (
            "review_records.csv",
            record_rows,
            ["cohort", "record_id", "student_id", "instrument",
             "reasons", "source_files"],
        ),
        (
            "review_pages.csv",
            page_rows,
            ["cohort", "source_pdf", "source_page", "instrument",
             "status", "page_quality", "ocr_text", "review_pdf"],
        ),
    ):
        temporary = report_dir / f"{name}.tmp"
        pd.DataFrame(rows, columns=columns).to_csv(temporary, index=False)
        temporary.replace(report_dir / name)

    kept, left_out = write_training_manifest(combined, report_dir, exclusions)

    return {
        "records_needing_review": len(record_rows),
        "ocr_training_records": kept,
        "ocr_training_excluded": left_out,
    }


# marker file written into each run directory when the run starts
STARTED_MARKER = "_started.json"


# Delete per-cohort run output that the combined manifest no longer uses
# output_dir - pipeline output directory containing runs/
# keep - (cohort name, "runs/<run>") pairs still referenced
# current_run - this run's directory (never deleted)
# min_age - unreferenced runs started more recently than this are left
#   alone, since they may still be in progress (runs without a marker
#   predate markers and are treated as old)
# return - list of deleted paths relative to output_dir
def prune_run_directories(
    output_dir: Path,
    keep: set[tuple[str, str]],
    current_run: Path,
    min_age: timedelta = timedelta(hours=6),
) -> list[str]:
    runs_dir = output_dir / "runs"
    removed = []

    if not runs_dir.is_dir():
        return removed

    now = datetime.now(timezone.utc)

    for run in sorted(runs_dir.iterdir()):
        if not run.is_dir() or run.resolve() == current_run.resolve():
            continue

        run_key = f"runs/{run.name}"
        referenced = {cohort for cohort, directory in keep if directory == run_key}
        marker = run / STARTED_MARKER

        if not referenced and marker.is_file():
            started = datetime.fromisoformat(
                json.loads(marker.read_text(encoding="utf-8"))["started_at"]
            )

            if now - started < min_age:
                continue

        # remove cohort folders nothing points to
        for cohort_dir in sorted(run.iterdir()):
            if cohort_dir.is_dir() and cohort_dir.name not in referenced:
                remove_tree(cohort_dir)
                removed.append(cohort_dir.relative_to(output_dir).as_posix())

        # remove the run itself once no cohort in it is referenced
        if not referenced:
            remove_tree(run)
            removed.append(run.relative_to(output_dir).as_posix())

    return removed


# page_overrides_path - optional CSV of manual page corrections (see
#   load_page_overrides); skipped with a message if the file is missing
# output_uri_prefix - optional URI that output_dir corresponds to
#   (e.g. gs://processed-bucket/), used for prepared PDFs' source URIs
# prune_runs - delete run output not referenced by the new manifest
# cohorts - optional cohort names to run; the other cohorts' rows are kept
#   from the existing combined manifest in output_dir/reports
def run_all_cohorts(
    input_dir: Path,
    output_dir: Path,
    student_data_path: Path,
    source_uri_prefix: str | None = None,
    output_uri_prefix: str | None = None,
    cohorts: list[str] | None = None,
    prune_runs: bool = False,
    workers: int = 1,
    page_overrides_path: Path | None = None,
) -> None:
    selected = select_cohorts(cohorts)

    # a missing overrides file is fine: there may be nothing to correct yet
    if page_overrides_path is not None and not page_overrides_path.is_file():
        print(
            f"No page overrides file at {page_overrides_path}; "
            "using OCR results only.",
            flush=True,
        )
        page_overrides_path = None
    input_dir = input_dir.resolve()
    output_dir = output_dir.resolve()
    student_data_path = (
        student_data_path.resolve()
    )

    if not student_data_path.is_file():
        raise FileNotFoundError(
            student_data_path
        )

    # validate cohort folders before processing
    for cohort in selected:
        cohort_input = (
            input_dir / cohort["folder"]
        )

        if not cohort_input.is_dir():
            raise NotADirectoryError(
                cohort_input
            )

        if cohort["prepare"]:
            for folder_name in (
                cohort[
                    "instrument_folders"
                ].values()
            ):
                instrument_dir = (
                    cohort_input / folder_name
                )

                if not instrument_dir.is_dir():
                    raise NotADirectoryError(
                        instrument_dir
                    )

    # each run gets a fresh directory
    runs_dir = output_dir / "runs"
    runs_dir.mkdir(
        parents=True,
        exist_ok=True,
    )

    run_dir = Path(
        tempfile.mkdtemp(
            prefix="preprocessing_",
            dir=runs_dir,
        )
    )

    # record start time so pruning never deletes a run that is in progress
    (run_dir / STARTED_MARKER).write_text(
        json.dumps(
            {"started_at": datetime.now(timezone.utc).isoformat()}
        ),
        encoding="utf-8",
    )

    manifests = []

    # process each cohort and generate combined manifest
    for cohort in selected:
        cohort_name = cohort["name"]
        cohort_input = (
            input_dir / cohort["folder"]
        )
        cohort_output = (
            run_dir / cohort_name
        )

        print(
            f"\nProcessing cohort: {cohort_name}",
            flush=True,
        )

        # if cohort requires prep, generate prepared PDFs first
        if cohort["prepare"]:
            prepared_dir = (
                cohort_output / "prepared"
            )

            prepare_student_pdfs(
                input_dir=cohort_input,
                output_dir=prepared_dir,
                instrument_folders=(
                    cohort[
                        "instrument_folders"
                    ]
                ),
                id_box=cohort["id_box"],
                id_digits=6,
                min_confidence=85,
                psm=cohort["ocr_psm"],
                workers=workers,
                # OCR'd IDs must be students of this grade and cohort
                known_ids=known_student_ids(
                    student_data_path,
                    grade=cohort["grade"],
                    cohort=cohort["cohort"],
                ),
                page_overrides=(
                    load_page_overrides(page_overrides_path, cohort_name)
                    if page_overrides_path is not None
                    else None
                ),
            )

            composition_input = (
                prepared_dir / "students"
            )

            # These are newly generated PDFs under output_dir, so their
            # URIs live under the output prefix (where they are published),
            # not the original input prefix.
            if output_uri_prefix is not None:
                students_relative = (
                    composition_input.relative_to(output_dir).as_posix()
                )
                cohort_source_uri = (
                    f"{output_uri_prefix.rstrip('/')}/"
                    f"{students_relative}"
                )
            else:
                cohort_source_uri = None

        else:
            composition_input = cohort_input

            if source_uri_prefix is not None:
                cohort_source_uri = (
                    f"{source_uri_prefix.rstrip('/')}/"
                    f"{cohort['folder']}"
                )
            else:
                cohort_source_uri = None

        # process cohort's compositions and generate manifest
        run_pipeline(
            input_dir=composition_input,
            output_dir=cohort_output,
            student_data_path=student_data_path,
            source_uri_prefix=cohort_source_uri,
            grade_filter=cohort["grade"],
            cohort_filter=cohort["cohort"],
            workers=workers,
        )

        manifest_path = (
            cohort_output
            / "reports"
            / "agent_input_manifest.csv"
        )

        try:
            manifest = pd.read_csv(
                manifest_path,
                dtype={"student_id": "string"},
            )
        except pd.errors.EmptyDataError:
            manifest = pd.DataFrame()

        if manifest.empty:
            raise RuntimeError(
                f"Cohort {cohort_name} produced no compositions. "
                "If it needs preparation, check prepared/page_manifest.csv "
                "for pages sent to review (e.g. wrong id_box)."
            )

        manifest["cohort"] = cohort_name

        # make record IDs unique across cohorts
        manifest["record_id"] = (
            cohort_name
            + "_"
            + manifest[
                "record_id"
            ].astype(str)
        )

        # Paths currently refer to cohort_output
        # Convert them to paths relative to the final output directory
        prefix = cohort_output.relative_to(
            output_dir
        )

        manifest[
            "rendered_page_paths"
        ] = manifest[
            "rendered_page_paths"
        ].map(
            lambda value: json.dumps(
                [
                    (
                        prefix / Path(path)
                    ).as_posix()
                    for path in json.loads(
                        value
                    )
                ]
            )
        )

        manifests.append(manifest)

    if not manifests:
        raise RuntimeError(
            "No cohort manifests were created."
        )

    combined = pd.concat(
        manifests,
        ignore_index=True,
    )

    report_dir = output_dir / "reports"

    # When only some cohorts were rerun, keep the other cohorts' rows from
    # the previous combined manifest (their files stay in older runs/ dirs).
    existing_manifest_path = report_dir / "agent_input_manifest.csv"

    if len(selected) < len(COHORTS):
        if existing_manifest_path.is_file():
            previous = pd.read_csv(
                existing_manifest_path,
                dtype={"student_id": "string"},
            )
            kept = previous[
                ~previous["cohort"].isin(
                    [cohort["name"] for cohort in selected]
                )
            ]
            combined = pd.concat(
                [kept, combined],
                ignore_index=True,
            )
        else:
            print(
                "WARNING: no existing combined manifest; it will only "
                "contain the cohorts run now.",
                flush=True,
            )

    # Publish the combined manifest only after every cohort finishes successfully
    report_dir.mkdir(
        parents=True,
        exist_ok=True,
    )

    manifest_path = (
        report_dir / "agent_input_manifest.csv"
    )
    temporary_manifest = (
        report_dir
        / "agent_input_manifest.csv.tmp"
    )

    combined.to_csv(
        temporary_manifest,
        index=False,
    )
    temporary_manifest.replace(
        manifest_path
    )

    review_counts = write_review_report(
        combined=combined,
        output_dir=output_dir,
        report_dir=report_dir,
    )

    # generate quality report with summary stats for all cohorts
    quality_report = {
        **review_counts,
        "run_directory": str(
            run_dir.relative_to(output_dir)
        ),
        "cohorts_run": [
            cohort["name"] for cohort in selected
        ],
        # differs from run_directory for cohorts kept from earlier runs
        "cohort_run_directories": cohort_run_directories(
            combined
        ),
        "number_of_compositions": len(
            combined
        ),
        "number_of_rendered_pages": int(
            combined[
                "number_of_rendered_pages"
            ].sum()
        ),
        "compositions_by_cohort": {
            str(key): int(value)
            for key, value in (
                combined[
                    "cohort"
                ].value_counts().items()
            )
        },
        "preprocessing_version": PREPROCESSING_VERSION,
    }

    temporary_report = (
        report_dir
        / "quality_report.json.tmp"
    )

    with temporary_report.open(
        "w",
        encoding="utf-8",
    ) as file:
        json.dump(
            quality_report,
            file,
            indent=2,
        )

    temporary_report.replace(
        report_dir / "quality_report.json"
    )

    print(
        json.dumps(
            quality_report,
            indent=2,
        )
    )
    print(
        f"Combined manifest: {manifest_path}"
    )

    # delete run output no longer referenced by the combined manifest
    if prune_runs:
        removed = prune_run_directories(
            output_dir=output_dir,
            keep=set(
                quality_report["cohort_run_directories"].items()
            ),
            current_run=run_dir,
        )

        for path in removed:
            print(f"Pruned unreferenced run output: {path}", flush=True)


def main() -> None:
    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--input",
        type=Path,
        required=True,
        help=(
            "Parent directory containing "
            "the cohort folders."
        ),
    )

    parser.add_argument(
        "--output",
        type=Path,
        required=True,
        help=(
            "Directory for prepared PDFs, "
            "images, and reports."
        ),
    )

    parser.add_argument(
        "--student-data",
        type=Path,
        required=True,
        help=(
            "Path to the student Excel "
            "data file."
        ),
    )

    parser.add_argument(
        "--input-uri",
        default=None,
        help=(
            "URI that --input corresponds to, e.g. gs://raw-bucket/ "
            "when --input is a Cloud Storage FUSE mount. Used for "
            "source file URIs in the manifest."
        ),
    )

    parser.add_argument(
        "--output-uri",
        default=None,
        help=(
            "URI that --output corresponds to, e.g. "
            "gs://processed-bucket/. Used for the source URIs of "
            "prepared (split) student PDFs."
        ),
    )

    parser.add_argument(
        "--cohort",
        dest="cohorts",
        action="append",
        choices=[cohort["name"] for cohort in COHORTS],
        default=None,
        help=(
            "Only run this cohort (repeatable). Other cohorts' rows are "
            "kept from the existing combined manifest. Default: all."
        ),
    )

    parser.add_argument(
        "--prune-runs",
        action="store_true",
        help=(
            "After a successful run, delete runs/ output that the "
            "combined manifest no longer references."
        ),
    )

    parser.add_argument(
        "--workers",
        type=int,
        default=default_workers(),
        help=(
            "Processes for OCR and rendering (default: available CPUs)."
        ),
    )

    parser.add_argument(
        "--page-overrides",
        type=Path,
        default=None,
        help=(
            "Optional CSV of manual page corrections with columns "
            "cohort, source_pdf, source_page, student_id, side "
            "(front, back, or skip). Ignored if the file does not exist."
        ),
    )

    args = parser.parse_args()

    run_all_cohorts(
        input_dir=args.input,
        output_dir=args.output,
        student_data_path=(
            args.student_data
        ),
        source_uri_prefix=args.input_uri,
        output_uri_prefix=args.output_uri,
        cohorts=args.cohorts,
        prune_runs=args.prune_runs,
        workers=args.workers,
        page_overrides_path=args.page_overrides,
    )


if __name__ == "__main__":
    main()
