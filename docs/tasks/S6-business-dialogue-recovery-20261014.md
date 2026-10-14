# S6 Business dialogue, recovery and truthful progress

Status: **PASS_WITH_LIMITATIONS**. Base: `65776e2`. Branch: `codex/deepseek-connection-20261012`.
Codex owns implementation and review; Cursor has no task.

## Approved scope / CR-S6-BUSINESS-DIALOGUE-001

The Human reports three concrete defects in the current local Business core: the
Analyst panel differs from Figma and must support natural conversation; a role action
appears unusable after sending; leaving the page loses the conversation entry and
progress is unclear. This task repairs those paths and the demonstrated pre-dispatch
blocker. Prior minimal local loading/restart approval carries forward. No automatic
model request, retry, Human confirmation, migration, new quota, account grant or global
resource creation is authorized. Existing unknown/usage history stays intact.

Sources: AGENTS, canonical README, CONTEXT, PROJECT_STATUS, preceding Business-core
record, Product/Architecture/UI/Frozen UI/Execution/DoD baselines, Business Analyst v1,
model configuration v2, Figma implementation map and fresh B02 `9:9` / Analyst `19:33`
design context and screenshots. P0 > formal Figma > contracts > code > fixtures.
Preserve the B02 three-panel composition and B04/B05 confirmation boundaries. Use
existing React components, tokens and pinned dependencies; no Figma file edits.

## Facts and minimum behavior

- The real submitted description and empty Draft exist, but its Turn remains accepted
  without a provider admission/job/claim/Proposal. No new real model request occurred.
  Read-only hashes show the approved fictitious goal matches; only the nonessential
  Business name differs from the ignored local activation guard. Remove name equality
  as an execution condition while retaining exact fictitious goal, owner/model, time
  and exclusive one-Business selection. Do not alter the saved user name or history.
- Show user/Analyst messages with preserved paragraphs and a stable composer following
  B02. Distinguish submitting, accepted, generating, waiting for answers, pending
  Proposal, read failure and terminal failure. No fake streaming/progress percentage.
  Disable concurrent input while a Turn is outstanding; reads/reopening never invoke.
- An empty unconfirmed Draft cannot bind roles. Show the actual phase and only enable
  role actions for an eligible existing node/requirement and existing resource. Missing
  candidates remain visible. Natural-language follow-up is not a confirmation record.
- Add owner-only discovery for one known Business through
  `GET /v1/analyst-conversations?business_id=<uuid>`, returning existing Conversation
  DTOs in descending created/id order, at most 50. Require a Human, current Business
  read authority and exact conversation ownership. Missing service/denial stays explicit;
  no cross-owner administrator shortcut, unscoped list or request-body logging.
  This additive read reuses existing persistence; no migration is required.
- Existing Business context gets a route back to its retained conversation. Reads
  restore messages/latest Turn/Proposal and are isolated by session and route. Browser
  state is only a location hint, never authority or persistence evidence.
- A deliberate continuation of an unstarted accepted Turn must first re-read exact
  server state and retain the single-dispatch boundary. Generating/unknown work must
  never be re-invoked. Final implementation requires an independent concurrency review;
  no new recovery protocol is assumed and no existing Turn is silently cancelled.

## Ownership, validation and stop

All pre-existing 31 W04 paths and main-repository 66 paths remain protected and unstaged.
Do not edit App.tsx, shared permission wiring or protected UI baseline/README.
Frontend writer owns BusinessWorkspace, business-interview CSS, useAnalystInterview,
the Analyst data adapters/contracts/mock and focused tests; a bounded Business-detail
resume link may be added. Backend writer owns Analyst discovery application/API/repository
and focused tests. Root owns contracts/task/status, private guard/release helpers and
integration review. Coordinate invocation-boundary changes before assigning a writer.

The additionally coordinated invocation writer owns configured_model.py,
model_credentials/api.py and test_configured_analyst_preflight.py. Root owns the
model-execution.ts client and tests. The authorized discovery route also adds only
the exact GET recognition in authorization/http.py; it grants no new authority.

Reproduce empty-Draft role prompting, accepted/generating send overlap, interrupted
read-only polling, lost route recovery and name-only rejection. Validate natural
multi-turn questions, immutable pending Proposal, explicit confirmation, account/route
switches, 401/403, no resend and current-owner discovery. Run relevant unit/integration,
lint/typecheck/build and isolated browser/visual checks against synthetic HTTP data;
do not access a live Key editor or label those checks real-provider acceptance.

Assemble only exact overlays over the currently verified release. Preserve prior
runtime and Web files for scoped rollback, including persistent conversation/ledger
data. Verify live health/resources and no provider count change after loading.
Stop after handing back the repaired original conversation for the Human's deliberate
next action; actual Proposal approval and Draft restart readback remain core-loop gates.

