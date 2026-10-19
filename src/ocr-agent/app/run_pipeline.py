
import argparse
import json
import os

from app.manifest_adapter import load_manifest
from app.ocr_agent import transcribe_composition
from app.run_experiment import run_experiment, save_experiment
from app.schemas import OCRResult


def mock_transcriber(image_paths):
    """
    Test the pipeline without calling an external LLM.
    This is NOT a real OCR prediction.
    """
    return OCRResult(
        verbatim="[MOCK OUTPUT]",
        adult_readable="[MOCK OUTPUT]",
        description="Mock response for pipeline testing",
        uncertain_spans=[],
        notes=["No LLM API was called"],
        needs_review=True,
    )


def main():
    parser = argparse.ArgumentParser(
        description="Run handwriting OCR evaluation pipeline"
    )

    parser.add_argument("--manifest", required=True)
    parser.add_argument("--processed-dir", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--dataset-version", required=True)

    parser.add_argument(
        "--mode",
        choices=["validate", "mock", "live"],
        default="validate",
    )

    parser.add_argument("--limit", type=int, default=5)
    parser.add_argument("--model", default=None)
    parser.add_argument(
        "--approved-external-processing",
        action="store_true",
        help="Confirm external API processing is authorized",
    )

    args = parser.parse_args()

    if args.limit < 1:
        parser.error("--limit must be at least 1")

    # Validate data and resolve paths
    samples = load_manifest(
        manifest_path=args.manifest,
        output_dir=args.processed_dir,
    )

    samples = samples[:args.limit]

    print(f"Loaded {len(samples)} samples")

    if not samples:
        raise ValueError("No valid samples found")

    # Validate-only mode: no OCR or result export
    if args.mode == "validate":
        print("Manifest validation successful!")
        return

    if args.mode == "mock":
        transcriber = mock_transcriber
        model_version = "mock"
        experiment_type = "offline_mock"

    else:
        if not args.approved_external_processing:
            parser.error(
                "Live mode requires explicit approval "
                "for external API processing."
            )

        model_version = args.model or os.getenv(
            "OCR_MODEL", "gpt-4o-mini"
        )

        def transcriber(paths):
            return transcribe_composition(
                paths,
                model=model_version,
            )

        experiment_type = "hosted_llm"

    results, summary = run_experiment(
        samples=samples,
        transcriber=transcriber,
        model_version=model_version,
        prompt_version="ocr_prompt_v1",
        dataset_version=args.dataset_version,
        experiment_type=experiment_type,
    )

    csv_path, json_path = save_experiment(
        results,
        summary,
        args.output,
    )

    print(json.dumps(summary, indent=2))
    print(f"Saved results to: {csv_path}")
    print(f"Saved summary to: {json_path}")


if __name__ == "__main__":
    main()
