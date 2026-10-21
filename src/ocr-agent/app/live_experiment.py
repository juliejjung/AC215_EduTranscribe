"""AC215: Live, privacy-aware OCR experiment with per-request API usage.

Defaults to one synthetic test image. Real student images require an explicit
external-processing approval flag and a restricted output directory.

Run from src/ocr-agent:
    uv run python -m app.live_experiment --mode synthetic
"""

import argparse
import json
import os
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path
from statistics import mean

from dotenv import load_dotenv
from openai import OpenAI, OpenAIError
from PIL import Image, ImageDraw, ImageFont

from app.evaluate import evaluate_transcription
from app.manifest_adapter import load_manifest
from app.ocr_agent import image_to_data_url
from app.prompts import SYSTEM_PROMPT, build_user_prompt
from app.schemas import OCRResult

# Official GPT-4o mini token prices in USD per 1 million tokens, as checked 2026-10-20.
# Adjust only after checking the official pricing page; invoice costs may differ.
PRICES = {
    "gpt-4o-mini": {"input": 0.15, "cached_input": 0.075, "output": 0.60},
    "gpt-4o-mini-2024-07-18": {"input": 0.15, "cached_input": 0.075, "output": 0.60},
}

SYNTHETIC_REFERENCE = "I lik my dog.\nHe is happi."


def estimate_cost_usd(model: str, input_tokens: int, output_tokens: int, cached_tokens: int = 0):
    """Return a rough USD estimate; None when pricing for the model is unknown."""
    price = PRICES.get(model)
    if price is None:
        return None
    cached = max(0, min(cached_tokens, input_tokens))
    uncached = input_tokens - cached
    return round(
        (uncached * price["input"] + cached * price["cached_input"]
         + output_tokens * price["output"]) / 1_000_000, 8
    )


def extract_usage(response, fallback_model: str):
    """Extract actual API token counts, without including image/text content."""
    usage = getattr(response, "usage", None)
    model = getattr(response, "model", None) or fallback_model
    if usage is None:
        return {
            "model": model, "usage_available": False,
            "input_tokens": None, "cached_input_tokens": None,
            "output_tokens": None, "total_tokens": None,
            "estimated_cost_usd": None,
        }
    input_tokens = int(getattr(usage, "input_tokens", 0) or 0)
    output_tokens = int(getattr(usage, "output_tokens", 0) or 0)
    total_tokens = int(getattr(usage, "total_tokens", input_tokens + output_tokens) or 0)
    details = getattr(usage, "input_tokens_details", None)
    cached_tokens = int(getattr(details, "cached_tokens", 0) or 0)
    return {
        "model": model,
        "usage_available": True,
        "input_tokens": input_tokens,
        "cached_input_tokens": cached_tokens,
        "output_tokens": output_tokens,
        "total_tokens": total_tokens,
        "estimated_cost_usd": estimate_cost_usd(model, input_tokens, output_tokens, cached_tokens),
    }


def create_synthetic_image(path: Path) -> Path:
    """Make a clearly synthetic, non-student image with invented spelling."""
    path.parent.mkdir(parents=True, exist_ok=True)
    image = Image.new("RGB", (1000, 380), "white")
    draw = ImageDraw.Draw(image)
    font = None
    candidates = [
        "/System/Library/Fonts/Supplemental/Arial.ttf",  # macOS
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",  # Linux
    ]
    for candidate in candidates:
        try:
            font = ImageFont.truetype(candidate, size=46)
            break
        except OSError:
            continue
    if font is None:
        font = ImageFont.load_default()
    draw.text((60, 95), "I lik my dog.", fill="black", font=font)
    draw.text((60, 195), "He is happi.", fill="black", font=font)
    image.save(path, format="PNG")
    return path


def run_ocr(client, image_paths: list[Path], model: str):
    """Use the same OCR prompt/schema as the existing agent, returning usage."""
    content = [{"type": "input_text", "text": build_user_prompt()}]
    content.extend(
        {"type": "input_image", "image_url": image_to_data_url(str(path))}
        for path in image_paths
    )
    start = time.perf_counter()
    response = client.responses.parse(
        model=model,
        instructions=SYSTEM_PROMPT,
        input=[{"role": "user", "content": content}],
        text_format=OCRResult,
        store=False,
        max_output_tokens=3000,
    )
    elapsed = round(time.perf_counter() - start, 3)
    prediction = response.output_parsed
    if prediction is None:
        raise ValueError("The model did not return a structured OCR result")
    return prediction, extract_usage(response, model), elapsed


def parser():
    p = argparse.ArgumentParser(description="Live OCR probe with token/cost tracking")
    p.add_argument("--mode", choices=["synthetic", "real"], default="synthetic")
    p.add_argument("--model", default=os.getenv("OCR_MODEL", "gpt-4o-mini"))
    p.add_argument("--manifest", help="For real mode: the Data Processor manifest CSV")
    p.add_argument("--processed-dir", help="For real mode: preprocessing output root")
    p.add_argument("--approved-external-processing", action="store_true",
                   help="Explicitly confirm authorized transmission to OpenAI API")
    p.add_argument("--limit", type=int, default=1, help="Real mode: max 1-10 compositions")
    p.add_argument("--output", help="Output directory. Real mode requires approved location outside Git repo")
    p.add_argument("--max-estimated-usd", type=float, default=0.10,
                   help="Soft estimated cost limit checked between requests; not a billing cap")
    return p


