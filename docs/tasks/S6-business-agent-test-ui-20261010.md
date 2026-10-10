# Business and Agent TEST lifecycle UI — 2026-10-10

## Authority and start gate

The user delegated completion of the Business and Agent TEST lifecycle through the
existing real pages, with isolated synthetic data/executors and explicit evidence
boundaries. This task owns frontend adaptation to the existing contracts, plus
isolated verification tooling. It does not authorize PROD, real provider calls,
channel delivery, permission changes, contract changes or new knowledge engines.

Baseline: `6ec23b3fc7ab6891a8c041ae9b1ddcf8e7b23470`.
Task branch: `codex/business-agent-test-ui-20261010`.
Work is performed in a separate worktree; the original checkout and branch are not
edited or switched. The integration coordinator retains the historical protected
path/snapshot/archive/lock/backup inventory. Main-checkout dirty and untracked paths
were recorded before work; none is staged or changed here. Both checkouts have no
`.agents` or `.agents/skills` directory.

Sources read: root `AGENTS.md`; baseline README, Product, Domain, Architecture, UI,
Frozen UI Rules, Execution Protocol and V1 DoD; `CONTEXT.md`; historical protected
`docs/PROJECT_STATUS.md`; ADR 0006/0007; S5 Agent/runtime, Business closure and
remediation task records; CR-S5-001; the current real-product-flow repair record;
frontend F9 audit and implementation mapping; Business publication, Agent assembly,
Agent entry, Agent runtime TEST and remediation HTTP v1 contracts. P0 > P1 > P2 >
P3 > P4 > P5 governs every change.

## Ownership and acceptance

- Business: existing capabilities/publication context, exact Frozen source,
  candidate preparation, Query/Action tests, retained evidence, explicit TEST
  publication and disable.
- Agent: existing Builder and TEST contexts, exact published capability assembly,
  Instructions and Extra Knowledge reference editing, freezing, entry policy,
  TEST claim/evidence, explicit availability deployment and disable.
- Validation: permission failures, optimistic revision conflicts, repeat requests,
  lost responses, incomplete prerequisites and non-success states remain visible;
  no response, pending intent or stale evidence can produce a success claim.
- Runtime integration: the coordinator owns `main.py`, `agent/composition.py`,
  local credential composition and `tools/local_acceptance/`. Shared `App.tsx`,
  `http.ts`, `access.ts`, `service.ts`, contracts, migrations and permissions remain
  unchanged in this worktree. New test tools are separately named and isolated.

Local checkpoints are authorized. No push, PR, rebase, reset, clean, production
operation, real credential access or paid request is performed. Stop after this
task's handoff; no automatic next phase.

## Evidence boundaries discovered before implementation

Saving or freezing Extra Knowledge references is supported by Agent assembly v1.
The existing Agent TEST model policy resolver rejects unresolved knowledge with
`agent_knowledge_policy_unresolved`; reference editing does not imply retrieval or
runtime support. Knowledge engine integration remains coordinator-owned.

Agent runtime testing proves only the retained `selected_query` scenario, not all
Actions, real model quality or PROD. Passing TEST does not automatically enable an
entry. Create Agent has no idempotency contract; an unknown create cannot be
silently retried. Query candidate tests also have no idempotency key; Action tests
retain exact intent/key/input and require successful Runtime evidence followed by
separate evidence recording and publication.

## Delivered behavior

The real Business capabilities page now selects an exact Frozen declaration and
prepares its candidate. Query tests record backend evidence. Action tests require
an existing matching TEST deployment or task, explicit Human confirmation, a
retained intent, successful Runtime command readback, and a separate evidence
record. Neither a 202 response nor a successful test automatically publishes.
Publication and disable require explicit actions and canonical readback.

