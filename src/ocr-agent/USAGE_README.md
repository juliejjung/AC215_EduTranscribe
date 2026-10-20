# AC215 Live OCR Experiment & API Usage Monitoring

Put `app/live_experiment.py` into `src/ocr-agent/app/` and `tests/test_live_experiment.py` into `src/ocr-agent/tests/`. Do not overwrite existing files. The new code reuses your current `OCRResult`, OCR prompt, image encoder, CER/WER evaluator, and manifest adapter.

## Step 1: Offline tests

```bash
cd src/ocr-agent
uv run python -m pytest tests/test_live_experiment.py -v
```

## Step 2: One real OpenAI request on a synthetic image

Check `src/ocr-agent/.env` contains `OPENAI_API_KEY=...` and `OCR_MODEL=gpt-4o-mini`. **Never commit `.env`.**

```bash
uv run python -m app.live_experiment --mode synthetic --max-estimated-usd 0.10
```

Writes only usage/metric metadata to ignored `outputs/live_probe/api_usage.jsonl` and `outputs/live_probe/experiment_summary.json`. Prints the synthetic prompt's transcription for sanity checking. Uses a single real GPT-4o-mini Responses API call; **tokens cost money**. `store=False`.

## Step 3: View usage

```bash
cat outputs/live_probe/experiment_summary.json
cat outputs/live_probe/api_usage.jsonl
```

Open https://platform.openai.com/usage for official project usage and costs. Depending on the course account's role, you may not have permission to see the project dashboard.

## Step 4: Real data (ONLY with explicit approval for the specific API provider)

Run only if your professor/data owner confirms that these restricted student PNGs and transcriptions may be sent to the **OpenAI API**. API-key availability is not authorization.

Use your actual approved external path, not a folder inside Git:

```bash
DATA_DIR="$HOME/Library/CloudStorage/GoogleDrive-yuhan_luo@brown.edu/My Drive/AC215_preprocessed_output"

uv run python -m app.live_experiment \
  --mode real \
  --approved-external-processing \
  --manifest "$DATA_DIR/reports/agent_input_manifest.csv" \
  --processed-dir "$DATA_DIR" \
  --output "/AN_APPROVED_RESTRICTED_LOCATION/ac215_live_ocr_results" \
  --limit 1 \
  --max-estimated-usd 0.10
```

Before using a real path, also confirm that local outputs in that location are permitted by the data agreement and can be read reliably (Drive file streaming may cause `Errno 5`).

The script uses matched records only, never sends reference transcriptions to the LLM, computes reference-vs-verbatim CER/WER locally, and writes only aggregate metrics plus metadata-only per-request logs. `--limit` is capped at 10. The cost threshold is **soft**, checked between calls, not a hard spending limit.

## For MS2

- Synthetic test: one actual model call, structured OCR, usage tokens and estimated USD.
- Real CER/WER: report **only** if approved real data experiments were run.
- Mock CER/WER: implementation-only, NOT model quality.
- Local mock FastAPI and SQLite integration: already tested separately.
- Reconcile invoices with the official API Usage Dashboard; local estimates can differ.
- The tool does **not** change your OCR service from mock mode to live mode. This is intentional for safe, independently controlled experiments.

Price reference (checked Oct 20, 2026): https://platform.openai.com/docs/models/gpt-4o-mini — $0.15/M input, $0.075/M cached input, $0.60/M output tokens. If pricing changes, update the constants.
