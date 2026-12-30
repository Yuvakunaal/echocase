# Phase 07 results: interface

**Exit test ("complete the workflow with a keyboard"): passed**, by hand in the built-in browser:
reviewer sign-in, open D-104, approve with a reason; lesson owner sign-in, approve the lesson.
Done on an empty practice database (`echocase_ui_check`), which also showed that a fresh start
loads everything by itself. **All data is made up.**

## Built

Appeals, Replay, Impact, Lesson and Audit reports screens, search (Cmd+K), demo logins, one start
command (`uv run python scripts/start.py`). No Gemini or Meko calls. The page holds no keys or
database address; the server listens on 127.0.0.1 only.

## Checked

- Server rules have automated tests (roles, outdated records, double click, exact lesson text).
- Phone size (375 px): no page scrolls sideways; wide tables scroll inside their card.

## Changed

The reports used to say there is no approve screen. The report program now points to the case
screen, one test was updated for that, and the reports were rebuilt from saved runs.

## Limits

- The logins are for the demo. There are no passwords.
- The keyboard and phone checks were done by hand. There are no automated browser tests yet.
- Not built: the overview page and the comparison of measured runs (sections 13 and 19).
- Publishing a lesson is still a separate command. Rejected lessons are not redrafted on screen.
- A recorded decision cannot be undone or reset.
- A screen reader has not been tried.
