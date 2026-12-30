# Phase 01 results

Last updated: 30 December 2026. The Phase 01 exit test is **met**. Event registration is still to be confirmed.

| # | Step | Result |
| --- | --- | --- |
| 1 | Register for the event | Not confirmed |
| 2 | First commit, private backup | Pass |
| 3 | Practice datapack and API key | Pass: API key works, `echocase-practice` created |
| 4 | Gemini key with billing off | Pass: AI Studio shows "Free tier" |
| 5 | `.env.example` | Pass |
| 6 | Gemini test | Pass: `gemini-3.1-flash-lite`, 33 tokens in, 28 out |
| 7 | Connect to Meko over MCP | Pass: 49 tools listed |
| 8 | Write and read a test note | Pass: one note saved, read back in a fresh run |
| 9 | Inspect a trace, look for export | Pass: trace seen, JSON downloaded from the portal |
| 10 | Sharing and publishing test | Pass: second account (Viewer) saw 0 memories before publishing and the note in Collective Memory after |
| 11 | Record remaining quotas | Pass: see below |

## Quotas on 30 December 2026

| Meko (free tier) | Used | Limit |
| --- | --- | --- |
| Datapacks | 3 | 10 |
| Conversation turns | 0 | 1,000 |
| Memory adds | 1 | 10,000 |
| Memory searches | 0 | 1,000 |
| Knowledge base searches | 0 | 1,000 |
| Knowledge base file storage | 0 B | 100 MB |
| Workbench tokens | 0 | 10 million |

| Gemini 3.1 Flash-Lite (free tier) | Limit |
| --- | --- |
| Requests per minute | 15 |
| Input tokens per minute | 250,000 |
| Requests per day | 500 |

## How to run

```bash
uv run python scripts/phase01/check_gemini.py
uv run python scripts/phase01/check_meko.py tools
uv run python scripts/phase01/check_meko.py write
uv run python scripts/phase01/check_meko.py read
```

## What we learned

- Meko asks for a `conversation_id` even to list or create datapacks.
- Meko's own pages disagree on free limits. The numbers below are from our
  account's Usage page and are the ones to plan with.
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