The Agent Builder edits Instructions, exact model/Extra Knowledge references and
channel intent using the existing draft CAS contract. Freeze navigates to the
exact immutable version. The TEST page saves explicit entry selectors, Human
audience and channels, submits a keyed claim, reads retained execution evidence,
and explicitly enables or disables TEST availability. A saved enabled record is
labelled historical persisted state, not proof of current entry admission.

Rejected writes preserve editable input. Uncertain configuration/availability
writes use read-only recovery. Action and Agent TEST recovery store opaque
provenance and input fingerprints in same-tab session storage, never input text or
tokens. Users re-enter original input to recover the original key; a new config
requires an explicit choice retaining the old unknown envelope. Concurrent
revision conflicts preserve input and require explicit comparison/reconfirmation.
Identity changes and unmounted requests cannot update the active session.

## Validation and evidence

Final full web validation passed: 119 Vitest files / 1,454 tests, ESLint with zero
warnings, nonincremental TypeScript, and Vite build. The build retains the existing
large-chunk advisory. The 122 focused lifecycle tests are included in that total.
The fixture has 14 passing isolation tests; Ruff, scoped mypy and the baseline
validator pass. The F9 anti-drift self-test passes as a guard self-test only.
Independent code review found no remaining P1/P2 findings. Screenshot inspection
confirmed the private three-column layout and long-hash wrapping; this is not
human Figma sign-off or complete responsive acceptance.
All generated logs, browser screenshots and source/artifact hashes remain ignored
under `.local/test-lifecycle/`, `.local/test-lifecycle-browser/` and
`.local/frontend-f9-antidrift/`; they are not repository deliverables.

The separately named fixture runs real PostgreSQL, platform HTTP services and the
locked Linux Gateway payload
`e12d9dba1c8c28c2fe27a88defbb13383845a4946cf0625af304904d6224f672`.
It uses synthetic identity, model and Workflow execution ports; it never loads a
real credential file. It rejects inherited operational configuration and only
creates uniquely named, loopback-bound ephemeral containers using approved pinned
images with `--pull=never`. No shared database or existing profile is used.

Real HTTP smoke covers 401/403, missing evidence, candidate/publication/freeze
idempotency, concurrent draft 200/409, stale configuration, changed-input key
conflict, missing deployment result, and actual response-body loss followed by
same-key Action/Agent recovery. Actual App Chrome covers Query publication,
Agent create/assembly/configure/freeze/test/enable/disable, a fresh synthetic login
reading retained evidence, Action start/command/evidence/publication, publication
disable and a separate ungranted Human's 403. A separate transport-fault browser
suite exercises UI denial, lost response, conflict and unproven/pending outcomes;
that suite is labelled as transport-double evidence, not backend integration.

The final full App browser artifact is
`real-api-20261010015613609-756ec9ca`; the transport-fault artifact is
`transport-20261010015600064-8da39d1c`. Both record zero page errors/external
requests and unchanged sources during their run; the real run records 44 stable
build hashes. A later narrow Business Action rejection/storage-exception guard
was verified with two regression tests and the full web suite/build; the browser
suite was not repeated for that exception-only change. The real HTTP report is
`http-concurrency-loss.result.json`. All owned fixture services exited normally;
the final cleanup record confirms zero remaining owned containers and no
persistent test volumes.

Reproduction uses existing approved Node/Python dependencies. From `apps/web`,
run `vitest run`, `eslint . --max-warnings 0`, `tsc --noEmit --incremental false`
and `vite build`. For the real App fixture, build to a dedicated output directory
with `VITE_DATA_MODE=api`, then run `tools/test_lifecycle_fixture.py --frontend
<api-dist> --gateway-install <verified-install> --port <free-loopback-port>` with
`PYTHONPATH=.:apps/api:apps/api/tests:services/workflow-adapter`. Run
`tools/test_lifecycle_http_smoke.py --origin <origin>` against that fixture. The browser
runner is `tools/frontend-test-lifecycle-browser.cjs`; provide explicit
`PLAYWRIGHT_MODULE`, `CHROME_EXECUTABLE`, and either
`TEST_LIFECYCLE_API_ORIGIN`/`TEST_LIFECYCLE_FRONTEND_DIST` or a dedicated
`TEST_LIFECYCLE_FIXTURE_PORT`. Use a clean environment and fresh isolated Chrome.
The fixture must be stopped normally to release its owned resources.

