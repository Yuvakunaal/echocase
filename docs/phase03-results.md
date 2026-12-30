# Phase 03 results

Last updated: 30 December 2026. Phase 03 is **complete**. 45 tests pass. No AI,
Meko or Gemini calls are used by the rules.

## Seeded orders

| Order | Decision | Amount | Rule | Why |
| --- | --- | --- | --- | --- |
| O-104 | RECOMMEND_REVIEW | ₹7,999 | 7 | Carrier confirmed the keyboard lost, nothing refunded |
| O-105 | BLOCK_DUPLICATE | ₹0 | 4 | ₹7,999 already refunded |
| O-106 | REQUEST_EVIDENCE | ₹0 | 5 | Keyboard has only an in-transit scan |

## Minimum decision suite

| Case | Status |
| --- | --- |
| T01 to T06, T09 to T11 | Pass at rule level |
| T07 | Pass: request evidence, flagged as a conflict |
| T08 | Pass at rule level; opening the new review is Phase 06 |
| T12 | Waits for Phase 04, when an agent reads ticket text |

The suite also asks for a captured trace and a reviewer report per case. Those
wait for Phases 04 to 06.

## Owner decisions on unclear points (30 December 2026)

1. T07: the action is request evidence, with a conflict flag.
2. Split units: recommend the lost units, never more than lost or claimed.
3. Split line with an earlier refund that may be for another unit: hold.

## Interpretations made while building

- Every stored carrier event counts as trusted. Ticket text never enters that table.
- "Delivered" and "lost" for the same parcel is a conflict. "In transit" followed
  by either is normal progress.
- A negative balance is held under rule 3 (reconciliation).

## Known limits

- Refunds and replacements store only their current status, so "what was known
  on the original date" cannot see an earlier status of the same record.
- There is no chargeback table yet; the rule is tested in code only.
- A loaded case claims the whole line; there is no separate claimed quantity.
