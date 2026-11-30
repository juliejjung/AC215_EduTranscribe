import json

import pandas as pd
import pytest

from processor.main import COHORTS, run_all_cohorts
from processor.pdf_processing import parse_filename


EXPECTED_FOLDERS = {
    "G2 cohort_Grade 2",
    "G2 cohort_Grade 3",
    "Kindergarten cohort_Grade 1",
}


def test_cohorts_cover_all_raw_folders():
    assert {cohort["folder"] for cohort in COHORTS} == EXPECTED_FOLDERS


def test_cohort_names_are_unique():
    names = [cohort["name"] for cohort in COHORTS]

    assert len(names) == len(set(names))


def cohort_by_folder(folder):
    return next(c for c in COHORTS if c["folder"] == folder)


def test_grade_3_instrument_folders_match_raw_data():
    assert cohort_by_folder("G2 cohort_Grade 3")["instrument_folders"] == {
        "TEWL": "TEWL_KIT",
        "Beaver": "Beaver",
        "WIAT": "WIAT",
    }


def test_kindergarten_instrument_folders_match_raw_data():
    assert cohort_by_folder("Kindergarten cohort_Grade 1")["instrument_folders"] == {
        "TEWL": "TEWL_SKA",
        "OneDay": "One Day",
        "Pets": "Pets",
    }


def test_prepared_instrument_keys_are_parseable():
    # prepare_student_pdfs writes <id>_<instrument>.pdf, which
    # find_compositions must be able to parse afterwards
    for cohort in COHORTS:
        for instrument in cohort.get("instrument_folders", {}):
            assert parse_filename(f"101001_{instrument}.pdf") is not None, instrument


def make_input_tree(root, skip=None):
    for cohort in COHORTS:
        cohort_dir = root / cohort["folder"]
        cohort_dir.mkdir(parents=True)
        for folder in cohort.get("instrument_folders", {}).values():
            if skip != (cohort["folder"], folder):
                (cohort_dir / folder).mkdir()


@pytest.fixture
def student_data(tmp_path):
    path = tmp_path / "combined_data.xlsx"
    pd.DataFrame([{"ST_ID": "1"}]).to_excel(path, index=False)
    return path


def test_run_all_cohorts_requires_student_data(tmp_path):
    make_input_tree(tmp_path / "input")

    with pytest.raises(FileNotFoundError):
        run_all_cohorts(
            input_dir=tmp_path / "input",
            output_dir=tmp_path / "output",
            student_data_path=tmp_path / "missing.xlsx",
        )


def test_run_all_cohorts_requires_every_cohort_folder(tmp_path, student_data):
    (tmp_path / "input" / "G2 cohort_Grade 2").mkdir(parents=True)

    with pytest.raises(NotADirectoryError):
        run_all_cohorts(
            input_dir=tmp_path / "input",
            output_dir=tmp_path / "output",
            student_data_path=student_data,
        )

    # validation happens before any output is written
    assert not (tmp_path / "output").exists()


def test_run_all_cohorts_requires_instrument_folders(tmp_path, student_data):
    make_input_tree(
        tmp_path / "input",
        skip=("Kindergarten cohort_Grade 1", "Pets"),
    )

    with pytest.raises(NotADirectoryError, match="Pets"):
        run_all_cohorts(
            input_dir=tmp_path / "input",
            output_dir=tmp_path / "output",
            student_data_path=student_data,
        )


