# Phase 08: release (in progress)

## Checked

- **The document's release gates:** amount and duplicate property tests, a fresh session, an expired
  lesson, a restart after approval and concurrent approvals are covered by tests. The disconnected
  stream check does not apply (no live updates). The independent two-minute review is still to do.

- **Clean install from a fresh copy:** all 198 tests passed and the app started with 3 appeals,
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

Added after the checks above. 206 tests pass with a pretend AI, including a keyboard-only run in
Google Chrome. It has not yet been run against real Gemini from the screen.
