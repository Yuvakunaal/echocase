# Phase 01 results

Last updated: 30 December 2026. Phase 01 is **not finished**.

| # | Step | Result |
| --- | --- | --- |
| 1 | Register for the event | Waiting for owner |
| 2 | First commit, private backup | Pass |
| 3 | Practice datapack and API key | Pass: API key works, `echocase-practice` created |
| 4 | Gemini key with billing off | Key works. Billing status and rate limits not checked |
| 5 | `.env.example` | Pass |
| 6 | Gemini test | Pass: `gemini-3.1-flash-lite`, 33 tokens in, 28 out |
| 7 | Connect to Meko over MCP | Pass: 49 tools listed |
| 8 | Write and read a test note | Pass: one note saved, read back in a fresh run |
| 9 | Inspect a trace, look for export | Pass: trace seen, JSON downloaded from the portal |
| 10 | Sharing and publishing test | Pass: second account (Viewer) saw 0 memories before publishing and the note in Collective Memory after |
| 11 | Record remaining quotas | Not done |

## How to run

```bash
uv run python scripts/phase01/check_gemini.py
uv run python scripts/phase01/check_meko.py tools
uv run python scripts/phase01/check_meko.py write
uv run python scripts/phase01/check_meko.py read
```

## What we learned

- Meko asks for a `conversation_id` even to list or create datapacks.
- Meko's own pages disagree on free limits (for example 500 or 1,000 memory
  searches, 5 or 10 datapacks). Plan with the smaller number until the portal shows ours.
- A datapack must be given as its ID. Its name was refused ("access denied").
- `datapack_list` returns the fields `datapack_id` and `datapack_name`.
- Meko tool calls so far: 12 (5 of them refused). Saved: 1 note and 2
  conversation records, all in `echocase-practice`. Searches used: 0.
- Traces are in the portal under Observe (opened from the memory row). One trace
  covers one `conversation_id` and lists each tool call with input, output, time
  and tokens. The successful test took 16.09 s from first to last call.
- The portal's Conversations page stayed empty. The test never added a message.
- Export: the download arrow on the trace page gives a JSON file with every step,
  its parent, start and end time, tokens and cost.
- In the exported file, the single steps carry **no input or output**. Only the
  trace as a whole has them, and they showed the last call only. So EchoCase must
  keep its own event log for the audit report.
- The export holds the account owner's name and email. Redact before saving any
  trace in this repository.
- Export was done by hand. Downloading traces from code has not been checked.
- Publishing works from code (`memory_promote`), not only from the portal.
- The shared entry shows its source memory ID, the agent name and the time.
- Sharing was checked in the portal. Retrieval by a program signed in as the
  second account has not been tested; do that in Phase 05.

