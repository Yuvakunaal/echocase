# Phase 06 results: replay and audit

**Exit test ("resume an interrupted batch without duplicate rows"): passed** on the real local
database: stopped after 17 of 36, continued with the other 19, a third run did nothing.

**All data here is MADE UP.** The counts show the system works, not how often real shops err.

## Review of the made-up history

| Measure | Count |
| --- | --- |
| Cases in the answer key | 40 |
| Refusals searched (this shop only) | 39 |
| Counted in the review | 34 |
| Mistakes / correct refusals / unclear | 12 / 12 / 10 |
| Marked "needs a person to check" | 8 |
| New reviews to open | 13 |
| Amount waiting for a person's decision | 84,488 rupees |

No money moved.

**Why 39 and not 40.** H38 belongs to another shop, so the search never reads it. Of the 39,
five are not counted: H35 (refused for a different reason), H36 (damaged item), H37 (one
parcel), H39 (second record of H01) and H40 (approved, so not a refusal). H35 and H37 still get
a "needs a person" note.

The answer key was committed before the reviewer and was not changed. It was written by the
same author as the code; the project owner checked five cases.

## Real run

Ten cases, 10 Gemini requests, traces in [traces/](traces/) and reports in [reports/](reports/).

**The AI's wording was not reliable.** In 4 of 10 drafts (H14, H25, H28, H37) it passed the
evidence and figure checks but said things the rules do not: unclear refusals were called
incorrect, and one approval step was invented. The reports are now written by the program from
the rule results. The drafts stay in the traces, with a note on the bad ones. The same drafts
are in the private Meko conversations, so do not show those four to anyone as findings.

## Report fixes after the owner read all ten

H03 (refund and its date), H25 (next step), H28 (then against later), H32 (why no policy
version), H37 (clear wording and where to act) and H34 (plain words). Made by the report
program with failing tests first, rebuilt from saved runs with no Gemini or Meko calls. The
answer key was not changed. EchoCase still has no screen to approve or reject a review.

## Usage

- Gemini requests: 10
- Meko calls: 35 (31 for the run, 4 for two privacy checks), no searches

## Limits

- The two-minute test has not been done yet.
- The Meko conversations have not been checked on the Meko website.
- Reports are rebuilt from saved runs; rebuilding adds nothing to the run diary.
