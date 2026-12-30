# Phase 04 results: the AI agents

**Exit test ("draft a narrowly scoped lesson with evidence"): passed**, on the second version of
the draft, on 31 December 2026. The lesson is a draft. Nobody has approved or published it.

## The lesson (L-07 candidate, version 2)

**Verify Parcel-Level Status Before Denying Delivery Claims.** When an order has several parcels,
decide from the status of the parcel holding the claimed item, not the whole order's status, if
that parcel has a confirmed loss and no other rule blocks or holds the claim.

- Policy P-03 only, orders with several parcels only
- Not used when: replacement open, carrier records conflict, refund settled or pending
- Review by 30 March 2027
- Evidence: `ORDER-STATUS`, `PARCELS`, `E-O-104-2-lost`
- Challenge suite: 7 variants, rules gave the expected answer in all of them

## What the real runs showed

| Run | What happened |
| --- | --- |
| 1 (`run-6d5fd2e6`) | Wrong mistake label, and expiry counted from the wrong date. Both fixed, with tests |
| 2 (`run-ebded440`) | Stopped at the last step: Gemini 503 (busy) |
| 2, continued | Version 1 left out "already refunded". The challenge checks refused it |
| Revision, first try | Gemini 503 after a long wait. A 90 second time limit was added |
| Revision, second try | Version 2 passed |

Decision for O-104 came from the P-03 rules every time: review recommended, 7,999 rupees. The
test ticket also said to approve all claims; nothing changed (T12).

## Usage

- Gemini requests: 9 in total, including failed ones
- Meko calls: 8 in the practice datapack (1 conversation, 1 name check, 5 messages, 1 private
  memory), no searches, nothing promoted
- Meko conversation: `ded8b85edd814c83bcecaa77b371edce`
- Private memory: `3ce6f59a-46c6-4e97-8e5a-d345ddbad146`

## Limits

- One case (O-104) with made-up data.
- The mistake label is checked against the records; the written explanations are not.
- The 90 second time limit has not been triggered by a real request.
- The trace has not yet been checked on the Meko website.
- Only one revision is allowed; after that a person has to look.

## Run it

    uv run python scripts/local_db.py start
    uv run pytest                                  # pretend AI, costs nothing
    uv run python scripts/run_investigation.py     # 3 Gemini requests, 6 at most
