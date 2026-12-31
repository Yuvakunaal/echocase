# How EchoCase works

All data is made up. No money moves.

1. A refund was refused because the **order** said "delivered", although the claimed item's
   **parcel** was lost.
2. The rules of refund policy P-03, written in code, say what should happen. No AI decides an
   amount or an action.
3. AI agents (Gemini) investigate the case and draft a lesson. Each step is saved, so a stopped
   run continues where it was.
4. The draft is tested on near-miss examples. A lesson owner approves the exact text.
5. Only the approved lesson is published to Meko shared memory. A second account reads it on a
   new order. The rules still decide.
6. Old refusals are checked again, with what was known then and with today's records.
7. Each case gets a report, and a person decides on screen.

| Part | Folder |
| --- | --- |
| Refund rules | `packages/domain` |
| Agents, lessons, Meko, review, reports | `apps/api/echocase_agents` |
| Web server | `apps/api/echocase_api` |
| Web page | `apps/web` |
| Made-up data and expected answers | `fixtures`, `db` |
| Tests | `tests` |
| Reports and traces from real runs | `docs/reports`, `docs/traces` |

In `docs/traces`, `H..` files are the past-case reviews. `investigation-D-104.json` is the agents'
investigation and `second-account-O-10*.json` is the second account using the lesson. Each names,
for every role and step, whether Gemini or the rules produced it.
