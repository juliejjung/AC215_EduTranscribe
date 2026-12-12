"""Synthetic local query benchmark. Never contacts a model or cloud database."""
import argparse
import json
import os
from pathlib import Path
import sys
import tempfile
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src/backend"))
from sqlalchemy import event, insert
from sqlalchemy.engine import Engine
from app import database as db, main
from app.models import submissions


def run(count, query_delay_ms):
    for key in ("DATABASE_URL", "INSTANCE_UNIX_SOCKET", "DB_SCHEMA"):
        os.environ.pop(key, None)
    os.environ["ENABLE_REVIEW_PRIORITY"] = "true"
    main.UPLOAD_DIR = None
    with tempfile.TemporaryDirectory() as tmp:
        db.DB_PATH = Path(tmp) / "synthetic.sqlite"
        db.initialize_database()
        engine = db.get_sqlalchemy_engine()
        with engine.begin() as conn:
            conn.execute(insert(submissions), [dict(record_id=f"synthetic-{i}", ai_status="completed",
                         ai_transcription="I lik dogs", ai_interpretation="I like dogs") for i in range(count)])
        engine.dispose()
        records = [dict(record_id=f"synthetic-{i}", student_id="900001", instrument="PETS",
                        rendered_page_paths='["page.png"]', student_data_match_status="matched")
                   for i in range(count)]
        main.load_manifest = lambda: records
        queries = [0]

        def observe(conn, cursor, statement, parameters, context, executemany):
            if statement.lstrip().upper().startswith("SELECT"):
                queries[0] += 1
                if query_delay_ms:
                    time.sleep(query_delay_ms / 1000)

        event.listen(Engine, "before_cursor_execute", observe)
        try:
            started = time.perf_counter()
            before = [main.to_submission(row) for row in records]
            before_seconds, before_queries = time.perf_counter() - started, queries[0]
            queries[0] = 0
            started = time.perf_counter()
            after = main.list_submissions()
            after_seconds = time.perf_counter() - started
            assert before == after, "List behavior changed"
            return dict(compositions=count, simulated_per_query_delay_ms=query_delay_ms,
                        baseline=dict(seconds=round(before_seconds, 4), queries=before_queries),
                        optimized=dict(seconds=round(after_seconds, 4), queries=queries[0]),
                        identical_responses=True,
                        limitation="Synthetic local database; not deployed browser latency or a 5-second SLA.")
        finally:
            event.remove(Engine, "before_cursor_execute", observe)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--count", type=int, default=1470)
    parser.add_argument("--query-delay-ms", type=float, default=0)
    args = parser.parse_args()
    if args.count < 1 or args.query_delay_ms < 0:
        parser.error("count must be positive and query delay nonnegative")
    print(json.dumps(run(args.count, args.query_delay_ms), indent=2))