def fake_pipeline(monkeypatch):
    """Replace OCR prep and rendering with stubs; record each cohort's call."""
    from processor import main as main_module

    calls = {}

    def fake_prepare(**kwargs):
        (kwargs["output_dir"] / "students").mkdir(parents=True)

    def fake_run_pipeline(**kwargs):
        calls[kwargs["output_dir"].name] = kwargs
        reports = kwargs["output_dir"] / "reports"
        reports.mkdir(parents=True)
        pd.DataFrame(
            [
                {
                    "record_id": "101001_TEWL",
                    "student_id": "101001",
                    "instrument": "TEWL",
                    "source_files": '["101001_TEWL.pdf"]',
                    "student_data_match_status": "matched",
                    "page_quality": '["ok"]',
                    "rendered_page_paths": '["processed/images/p1.png"]',
                    "number_of_rendered_pages": 1,
                }
            ]
        ).to_csv(reports / "agent_input_manifest.csv", index=False)

    monkeypatch.setattr(main_module, "prepare_student_pdfs", fake_prepare)
    monkeypatch.setattr(main_module, "known_student_ids", lambda *a, **k: set())
    monkeypatch.setattr(main_module, "run_pipeline", fake_run_pipeline)
    return calls


def test_run_all_cohorts_source_uris(tmp_path, student_data, monkeypatch):
    calls = fake_pipeline(monkeypatch)
    make_input_tree(tmp_path / "input")
    output_dir = tmp_path / "output"

    run_all_cohorts(
        input_dir=tmp_path / "input",
        output_dir=output_dir,
        student_data_path=student_data,
        source_uri_prefix="gs://raw/",
        output_uri_prefix="gs://processed/",
    )

    # already-split cohort points at the original raw files
    assert calls["G2_cohort_Grade_2"]["source_uri_prefix"] == (
        "gs://raw/G2 cohort_Grade 2"
    )

    # prepared cohorts point at the split PDFs published under the output
    # prefix, never at the container's temporary local paths
    for name in ["Kindergarten_cohort_Grade_1", "G2_cohort_Grade_3"]:
        call = calls[name]
        relative = call["input_dir"].relative_to(output_dir).as_posix()
        assert call["source_uri_prefix"] == f"gs://processed/{relative}"
        assert relative.startswith("runs/preprocessing_")
        assert relative.endswith(f"{name}/prepared/students")

    # combined manifest prefixes rendered paths with the run directory
    combined = pd.read_csv(output_dir / "reports" / "agent_input_manifest.csv")
    assert len(combined) == 3
    assert all(p.startswith('["runs/preprocessing_') for p in combined["rendered_page_paths"])


def test_run_all_cohorts_without_uris_uses_local_paths(tmp_path, student_data, monkeypatch):
    calls = fake_pipeline(monkeypatch)
    make_input_tree(tmp_path / "input")

    run_all_cohorts(
        input_dir=tmp_path / "input",
        output_dir=tmp_path / "output",
        student_data_path=student_data,
    )

    assert all(call["source_uri_prefix"] is None for call in calls.values())


def test_run_all_cohorts_fails_clearly_on_empty_cohort(tmp_path, student_data, monkeypatch):
    from processor import main as main_module

    fake_pipeline(monkeypatch)

    def empty_run_pipeline(**kwargs):
        reports = kwargs["output_dir"] / "reports"
        reports.mkdir(parents=True)
        (reports / "agent_input_manifest.csv").write_text("\n")

    monkeypatch.setattr(main_module, "run_pipeline", empty_run_pipeline)
    make_input_tree(tmp_path / "input")

    with pytest.raises(RuntimeError, match="produced no compositions"):
        run_all_cohorts(
            input_dir=tmp_path / "input",
            output_dir=tmp_path / "output",
            student_data_path=student_data,
        )


def test_cli_passes_paths_and_uris(monkeypatch):
    from processor import main as main_module

    captured = {}
    monkeypatch.setattr(main_module, "run_all_cohorts", lambda **kw: captured.update(kw))
    monkeypatch.setattr(
        "sys.argv",
        [
            "processor.main",
            "--input=/mnt/raw",
            "--output=/mnt/processed",
            "--student-data=/mnt/raw/combined_data.xlsx",
            "--input-uri=gs://raw/",
            "--output-uri=gs://processed/",
        ],
    )

    main_module.main()

    assert str(captured["input_dir"]) == "/mnt/raw"
    assert str(captured["output_dir"]) == "/mnt/processed"
    assert str(captured["student_data_path"]) == "/mnt/raw/combined_data.xlsx"
    assert captured["source_uri_prefix"] == "gs://raw/"
    assert captured["output_uri_prefix"] == "gs://processed/"


