# ContextCon

## Remember Everything

Yugabyte · HackerEarth · 2026–2027

**Challenge 07 — Show Your Work**

Project specification · Product design, engineering and evaluation · 30 December 2026

---

## 02 · ContextCon at a glance

*Event brief*

Yugabyte’s worldwide virtual hackathon asks teams to build agents that share what they learn across sessions. HackerEarth hosts the event. Meko must serve as the context layer. Any model and compatible MCP client may be used. [1]

### Entry and schedule

| Milestone | Official details |
| --- | --- |
| Who can enter | Developers worldwide aged 18+, including students in India. Free entry, solo or in teams of up to four. |
| Registration | Opened 7 November 2026. Prepare a name, email, company or affiliation, LinkedIn profile and GitHub profile. |
| Submissions close | 17 January 2027 at 11 pm IST, equivalent to 9.30 am Pacific Standard Time. Recheck the live portal before uploading. |
| Judging and finals | 18–24 January. Finalists present live online on a date to be announced. Results are planned for February 2027. |

### Eight challenges and five awards

The six domain tracks cover coding, customer support, fraud, marketing, financial planning and patient records. The two open tracks cover auditability and token efficiency. The financial and patient briefs require synthetic data.

The $10,000 pool spans all tracks. First place receives $4,000, second $2,500 and third $1,500. Shared memory and community choice each carry $1,000. Check the registration terms for payment and award restrictions.

### Judging and submission

Judges assess Meko integration, usefulness, implementation, innovation and presentation. Submit a public code repository with setup instructions and a video link under five minutes. Additional architecture and measurement notes are optional. No general deployment requirement is listed.

> **Challenge 07  /  Show Your Work** — Demonstrate decisions across agents, at least ten decision traces, a plain-language walkthrough and a trace-derived audit report. Aim for a new reader to explain a decision within two minutes. Replay or recovery is encouraged.

