from __future__ import annotations
import json
from pathlib import Path
import pandas as pd


# necessary columns
REQUIRED_COLUMNS = {
    "ST_ID",
    "instrument",
    "ideas_rating",
    "verbatim_text",
    "adult_translation_text",
}

# workbook fields copied into the manifest for a matched record
MATCH_FIELDS = (
    "ideas_rating",
    "verbatim_text",
    "adult_translation_text",
)


# Student IDs in the student data for one grade and cohort
# student_data_path - path to Excel file with student data
# grade - grade value, e.g. "G1"
# cohort - cohort value, e.g. "K"
# return - set of normalized student ID strings
def known_student_ids(
    student_data_path: Path,
    grade: str,
    cohort: str,
) -> set[str]:
    data = load_student_data(student_data_path)
    rows = data[
        data["grade"].astype("string").str.strip().eq(grade)
        & data["cohort"].astype("string").str.strip().eq(cohort)
    ]
    return set(rows["student_id"].dropna())


# Convert student IDs into consistent strings
# value - student ID to normalize
# return - normalized student ID string or None
def normalize_student_id(value) -> str | None:
    if pd.isna(value):
        return None

    value = str(value).strip()

    if value.endswith(".0"):
        value = value[:-2]

    return value

# Convert workbook instrument values to broad PDF instrument key
# value - instrument
# return - normalized instrument key string or None
def normalize_instrument(value) -> str | None:
    if pd.isna(value):
        return None

    value = str(value).strip().upper()

    if value.startswith("TEWL"):
        return "TEWL"

    if value.startswith("WIAT"):
        return "WIAT"

    if value.startswith("BEAVER"):
        return "BEAVER"

    return value

# Read and prepare Excel student data
# path - path to Excel file
# return - DataFrame with normalized student data
def load_student_data(path: Path) -> pd.DataFrame:
    # read Excel file with student data
    data = pd.read_excel(
        path,
        dtype={"ST_ID": "string"},
    )

    # grade/cohort filtering is done per cohort in attach_student_data
    missing_columns = REQUIRED_COLUMNS - set(data.columns)

    # if any required columns are missing, raise error
    if missing_columns:
        raise ValueError(
            "The student data are missing required columns: "
            f"{sorted(missing_columns)}"
        )

    data = data.copy()

    data["student_id"] = data["ST_ID"].apply(
        normalize_student_id
    )

    data["instrument_key"] = data["instrument"].apply(
        normalize_instrument
    )

    data["student_data_source_row"] = (
        data.index + 2
    )

    return data

# Match each processed composition to student data
# records - list of dicts with student ID and instrument
# student_data_path - path to Excel file with student data
# grade_filter - optional filter for student grade
# cohort_filter - optional filter for student cohort
# return - list of dicts with necessary student data
def attach_student_data(
    records: list[dict],
    student_data_path: Path,
    grade_filter: str | None = None,
    cohort_filter: str | None = None,
) -> list[dict]:
    student_data = load_student_data(
        student_data_path
    )

    # apply optional filters for grade and cohort if provided
    if grade_filter is not None:
        student_data = student_data[
            student_data["grade"]
            .astype("string")
            .str.strip()
            .eq(str(grade_filter))
        ]

    if cohort_filter is not None:
        student_data = student_data[
            student_data["cohort"]
            .astype("string")
            .str.strip()
            .eq(str(cohort_filter))
        ]

    enriched_records = []

    for record in records:
        student_id = normalize_student_id(
            record["student_id"]
        )

        instrument_key = normalize_instrument(
            record["instrument"]
        )

        # find matching student data rows based on student ID and instrument key
        matches = student_data[
            (student_data["student_id"] == student_id)
            & (
                student_data["instrument_key"]
                == instrument_key
            )
        ]

        # repeated workbook rows with the same rating and texts are one
        # match (e.g. the same response entered twice)
        if len(matches) > 1 and len(
            matches[list(MATCH_FIELDS)].astype("string").drop_duplicates()
        ) == 1:
            matches = matches.iloc[:1]

        enriched_record = record.copy()

        # determine match status based on number of matches found
        enriched_record["student_data_match_status"] = (
            "matched"
            if len(matches) == 1
            else "missing"
            if len(matches) == 0
            else "ambiguous"
        )

        # if matched, attach student data to record, otherwise None
        enriched_record[
            "matched_workbook_instruments"
        ] = json.dumps(
            sorted(
                matches["instrument"]
                .dropna()
                .astype(str)
                .unique()
                .tolist()
            )
        )

        # if exactly one match found, attach relevant student data fields to record
        if len(matches) == 1:
            match = matches.iloc[0]

            enriched_record["writing_quality_score"] = (
                match["ideas_rating"]
            )

            # Keep the original workbook name too.
            enriched_record["ideas_rating"] = (
                match["ideas_rating"]
            )

            enriched_record["verbatim_text"] = (
                match["verbatim_text"]
            )

            enriched_record[
                "adult_translation_text"
            ] = match["adult_translation_text"]

            enriched_record[
                "matched_student_data_source_row"
            ] = int(
                match["student_data_source_row"]
            )

        else:
            enriched_record["writing_quality_score"] = None
            enriched_record["ideas_rating"] = None
            enriched_record["verbatim_text"] = None
            enriched_record[
                "adult_translation_text"
            ] = None
            enriched_record[
                "matched_student_data_source_row"
            ] = None

        enriched_records.append(enriched_record)

    return enriched_records