def test_cli_uris_are_optional_for_docker_compose(monkeypatch):
    from processor import main as main_module

    captured = {}
    monkeypatch.setattr(main_module, "run_all_cohorts", lambda **kw: captured.update(kw))
    monkeypatch.setattr(
        "sys.argv",
        ["processor.main", "--input", "/pdf_data", "--output", "/outputs",
         "--student-data", "/student_data/combined_data.xlsx"],
    )

    main_module.main()

    assert captured["source_uri_prefix"] is None
    assert captured["output_uri_prefix"] is None


# --cohort / partial reruns

from processor.main import select_cohorts


def test_select_cohorts_defaults_to_all():
    assert select_cohorts(None) == COHORTS
    assert select_cohorts([]) == COHORTS


def test_select_cohorts_keeps_config_order():
    names = [c["name"] for c in select_cohorts(["G2_cohort_Grade_3", "G2_cohort_Grade_2"])]

    assert names == ["G2_cohort_Grade_2", "G2_cohort_Grade_3"]


def test_select_cohorts_rejects_unknown_name():
    with pytest.raises(ValueError, match="Unknown cohort"):
        select_cohorts(["Grade_9"])


def read_combined(output_dir):
    return pd.read_csv(output_dir / "reports" / "agent_input_manifest.csv")


def test_partial_rerun_replaces_only_selected_cohort(tmp_path, student_data, monkeypatch):
    calls = fake_pipeline(monkeypatch)
    make_input_tree(tmp_path / "input")
    output_dir = tmp_path / "output"
    kwargs = dict(input_dir=tmp_path / "input", output_dir=output_dir, student_data_path=student_data)

    run_all_cohorts(**kwargs)
    first = read_combined(output_dir)
    first_report = json.loads((output_dir / "reports" / "quality_report.json").read_text())

    calls.clear()
    run_all_cohorts(**kwargs, cohorts=["G2_cohort_Grade_3"])
    second = read_combined(output_dir)
    report = json.loads((output_dir / "reports" / "quality_report.json").read_text())

    # only Grade 3 was reprocessed
    assert list(calls) == ["G2_cohort_Grade_3"]

    # all three cohorts are still in the combined manifest, once each
    assert sorted(second["cohort"]) == sorted(first["cohort"])

    by_cohort = report["cohort_run_directories"]
    assert by_cohort["G2_cohort_Grade_3"] == report["run_directory"]
    assert by_cohort["G2_cohort_Grade_2"] == first_report["run_directory"]
    assert by_cohort["Kindergarten_cohort_Grade_1"] == first_report["run_directory"]
    assert report["cohorts_run"] == ["G2_cohort_Grade_3"]

    # untouched cohorts keep their original rows
    kept = second[second["cohort"] != "G2_cohort_Grade_3"].reset_index(drop=True)
    original = first[first["cohort"] != "G2_cohort_Grade_3"].reset_index(drop=True)
    pd.testing.assert_frame_equal(kept, original)


def test_partial_rerun_without_existing_manifest_warns(tmp_path, student_data, monkeypatch, capsys):
    fake_pipeline(monkeypatch)
    make_input_tree(tmp_path / "input")
    output_dir = tmp_path / "output"

    run_all_cohorts(
        input_dir=tmp_path / "input",
        output_dir=output_dir,
        student_data_path=student_data,
        cohorts=["G2_cohort_Grade_2"],
    )

    assert "no existing combined manifest" in capsys.readouterr().out
    assert set(read_combined(output_dir)["cohort"]) == {"G2_cohort_Grade_2"}


