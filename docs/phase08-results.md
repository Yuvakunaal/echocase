# Phase 08: release (in progress)

## Checked

- **The document's release gates:** amount and duplicate property tests, a fresh session, an expired
  lesson, a restart after approval and concurrent approvals are covered by tests. The disconnected
  stream check does not apply (no live updates). The independent two-minute review is still to do.

- **Clean install from a fresh copy:** all 224 tests pass on a brand-new database (latest run,
  31 December 2026). The first clean install also started the app with 3 appeals,
  36 replayed cases, a lesson waiting for approval and 10 reports. It found one fault (the browser
  tests built the page before installing it), now fixed.
- **Access:** other websites are refused, every screen's data needs a sign-in, a reviewer cannot
  approve a lesson and a lesson owner cannot decide an appeal.
- **Two approvals at the same moment** leave one decision, for appeals and for lessons.
- **Browser tests:** keyboard-only approval of an appeal and a lesson; no sideways scrolling at
  phone size.
- **Leaks:** no keys or database passwords in any file or in Git history; `.env` was never
  committed. Commits carry the author's name and email address, which would be public if the
  repository is.

The clean install was on the same computer, so tools and downloads were already there. A second
person has not yet installed it or tried the two-minute test.

## Run investigation button

Added after the checks above. All 224 tests pass with a pretend AI, including a keyboard-only run in
Google Chrome. It has not yet been run against real Gemini from the screen.

## Lesson measurement (made-up data)

Table in [measurement.md](measurement.md), every answer in [measurement.json](measurement.json).
The AI alone was asked; in the app the rules decide, so its errors do not change any decision.

- **The approved lesson did not help.** 23 of 30 correct, against 25 with no lesson. With no lesson
  the AI already never repeated the old mistake (0 of 12), so there was nothing left to fix.
- **It did better than the too-broad draft** (21 of 30). The draft wrongly reversed 3 of 10 right
  refusals; the approved lesson reversed none.
- **With the lesson the AI made new errors:** it treated a part refund as a full one (H04), said
  nothing was left to refund when something was (H19), recommended a refund although the item was
  not matched to a parcel (H32), and in 3 answers cited something that is not a case record.
- **The lesson cost more:** about 22% more input tokens than no lesson.
- "Mistakes found" can reach at most 9 of 10: in H03 the money has since been refunded.

95 Gemini requests (5 timed out and were asked again) and 2 Meko calls. The lesson was not changed
afterwards to improve the score.
