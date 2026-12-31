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

It runs on your computer only and uses saved, made-up records. Starting and browsing it calls
neither Gemini nor Meko, and the web page holds no keys or database address. The sign-in is for the demo and has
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

## How we use Meko

Meko is where a lesson is passed from one account to another. **The app itself does not call
Meko.** Separate commands do (`scripts/transfer.py`, `scripts/review_history.py`).

```mermaid
flowchart LR
    A["First account<br/>EchoCase commands"]
    P[("echocase-private-practice<br/>PRIVATE<br/>10 past-case traces<br/>and the D-104 investigation")]
    G{"Policy owner<br/>approves the exact text"}
    S[("echocase-shared-practice<br/>SHARED<br/>the approved lesson only")]
    B["Second account<br/>Viewer, fresh agent"]
    R["Rules decide the action.<br/>Gemini gives an opinion."]
    A -->|saves traces| P
    A -->|drafts a lesson| G
    G -->|publishes| S
    S -->|reads| B
    B --> R
    B -.->|refused| P
```

| Datapack | What we stored there | Second account |
| --- | --- | --- |
| `echocase-private-practice` | Agent conversations for 10 reviewed past cases; the D-104 investigation and its draft note | No access |
| `echocase-shared-practice` | One approved lesson (L-07, version 2) | Can read (Viewer) |
| `echocase-practice` | Old test notes, including one private draft note | Viewer |

**How the second account uses the lesson**

1. It reads the shared notes.
2. It accepts a lesson only if the text is exactly what was approved, and still current. The
   approval register is EchoCase's own database.
3. The rules decide the action and the amount. Gemini only says whether the lesson applies.

**Tested with real Meko, two accounts, made-up data** (31 December 2026)

- Before approval, the private datapack refused the second account. It found no draft and no
  lesson in the other two.
- After publishing, it could read the approved text.
- Order O-104 (keyboard lost): the lesson applied, and a person should review ₹7,999.
- Order O-105 (already refunded): the lesson did not apply, and a second refund was blocked.

**What went wrong first.** A draft conversation saved in `echocase-practice` could be opened by
the second account. We moved drafts to a private datapack and deleted that conversation. See
[decisions](docs/decisions.md).

**Limits**

- Only tested with a pretend Meko: restart during publication, and expired, withdrawn or edited
  lessons.
- The second account's agent ran on the same Mac and checked the same database.
- The D-104 investigation was saved to the private datapack afterwards, from records on this
  computer, not while the agents ran: 5 finished steps and 1 draft note (labelled "not approved",
  as it was then). The second account was refused both the conversation and the note.
- The rule "only approved lessons in the shared datapack" is enforced by our programs, not by Meko.

## Measured results (made-up data)

30 made-up cases, each asked once per setup. The AI alone was asked; in the app the rules decide.

| | No lesson | Too-broad draft | Approved lesson |
| --- | --- | --- | --- |
| Correct decisions | 25 of 30 | 21 of 30 | 23 of 30 |
| Right refusals wrongly reversed | 0 of 10 | 3 of 10 | 0 of 10 |
| Tokens in | 27,271 | 28,111 | 33,241 |
| Tokens out | 2,670 | 2,578 | 3,127 |
| Tokens in total | 29,941 | 30,689 | 36,368 |

**The approved lesson did not improve accuracy.** It scored 23 against 25 with no lesson, and used
about 22% more input tokens. It did better than the too-broad draft. With one try per case, small
differences may be chance. [Full table](docs/measurement.md).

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

There are 224 tests. They use separate test databases, a pretend AI and a pretend Meko. The browser tests need
Google Chrome and are skipped without it.

The fingerprint of a freshly seeded database is `2693eb4b3957a19e`.

Stop the database with `uv run python scripts/local_db.py stop`.

## Licence

[MIT](LICENSE)