def test_partial_rerun_only_validates_selected_folders(tmp_path, student_data, monkeypatch):
    fake_pipeline(monkeypatch)
    (tmp_path / "input" / "G2 cohort_Grade 2").mkdir(parents=True)

    # Kindergarten and Grade 3 folders are absent, but they were not selected
    run_all_cohorts(
        input_dir=tmp_path / "input",
        output_dir=tmp_path / "output",
        student_data_path=student_data,
        cohorts=["G2_cohort_Grade_2"],
    )


def test_cli_cohort_flag_is_repeatable(monkeypatch):
    from processor import main as main_module

    captured = {}
    monkeypatch.setattr(main_module, "run_all_cohorts", lambda **kw: captured.update(kw))
    monkeypatch.setattr(
        "sys.argv",
        ["processor.main", "--input=/i", "--output=/o", "--student-data=/s.xlsx",
         "--cohort=G2_cohort_Grade_3", "--cohort=Kindergarten_cohort_Grade_1"],
    )

    main_module.main()

    assert captured["cohorts"] == ["G2_cohort_Grade_3", "Kindergarten_cohort_Grade_1"]


def test_cli_rejects_unknown_cohort(monkeypatch):
    from processor import main as main_module

    monkeypatch.setattr(
        "sys.argv",
        ["processor.main", "--input=/i", "--output=/o", "--student-data=/s.xlsx", "--cohort=Grade_9"],
    )

    with pytest.raises(SystemExit):
        main_module.main()


# --prune-runs

from datetime import datetime, timedelta, timezone

from processor.main import STARTED_MARKER, prune_run_directories


def make_run(output_dir, name, cohorts, started=None):
    run = output_dir / "runs" / name
    for cohort in cohorts:
        (run / cohort / "processed" / "images").mkdir(parents=True)
        (run / cohort / "processed" / "images" / "p1.png").write_bytes(b"png")
    run.mkdir(parents=True, exist_ok=True)
    if started is not None:
        (run / STARTED_MARKER).write_text(json.dumps({"started_at": started.isoformat()}))
    return run


def test_prune_keeps_referenced_and_deletes_the_rest(tmp_path):
    long_ago = datetime.now(timezone.utc) - timedelta(days=2)
    a = make_run(tmp_path, "preprocessing_A", ["G2", "K", "G3"], started=long_ago)
    make_run(tmp_path, "preprocessing_old", ["G2", "K", "G3"], started=long_ago)
    make_run(tmp_path, "preprocessing_partial", ["G2"])  # cancelled, no marker
    current = make_run(tmp_path, "preprocessing_B", ["G2"])

    removed = prune_run_directories(
        output_dir=tmp_path,
        keep={("G2", "runs/preprocessing_B"), ("K", "runs/preprocessing_A"), ("G3", "runs/preprocessing_A")},
        current_run=current,
    )

    assert sorted(p.name for p in (tmp_path / "runs").iterdir()) == ["preprocessing_A", "preprocessing_B"]
    # A keeps only the cohorts still referenced; its stale G2 output goes
    assert sorted(p.name for p in a.iterdir() if p.is_dir()) == ["G3", "K"]
    assert "runs/preprocessing_A/G2" in removed
    assert "runs/preprocessing_old" in removed
    assert "runs/preprocessing_partial" in removed
    assert (current / "G2" / "processed" / "images" / "p1.png").exists()


def test_prune_skips_recent_unreferenced_run(tmp_path):
    # another execution may still be writing this run
    make_run(tmp_path, "preprocessing_inprogress", ["G2"], started=datetime.now(timezone.utc))
    current = make_run(tmp_path, "preprocessing_B", ["G2"])

    removed = prune_run_directories(
        output_dir=tmp_path,
        keep={("G2", "runs/preprocessing_B")},
        current_run=current,
    )

    assert removed == []
    assert (tmp_path / "runs" / "preprocessing_inprogress").is_dir()