def validate_config(args):
    if args.model not in PRICES:
        raise SystemExit("Unknown model pricing. Use gpt-4o-mini or update PRICES after checking rates.")
    if args.max_estimated_usd <= 0:
        raise SystemExit("--max-estimated-usd must be positive")
    if args.mode == "real":
        if not args.approved_external_processing:
            raise SystemExit("Real student images require explicit approval for this OpenAI endpoint. Refusing API call.")
        if not args.manifest or not args.processed_dir or not args.output:
            raise SystemExit("Real mode requires --manifest, --processed-dir and --output")
        if not 1 <= args.limit <= 10:
            raise SystemExit("Real mode --limit must be 1..10")
        repo_root = Path(__file__).resolve().parents[3]
        output_dir = Path(args.output).expanduser().resolve()
        if output_dir == repo_root or output_dir.is_relative_to(repo_root):
            raise SystemExit("Real-data experiment output must be outside the Git repository")
    return True


def main(argv=None):
    args = parser().parse_args(argv)
    validate_config(args)
    env_path = Path(__file__).resolve().parents[1] / ".env"
    load_dotenv(env_path, override=True)
    output_dir = Path(args.output).expanduser().resolve() if args.output else (Path.cwd() / "outputs/live_probe")
    output_dir.mkdir(parents=True, exist_ok=True)

    if args.mode == "synthetic":
        temp = tempfile.TemporaryDirectory(prefix="ac215_ocr_synthetic_")
        cases = [(0, [create_synthetic_image(Path(temp.name) / "test.png")], SYNTHETIC_REFERENCE)]
    else:
        temp = None
        samples = load_manifest(str(args.manifest), str(args.processed_dir))
        cases = [(i, list(s.image_paths), s.verbatim_text) for i, s in enumerate(samples[:args.limit])]
        if not cases:
            raise SystemExit("No evaluation-ready matched samples were found")

    total_cost = 0.0
    successful = 0
    failed = 0
    cer_values, wer_values, latencies = [], [], []
    input_total = output_total = cached_total = 0
    usage_log = output_dir / "api_usage.jsonl"
    try:
        client = OpenAI(max_retries=0, timeout=75.0)
        with usage_log.open("a", encoding="utf-8") as log:
            for i, paths, reference in cases:
                if total_cost >= args.max_estimated_usd:
                    print("Soft estimated spending threshold reached; stopping BEFORE next request.")
                    break
                timestamp = datetime.now(timezone.utc).isoformat()
                try:
                    prediction, usage, latency = run_ocr(client, paths, args.model)
                except (OpenAIError, ValueError, OSError) as exc:
                    failed += 1
                    log.write(json.dumps({
                        "timestamp_utc": timestamp, "case_number": i + 1,
                        "status": "failed", "error_type": type(exc).__name__,
                        "usage_available": False,
                    }) + "\n")
                    print(f"Case {i + 1}: FAILED ({type(exc).__name__}); check API access/model/settings")
                    continue

                successful += 1
                latencies.append(latency)
                if usage["usage_available"]:
                    input_total += usage["input_tokens"]
                    cached_total += usage["cached_input_tokens"]
                    output_total += usage["output_tokens"]
                if usage["estimated_cost_usd"] is not None:
                    total_cost += usage["estimated_cost_usd"]
                metrics = evaluate_transcription(reference, prediction.verbatim) if reference else None
                if metrics:
                    cer_values.append(metrics["cer"])
                    wer_values.append(metrics["wer"])
                safe_record = {
                    "timestamp_utc": timestamp,
                    "case_number": i + 1,
                    "status": "success",
                    "page_count": len(paths),
                    "latency_seconds": latency,
                    **usage,
                    "cer": metrics["cer"] if metrics else None,
                    "wer": metrics["wer"] if metrics else None,
                }
                log.write(json.dumps(safe_record, ensure_ascii=False) + "\n")
                print(f"Case {i + 1}: success | input={usage['input_tokens']} | "
                      f"output={usage['output_tokens']} | latency={latency}s | "
                      f"estimated USD={usage['estimated_cost_usd']}")
                if args.mode == "synthetic":
                    print("Verbatim:", prediction.verbatim)
                    print("Adult-readable:", prediction.adult_readable)
                    print("CER:", metrics["cer"] if metrics else None,
                          "WER:", metrics["wer"] if metrics else None)

        summary = {
            "experiment_type": "synthetic_live_probe" if args.mode == "synthetic" else "approved_real_llm_ocr",
            "model": args.model,
            "prompt_version": "ocr_prompt_v1",
            "timestamp_utc": datetime.now(timezone.utc).isoformat(),
            "num_attempted": successful + failed,
            "num_success": successful,
            "num_failed": failed,
            "mean_cer": round(mean(cer_values), 4) if cer_values else None,
            "mean_wer": round(mean(wer_values), 4) if wer_values else None,
            "mean_latency_seconds": round(mean(latencies), 3) if latencies else None,
            "input_tokens": input_total,
            "cached_input_tokens": cached_total,
            "output_tokens": output_total,
            "estimated_cost_usd": round(total_cost, 8),
            "pricing_note": "Soft estimate from response token usage; not an invoice or hard spending cap.",
        }
        (output_dir / "experiment_summary.json").write_text(
            json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8"
        )
        print("\n=== EXPERIMENT SUMMARY (no student text) ===")
        print(json.dumps(summary, indent=2, ensure_ascii=False))
        print("Usage saved to:", usage_log)
        print("Summary saved to:", output_dir / "experiment_summary.json")
    finally:
        if temp is not None:
            temp.cleanup()


if __name__ == "__main__":
    main()
