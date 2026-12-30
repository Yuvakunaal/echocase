# Known limits

- **All data is made up.** The counts show the system works, not how often real shops err.
- The expected answers were written by the author of the code; the project owner checked five.
- Only case D-104 can be investigated from the screen. The other screens show saved results.
- A run's progress is shown only while the server keeps running. Restarting it clears the screen
  (the steps stay in the database) and there is no resume button.
- Publishing a lesson is a command, not a button. A rejected lesson is not redrafted on screen.
- The demo logins have no passwords. The app is meant to run on one computer only.
- A recorded decision cannot be undone.
- The AI's explanations were wrong in 4 of 10 drafts, so the program writes the reports. The
  drafts stay in `docs/traces`, with a note on the bad ones.
- Sharing between accounts was tested with two Meko accounts. Restart, expiry and withdrawal
  were tested with a pretend Meko only.
- Keyboard use and phone layout are tested in Google Chrome. No screen reader has been tried.
- Not built: the overview page and the run comparison page.
- The document asks for a disconnected live-update stream to be checked. The app has no live
  updates, so there is nothing to disconnect.
- **The approved lesson did not make the AI more accurate** in our measurement (23 of 30 correct,
  against 25 of 30 with no lesson). See [measurement.md](measurement.md). Each case was asked once,
  on 30 made-up cases, so small differences may be chance.