def test_prune_without_runs_dir(tmp_path):
    assert prune_run_directories(tmp_path, set(), tmp_path / "runs" / "x") == []


def test_run_all_cohorts_prune_after_partial_rerun(tmp_path, student_data, monkeypatch):
    fake_pipeline(monkeypatch)
    make_input_tree(tmp_path / "input")
    output_dir = tmp_path / "output"
    kwargs = dict(input_dir=tmp_path / "input", output_dir=output_dir, student_data_path=student_data)

    run_all_cohorts(**kwargs)
    first_run = json.loads((output_dir / "reports" / "quality_report.json").read_text())["run_directory"]

    # make the first run look old enough to prune
    marker = output_dir / first_run / STARTED_MARKER
    marker.write_text(json.dumps({"started_at": "2020-01-01T00:00:00+00:00"}))

    run_all_cohorts(**kwargs, cohorts=["G2_cohort_Grade_2"], prune_runs=True)
    report = json.loads((output_dir / "reports" / "quality_report.json").read_text())

    first = output_dir / first_run
    assert sorted(p.name for p in first.iterdir() if p.is_dir()) == [
        "G2_cohort_Grade_3",
        "Kindergarten_cohort_Grade_1",
    ]
    # every directory the manifest points to still exists
    for directory in report["cohort_run_directories"].values():
        assert (output_dir / directory).is_dir()


def test_run_writes_started_marker(tmp_path, student_data, monkeypatch):
    fake_pipeline(monkeypatch)
    make_input_tree(tmp_path / "input")
    output_dir = tmp_path / "output"

    run_all_cohorts(input_dir=tmp_path / "input", output_dir=output_dir, student_data_path=student_data)

    run = json.loads((output_dir / "reports" / "quality_report.json").read_text())["run_directory"]
    started = json.loads((output_dir / run / STARTED_MARKER).read_text())["started_at"]
    assert datetime.fromisoformat(started) <= datetime.now(timezone.utc)


def test_remove_tree_ignores_directories_that_vanish(tmp_path, monkeypatch):
    # Cloud Storage FUSE drops an implicit directory once it is empty, so
    # the final rmdir of a tree raises FileNotFoundError
    import os

    from processor.main import remove_tree

    tree = tmp_path / "runs" / "old" / "cohort"
    tree.mkdir(parents=True)
    (tree / "page.png").write_bytes(b"x")
    real_rmdir = os.rmdir

    def vanishing_rmdir(path, *args, **kwargs):
        real_rmdir(path, *args, **kwargs)
        raise FileNotFoundError(path)

    monkeypatch.setattr(os, "rmdir", vanishing_rmdir)

    remove_tree(tmp_path / "runs" / "old")

    assert not (tmp_path / "runs" / "old").exists()


def test_remove_tree_still_raises_other_errors(tmp_path, monkeypatch):
    import os

    from processor.main import remove_tree

    tree = tmp_path / "old"
    tree.mkdir()

    def denied_rmdir(path, *args, **kwargs):
        raise PermissionError(path)

    monkeypatch.setattr(os, "rmdir", denied_rmdir)

    with pytest.raises(PermissionError):
        remove_tree(tree)