## Remaining gates and handoff

- Extra Knowledge supports reference editing and freezing only. Retrieval and
  knowledge policy execution remain an explicit runtime blocker.
- Agent passed evidence covers only `selected_query`; an Action-only Agent has
  no supported pass path in the current contract. Business Action start is
  independently exercised; all task-action combinations are not browser-proven.
- Business authoring/declaration/freeze and Workflow deployment use their
  existing owning flows. This task does not add a Workflow deployment UI.
- Same-tab storage recovery is not a cross-device or cross-tab recovery service.
  Query tests have no keyed request or independent evidence GET contract.
- Real IdP/model quality/Flowable/knowledge retrieval/channel delivery, PROD,
  third-business acceptance and human visual approval are not claimed.
- The coordinator's production runtime composition patch is separate. This
  fixture uses the existing explicit runtime-service injection point; integrating
  both commits still needs coordinator-owned combined validation.

No frozen contract, migration, permission rule, shared runtime composition or
protected path changed. No unresolved Source-of-Truth conflict was found. The
next ready action is coordinator review/cherry-pick and combined validation; this
window stops after its local checkpoint handoff.

## Follow-up: original Action recovery after completion — 2026-10-10

Entry checkpoint: `8409fef25dbf16eab4ab578e67de96cdc9aec072`. The user explicitly
requested a Chrome check of the final storage-exception branch, then prioritized
an independent review's P2: a Task Action could complete after its response was
lost, while a refreshed current SELF task read returned 403 and hid the original
request's recovery form. A second Chrome check reproduced the same-page storage
exception path clearing confirmation while the retained submission stayed locked.

These are frontend recovery defects, not reasons to relax runtime authorization.
The existing Business publication contract and `BusinessCapabilityActions` permit
actor/key/full-input matching replay against the retained `command.before` while
rechecking current Human, capability, role/organization and task-action authority.
Current task read and original command receipt authority are intentionally separate.

The narrow repair derives blank re-entry fields from the currently readable exact
Frozen Business Version and matching candidate. It never loads current task values
into recovery. Original target/action/revision/target Human/key remain fixed in the
retained envelope. A matching fingerprint and explicit Human confirmation precede
POST; incorrect fields/comment send no POST. Missing/mismatched Frozen schema remains
blocked. Current task 403 remains visible; successful receipt recovery is not itself
Action evidence or publication. A rejected retained request can be explicitly
rechecked without requiring the current task projection to become readable.

Only the Business client/component/tests, separately owned browser harness and one
isolated backend regression tool belong to this repair checkpoint. No backend
product, contract, permission or shared assembly change is required. Uncommitted
mixed-Agent fixture exploration and the S7 design are deliberately excluded from
this checkpoint and remain deferred until the P2 handoff.

Verification completed on the final narrow source:

- Business focused checks: 50 tests pass. Full Web: 119 files / 1,466 tests pass;
  lint, TypeScript, build, baseline validation and diff checks pass. The build
  retains the existing large-chunk warning. Independent narrow review found no
  remaining P1/P2.
- Fresh isolated Chrome: eight recovery cases pass, plus the original eight-group
  transport fault chain. Wrong fields/comment cause zero POST; explicit marker
  recheck causes zero HTTP; storage get/remove exceptions recover on the same page
  and after reload. Task current-read 403 and authoritative replay 403 remain
  visible. Restored synthetic authority still requires explicit same-body/key
  submission, with one synthetic transport effect. Both reports have no page
  errors, unhandled rejections, external requests or source changes during the run.
  Evidence: `.local/test-lifecycle-browser/transport-20261010021701346-9dbd7f2b/`
  and `transport-20261010021754738-8803ef25/`. Screenshots were inspected; isolated
  Chrome and the owned frontend server were stopped.
