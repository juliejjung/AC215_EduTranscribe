import hashlib
import json
import sys

import pytest

from app import run_pipeline
from app.manifest_adapter import CompositionSample
from app.prompts import build_user_prompt
from app.schemas import OCRResult


def test_pipeline_uses_candidate_and_records_its_fingerprint(tmp_path, monkeypatch):
    image = tmp_path / "synthetic.png"
    image.write_bytes(b"synthetic-image")
    manifest = tmp_path / "manifest.csv"
    manifest.write_text("synthetic manifest placeholder")
    candidate = tmp_path / "candidate.txt"
    candidate.write_text("Synthetic prompt for a controlled test.")
    monkeypatch.setattr(run_pipeline, "load_manifest", lambda **kwargs: [
        CompositionSample("synthetic", [image], "I lik", "v1", "I like"),
    ])
    captured = {}

    def transcriber(paths, **kwargs):
        captured.update(kwargs)
        return OCRResult(
            verbatim="I lik", adult_readable="I like", description="Synthetic",
            uncertain_spans=[], notes=[], needs_review=False,
        )

    monkeypatch.setattr(run_pipeline, "transcribe_composition", transcriber)
    monkeypatch.setattr(sys, "argv", [
        "run_pipeline", "--manifest", str(manifest), "--processed-dir", str(tmp_path),
        "--output", str(tmp_path / "output"), "--dataset-version", "synthetic",
        "--mode", "live", "--model", "synthetic-model", "--approved-external-processing",
        "--system-prompt-file", str(candidate), "--ignore-case", "--ignore-punctuation",
    ])
    run_pipeline.main()
    assert captured["system_prompt"] == candidate.read_text()
    summary = json.loads((tmp_path / "output/experiment_summary.json").read_text())
    assert summary["prompt_version"] == hashlib.sha256(
        (candidate.read_text() + "\n" + build_user_prompt()).encode("utf-8")
    ).hexdigest()
    assert summary["mean_cer"] == summary["mean_adult_cer"] == 0


def test_remote_service_rejects_custom_prompt_before_loading_data(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(sys, "argv", [
        "run_pipeline", "--manifest", "unused.csv", "--processed-dir", str(tmp_path),
        "--output", str(tmp_path), "--dataset-version", "synthetic", "--mode", "live",
        "--ocr-service-url", "https://synthetic.example",
        "--system-prompt-file", "candidate.txt",
    ])
    with pytest.raises(SystemExit) as error:
        run_pipeline.main()
    assert error.value.code == 2
    assert "custom system prompt requires direct model calls" in capsys.readouterr().err
