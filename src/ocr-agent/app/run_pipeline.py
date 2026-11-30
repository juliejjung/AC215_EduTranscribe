
import argparse
import hashlib
import json
import os
from pathlib import Path

from app.manifest_adapter import load_manifest
from app.ocr_agent import transcribe_composition, transcribe_service_composition
from app.prompts import SYSTEM_PROMPT, build_user_prompt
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
    parser.add_argument("--ignore-case", action="store_true")
    parser.add_argument("--ignore-punctuation", action="store_true")
    parser.add_argument("--prompt-version", default=None)
    parser.add_argument(
        "--system-prompt-file",
        help="Use a candidate system prompt for direct model calls",
    )
    parser.add_argument(
        "--checkpoint-namespace",
        help="Reuse the inference cache when extending an existing evaluation set",
    )
    parser.add_argument(
        "--ocr-service-url",
        help="Use an existing private OCR API with gcloud authentication",
    )
    parser.add_argument(
        "--approved-external-processing",
        action="store_true",
        help="Confirm external API processing is authorized",
    )

    args = parser.parse_args()

    if args.limit < 1:
        parser.error("--limit must be at least 1")
    if args.system_prompt_file and args.ocr_service_url:
        parser.error("A custom system prompt requires direct model calls; the remote API accepts images and context")
    if args.mode == "live" and args.ocr_service_url:
        if not args.model or not args.prompt_version:
            parser.error("A remote OCR service requires --model and --prompt-version metadata")

    system_prompt = SYSTEM_PROMPT
    if args.system_prompt_file:
        system_prompt = Path(args.system_prompt_file).read_text(encoding="utf-8")
        if not system_prompt.strip():
            parser.error("The system prompt file is empty")

    prompt_version = args.prompt_version or hashlib.sha256(
        (system_prompt + "\n" + build_user_prompt()).encode("utf-8")
    ).hexdigest()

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
            if args.ocr_service_url:
                return transcribe_service_composition(paths, args.ocr_service_url)
            return transcribe_composition(
                paths,
                model=model_version,
                system_prompt=system_prompt,
            )

        experiment_type = "hosted_ocr_service" if args.ocr_service_url else "hosted_llm"

    results, summary = run_experiment(
        samples=samples,
        transcriber=transcriber,
        model_version=model_version,
        prompt_version=prompt_version,
        dataset_version=args.dataset_version,
        experiment_type=experiment_type,
        ignore_case=args.ignore_case,
        checkpoint_dir=Path(args.output) / "checkpoints",
        inference_endpoint=args.ocr_service_url,
        ignore_punctuation=args.ignore_punctuation,
        checkpoint_namespace=args.checkpoint_namespace,
    )

    summary["inference_endpoint"] = args.ocr_service_url
    summary["model_version_source"] = (
        "caller_supplied_service_configuration" if args.ocr_service_url else "request"
    )
    summary["manifest_sha256"] = hashlib.sha256(
        Path(args.manifest).read_bytes()
    ).hexdigest()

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
