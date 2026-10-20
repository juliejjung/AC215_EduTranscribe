"""Offline tests for live OCR experiment instrumentation (no API calls)."""
from pathlib import Path
from types import SimpleNamespace

import pytest
from PIL import Image

from app.live_experiment import (
    create_synthetic_image,
    estimate_cost_usd,
    extract_usage,
    parser,
    validate_config,
)


def test_estimate_cost():
    # 1,000 input and 100 output tokens at GPT-4o mini rates
    assert estimate_cost_usd("gpt-4o-mini", 1000, 100) == 0.00021
    assert estimate_cost_usd("unsupported", 1000, 100) is None


def test_cached_tokens_have_separate_rate():
    assert estimate_cost_usd("gpt-4o-mini", 1000, 100, 500) == 0.0001725


def test_usage_extraction():
    response = SimpleNamespace(
        model="gpt-4o-mini",
        usage=SimpleNamespace(
            input_tokens=1000,
            output_tokens=100,
            total_tokens=1100,
            input_tokens_details=SimpleNamespace(cached_tokens=200),
        ),
    )
    report = extract_usage(response, "gpt-4o-mini")
    assert report["input_tokens"] == 1000
    assert report["cached_input_tokens"] == 200
    assert report["output_tokens"] == 100
    assert report["total_tokens"] == 1100
    assert report["estimated_cost_usd"] is not None


def test_synthetic_image(tmp_path):
    path = create_synthetic_image(tmp_path / "demo.png")
    assert path.is_file()
    with Image.open(path) as img:
        assert img.size == (1000, 380)
        assert img.format == "PNG"


def test_real_mode_requires_approval():
    args = parser().parse_args(["--mode", "real", "--manifest", "x.csv", "--processed-dir", "x", "--output", "/tmp/test"])
    with pytest.raises(SystemExit, match="explicit approval"):
        validate_config(args)


def test_real_mode_rejects_missing_paths_and_large_limit():
    args = parser().parse_args(["--mode", "real", "--approved-external-processing"])
    with pytest.raises(SystemExit, match="requires"):
        validate_config(args)
    args = parser().parse_args(["--mode", "real", "--approved-external-processing",
                                "--manifest", "x.csv", "--processed-dir", "x",
                                "--output", "/tmp/test", "--limit", "100"])
    with pytest.raises(SystemExit, match="1..10"):
        validate_config(args)