def test_run_pipeline_parallel_matches_sequential(tmp_path, monkeypatch):
    import pymupdf

    import processor.main as main_module

    monkeypatch.setattr(
        main_module, "attach_student_data", lambda records, **kwargs: records
    )
    input_dir = tmp_path / "in"

    for name, pages in [
        ("101007_WIAT_Front.pdf", 1),
        ("101007_WIAT_Back.pdf", 1),
        ("101008_TEWL.pdf", 2),
        ("101009_Beaver.pdf", 1),
    ]:
        document = pymupdf.open()
        for _ in range(pages):
            document.new_page(width=100, height=100)
        input_dir.mkdir(exist_ok=True)
        document.save(input_dir / name)
        document.close()

    manifests = []

    for workers in (1, 3):
        output_dir = tmp_path / f"out_{workers}"
        main_module.run_pipeline(
            input_dir=input_dir,
            output_dir=output_dir,
            student_data_path=tmp_path / "unused.xlsx",
            source_uri_prefix="gs://raw/",
            workers=workers,
        )
        manifests.append(
            pd.read_csv(output_dir / "reports" / "agent_input_manifest.csv")
        )

    pd.testing.assert_frame_equal(manifests[0], manifests[1])
    assert list(manifests[0]["record_id"]) == ["101007_WIAT", "101008_TEWL", "101009_BEAVER"]
    assert list(manifests[0]["number_of_rendered_pages"]) == [2, 2, 1]
    assert json.loads(manifests[0]["source_files"][0]) == [
        "gs://raw/101007_WIAT_Front.pdf",
        "gs://raw/101007_WIAT_Back.pdf",
    ]


# review report

from processor.main import review_reasons, write_review_report


def manifest_row(**overrides):
    row = {
        "cohort": "Kindergarten_cohort_Grade_1",
        "record_id": "Kindergarten_cohort_Grade_1_101001_ONEDAY",
        "student_id": "101001",
        "instrument": "ONEDAY",
        "student_data_match_status": "matched",
        "source_files": '["gs://p/101001_OneDay.pdf", "gs://p/101001_OneDay_Back.pdf"]',
        "page_quality": '["ok", "ok"]',
        "number_of_rendered_pages": 2,
        "rendered_page_paths": (
            '["runs/r1/Kindergarten_cohort_Grade_1/processed/images/p1.png"]'
        ),
    }
    row.update(overrides)
    return pd.Series(row)


def test_clean_record_needs_no_review():
    assert review_reasons(manifest_row(), set()) == []


def test_review_reasons_cover_each_problem():
    row = manifest_row(
        student_data_match_status="missing",
        source_files='["gs://p/106027_OneDay_Back.pdf"]',
        page_quality='["mostly_dark", "ok", "blank"]',
    )
    multiple = {("Kindergarten_cohort_Grade_1", "101001", "ONEDAY")}

    assert review_reasons(row, multiple) == [
        "student_data_missing",
        "back_pages_only",
        "damaged_pages:blank+mostly_dark",
        "multiple_class_scans",
    ]


def test_write_review_report_lists_records_and_pages(tmp_path):
    prepared = tmp_path / "runs" / "r1" / "Kindergarten_cohort_Grade_1" / "prepared"
    prepared.mkdir(parents=True)
    pd.DataFrame(
        [
            {"source_pdf": "One Day/a.pdf", "source_page": 1, "instrument": "ONEDAY",
             "student_id": "101001", "status": "accepted", "page_quality": "ok",
             "ocr_text": "101001", "output_pdf": "students/101001_ONEDAY.pdf"},
            {"source_pdf": "One Day/a.pdf", "source_page": 2, "instrument": "ONEDAY",
             "student_id": "", "status": "review_no_id", "page_quality": "ok",
             "ocr_text": "Golson [G1]", "output_pdf": "review/ONEDAY_source_0001_page_0002.pdf"},
        ]
    ).to_csv(prepared / "page_manifest.csv", index=False)
    pd.DataFrame(
        [{"student_id": "101001", "instrument": "ONEDAY",
          "source_pdfs": "One Day/a.pdf;One Day/b.pdf", "kept_pdf": "One Day/a.pdf"}]
    ).to_csv(prepared / "multiple_copies.csv", index=False)

    combined = pd.DataFrame(
        [manifest_row(), manifest_row(student_id="101002", record_id="x_101002",
                                      student_data_match_status="ambiguous")]
    )
    report_dir = tmp_path / "reports"
    report_dir.mkdir()

    counts = write_review_report(combined, tmp_path, report_dir)

    records = pd.read_csv(report_dir / "review_records.csv", dtype="string")
    pages = pd.read_csv(report_dir / "review_pages.csv", dtype="string")
    assert counts["records_needing_review"] == 2
    assert records["reasons"].tolist() == ["multiple_class_scans", "student_data_ambiguous"]
    assert pages["review_pdf"].tolist() == [
        "runs/r1/Kindergarten_cohort_Grade_1/prepared/review/ONEDAY_source_0001_page_0002.pdf"
    ]


