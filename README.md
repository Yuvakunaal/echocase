# EchoCase

One customer proves a refund denial was wrong. EchoCase helps a support team find
other customers affected by the same mistake. All data is made up. No money moves.

Read [how it works](docs/how-it-works.md), the [known limits](docs/limits.md), an
[example report](docs/reports/H02.md), the
[measured results](docs/measurement.md) and the [specification](docs/EchoCase.md).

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

## What you can do in the app

| Screen | What it shows |
| --- | --- |
| Appeals | A refused refund, parcel by parcel. A support reviewer approves or rejects it. |
| Replay | 36 old made-up refusals, checked with what was known then and with today's records. |
| Impact | The counts, a chart with its table, and the cases as a picture. |
| Lesson | What was learned, its limits and tricky examples. Only the lesson owner can approve. |
| Audit reports | Ten written records, to print (or save as PDF) or download as JSON. |

On case D-104, **Run investigation** starts a new AI run. It asks first, then uses 3 Gemini
requests (6 at most) and needs `GEMINI_API_KEY` in `.env`. The result is a new draft only.

Press Cmd+K (Ctrl+K) to search. Publishing a lesson is not done from the app.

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

## Run the tests

```bash
uv run python scripts/test.py
```

It uses separate test databases, a pretend AI and a pretend Meko. The browser tests need
Google Chrome and are skipped without it.

The fingerprint of a freshly seeded database is `2693eb4b3957a19e`.

Stop the database with `uv run python scripts/local_db.py stop`.

## Licence

[MIT](LICENSE)
