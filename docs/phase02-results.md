# Phase 02 results

Last updated: 30 December 2026. Phase 02 is **complete**.

| Check | Result |
| --- | --- |
| Database | Local PostgreSQL 14 on the owner's Mac (`.pgdata`, port 55432) |
| Save progress and resume after a crash | Pass: process killed mid-step, a fresh process finished, no step repeated |
| Tables created by migrations | Pass |
| Policy P-03 and three orders seeded | Pass: 33 rows, running the seed twice adds nothing |
| Two fresh builds give the same data | Pass: fingerprint `2693eb4b3957a19e` |
| Database refuses bad changes | Pass: 9 tests |
| Delete the test spaces and rebuild | Pass: same fingerprint, 9 tests and crash test passed again |

## Change from the specification

The specification names Meko's PostgreSQL endpoint. WorkbenchLM said it cannot
create one, our API key lists no database commands, and the docs give no other
way. The owner chose the local database on 30 December 2026. To move later,
change `DATABASE_URL` and repeat the checks above. The policy table uses the
`btree_gist` extension, which has not been checked on Meko.
