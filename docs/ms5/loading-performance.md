# Dashboard loading performance

Base: `integration/full-pipeline`, commit `755f962cf30a2d39a7839724640589b1d52e3651`.

## Changes

- `/submissions` previously called the state and priority getters once per
  composition: 2,940 SELECT queries for 1,470 rows with priority enabled.
  It now reads state and the current completed OCR run in batches of 500,
  using three SELECT queries on one connection. Missing records remain pending.
  The response schema, ordering, teacher edits, and priority checks are unchanged.
- The existing frontend client is browser-session scoped. A 15-second list cache
  avoids fetching the entire list again for search, pagination, row selection,
  and returning to the dashboard. Writes invalidate it before the request;
  errors are not cached. Other teachers' changes may take up to 15 seconds to
  appear on the next rerun. **Refresh list** bypasses the cache immediately.
- Dashboard and Processed Documents show loading indicators.
- Processed Documents now uses the same authenticated client and canonical
  audience as Dashboard, instead of unauthenticated `requests.get/post` calls.
  This covers its list, image and OCR requests. Backend access remains private.
- Backend list logs report count, manifest, database, serialization, and total
  duration, without student IDs/text or credentials.

## Validation

Backend: 99 tests passed. Frontend: 103 tests passed. Ruff 0.8.0 and diff
whitespace checks passed. Includes a 1,470-row SQL-count regression, list/detail
parity with teacher changes and OCR history, cache expiration/session isolation/
write invalidation, and authenticated document requests.

`loading_benchmark.json` records a **synthetic local** SQLite benchmark:

| Path | SELECTs | Time |
|---|---:|---:|
| Previous per-record implementation | 2,940 | 35.8628 s |
| Batched implementation | 3 | 0.0514 s |

Each SELECT was deliberately delayed by 10 ms to simulate database round-trip
cost. All 1,470 response objects were identical. These numbers do not measure
Cloud Run, HTTP transfer, browser rendering, or actual Cloud SQL latency.

Reproduce in the backend development environment from the repository root:

```sh
python scripts/benchmark_submission_loading.py --query-delay-ms 10
```

This uses only a temporary synthetic database and makes no cloud/model requests.

## Deployment acceptance (still required)

Deploy the backend and frontend from the same reviewed revision to **test**.
Do not move production traffic until test validation passes. No schema migration
or model change is needed for this patch.

The target is a usable Dashboard or existing review within 5 seconds. Measure
first access separately from warm accesses. For at least 20 warm visits, record
median, p95, errors, response sizes, and backend stage timings. Also check several
concurrent visitors; a fast synthetic test does not establish a production SLA.

Verify:
1. Dashboard shows all 1,470 samples and preserves filters/queue navigation.
2. Search/pagination/return within 15 seconds reuses the session list.
3. Save a synthetic review or run mock OCR, return immediately, and see updated
   status; an upload appears immediately. A second browser can refresh explicitly.
4. Processed Documents lists documents and loads images without 403; any OCR
   button follows the existing authorization and feature-flag policy.
5. On backend failure, show an actionable error rather than silently serving an
   expired list. No student text, IDs, auth headers or tokens appear in timing logs.

If the five-second target still fails, use stage timings to investigate manifest
mount I/O, Cloud SQL connection setup, payload size, cold starts, and image reads.
Further options include server-side pagination, measured manifest caching, image
caching, and deployment capacity changes. None has been silently enabled here.