- `tools/test_lifecycle_task_recovery_test.py` passes against a fresh isolated real
  PostgreSQL database and public ASGI routes. The first response body is discarded;
  natural SELF ownership loss then returns 403 for current task/interaction reads.
  Two original-body/key recoveries return 202 and the same intent/command; changed
  comment or revision returns 409; two worker dispatch attempts yield one effect.
  Removing the current task-action grant causes replay and receipt reads to return
  403 without changing historical task/command/receipt facts. Ruff, formatting and
  scoped mypy pass; owned database cleanup succeeds. Evidence:
  `.local/test-lifecycle/task-self-recovery-asgi.log`.

Status: `PASS_WITH_LIMITATIONS`. Chrome uses the explicitly labelled public UI
service transport double; the separate real-PG check uses in-process public ASGI,
synthetic IdP/Workflow ports, and no TCP/browser. These are complementary checks,
not a newly repeated combined Chrome-to-PG or real external engine acceptance.
The next ready action is coordinator cherry-pick of the entry checkpoint plus this
narrow repair and combined validation. Mixed Query+Action execution and the S7
reviewable design remain separate follow-up deliverables.


## Follow-up: ordinary Conversation normalization and mixed execution — 2026-10-10

The parent explicitly authorized the narrow ordinary-Conversation client repair after
its P2 was found while validating the mixed Query/Action chain. Work continues on the
same independent branch; `977d5a4` separately fixes the S7 design/split document only.
Neither checkpoint integrates the coordinator's newer runtime/knowledge assembly.

A new Action preparation previously sent string fields/comments unchanged while the
existing Pydantic DTO stripped Unicode White_Space from their edges. The server could
persist a valid offer and return 201, but the client's exact request comparison then
rejected it and prevented Human confirmation. The repair normalizes only newly
prepared Action editable defaults/fields, comment and idempotency key before local
validation, POST and strict response comparison. It preserves interior content,
Unicode composition, nonstring scalars, omitted/null fields, readonly facts, unknown
field rejection and already retained request bodies. It does not relax response
source checks or re-normalize a historical confirmation.

Unicode handling matches the existing two server rules: Pydantic strips White_Space
but retains FEFF and U+001C–U+001F; S3's Python required-value check additionally treats
U+001C–U+001F as blank. JavaScript trim is not an equivalent substitute. The owning
product change is limited to `conversation-runtime.ts` and its existing unit test.

The isolated fixture now routes an explicit synthetic Action marker through the real
ordinary Conversation router, retained Human confirmation, fixed Linux Gateway and
S3 command admission. Query-selected Agent TEST evidence remains the only passing
Agent evidence. Ordinary Action execution does not create an Agent passing result.
Each unexecuted confirmation gets one Gateway attempt in this disposable fixture;
unknown delivery is retained as an error, never automatically retried. Fixture-only
resource logs record exact owned container IDs/ports without credential values.

Final source verification: 90 focused client checks (50 added), full Web
119 files / 1,516 tests, lint, TypeScript and build pass. The existing build chunk-size
warning remains. Independent narrow review found no remaining P1/P2; source diff
checks pass. The fixture has 16 passing unit checks.

Real HTTP/PG/Gateway evidence is saved separately in
`.local/test-lifecycle/action-http-normalization-final.result.json`, with source hashes
in the matching `.sources.json` / `.verification.json`; all eight tracked hashes were
unchanged during execution. Raw Unicode and normalized requests recover the same
message/offer/confirmation under the same key; semantic input changes return 409.
Whitespace-only messages reject with 422; an optional whitespace-only field becomes
an empty value under the existing contract. S3 retains normalized nonempty fields.
Nonowner/false-confirmation/hash/revision denials and unconfirmed text/offers create
no effects; lost confirmation response recovers the original invocation. The ordinary
Start result is `succeeded`, Instance source is `conversation`, external synthetic
effect count increases by one and Agent passing-result count increases by zero.
Disabling TEST availability denies later ordinary Conversation and receipt reads.

