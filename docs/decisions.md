# Decisions

## 31 December 2026: drafts and shared lessons live in different datapacks

**What happened.** Phase 04 saved the agents' conversation in `echocase-practice`, which the
second account could read as a Viewer. On 31 December the second account opened that
conversation by its ID and saw the draft lesson. Nothing had been approved or published.

**What Meko does.** A private note was not readable by the second account, but a conversation in
the same datapack was. The agent name on a conversation does not protect it: the refusal for a
wrong name states the right one.

**Decision (project owner).**

| Datapack | Holds | Second account |
| --- | --- | --- |
| `echocase-practice` | Drafts, agent conversations, traces | No access |
| `echocase-shared-practice` | Approved lessons only | Viewer |

**How it is enforced.** For the shared datapack the program allows reading, adding the exact
text of an approved, current lesson, and promoting that note. Every other write is refused
before it is sent, and no conversation is created there. Tests: `tests/test_shared_datapack.py`.

**Limits.** This guards EchoCase's own programs, not someone writing through Meko's website or
another tool. Meko may keep its own activity record of calls made against a datapack.
