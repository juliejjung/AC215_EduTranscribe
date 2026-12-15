# Migration validation: PostgreSQL and Cloud SQL

The application Alembic chain is:

```text
457801b6bab9 -> 5d679ba79862 -> 8c21d9a40001
             -> b3f1c2d4e5a6 -> d4e5f6a7b8c9
```

Use `uv run --frozen --group dev alembic heads` from `src/backend` to resolve
the actual head after later migrations. Do not stamp an unversioned database
without first matching its real schema. Runtime `create_all()` and a working
application are not proof that an Alembic migration was tested.

## Automated test

`tests/integration/test_postgres_migrations.py` upgrades a fresh schema and two
versioned historical schemas, preserves synthetic teacher reviews, checks the
actual Alembic head, repeats the upgrade, and exercises new review/chat storage.
It creates and removes only uniquely named `ms5mig_*` schemas. It requires a
dedicated PostgreSQL database whose name ends in `_test`; it never targets the
application's default database implicitly.

CI runs this against an ephemeral PostgreSQL 16 service. A passing local/CI
PostgreSQL result does **not** establish real Cloud SQL validation.

## Cloud SQL operator steps (still require execution)

1. Provision/select a dedicated empty Cloud SQL test database, with a name
   ending in `_test`, and an identity allowed to create/drop schemas there.
   Use the project's authenticated Cloud SQL Auth Proxy or approved private
   connectivity. The runtime's recorded application instance is
   `sturdy-sentry-513821-e4:us-east1:ac215-postgres`; confirm the intended test
   target rather than using its application database `ac215_db`.
2. Configure `TEST_DATABASE_URL` privately for that **test** database. Do not
   paste credentials into a command history, screenshots, or committed files.
3. In `src/backend`, run:

   ```bash
   uv run --frozen --group dev python -m pytest \
     ../../tests/integration/test_postgres_migrations.py \
     --junitxml=../../artifacts/cloud-sql-migrations-junit.xml -v
   ```

4. Save the code commit, Cloud SQL instance/database identity (no credentials),
   proxy/connectivity version, and the test output/JUnit report. Confirm **three
   passed**, not three skipped. Review the evidence before publishing it.
5. Add a link to that reviewed evidence in the MS5 evidence index.

## Result (December 15, 2026)

Run on instance `ac215-postgres`, dedicated database `ac215_migration_test`,
through the Cloud SQL Auth Proxy: **3 passed, 0 failed, 0 skipped** (19.75 s).
See the [log, JUnit report and summary](../final-evidence/database/README.md).

The test uses synthetic records and makes no OCR/model requests. Its teardown
removes its disposable schemas; it never downgrades or drops existing app data.