Final isolated Chrome passes against the actual App, HTTP API, new PostgreSQL and
fixed Gateway/S3 graph. Evidence:
`.local/test-lifecycle-browser/real-api-20261010025031261-5ec0a94a/report.json`.
The six recorded groups cover Business Query and Action publication, mixed Agent
assembly/freeze/selected_query TEST/explicit enable, ordinary nonempty Unicode input,
nonowner rejection, explicit confirmation with actual response-body loss and same-key
recovery, pending-to-succeeded receipt, GET-only history recovery and disable denial.
One confirmation/execution/effect is added; no Agent passing result is added. Page
errors, unhandled rejections and external requests are empty. Source hashes are stable
and the API artifact is unchanged. Two scoped screenshots were inspected; this is
not human visual approval or a new full Figma comparison.

The earlier Chrome attempt is retained at
`.local/test-lifecycle-browser/real-api-20261010024847042-b28b162c/`: its runner omitted
the real page's explicit “选择其他能力” step when switching from Query to Action on
the same page. The helper was repaired and a fresh database was used; no assertion
was weakened or product source changed to accommodate the test.

Final fixture checks: 16 unit tests, Ruff, format check and scoped mypy pass. All
owned HTTP/browser API processes and PostgreSQL/Gateway containers were stopped and
verified absent; ports 18141/18143 have no listeners. Exact owned IDs/ports and
created/removed correspondence are recorded in
`.local/test-lifecycle/normalized-action-http-resources.json` and
`normalized-action-browser-final-cleanup.json`; the first browser attempt has its
own cleanup record. The earlier disconnected residue was matched to its synthetic
users before targeted cleanup; no shared database, old volume or existing browser
profile was touched. The worktree also retains the earlier failure evidence.

Handoff: `PASS_WITH_LIMITATIONS`. The only product change is the two-file client
repair; supporting changes are the three isolated Python fixture/smoke/unit tools,
two browser runner files and this task record. No backend product, shared assembly,
contract, grant, migration, dependency or protected path changed. No push/PR.

Real HTTP/PostgreSQL/Gateway/S3 acceptance here uses synthetic IdP, model and external
Workflow ports. Chrome covers ordinary Start Action with nonempty normalized string
fields; TaskAction comments and other field types have client unit/DTO checks,
not new ordinary Task Action HTTP/browser execution evidence. Same-Human mid-flight grant revocation, attachments, real
Flowable/model/channel operation, Action-only TEST pass and PROD are not claimed.
Extra Knowledge keeps its prior failure-closed UI boundary: the coordinator confirmed
its newer processing journal is not an Agent knowledge execution port. These checks
are against this independent source/artifact, not combined acceptance with the
coordinator's newer runtime/knowledge/Modal commits. Next ready: coordinator review,
cherry-pick and focused combined validation; S7-A0 stays with coordinator integration.

## Unicode length follow-up — 2026-10-10

Independent review found that frontend UTF-16 length rejected valid non-BMP field
values and prevented recovery of a historical 251-emoji Task comment. New Action
field validation and retained comment/message reads now count Unicode code points,
matching Python/Pydantic. Existing normalization, original retained request/key,
NUL rejection, ASCII Action keys, ownership and upper limits remain unchanged.

Thirteen additional cases cover emoji/CJK extension characters, combining sequences,
field min/max/global limits, 500/501-point comments, 16000/16001-point messages and
lost confirmation recovery with identical body/key. The pre-fix focused run reproduced
seven failures. After the fix, five focused files / 106 tests, full Web TypeScript,
changed-file ESLint and diff checks passed; an independent root run of the runtime
file passed all 85 tests. No new database or browser claim is made for this narrow
client correction. This checkpoint is isolated from S7 governance implementation.
