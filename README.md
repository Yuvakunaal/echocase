# EchoCase

One customer proves a refund denial was wrong. EchoCase helps a support team find
other customers affected by the same mistake. All data is made up. No money moves.

**Status:** under construction. The specification is in [docs/EchoCase.md](docs/EchoCase.md).

## Start the app

You need [uv](https://docs.astral.sh/uv/), PostgreSQL 14 or newer, and Node with
[pnpm](https://pnpm.io/). The first time, also run `cp -n .env.example .env`.

```bash
uv run python scripts/start.py
```

Then open <http://127.0.0.1:8000> and choose **Support reviewer**. Press Ctrl+C to stop.

It runs on your computer only and uses saved, made-up records. It calls neither Gemini nor
Meko, and the web page holds no keys or database address. The sign-in is for the demo and has
no password. A decision, once recorded, cannot be edited.

## Set up the database

You need [uv](https://docs.astral.sh/uv/) and PostgreSQL 14 or newer
(`initdb` and `pg_ctl` on your PATH). Tested on macOS with PostgreSQL 14.

```bash
cp -n .env.example .env
uv sync
uv run python scripts/local_db.py start
uv run alembic upgrade head
uv run python db/seed.py
uv run python db/fingerprint.py
```

Run the tests (they use the separate `echocase_test` database, built first):

```bash
DATABASE_URL="postgresql://echocase@127.0.0.1:55432/echocase_test?sslmode=disable" \
  sh -c 'uv run alembic upgrade head && uv run python db/seed.py'
uv run pytest
```


The fingerprint of a freshly seeded database is `2693eb4b3957a19e`.

Stop the database with `uv run python scripts/local_db.py stop`.
