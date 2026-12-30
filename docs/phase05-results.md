# Phase 05 results: approval and transfer

**Exit test ("show pre-approval isolation and post-approval retrieval"): passed** on
31 December 2026, after the fix described in [decisions.md](decisions.md).

## What happened with the real services

| Step | Result |
| --- | --- |
| First visibility check | The second account could open the Phase 04 draft conversation. Stopped |
| Fix | Drafts moved to `echocase-private-practice`; that conversation was deleted |
| Second check | Draft seen nowhere by the second account (details below) |
| Approval | L-07 version 2, check code `9a131c09607a`, approved by the project owner |
| Publication | Exactly the approved text, to `echocase-shared-practice`; read back by the second account |
| Fresh agent, O-104 (keyboard lost) | Lesson applies; rules say review recommended, 7,999 rupees |
| Fresh agent, O-105 (already refunded) | Lesson excluded; rules block a second refund, 0 rupees |

In both orders the AI's view of whether the lesson applies matched the program's.

## Visibility check before approval, second account

| Datapack | List and search | Draft note and conversation by ID |
| --- | --- | --- |
| `echocase-private-practice` | Refused: no access | Refused: no access |
| `echocase-practice` | Nothing found | Refused: not found |
| `echocase-shared-practice` | Nothing found | Refused: not found |

The first account, running the same tries in `echocase-practice`, found the private draft note by
list, search and ID. Conversation lists show titles only, so they are weak evidence by themselves.

## Tested only with a pretend Meko

- Restart between approval and publication gives one approval and one published lesson
- Publication stays "pending" until the second account can read the text
- Nothing is published if Meko stores different text
- Unapproved, rejected, withdrawn, expired or edited lessons are ignored

## Usage

- Gemini requests: 2
- Meko calls: 57, including the failed run, the diagnosis, two visibility checks and the deletion

## Limits

- One lesson and two made-up orders.
- "Approved" is recorded in EchoCase's own database. The second account's agent was run on the
  same Mac and checks that database, so another team would need the same register.
- The second account still has Viewer access to `echocase-practice`, which holds old test notes.