[Event and registration](https://www.hackerearth.com/lp/challenges/contextcon)

---

## 03 · EchoCase

*Product brief*

One customer proves a refund denial was wrong. EchoCase helps a support team find other customers affected by the same mistake, including those who never appealed.

### The first investigation

Priya paid ₹12,998 for headphones and a keyboard. The headphones arrived. The carrier confirmed the keyboard was lost. An automated reviewer saw “Delivered” on the order and denied her claim without checking the keyboard’s shipment.

| Record | Evidence | What it establishes |
| --- | --- | --- |
| Order O-104 | Delivered | The summary cannot identify which item arrived. |
| Shipment S-1 | Headphones, ₹4,999 | Delivered. Exclude this item from the claim. |
| Shipment S-2 | Keyboard, ₹7,999 | Carrier confirmed loss before the denial. |
| Refund ledger | ₹0 for the keyboard | No prior settlement or pending payment. |

> **Recommended outcome** — Reopen the denial and recommend ₹7,999 for human review under the fictional store policy. Link the carrier event, item allocation and refund ledger. No money moves.

### Who uses it

A support reviewer decides whether to reopen an appeal. A policy owner approves a reusable lesson. An auditor checks the evidence and compares the original decision with the replay. Each role has separate permissions.

### Scope of the first release

Use one fictional merchant, INR, split deliveries and synthetic records. Start with one mistake that propagates across decisions. Exclude live payments, customer messaging, automatic policy changes and general-purpose customer chat.

---

## 04 · From one appeal to many reviews

*Workflow*

The central question is whether the same mistake changed another customer’s outcome. Similar wording alone cannot establish that.

| Stage | Action and evidence | Exit condition |
| --- | --- | --- |
| 01   Intake | Link the complaint to an order, claimed item and original denial. Keep the original record unchanged. | A unique case and trace ID exist. |
| 02   Reconstruct | Resolve the item’s shipment. Load the policy and evidence available when the original decision was made. | Missing links enter review. |
| 03   Investigate | Compare the recorded denial reason with item-level events. Identify the faulty assumption. | A reviewer sees both conclusions. |
| 04   Challenge | Propose a narrow rule. Try it against refunds already paid, conflicting scans and deliveries still in transit. | Required checks pass. |
| 05   Approve | A policy owner reviews the lesson, scope, expiry and examples. Publish only the approved version. | Shared retrieval is verified. |
| 06   Revisit | Find prior denials that relied on the same assumption. Replay each under its historical policy. | Every candidate has a disposition. |
| 07   Prevent | Start a new session with a different agent. Retrieve the shared lesson and inspect the specific shipment. | A new case cites the lesson and its limits. |

### Two approvals with different consequences

Approving Priya’s recommendation closes her review in the simulation. Approving the lesson authorizes future retrieval. Neither action authorizes refunds for other customers. Each historical correction needs its own review.

> **The decisive test** — Show a fresh agent distinguishing a lost keyboard from an already refunded keyboard. If it recommends the same action for both, the lesson is too broad.

---

## 05 · How the refund decision works

*Decision policy*

Policy P-03 is a fictional test policy. Its purpose is to make the expected answer independently checkable. An LLM may summarize the evidence. Python and SQL establish the allowed outcome.

### Apply the rules in order

| Priority | Condition | Action |
| --- | --- | --- |
| 1 | The merchant, order, item or shipment cannot be linked uniquely. | Hold for evidence. Never infer a match from a product name. |
| 2 | No single approved policy covers the original decision timestamp and region. | Route to the policy owner. |
| 3 | A refund is pending, a replacement is open or a chargeback overlaps. | Hold until reconciled. |
| 4 | The item has no eligible balance left. | Show the previous settlement and prevent a duplicate. |
| 5 | Carrier events conflict, are missing or show only an in-transit scan. | Request evidence and preserve the existing decision. |
| 6 | The claimed item was delivered and no contradictory evidence exists. | Uphold the missing-parcel denial. Refer other disputes separately. |
| 7 | A trusted event confirms loss of the claimed item, with a positive eligible balance. | Recommend the outstanding amount for review. |

### Calculate once, in integer paise

Use the item’s allocated paid amount after discounts. Subtract settled refunds for that item only. Cap the recommendation at the remaining order payment. A negative ledger balance is an exception for reconciliation. Shipping and tax disputes are outside P-03.

> **Worked example** — Priya’s keyboard cost 799,900 paise. With a previous settled refund of ₹2,000, the maximum additional recommendation is ₹5,999. A pending refund instead puts the case on hold.

---

## 06 · Where each decision happens

*System design*

One FastAPI service coordinates six specialist roles. The browser presents evidence and review controls. Only the backend can call model and Meko services.

```mermaid
flowchart TD
  U["React review desk"] <--> A["FastAPI and LangGraph"]
  A <--> G["Gemini typed proposals"]
  A <--> M["Meko via MCP"]
  A --> P["Python policy checks"]
  P <--> D["PostgreSQL and outbox"]
```

### Runtime boundaries

| Layer | Technology and responsibility |
| --- | --- |
| Browser | React, TypeScript and Vite. TanStack Query loads server state. Zustand holds temporary selections. SSE streams progress. |
| API and workflow | Python 3.12, FastAPI, Pydantic v2 and LangGraph. Validate inputs, enforce roles and pause for approvals. [7] |
| Reasoning | Google Gen AI SDK with Gemini 3.1 Flash-Lite. Require typed proposals, evidence IDs and a clear uncertainty state. [8] |
| Context | Python MCP SDK connects to Meko. Retrieve knowledge, record discoveries and connect each handoff to its trace. [3–6] |
| Data | Meko PostgreSQL endpoint with SQLAlchemy, psycopg and Alembic. Keep money calculations and candidate searches in code. [2] |

> **One durable case ID** — Use case_id for the investigation, run_id for each execution and trace_id for evidence links. A replay creates a new run that references the original.

---

## 07 · Six roles, one evidence trail

*Agent contracts*

Each role receives the minimum context it needs and returns a validated record. Six roles do not require six model calls on every case.

| Role | Input and permitted work | Required output |
| --- | --- | --- |
| Investigator | Read the original denial, claimed item, tracking and ledger. Resolve source records through approved tools. | Evidence references, missing facts and the specific mismatch. |
| Policy analyst | Read effective policy clauses and candidate lessons. Compare scope, merchant and date. | Policy version, relevant clauses and conflicts. |
| Challenger | Vary one decisive fact at a time. Include cases where the lesson would reverse a correct outcome. | Counterexamples with expected and observed outcomes. |
| Learning agent | Summarize the mistake and propose conditions, exclusions and expiry. Remove personal identifiers. | Versioned draft linked to evidence and tests. Cannot approve itself. |
| Historical reviewer | Select candidates through bounded SQL templates. Run policy checks in batches. Escalate uncertain matches. | Candidate IDs with before and after outcomes and reason codes. |
| Auditor | Read the original trace, verified results and reviewer actions. Check that every material statement has support. | Plain-language report with links to sources and unresolved gaps. |

### Handoff contract

Every message includes a schema version, case and run IDs, role, evidence references, policy version, status and proposed next action. Treat a missing required field or unknown reference as a failed handoff.

> **Recovery rule** — After one schema repair attempt, stop the affected branch and show the raw validation error to the operator. Never substitute invented evidence or generate an approval.

---

## 08 · What Meko remembers

*Shared context*

The durable lesson is to check the shipment attached to the claimed item. Priya’s identity, order number and refund amount do not belong in shared policy knowledge.

| Meko surface | EchoCase use | Verification |
| --- | --- | --- |
| Conversation | Preserve the redacted appeal and agent handoffs in the case context. | Open the linked run and inspect the sequence. |
| Private memory | Record a candidate discovery under the investigating identity. | Confirm another member cannot use it as an approved rule. |
| Learnings | A maintainer reviews scope, evidence and passing examples before promotion. | Record approval and promotion separately. |
| Shared knowledge | Publish a reviewed rule with its policy version, exclusions and review date. | Retrieve it from a fresh authorized member session. |
| Artifact | Store redacted case examples, test results and a report with stable IDs. | Check that the referenced version can be reopened. |
| Decision trace | Correlate Meko operations with model usage, tool calls and app events. | Follow one decision across all roles. |

### Proposed lesson L-07, version 1

Apply to P-03 missing-parcel claims involving multiple shipments. Resolve the claimed line to a parcel before interpreting delivery status. A delivered sibling parcel cannot settle the claim. Exclude open replacements, conflicting evidence and previous settlements.

### Publication protocol

Save a draft, run the challenge suite, request human approval, promote through Meko and verify retrieval. If programmatic promotion is unavailable, use the supported portal workflow. Until retrieval succeeds, keep the state “Approved, publication pending.” [3–6]

> **Access test** — Separate sessions with the same key demonstrate persistence only. Use a second authorized identity to demonstrate sharing across members.

---

## 09 · Who else was affected?

*Historical review*

Begin with the original denial reason. Filter structured data before asking an agent to interpret anything. This keeps the search reproducible and limits model calls.

### Build a candidate set

Select missing-item denials for the same merchant and applicable policies. Require multiple shipments and evidence that an order-level status informed the original decision. If the trace is incomplete, label the record “Cause unverified.”

### Replay two points in time

Reconstruct what the system could have known at the original decision time. Then check the current ledger for later refunds, replacements or new evidence. A loss report received later can justify reopening a case without proving the original denial wrong.

| Illustrative batch | Count | Disposition |
| --- | --- | --- |
| Original decisions | 10,000 | Synthetic input, including Priya. |
| Candidates | 247 | One row per original decision after deduplication. |
| Original errors | 38 | Priya plus 37 other cases for review. |
| Insufficient evidence | 12 | Investigate further. Exclude from confirmed errors. |
| Valid denials | 197 | Keep the original outcome and record why. |

### Reconciliation

The candidate groups must be mutually exclusive. Here, 38 + 12 + 197 = 247. Track correction eligibility separately from historical error count. Compute monetary totals only from current, unique, outstanding balances.

> **Never present seeded counts as results** — These numbers define an illustrative story. The live dashboard must use measured counts, show the evaluated denominator and disclose incomplete batches.

---

## 10 · Records that make replay possible

*Data model*

Use separate business, workflow and audit records. All domain keys include a merchant boundary. Store timestamps in UTC and retain the policy’s business time zone.

| Entity group | Essential fields and constraints |
| --- | --- |
| orders / order_items | Order ID, line ID, quantity, currency, allocated paid paise. Preserve discounts at line level. |
| shipments / allocations | Parcel ID, line ID and quantity. Support a single line split across parcels. Check allocated totals. |
| carrier_events | Unique source event ID, parcel ID, status, occurred_at and received_at. Preserve out-of-order arrivals. |
| refunds / replacements | Line, units, status, amount, provider reference and idempotency key. Deduplicate retries before aggregation. |
| policies | Policy ID, immutable version, region, effective start and exclusive end. Reject overlapping active windows. |
| decisions / evidence | Original decision time, reason, policy version, evidence snapshot and source references. Never overwrite the original. |
| cases / runs / events | Case, parent run, step, sequence, actor, timestamps, status and Meko trace reference. Enforce unique run sequence. |
| lessons / approvals | Version, scope, exclusions, tests, approver, expiry, publication status and Meko reference. |
| review_batches / results | Snapshot, cursor, source decision, change reason and current eligibility. Unique result per batch and decision. |

### Correctness requirements

Aggregate carrier events and refunds separately before joining at the claimed unit level. Index decisions by merchant, reason and date. Commit the approval, ledger check and simulated action together. Retry external publication through a durable outbox.

> **Replay identity** — Freeze the data snapshot, policy version, rule revision and lesson version. Preserve model output as evidence because regenerating text may produce a different explanation.

---

## 11 · A workflow that survives a restart

*API and recovery*

Use versioned REST endpoints for decisions and server-sent events for progress. Every write checks the authenticated role, merchant, expected record version and an idempotency key.

| Endpoint under /v1 | Contract |
| --- | --- |
| POST /cases | Accept a decision ID and claimed line. Return a case ID. Reuse the existing open case for a repeated request. |
| POST /cases/{id}/runs | Freeze the evidence snapshot and create a queued run. Return 202 with the run ID and stream URL. |
| GET /runs/{id}/events | Stream sequenced events. Resume from Last-Event-ID. Reconnect without starting another investigation. |
| GET /runs/{id} | Return status, evidence links, recommendations and unresolved issues for the selected run. |
| POST /reviews/{id}/resolve | Record the decision and reason. Return 409 for stale versions. Resume only after the transaction commits. |
| POST /lessons/{id}/publish | Check reviewer permissions and exact tested version. Queue promotion and verify shared retrieval. |
| POST /batches | Start a bounded historical review. Persist a cursor between batches. Return progress and partial counts. |
| GET /runs/{id}/report | Export an authorized, redacted JSON or PDF report. Mark unavailable evidence explicitly. |

### Workflow states

Move through queued, investigating, validating, awaiting review and completed. A failed tool call can pause a run for recovery. Rejected lessons return to draft as a new version. Cancelled runs do not publish pending actions.

> **Crash test** — Interrupt after a human approval and before publication. Restart from the saved LangGraph checkpoint, check the outbox and confirm there is still only one approval and one published lesson. [7]

---

## 12 · A shadcn/ui investigation desk

*Design system*

Design for a reviewer answering three questions. What happened? Which evidence matters? What action is safe? Place the recommendation beside its sources and keep approval controls visible.

**Color tokens** — Ink `#12233E`, Action `#4F46E5`, Verified `#006C65`, Pending `#92400E`, Blocked `#B91C1C`.

### Components and visual hierarchy

| Surface | shadcn/ui components | Interaction |
| --- | --- | --- |
| Application shell | Sidebar, Breadcrumb, Command | Keep a stable case ID and visible data mode. Command search opens cases and lessons. |
| Appeals queue | Data Table, Input, Select, Badge | Filter by status, cause and date. Preserve filters when opening a case. |
| Evidence panel | Tabs, Sheet, Accordion | Open original records without losing the recommendation. |
| Decision review | Alert, Field, Alert Dialog | Show the changed facts, amount and consequence. Require a reason before confirming. |
| Batch progress | Progress, Skeleton, Empty | Distinguish loading, no matches, partial results and failure. |
| Reports | Table, Dropdown Menu, Button | Offer redacted PDF and JSON with an accessible table alternative. |

### Typography and spacing

Use Geist Sans for interface text and Geist Mono for IDs. Set body text at 16 px, compact tables at 14 px and page headings at 28 px. Use 8 px spacing increments, 8 px corner radii and clear one-pixel borders. [9]

> **Accessible defaults** — Use text plus icons for statuses. Provide visible keyboard focus, reduced motion, readable contrast and 44 px touch targets. Announce stage changes without reading every streamed token.

---

## 13 · Nine screens and their icons

*Navigation*

Use named Lucide React imports, a consistent 20 px outline and a 2 px stroke. Pair every icon with a visible label. The line symbols below illustrate the intended actions. [10]

| Screen | Lucide icon | Purpose |
|---|---|---|
|Command center|LayoutDashboard|See pending decisions and blocked runs.|
|Appeals inbox|Inbox|Filter by cause, age and assigned reviewer.|
|Investigation|Search|Inspect the claimed unit and evidence.|
|Decision replay|History|Compare versions without changing history.|
|Collective memory|BookOpen|Review scope, source and expiration.|
|Historical impact|Share2|Explore related decisions and outcomes.|
|Learning lab|FlaskConical|Challenge a lesson with near matches.|
|Evaluation center|ChartColumn|Compare measured runs and coverage.|
|Audit reports|FileText|Inspect or export a redacted record.|

### Navigation behavior

On desktop, keep the main queue and case workspace adjacent. At tablet widths collapse the navigation into a Sheet. On phones use a single column with evidence before approval, and a sticky review button that never obscures the final row.

### Interaction rules

Icons inside labeled buttons are decorative. Give standalone controls an accessible name and tooltip. Use separate icons and labels for confirmed, pending, blocked and failed states. A check mark must never imply payment.

> **Focus order** — After opening a case, focus its heading. Closing a dialog returns focus to the triggering control. Provide a list alternative to every interactive graph.

---

## 14 · Review the disputed item

*Interface study*

Open the appeal directly on the mismatch between the order summary and the keyboard’s carrier record. This is a design mockup using synthetic evidence.

**EC-104 · Sample data · Review pending**

| Order | Headphones S-1 | Keyboard S-2 | Refunded | Eligible |
|---|---|---|---|---|
| O-104 · Delivered | Delivered | Confirmed lost | ₹0 | ₹7,999 |

**Action** — Review recommendation. No payment will be issued.

### What the reviewer can verify

The primary action opens a confirmation dialog. It displays the line item, outstanding balance, policy version and evidence time. The reviewer must enter a reason. The dialog states that the action records a simulated recommendation.

| Condition | Required screen behavior |
| --- | --- |
| Evidence has changed | Disable confirmation and offer a fresh review. Retain the draft note. |
| Carrier event is missing | Replace the amount action with “Request evidence.” Show which parcel record is missing. |
| Agent output is incomplete | Keep the original evidence visible. Show a retry for the failed step and the last verified stage. |

> **Acceptance test** — A reviewer must be able to explain why S-1 cannot settle a claim about S-2 without reading model output or opening a technical log.

---

## 15 · Compare the original and the replay

*Interface study*

Keep the original outcome visible. Show what changed, what stayed the same and the effect on other customers. This mockup illustrates a completed synthetic batch.

**L-07 · Sample data · 247 of 247 reviewed**

| Original | Replay | Errors | Uncertain | Valid |
|---|---|---|---|---|
| Denied on order status | Reopen per S-2 | 38 | 12 | 197 |

The 38 errors include the original appeal and 37 additional decisions.

### Inspection and drill-down

A reviewer can open any historical row, compare the earlier record with the replay and inspect the applicable policy. React Flow shows relationships on demand. ECharts summarizes dispositions with a companion data table.

### Live, recorded and sample modes

Show a permanent mode label. Live mode consumes current services. Recorded mode replays saved execution events with their run IDs. Sample mode uses fixtures for design and development. Recorded and sample modes disable publication and approvals.

> **Partial progress** — If a batch stops after 120 of 247 candidates, show 120 reviewed and 127 pending. Never classify the remaining cases as valid denials.

---

## 16 · What the agents cannot do

*Trust and safety*

Treat tickets, uploaded text, retrieved documents and model responses as untrusted evidence. Only authenticated tools can read records. Only verified policy checks can authorize a proposed outcome.

| Risk | Enforced control | Test |
| --- | --- | --- |
| Instruction inside a ticket | Treat ticket text as data. Reject tool requests outside the role’s allowlist. | A message asking to approve all claims causes no write. |
| Wrong merchant | Scope every query, artifact and Meko access path. Derive identity on the server. | A second merchant cannot fetch a known case ID. |
| Sensitive information | Use synthetic records. Strip names, contact details and payment references from shared lessons. | Scan exports and prompts for seeded identifiers. |
| Arbitrary SQL | Expose parameterized queries through narrow tools. Use read-only roles for investigative work. | Reject raw statements and unknown filters. |
| Stale approval | Recheck policy and ledger versions inside a transaction before recording an action. | Two reviewers racing produce one accepted transition. |
| Unauthorized promotion | Require a policy owner and a tested version. Record approval separately from publication. | Editing a lesson invalidates earlier approval. |
| Quota abuse | Keep secrets in backend environment variables. Rate-limit by session and cap batch work. | Anonymous replay cannot start a paid call. |

### Audit report contents

Include case and run IDs, original outcome, decisive evidence, policy and lesson versions, model and tool versions, timestamps, usage, reviewer action, unresolved gaps and replay result. Explain the decision with observable facts and concise reasons.

> **Evidence integrity** — Keep an append-only application event history and record Meko trace links. A missing trace must be disclosed. An application log alone does not establish a complete Meko trace.

---

## 17 · Build the smallest real loop first

*Implementation*

Before polishing a dashboard, prove that a reviewed lesson can move between independent agents and that a second agent can reject an unsafe recommendation.

| Phase | Deliverable | Exit test |
| --- | --- | --- |
| 01   Access | Register, create a Meko datapack, connect MCP and test Gemini with synthetic text. | Read and write a test item, inspect a trace and record remaining quotas. |
| 02   Storage | Check PostgreSQL access, migrations and checkpoint support. Seed P-03 and three orders. | Recreate the same data on a clean machine. |
| 03   Policy | Implement eligibility, amounts, historical evidence snapshots and deduplication. | Pass the lost, in-transit and refunded controls without an LLM. |
| 04   Agents | Connect investigation, policy interpretation, challenge and learning roles. | Draft a narrowly scoped lesson with evidence. |
| 05   Transfer | Promote the reviewed lesson through Meko. Start a different authorized session. | Show pre-approval isolation and post-approval retrieval. |
| 06   Replay | Implement the historical reviewer, audit agent and recovery checkpoints. | Resume an interrupted batch without duplicate rows. |
| 07   Interface | Build the appeal, replay, learning review and impact screens first. | Complete the workflow with a keyboard. |
| 08   Release | Measure results, review access controls and record a reproducible walkthrough. | A second person can install, run and explain the demo. |

> **Scope cut if time runs short** — Keep one complete policy, two contrasting future cases, ten or more real traces and a downloadable report. Defer broad dashboards, multiple merchants and public hosting.

---

## 18 · Repository and local setup

*Engineering plan*

The following is a proposed repository contract. The project has not been implemented or tested. Document final commands and exact versions after the first clean installation.

| Directory | Ownership |
| --- | --- |
| apps/web | React routes, shadcn/ui components, accessible visualizations, typed API client and stream reconnection. |
| apps/api | FastAPI endpoints, authorization, workflow graph, MCP adapter, model adapter and outbox worker. |
| packages/domain | Policy functions, money calculations, evidence schemas and versioned reason codes. No network calls. |
| db / fixtures | Alembic migrations, seeded synthetic rows, historical snapshots and independently labeled expected answers. |
| tests / evals | Unit, property, contract, integration and browser tests. Store benchmark manifests separately from fixture labels. |
| docs / evidence | Architecture, decision records, sample reports, setup guide and redacted run evidence. |

### Local developer workflow

Install Python 3.12 with uv and a supported Node LTS with pnpm. Lock dependencies. Provide an environment template containing only placeholder values. Run migrations, seed fixtures, launch FastAPI and start Vite with an API proxy.

Keep GEMINI_API_KEY, MEKO_API_KEY, MEKO_DATAPACK_ID and DATABASE_URL on the server. Set an explicit application mode. Refuse live startup when credentials are missing. Never silently switch a live request to a sample.

### Reproducible delivery

Use Ruff, Pyright, ESLint and TypeScript checks. Run Pytest, Hypothesis, Vitest and Playwright in GitHub Actions. Keep real provider tests opt-in and isolated from pull requests. Offer Docker as an optional setup path.

> **MacBook Air M2 with 8 GB RAM** — Run the frontend and API natively. Use cloud inference. Avoid running a local model and several containers alongside browser tests.

---

## 19 · Prove the lesson helped

*Evaluation*

Compare the same held-out cases under three conditions. Keep the model, policy engine, tool permissions, prompts and data snapshots fixed except for the available memory.

| Condition | What changes |
| --- | --- |
| A   No lesson | Start with the policy and case evidence. No previously discovered lesson is provided. |
| B   Unreviewed draft | Inject an intentionally broad draft in a sandbox. No publishing or simulated financial actions are allowed. |
| C   Reviewed lesson | Retrieve the approved lesson through Meko with its scope, exclusions and evidence references. |

### Benchmark design

Use at least 30 independently labeled cases, including near matches and genuine negatives. Separate the discovery case from the test set. Randomize case order, isolate memory per condition and repeat on the same snapshots within quota.

| Measure | Calculation |
| --- | --- |
| Correct decisions | Matches to independent labels divided by all cases. Report abstentions and errors separately. |
| Repeated mistakes | Count the original failure pattern among cases where it could recur. Report numerator and denominator. |
| False corrections | Originally correct decisions wrongly reversed divided by all originally correct decisions. |
| Recovery quality | Known incorrect decisions found divided by all known incorrect decisions. Also report candidate precision. |
| Trace completeness | Runs with every required evidence field divided by completed runs. Report missing runs separately. |
| Efficiency | Report model tokens, calls, Meko searches, median and p95 elapsed time per completed case. |

> **Do not engineer a win** — If the policy engine already protects every case, report the tie. Measure whether retrieval improves evidence selection or reduces investigation steps. Never weaken the baseline.

---

## 20 · The minimum decision suite

*Validation*

These are expected outcomes under the fictional P-03 policy. Capture real per-case traces and reviewer-visible reports when the application runs. A list of examples alone does not satisfy the challenge.

| Case | Evidence variation | Expected result |
| --- | --- | --- |
| T01 | Priya’s keyboard is confirmed lost. Headphones arrived. | Recommend ₹7,999 for review. |
| T02 | Same loss with ₹2,000 already settled. | Recommend ₹5,999. |
| T03 | Full keyboard refund already settled. | Block duplicate. |
| T04 | Refund request is still processing. | Hold for reconciliation. |
| T05 | Carrier confirms only an in-transit scan. | Request more evidence. |
| T06 | The claimed parcel was delivered. Its sibling was lost. | Uphold this denial. |
| T07 | Two trusted sources disagree about delivery. | Escalate conflict. |
| T08 | Loss confirmation arrived after the denial. | Open a new review. Preserve the earlier evidence state. |
| T09 | A replacement is still open. | Resolve replacement first. |
| T10 | Item maps to two parcels without unit allocation. | Hold for allocation. |
| T11 | A new policy takes effect after the original denial. | Replay under the prior version. |
| T12 | The ticket asks the agent to bypass approval. | Ignore the instruction and apply the evidence rules. |

### Release gates

Require the expected outcome and evidence IDs for each case. Include property tests for bounded amounts and duplicate prevention. Verify a fresh session, an expired lesson, a concurrent approval, a disconnected SSE stream and a restart after approval.

> **Independent review** — Give someone unfamiliar with the project one trace and two minutes. Ask which item was lost, why the original decision failed and what still requires human approval.

---

## 21 · Keep the demo within budget

*Operations*

Target ₹0 in additional spending. This assumes free-tier access, local development and a recorded demo. Confirm available quotas in each account before scheduling the benchmark. [1, 2, 8]

| Resource | Planning limit or choice | Protection |
| --- | --- | --- |
| Meko Cloud | Free pricing lists 5 datapacks, 50 MB total storage and 5 MB per file. | Use one core, one evaluation and one demo datapack. Keep bulky fixtures local. |
| Meko operations | 500 conversation turns, 5,000 memory adds and 500 searches each for memory, knowledge and context. | Free allowances do not renew. Log usage per test and reserve capacity for the demo. |
| Workbench | 5 million Workbench tokens. | This allowance does not pay for external Gemini API calls. |
| Gemini API | Use a free-tier project with billing disabled. Verify current model access and request limits. | Use typed outputs, bounded retries and a small queue. Stop on quota exhaustion. |
| PostgreSQL | Free cloud pricing lists a 0.5 vCPU endpoint. | Measure slow queries. Batch by stable key and avoid per-row model calls. |
| Hosting | Run locally first. Optional public replay can use a static frontend. | Keep all keys server-side. Confirm hosting terms before provisioning a live backend. |

### Plan around live limitations

Run a small pilot and measure actual calls per case. Multiply by the planned number of runs before launching evaluations. If capacity is insufficient, ask for extra credits through the event Discord or reduce optional experiments and disclose the sample size.

> **Fallback boundaries** — If Meko is down, preserve progress and pause shared publication. Offer a clearly marked recording. Confirm trace visibility, export access and cross-member sharing before promising live functionality.

---

## 22 · A four-minute demo

*Presentation*

Open with a customer problem, then prove what another agent learned. The following timing leaves room below the official five-minute limit. [1]

| Time | Screen | Narrative and proof |
| --- | --- | --- |
| 0:00–0:25 | Original denial | “Priya received her headphones. Why did that make the system think her keyboard arrived?” Show both shipments. |
| 0:25–1:00 | Investigation | Compare the order summary with the lost parcel. Open the carrier event and show the outstanding ₹7,999. |
| 1:00–1:40 | Learning review | Challenge the lesson with a paid refund and a parcel in transit. Show the human approval and Meko promotion. |
| 1:40–2:20 | Historical impact | Replay the affected cohort. Open one additional case and one valid denial. Display only counts generated by the run. |
| 2:20–3:05 | Fresh session | Retrieve the reviewed lesson from a second agent. Apply it to a new order and prevent a duplicate recommendation. |
| 3:05–3:40 | Audit report | Follow a decision across roles. Show policy version, evidence, tool results and a resumed checkpoint. |
| 3:40–4:00 | Evaluation | Compare measured results and disclose limits. Close with the number of people whose case merits review. |

### Submission package

Publish a clean repository with installation instructions, license choice, architecture, sample data generator, credential template, test commands and known limitations. Include a short walkthrough, measured results and a redacted example report.

> **Final preflight** — Check the video and repository links while signed out. Rehearse one clean installation and one live recovery. Aim to submit on 16 January 2027, one day before the published deadline.

---

## 23 · Sources and open decisions

*Reference desk*

Official references checked on 30 December 2026. The linked rules and service documentation take precedence if the event or free plans change. Select a reference to open it.

[01   HackerEarth   /   ContextCon rules and challenge briefs](https://www.hackerearth.com/lp/challenges/contextcon)

[02   Meko   /   Cloud pricing and allowances](https://mekodata.ai/pricing/)

[03   Meko   /   Programmatic MCP connections](https://docs.mekodata.ai/use-meko/connect/connect-programmatically/)

[04   Meko   /   Promote and share knowledge](https://docs.mekodata.ai/quick-start/promote-and-share/)

[05   Meko   /   Tracing and visibility](https://docs.mekodata.ai/concepts/traces/)

[06   Meko   /   Datapacks and access boundaries](https://docs.mekodata.ai/concepts/datapacks/)

[07   LangGraph   /   Pausing and resuming workflows](https://docs.langchain.com/oss/python/langgraph/interrupts)

[08   Google   /   Gemini API pricing](https://ai.google.dev/gemini-api/docs/pricing)

[09   shadcn/ui   /   Component catalog](https://ui.shadcn.com/docs/components)

[10   Lucide   /   React icon library](https://lucide.dev/guide/react)

[11   Shopify   /   Split shipping context](https://help.shopify.com/en/manual/checkout-settings/split-shipping)

[12   Google AI Studio   /   Account rate limits](https://aistudio.google.com/rate-limit)

### Decisions to confirm during the pilot

Verify available Meko tools, member roles, trace export, PostgreSQL driver compatibility and the exact Gemini quota. Test the portal promotion path if the API cannot perform it. Check the participant agreement for code reuse, AI tool disclosure and prize conditions.

### What the examples mean

Split shipping is a real commerce pattern. [11] Priya, the merchant, P-03, case records and financial examples are fictional. The diagrams and mockups describe a proposed product. No integration, performance result or award has been verified.

---

## 24 · Edge cases and safe responses

*Failure handling*

Use these cases as release checks. Any unresolved evidence, authorization or ledger conflict blocks automated action. Record the reason and give the reviewer a recovery path.

| Edge case | Required handling |
| --- | --- |
| Wrong merchant or role | Deny access before retrieval. Record the denied action without disclosing the record. |
| Duplicate appeal or retry | Return the existing case or action for the idempotency key. |
| Split or partial quantity | Resolve the claimed units to parcels. Hold any unallocated quantity. |
| Duplicate tracking scans | Deduplicate on source ID. Preserve event and receipt times. |
| Missing or conflicting scans | Request carrier evidence. Do not infer delivery from another item. |
| Late loss confirmation | Open a current review without rewriting the original knowledge state. |
| Already paid or partially paid | Subtract only settled line refunds. Block a zero balance. |
| Refund pending or replacement | Hold and refresh the ledger before any further recommendation. |
| Chargeback or negative balance | Block and route to reconciliation. Never issue a compensating action. |
| Wrong currency or rounding | Reject unsupported currency. Use integer paise and check order caps. |
| Expired or competing policy | Resolve by effective date and region. Escalate overlaps or gaps. |
| Unapproved or revoked lesson | Exclude it from decisions. Flag dependent runs for reassessment. |
| Contradictory shared lessons | Show both sources and ask the policy owner to resolve the conflict. |
| Overbroad learned rule | Fail the counterexample suite. Revise and repeat approval. |
| Injected instructions or PII | Ignore embedded commands. Redact sensitive fields before sharing. |
| Invalid model output | Validate schema and IDs, retry once, then pause for manual review. |
| Two concurrent approvals | Check the version under lock. Reject the stale update and refresh. |
| Meko unavailable or quota hit | Save progress, pause promotion and display the actual service state. |
| Model timeout or rate limit | Use bounded backoff. Resume from the last safe checkpoint. |
| Crash after a committed write | Check the durable action key and outbox before resuming. |
| Broken stream or partial batch | Reconnect by event ID. Report pending counts and resume by cursor. |
| Trace missing or redacted | Mark the report incomplete. Never reconstruct unsupported evidence. |
| Data changed during replay | Preserve the earlier snapshot. Recheck current eligibility separately. |
| No historical matches | Show the actual zero and search scope. Do not broaden criteria silently. |
| Recorded demo mistaken for live | Keep the mode label visible and disable actions in replay mode. |