def test_duplicate_pages_are_a_review_reason():
    row = manifest_row(duplicate_page_pairs="[[1, 2]]")

    assert review_reasons(row, set()) == ["duplicate_pages:1=2"]


from processor.main import missing_content_candidates


def test_missing_content_lists_records_with_little_handwriting():
    rows = []

    for i in range(10):
        rows.append(
            manifest_row(
                record_id=f"r{i}",
                verbatim_text="x" * 200,
                page_handwriting_ink="[0.01]",
            )
        )

    # 102025-like: long reference text, almost no handwriting on page 2
    rows.append(
        manifest_row(
            record_id="short",
            verbatim_text="x" * 500,
            page_handwriting_ink="[0.005, 0.0005]",
        )
    )
    # unmatched or too-short references are not compared
    rows.append(manifest_row(record_id="unmatched", student_data_match_status="missing",
                             verbatim_text="x" * 500, page_handwriting_ink="[0.0]"))
    rows.append(manifest_row(record_id="tiny", verbatim_text="x" * 10,
                             page_handwriting_ink="[0.0]"))

    candidates = missing_content_candidates(pd.DataFrame(rows))

    assert candidates["record_id"].tolist() == ["short"]
    assert candidates["ratio_to_peers"].iloc[0] == 0.22


def test_missing_content_skips_manifests_without_ink():
    candidates = missing_content_candidates(pd.DataFrame([manifest_row()]))

    assert candidates.empty


# OCR training manifest

from processor.main import training_exclusion_reasons


def test_clean_complete_record_is_kept_for_training():
    row = manifest_row(verbatim_text="i lik dogs", adult_translation_text="I like dogs.")

    assert training_exclusion_reasons(row, [], False) == []


def test_training_exclusion_reasons():
    row = manifest_row(verbatim_text="i lik dogs", adult_translation_text=float("nan"))

    assert training_exclusion_reasons(row, ["damaged_pages:blank"], True) == [
        "damaged_pages:blank",
        "missing_adult_translation_text",
        "possible_missing_content",
    ]


def test_write_review_report_writes_training_manifest(tmp_path):
    report_dir = tmp_path / "reports"
    report_dir.mkdir()
    texts = {"verbatim_text": "i lik dogs", "adult_translation_text": "I like dogs."}
    combined = pd.DataFrame(
        [
            manifest_row(record_id="clean", **texts),
            manifest_row(record_id="damaged", page_quality='["ok", "blank"]', **texts),
            manifest_row(record_id="no_adult", verbatim_text="i lik dogs",
                         adult_translation_text=""),
            manifest_row(record_id="unmatched", student_data_match_status="missing"),
        ]
    )

    counts = write_review_report(combined, tmp_path, report_dir)

    training = pd.read_csv(report_dir / "ocr_training_manifest.csv", dtype="string")
    excluded = pd.read_csv(report_dir / "ocr_training_excluded.csv", dtype="string")
    assert training["record_id"].tolist() == ["clean"]
    # the training manifest keeps every manifest column
    assert list(training.columns) == list(combined.columns)
    assert dict(zip(excluded["record_id"], excluded["reasons"])) == {
        "damaged": "damaged_pages:blank",
        "no_adult": "missing_adult_translation_text",
        "unmatched": (
            "student_data_missing;missing_verbatim_text;"
            "missing_adult_translation_text"
        ),
    }
    assert counts == {
        "records_needing_review": 2,
        "ocr_training_records": 1,
        "ocr_training_excluded": 3,
    }