## Review and evidence

The old route rejected the legitimate discovery GET with 403 (red test exit 1).
The old invoke route returned 202 for an existing Business egress denial and retained
the slot after Thread.start failure (two red tests). The exact name mismatch and missing
preflight guard also failed three isolated regressions before repair. No historical
provider-unknown cause is inferred from these independent failures.

New discovery checks cover exact query/owner/action, sorting/limit, integrity and no
domain writes: 13 passed. Relevant Analyst/auth/qualification regression: 51 passed,
86 skipped because those existing PostgreSQL tests need an isolated database.
New preflight plus current API/qualification regression: 140 passed under OS deny-network.
New HTTP preflight tests use actual application checks with an in-memory transaction;
the threadpool is adapted to the same thread to avoid the fake's thread-owned RLock.
This does not prove PostgreSQL cross-thread/concurrent behavior.

The client has 52 passing checks, including fresh continuation, no automatic retry,
wrong ownership/execution state and pre-read versus lost-POST distinction. The ignored
local guard/egress helper has 53 passing OS-isolated synthetic checks. Independent
review found and fixed stale-navigation operation ownership, A→B→A route epochs,
archived role actions and pre-dispatch read-failure recovery.
The focused UI/adapter/hook suite passes 115 checks in seven files. Targeted ESLint,
TypeScript, Vite build, Python Ruff/mypy and diff checks pass; the existing Vite chunk
size warning remains. The isolated switch helper passes 11 rollback/resource tests.

Isolated installed Chrome, fresh profile and loopback-only synthetic transport verified
natural paragraphs, sustained generating status, no premature role action, scoped
Business return link, reload with zero invokes, a visible 503 and read-only recovery,
unchanged Draft for a pending Proposal, explicit synthetic confirmation and retained
Draft on reload, honest missing-role state and discovery 403. Screenshots at 1448×1086
were visually inspected against B02/19:33; Human visual approval remains outstanding.
The fixture was corrected to inspect canonical workflow nodes, including start/end;
no product assertion or backend acceptance requirement was removed.

No true provider request, real Proposal confirmation or real Draft mutation was
performed. Existing main 66 + W04 31 protected path hashes remain unchanged.

## Exact candidate and local load — 2026-10-14 10:59 Asia/Shanghai

Code checkpoint `c0782fdc298c56ad09ead7898915c52ed7b8273f` contains only the
32 explicitly reviewed task paths. The 1,708-file candidate starts from the verified
`36cf200` clean release and overlays seven API files, ten Web sources and twelve
validation files. It excludes the 31 W04 candidates and contains no whole-tree copy.
Candidate verification passes 448 existing DSH/platform checks under OS deny-network,
181 scoped API/qualification/discovery/probe checks, 165 selected frontend checks,
TypeScript and Vite build. The existing six synthetic Pydantic warnings and Vite
chunk-size warning remain. Installed Chrome against the exact candidate again passes
the isolated interaction checks; final screenshots were inspected. No dependencies
were installed or upgraded; no Linux ARM/AMD claim is made.

The non-listening real-database qualification confirms the retained real-provider
passed connection and current runtime eligibility, without a blocker. Exact local
loading then restarted only the approved API and retained the existing Web process.
API and Web-proxied health return 200; unauthenticated credential status returns 401.
All ten Web raw-source hashes and compiled modules, including CSS and the new resume
component, verify. Existing policy/scope/artifact hashes and expiry are unchanged.
No migration, quota change, startup model dispatch or rollback occurred.

Post-load read-only reconciliation confirms the same active Conversation, one saved
message, one accepted Turn with no execution kind/job/admission/claim/Proposal, and
Draft revision 1. No Proposal or confirmation exists; no new provider rows were created.
Ledger totals and all protected path hashes remain unchanged. Private evidence stores
only the necessary finite IDs/status/counts/hashes, not credentials or raw message bodies.

Rollback uses the reviewed helper to close Business execution through the prior
launcher and independently restore exact prior Web files; the new resume component
is removed only if it still has this task's hash. It never rewrites stored Drafts,
messages, confirmations, credentials or accounting. Explicit source rollback should
revert only this checkpoint's paths, never reset/clean or absorb protected changes.

Next ready: the Human refreshes the logged-in page, returns to the original retained
conversation and clicks **继续本轮分析** once. No re-entry of the description or new
Business is needed. Current finite approval ends at **2026-10-14 13:49:46 Beijing**
and is not renewed automatically. A generated Proposal still needs separate Human
confirmation before application, followed by real Draft refresh/restart readback.

Five states: development complete; scoped offline/synthetic UI checks passed;
minimal local deployment complete; real Business core loop not executed/not passed;
customer deliverability not passed. The earlier real connection pass remains valid
evidence; synthetic Proposal confirmation is not real Business acceptance.
