# S3 — Workflow Runtime Epic

## TASK / STATUS

Phase 4 / S3 — Workflow Runtime Epic, start gate on 2026-09-23.
CR-S3-001 **A1+A2 approved** by the user on 2026-09-23. Implementation has resumed on
the same branch. The pre-approval conflict report and handoff below are retained as history;
their pending/FAIL language is superseded by this approval, not a current acceptance verdict.
S3 final acceptance is **PASS_WITH_LIMITATIONS**; see
[final acceptance matrix](S3-runtime-acceptance.md) for scope, evidence and exclusions.

CR-S3-002 **A approved** by the user on 2026-09-23. Implementation has resumed; the lifecycle
decision is no longer a blocker. CP1–CP6 are complete within the approved TEST-only scope.
The CP1 verification/handoff below is historical evidence, not the current stopping state.

## Approved execution

### CR-S3-002 implementation checkpoints — completed

#### CP6 — dynamic acceptance and final hardening

- All 15 S3 acceptance rows have automated evidence in `S3-runtime-acceptance.md`. Three generated
  Businesses use distinct fields, paths and designated/pool/all-required assignment. Each runs
  deploy/start/task/act/transition/completion/timeline without Business-specific Core, table, page or
  fixed production template. New Frozen deployment leaves old instance/field definitions pinned;
  a real owned-engine restart preserves the same process and task before continuation.
- Public-seam red/green tests fixed three fail-closed gaps: unverified start association,
  unrepresentable input reaching persistence, and finished Human history not reconciled to platform
  task facts. No existing S1/S2 assertion, grant or frozen snapshot changed. No dependency/migration
  was added in CP6. Approved earlier Runtime migrations remain 0008–0013.
- Final backend **676 PASS / 217.04s**; adapter **22 PASS**; frontend **265 PASS / 59 files** plus
  lint/typecheck/build. Ruff, mypy **178 files**, baseline, REST-only boundary **409 files** plus
  negative self-test, offline uv consistency and whitespace checks PASS.
- Real Compose `wf-gate-7e20ebcbbabd` passes the engine gate. Its strengthened platform rerun
  `platform-runtime-final.xml` has **18 tests, 0 failures/errors/skips / 85.917s**, including platform
  version/restart checks. A new project `wf-gate-a5bbeaacd9f1` could not allocate a Docker network:
  all default address pools were exhausted by retained owned test projects. Read-only diagnosis
  and reuse of the inspected prior isolated project resolved execution; nothing was pruned and no
  global setting changed. The gate's bounded platform timeout is now 180s for the added restart.
- Final real browser `2026-09-23T00-03-07-391Z` PASS, including timezone-bearing datetime roundtrip.
  A preceding visible test reproduced the datetime-local input rejecting an offset; a generic
  explicit ISO-8601 input preserves the backend contract without guessing timezone. Return,
  applicant supplement, new review, approval, real Timer, status mapping and completed Timeline
  all pass. F9 anti-drift **29 PASS** and negative guard **1 PASS**. Screenshots inspected; human
  visual approval is not claimed. No Figma formal board was changed.
- Earlier Windows 10048 fixture connection failures are retained as historical limitations; the
  unchanged full suite passed after connection churn subsided. No pool, dependency, OS tuning or
  weakened assertion was introduced. Protected paths remain excluded from commits. No S4/PROD,
  push or PR. The final matrix is authoritative over earlier checkpoint pending language below.

#### CP5 frontend — real shared Runtime and visible browser journey

- Based on `78e8075`, existing Runtime/My Work/H5/TEST pages opt into a typed authenticated
  Runtime Repository/Service. Default preview stays unchanged; no business-specific page, new
  navigation, dependency or backend domain change. Server Interaction controls fields/actions.
- One confirmed intent captures immutable task/version/revision and issues one write even after
  duplicate clicks or a lost response. Read-only receipt refresh never replays. TDD reproduced
  mutable target capture, locked inputs after 422 and missing existing Timer metadata in an editing
  proposal, then verified fixes. Unknown outcomes remain blocked for verification.
- Frontend lint/typecheck/build and **265 tests / 59 files PASS**. Existing Vite >500 kB chunk
  warning remains. Real browser evidence `2026-09-22T23-29-01-772Z` PASS: TEST start, invalid-input
  correction, reason guard, return/applicant supplement/new review, approval, actual Flowable Timer,
  explicit status mapping, completed timeline, scoped/global identity and unauthorized empty work.
  Desktop and 390px H5 have no page errors or horizontal overflow. The initial mobile test wrongly
  hard-reloaded a memory-only bearer; using the real visible SSO path fixed the test without changing
  authentication storage. Earlier valid-path browser evidence is retained, not substituted.
- Figma formal U08/R01/T01/R09/R11/R12/H10/H12/H17 inspected; existing tokens/layouts/components
  reused. Screenshots inspected, not human-approved/pixel-identical. Real stable IDs/event density
  differ from illustrative text; separate runtime metrics do not invent SLA or successful Business facts.
- Agent-context view requires explicit Business filter and shares real task IDs. No authoritative
  Agent assembly/Conversation Runtime is claimed; API-mode absence is explicit. Backend gaps and
  implementation mapping updated; domain glossary distinguishes Runtime Interaction from permission
  and execution. No protected path touched. Continue CP6 A/B/C and final regression; S3 not complete.

#### CP5 query foundation — shared facts and server Interaction projection

- Previous recovery checkpoint: `bd429e5` (local only). Shared task/instance/deployment keyset
  queries and exact-version Interaction/Start projections require current Human and S1 facts.
  Business filters grant nothing; completion authority does not imply task read, and instance read
  does not imply task read. Empty filtered pages retain their continuation cursor.
- Interaction fields come only from the pinned visible UI declaration. Editable fields, action
  state/rules and eligible targets reuse the authoritative command service. Projection creates no
  task/event/command; final submission still rechecks every condition. Safe diagnostics are separate
  from the Business Timeline and do not grant general Trace/Audit access. No migration/dependency.
- Public PostgreSQL/HTTP tests cover current revocation/disabled/Service denials, exact identity
  across global/business projections, 101-occurrence pagination, hidden fields, input-dependent
  rules, current targets, independent instance/task read and causal timelines. The synthetic paging
  fixture is not a claim of parallel BPMN support. OpenAPI is generated from the typed route models.
- Full regression first exposed a pre-existing intermittent order defect: same-timestamp causal
  events were ordered by random UUID. A fixed reverse-ID public Repository regression failed, then
  passed when event/Outbox/timeline reads honored stored causes. No fact timestamp was rewritten and
  no old assertion was weakened. Focused event/task/query suite: **15 PASS**.
- Latest full backend **665 PASS in 204.48s** (unchanged S1/S2, PostgreSQL, rollback). The preceding
  run had 662 PASS and three Windows 10048 connection-setup failures; after TIME_WAIT returned to
  zero the unchanged suite passed. No OS setting, connection pool, dependency or retry was added.
- Real Compose `wf-gate-b15924f0fe6f` **PASS: 15 platform cases, 0 failures/errors/skips**. Actual
  return/Timer completion now also verifies shared task IDs, declared actions, pinned Start schema,
  retained timeline and completed detail. Owned services stopped with evidence/volumes retained.
- Ruff/mypy (**175 files**), baseline, REST boundary (**400 files**, negative self-test), offline
  uv lock consistency PASS. Frontend work is underway separately and is not part of this checkpoint;
  its new Service/Repository tests currently pass, but no S3 browser/visual or final acceptance claim.
  Continue CP5 real frontend and CP6 dynamic A/B/C acceptance. No S4/PROD, push or PR.

#### CP4 recovery continuation — retained intervention and classified failures

- Previous event checkpoint: `f092d80` (local only). Re-observation can resolve an unassigned
  intervention using the same Frozen selector and current Human/role/scope/precondition facts.
  The stable task occurrence, earlier intervention and participant history are preserved. No
  administrator fallback, engine reassignment, grant or version rewrite is introduced.
- Additive `0013_runtime_diagnostics` retains independent task-read, workflow-read and Timer
  execution evidence with deduplication, causal recovery and atomic Outbox. Technical diagnostics
  do not run Business Status mappings. A missing Timer dead-letter job is not proof of repair;
  Timer intervention remains until independently verified Workflow completion.
- Safe HTTP command/error projections distinguish reread, correction, conflict, intervention and
  unknown/reconciliation. Dispatching/unknown writes cannot be automatically replayed. The worker
  records controlled observation errors without leaking engine exception bodies or credentials.
- A public-monitor regression reproduced completion despite failed task observation, then passed
  after preventing observation effects until task reads succeed. Lifecycle reads can still diagnose
  engine problems; they cannot fabricate completion while task facts are unverified.
- Full backend **657 PASS in 190.49s**, including unchanged S1/S2, PostgreSQL and migration rollback.
  The final task-read barrier was added afterward: its full diagnostic suite **3 PASS**, plus the
  real gate below. Adapter **21 PASS**; Ruff/mypy (**170 files**), baseline, REST-only boundary
  (**392 files**, negative self-test), offline uv consistency and whitespace checks PASS.
- Real Compose `wf-gate-44af5beb0493` **PASS**, **15 platform cases, 0 failures/errors/skips**.
  Exact public dead-letter Timer reads work against the approved engine; real return, Timer,
  status mapping, completion, restart and prior task management/aggregation gates remain green.
  Actual Timer execution fault injection is not claimed; failure/foreign-association cases use
  the public external-engine seam with real platform persistence. Owned services stopped.
- No frontend change: prior **256 tests**, lint/typecheck/build remain the latest frontend evidence.
  No new browser/visual claim. All 32 protected hashes match. Full S3 remains in progress: shared
  queries, server Interaction projection, frontend/Figma/browser and final dynamic A/B/C acceptance
  are next. No S4/PROD, dependency, push or PR.

#### CP4 event continuation — explicit status effects and verified engine observations

- Prior graph checkpoint: `1104767` (local only). Additive `0012_runtime_event_context` retains
  event node/outcome, causal link, status before/after, controlled diagnostics and engine-occurrence
  identity. No dependency, grant, provider-private table or existing Frozen snapshot was changed.
- Public Runtime/Task Service and Repository tests first reproduced missing status effects and
  missing action-executed facts. Task creation/assignment, successful action execution, aggregate
  completion and verified start events now use the pinned explicit mapping in the same transaction
  as their facts and Outbox. Ambiguity/unknown typed predicates retain the observed fact and original
  status with causal intervention evidence. Terminal Business Status cannot implicitly reopen.
- Tests verify full transaction rollback of task, receipt, status and Outbox, exact-cause evidence,
  no duplicate dispatch effects and a pending-action barrier so new observations cannot overtake
  the reserved field/instance revision. Existing Human participant facts remain retained.
- Read-only Runtime observation validates exact historic process, definition and platform business
  key, then bounded complete activity pages. Configured Timer occurrences deduplicate before mapping;
  independently verified process completion waits for reconciled platform work. Absent, unavailable,
  wrong-version/instance, duplicated, undeclared, unfinished and incomplete history changes no facts.
- Real gate `wf-gate-9e2503788b98` exposed legitimate sequence-flow history being rejected as an
  unknown node. Bounded public REST metadata inspection identified the exact cause; no credentials
  or business fields were printed. A minimized public-observer regression first failed, then passed
  after checking sequence-flow identity against the same Frozen graph. Unknown flows still reject.
  The original real return/Timer case also passed on rerun; the inspected services were stopped.
- Latest real Compose `wf-gate-98247bde0c69` PASS: **15 platform cases, 0 failures/errors/skips**.
  The return journey now edits a declared field as the original applicant, retains prior review facts,
  and verifies one Timer event and terminal Workflow State. Two configurations prove no Business
  inference without mappings and the explicit Timer -> status -> completion -> status chain with
  mappings. Repeat observation is idempotent; associated Outbox facts persist.
- Checkpoint validation: full backend **631 PASS in 174.41s**, including unchanged S1/S2,
  PostgreSQL, migration up/down and unknown-reference rollback protection. Adapter **20 PASS**,
  Ruff/mypy (**163 files**), baseline, REST-only boundary
  (**383 files**, including negative self-test), offline uv consistency and whitespace checks PASS.
  Frontend unchanged since its latest **256 tests / 58 files**, lint/typecheck/build PASS at the prior
  checkpoint; no fresh browser/visual acceptance is claimed. All 32 protected hashes still match;
  explicit staged paths and the full staged diff were inspected before the local checkpoint.
- This is not full S3 acceptance. Assignment intervention recovery, durable failure diagnostics,
  shared task/instance queries, server interaction projection, real frontend/Figma/browser wiring
  and final A/B/C acceptance remain in scope for continuation. No S4/PROD, push or PR.

#### CP4 graph continuation — declared outcomes, applicant supplement and Timer

- Prior required-work checkpoint: `27e74bf` (local only). Under the approved typed v2 extension,
  optional original-applicant selection and literal-duration Timer declarations preserve absent-field
  serialization for older v1/v2 snapshots. No existing Frozen record or running instance is rewritten.
- The controlled compiler validates BPMN connectivity, exclusive outcome paths and Human return
  targets, then emits only owned digest-based conditions and Timer XML. Harmless connectivity
  references are checked; ambiguous outcomes, undeclared paths, invalid durations and source
  expressions reject. Flowable, not platform code, traverses the graph and schedules the Timer.
- Original-applicant supplement uses the stored applicant and current explicit S1 grants, not the
  caller or conversation user. Role needs/bindings are authored through public Modeling/Role seams.
- Real Compose `wf-gate-915810aecb8e` PASS: **14 platform cases, 0 failures/errors/skips**. New
  journey returns to applicant-only supplement, rejects a different Human, resubmits to a new review
  occurrence in the same instance/version, approves to a real Timer job, and observes historic
  engine completion. Earlier review facts and the independent initial Business Status remain.
- Red real gate `wf-gate-665a0ab827e2` exposed an unqualified generated `tFormalExpression` XML
  type; bounded engine logs identified the namespace failure. Namespace-qualified output and an
  explicit regression assertion fixed it. The REST completion test first exposed the missing atomic
  route digest; adding that owned variable restored the exact request assertion. No assertion removed.
- Checkpoint validation: full backend **609 PASS in 152.96s** (unchanged S1/S2, PostgreSQL and
  migration regression); adapter **19 PASS**; Ruff/mypy (**156 files**) PASS; baseline/boundary
  (**374 files**, negative self-test)/offline uv consistency PASS. Frontend freshly rerun:
  **58 files / 256 tests**, lint/typecheck/build PASS; existing >500 kB chunk warning remains.
  A prior full run had 608 PASS plus one fixture-setup Windows 10048 connection error, and an
  adapter empty-response test failed transiently. The isolated adapter test and unchanged suites
  subsequently passed. TIME_WAIT count fell from 6151 to 1110 before the full rerun; no OS setting,
  dependency, pool, retry or assertion was changed. This is correlation, not a proven root cause.
- All 32 protected-file hashes match the initial snapshot; full staged diff reviewed. Live Figma
  H10/H12/H17 and R11/R12 were read for shared-task, confirmation, return and independent-state
  constraints; no Figma/UI source was edited and this is not browser/visual acceptance.
- This is partial CP4, not S3 acceptance: platform Timer events/instance completion synchronization,
  status mapping, intervention/recovery, shared query/interaction APIs, frontend/Figma/browser and
  final dynamic A/B/C acceptance remain pending. No new dependency or migration in this slice.

#### CP3 continuation — required work and current eligibility

- Prior management checkpoint: `378c898` (local only). No migration, dependency or S1/S2 contract
  change in this slice. Completed platform participant facts remain immutable.
- Public Service/Repository tests cover all-required/any-one, every added-work placement, blocked
  out-of-order handling, repeat dispatch, restart reads, retained earlier results and atomic Outbox.
  Concurrent opposite outcomes at the same revision reserve only one command and one final result.
- Regression tests first exposed local-only progress ignoring a pending engine delegation. Dispatch
  and read-only recovery now refuse that progress; no external write is used to repair the mismatch.
- Eight scope-revocation negatives first failed for already claimed/transferred/delegated/added work,
  both at request time and after enqueue. Current eligibility now follows immutable successful
  creation evidence and the pinned scope; disabling a unit denies the next handling/dispatch while
  retaining participants. No role or policy grant is inferred from assignment provenance.
- Real Compose `wf-gate-d6ada4dbfd78` PASS added 12 real designated/multi-person/any-one x
  no-added-work/before/after/parallel cases to the prior full platform journey. Each observes the
  real historic task after actions: only final aggregate completion ends it. The prior run
  `wf-gate-df3a087d5532` failed test collection due to a missing pytest import; adding the test
  import fixed collection without changing acceptance assertions. Later gate runs also record
  structured test counts and reject empty/skipped acceptance runs.
- Latest real Compose `wf-gate-7bbb0a884413` PASS after scope enforcement, with **13 platform
  integration cases, 0 failures/errors/skips**. Full backend **597 PASS in 154.18s**, including
  unchanged S1/S2 and PostgreSQL; adapter **19 PASS**; Ruff/mypy (**153 files**) PASS;
  baseline/boundary (**371 files**, negative self-test)/offline uv consistency PASS. No frontend
  change since its prior 256 tests/lint/typecheck/build PASS. All 32 protected-file hashes remain
  unchanged; complete staged diff reviewed. Runtime browser/visual acceptance remains pending.
- Full CP3/S3 remains pending: rule recovery, return/supplement graph, Timer/status/events,
  interaction projections, frontend/browser/Figma and final dynamic A/B/C acceptance.

#### CP3 continuation — management effects and owning-instance termination

- Prior completion checkpoint: `78c6694` (local only). No new migration or dependency in this slice.
- One public REST operation per Claim/Release/Transfer/Delegate/Resolve/Cancel effect. Delegation
  retains the original owner and returns its result without advancing. Owning-instance cancellation
  (including authorized original-applicant Withdraw) closes open work atomically while retaining
  completed task/participant history, explicit events and Outbox. Business Status is independent.
- Unknown effects never replay. Assignment markers and exact current delegation/assignee facts are
  used for read-only management reconciliation; cancellation requires exact historic process,
  definition, platform business key and unique delete reason. Wrong-definition observations remain
  unknown. Claim/resolve evidence is state observation, not a fabricated engine callback.
- Public S1/Service/Repository tests run the pool -> claim/release -> transfer -> delegate -> result
  -> owner confirmation journey, with both normal and deliberately lost external responses; cancel
  and withdraw also preserve earlier completed facts and close parallel open platform occurrences.
  The additional occurrences in the engine-port test are synthetic observations, not real BPMN
  parallel/loop execution evidence. A non-applicant cannot withdraw.
- Real Compose `wf-gate-737f862af25b` PASS added the full pool/transfer/delegate/owner-confirmation
  journey; latest `.local/workflow-gate/wf-gate-622a6d1691f0/result.json` PASS additionally verifies
  actual owning-instance Cancel and original-applicant Withdraw with historic reason retention.
  Real response-loss injection remains the completed-task scenario; management loss cases above
  use the explicit external engine port, not a claim of real network fault injection.
- Checkpoint validation: full backend **578 PASS in 123.62s**, including unchanged S1/S2 and
  PostgreSQL; adapter **19 PASS**; Ruff PASS; mypy **151 files PASS**; baseline/boundary
  (**369 files**, negative self-test)/offline uv consistency PASS. Frontend is unchanged since
  256 tests/lint/typecheck/build PASS earlier this turn; Runtime browser/visual acceptance remains
  pending. All 32 protected-file hashes match the start snapshot. Complete staged diff reviewed;
  no protected path or generated local evidence is included.
- S3 remains in progress: full multi-person/any-one/added-work persistence and real matrix, advanced
  graph/return/supplement, runtime Timer/status/events, controlled intervention/recovery,
  frontend/Figma/browser and final dynamic A/B/C acceptance remain pending. No S4/PROD, push or PR.

#### CP3 continuation — durable completion commands

- Task foundation saved in local `cd1f015`; this continuation remains within CR-S3-002 A.
- Additive 0011 stores immutable typed action plans and guards command identity/state/revision.
  Enqueue atomically reserves a task revision with an action-requested event and Outbox. One
  unresolved action per instance serializes field/cancellation effects. Exact participant IDs
  survive restart; success/failure persistence rolls back atomically and preserves completed facts.
- Public Human Task action/read routes and task command receipts use verified Human actors,
  distinct current S1 grants, Frozen configuration, actor relations, typed fields/rules and
  current target eligibility. The worker checks current authority again before its single write.
  Concurrent HTTP requests for one revision yield one 202 and one 409, with one durable request.
- The completion adapter writes a unique task/command marker atomically with the outcome.
  Unknown completion remains reserved; exact historic task and matching process marker restore
  success without another external write. No engine-private DB, provider types or dependency added.
- Real Compose `.local/workflow-gate/wf-gate-4a77438af70e/result.json` PASS: original gate, prior
  deployment/start/observation and now real task completion with deliberately lost response,
  recovered by the actual standalone worker. Red run `wf-gate-768d582acd79` first demonstrated
  the missing worker dispatch integration; wiring it enabled the unchanged acceptance assertion.
- This is not full CP3/S3: Claim/Release/Transfer/Delegate/Resolve/Cancel engine effects, advanced
  graph/Timer/status integration, intervention recovery, list/dynamic interaction projections,
  Figma/frontend/browser and final A/B/C acceptance remain to implement. Non-enabled task effects
  fail explicitly without an engine write. No full action-matrix or final runtime acceptance claim.
- Checkpoint validation: full backend **574 PASS in 113.75s**, including unchanged S1/S2,
  PostgreSQL concurrent HTTP and composite 0011 rollback; adapter **13 PASS**; Ruff PASS;
  mypy **150 files PASS**; baseline/boundary (**368 files**, negative self-test)/offline uv
  consistency PASS. Frontend remains unchanged since 256 tests/lint/typecheck/build PASS earlier
  this turn; Runtime browser/visual acceptance is still pending. All 32 protected-file hashes
  match the start snapshot. Full staged diff reviewed; no local evidence or protected path staged.

#### CP3 foundation — task observation and Human work semantics

- CP2 continuation saved in local commit `ea1358bf9c015d12ed82b085872fa4a6f9bde03f`; no push.
- Additive 0010 stores platform Human Tasks and participant work records, guarded retained identities,
  exact running-instance/configured-node association and terminal facts. Engine observations use
  explicit source with null Human actor/command rather than fabricated attribution. Task events join
  the owning instance Timeline and atomic Outbox. Composite disposable rollback retains S1/S2.
- A standalone worker reads bounded task pages through the REST adapter, validates exact association,
  and materializes each engine occurrence once. Missing observations never mean completed tasks.
  Platform assignment combines Frozen node Role binding, current Human/role/unit facts and independent
  action permission. Typed rules require one match; no eligible person means intervention, not fallback.
- Approved explicit candidate/participant/delegate/applicant S1 relationship facts do not expand any
  grant or relax disabled/Service/self-approval checks. New optional action target/placement/actor/rule
  declarations preserve old v2 serialization; incomplete historical actions remain non-deployable.
- Public Domain transition tests cover claim/release, all-required/any-one, rejection, delegate result
  versus owner confirmation, permanent transfer, required before/after/parallel work and withdraw/cancel.
  This is Human work aggregation, not platform workflow traversal. The planner is not yet exposed as
  an executable task HTTP command: durable dispatch, real effects and UI acceptance remain to implement.
- Real Compose `.local/workflow-gate/wf-gate-e5a4efd5fbcd/result.json`: original gate and CP2 checks PASS;
  additionally a public-authoring Frozen Human workflow starts in real Flowable and its real task becomes
  a platform task/participant through the actual worker. Earlier `wf-gate-9aa1a674b111` failed because
  the new test setup reused an immutable policy revision ID; new revision IDs retained the same grants
  and the corrected run passed. No S1 constraint or assertion was weakened.
- This remains partial CP3, not final S3: task action persistence/engine execution, extended graph and
  Timer/status mapping, frontend/browser/Figma and final dynamic A/B/C acceptance are still pending.
- Checkpoint validation: unchanged full backend **572 PASS in 110.27s**, including dedicated
  PostgreSQL and S1/S2 regressions; adapter **12 PASS**; Ruff PASS; mypy **144 files PASS**;
  baseline/boundary (**360 files**, negative self-test)/offline uv lock consistency PASS.
  Two preceding full runs hit Windows connection error 10048 (one test connection, one fixture
  teardown); the isolated test passed, and the final unchanged suite passed after TIME_WAIT
  connections naturally fell from thousands to 116. No OS setting, connection pool, retry,
  assertion or dependency was changed. This is observed environment correlation, not a proven
  operating-system root cause. Protected 32-file hashes still match the initial snapshot.

#### CP2 continuation — controlled start, recovery and worker

- Local foundation commit `4e0167558d6e598cd50e828dcc053b7b9e17146d` preserved the first tracer bullet.
- Added public start/instance query, current Business read/execute checks, typed Frozen-field input
  validation and 0009 immutable instance association guards. No Platform grant implies Business access.
- Added read-only recovery for lost deploy/start responses and a bounded standalone worker. Unique
  exact matching is required; no-match/ambiguous/unavailable results stay unresolved without replay.
  Keyset paging continues beyond 100 unresolved commands; exact receipt/revision and binding rowcount
  protect persistence. HTTP still only enqueues, and the worker refuses ambient request transactions.
- Real Compose `.local/workflow-gate/wf-gate-4016e0419ce3/result.json`: PASS original gate plus platform
  deploy/start, injected lost-successful-response recovery without duplicate engine records, and the
  actual standalone worker entrypoint. Injection is explicit; real health timeout remains the separate
  original gate case. Prior invocation `wf-gate-3b768fffbcd0` omitted the dedicated platform test DSN,
  so fixture setup failed before platform assertions; corrected invocation passed without test changes.
- Full task lifecycle, compiler expansion, Timer/status integration, frontend/browser and A/B/C final
  acceptance remain in progress, not implied by CP2. No new dependency, push or protected-path edit.
- Checkpoint validation: backend **548 PASS in 109.82s**, including unchanged S1/S2 and guarded
  PostgreSQL migration tests; adapter **11 PASS**; Ruff PASS, mypy **130 files PASS**;
  baseline/boundary (**344 files**, negative self-test)/offline uv consistency PASS. Frontend code
  is unchanged since this turn's **58 files / 256 tests** and lint/typecheck/build PASS. No browser
  or visual acceptance claim is made for the unfinished Runtime integration.

#### Earlier CP2 tracer bullet evidence

- Approval A is recorded in the owning Domain baseline; the original matrix is retained.
- Typed pool/rule-based/multi-person/any-one declarations preserve old v1 and v2 serialized shapes.
- Additive 0008 owns TEST deployments, stable instances, durable command receipts, events and Outbox.
  Immutable version/artifact and exact engine mappings are preserved. Service/Repository tests
  verify duplicate keys, conflicts, restart reads, atomic evidence and rollback with S1/S2 retained.
- HTTP deployment/query/receipt routes enforce current explicit TEST deployment authority. No
  administrator bootstrap or freeze/execute alias grants deployment. Start Domain/dispatch uses
  separate existing exact Business execution policies; no public start endpoint yet.
- Worker commits intent before REST, checks current S1 again, rejects ambient HTTP transactions,
  never repeats a dispatching/unknown/succeeded write. Disabled queued actors fail closed.
- Real Compose evidence `.local/workflow-gate/wf-gate-14db4bc726f6/result.json`: PASS for original
  GATE-WF-01 scenarios plus Frozen -> platform deployment -> exact process instance using the
  public dispatcher, real PostgreSQL and real REST. Workflow completion leaves Business Status
  unchanged without a mapping. Synthetic local actors/data only; no private engine SQL.
- This is a CP2 tracer bullet, not full CP2/S3 completion: task execution, expanded compiler,
  reconciliation, public start/instance APIs, UI, timers/status mapping and final A/B/C remain.
  No new decision is requested; continue the approved Epic. Existing protected paths remain untouched.
- Checkpoint verification: backend **539 PASS in 106.81s**, unchanged S1/S2 included; Ruff PASS,
  mypy **128 files PASS**; adapter **10 PASS**; frontend **58 files / 256 tests PASS** with
  lint/typecheck/build PASS (existing large-chunk warning unchanged); baseline/boundary/uv-lock PASS.
  First full backend run had 538 PASS and one fixture connection error (Windows 10048, no test
  assertion executed); dedicated DB was healthy with 4158 TIME_WAIT sockets. The unchanged failing
  test passed alone and the entire suite then passed. No pool, dependency or test relaxation added.
  Protected 32-file hashes match the start snapshot. Browser/Figma anti-drift is not rerun yet;
  frontend code is unchanged. Real Compose services were stopped, their evidence/volumes retained.

- CP0: `67ecf63`, report-only checkpoint.
- CP1 foundation checkpoint: A2's seven independently granted task actions; opt-in typed v2
  declarations, designated-user shape, event/status references and unchanged v1 hash/serialization.
  PostgreSQL save/freeze/history proves old Frozen content survives an explicit new revision.
  This is a partial A1 implementation: other assignment modes and runtime behavior await the
  lifecycle decision. No checkpoint is labelled complete for the whole Epic.
- Confirmed test seams are the approved plan's public Domain/Service/Repository, HTTP, migration,
  WorkflowEnginePort and browser-visible behavior. Existing S1/S2 assertions remain unchanged.
- The remaining stop conditions remain in force, including undefined major cross-module state
  decisions. A1/A2 permits contract extension, not arbitrary lifecycle semantics.

### CP1 verification — 2026-09-23

- TDD: the seven new permission cases first failed as unknown/invalid actions; they now pass
  only with independent grants. No matching complete grant, disabled actor, revoked role,
  Service principal or Platform-only role can authorize them.
- Definition negatives first exposed accepted dangling/duplicate configuration; validation now
  rejects unknown/missing/duplicate task nodes, fields/targets, duplicate actions, non-singleton
  designated assignment, absent completion outcomes and unknown status/event/rule references.
- PostgreSQL test first exposed reuse of a workflow revision with a different runtime definition;
  the public ModelingService now rejects it. Explicit revision 2 freezes separately, preserving
  revision 1's full serialized snapshot and hash. No old test was edited or weakened.
- Full backend: **514 passed in 101.01 seconds**, no skips/failures, dedicated disposable PostgreSQL
  enabled. Includes unchanged S1/S2, migration/rollback and target-safety regressions; 21 new cases.
  The earlier run passed 513 cases; final review added a failing public test proving mandatory
  action confirmation cannot be disabled, then enforced true-only confirmation and reran all tests.
- Ruff: PASS. Mypy: **111 source files PASS**. Frontend CI: lint/typecheck/build PASS,
  **58 files / 256 tests PASS**. Existing Vite chunk warnings remain (main 915.87 kB, BPMN 575.08 kB).
- Adapter public tests: **10 PASS**. Workflow boundary scanner: **319 files PASS**, negative
  self-test PASS. Baseline validator PASS. `uv lock --project apps/api --check --offline`: PASS,
  31 packages; no dependency or lock change. The first attempt via the API Python environment
  found no uv module; the existing installed uv command completed the check, without installation.
- Read-only live Figma R03/H10/H12/H17 checked current action/state specifications. No Figma write,
  frontend code change, browser visual QA, anti-drift browser rerun or new Compose smoke in CP1.
  Prior GATE-WF-01 remains evidence for the unchanged adapter, not proof of S3 execution.

### Archived CP1 handoff (superseded by CR-S3-002 A approval)

| Required field | Result |
| --- | --- |
| TASK / STATUS | S3 Workflow Runtime Epic / FAIL: CR-S3-002 decision blocks full implementation. |
| BRANCH | codex/phase4-s3-workflow-runtime |
| COMMITS / CHECKPOINTS | CP0 67ecf63; partial CP1 foundation and decision report in this enclosing local commit. CP2–CP6 not implemented. |
| WORKFLOW DEPLOYMENT / BUSINESS INSTANCE | Not implemented; no TEST execution or stable instance store yet. |
| RUNTIME STATE MODEL / HUMAN TASK | Typed definition foundation only; persisted runtime state machine pending. |
| TASK ASSIGNMENT | Designated-user declaration only; eligibility resolution and other modes pending. |
| TASK ACTIONS / AUTHORIZATION | Seven new finite S1 actions with independent-grant regression evidence; no runtime command endpoint. |
| CONCURRENCY / IDEMPOTENCY | Existing modeling revision guards preserved/extended; runtime concurrency pending. |
| TIMER / RUNTIME EVENTS | Typed event/status mapping declaration only; S3 timer integration/Outbox pending. |
| FAILURE / RECOVERY / TRIGGER CONTRACT / TIMELINE | No S3 implementation or acceptance yet. |
| DYNAMIC INTERACTION / FRONTEND INTEGRATION | Unchanged; S2 frontend is intentionally v1-only and explicitly rejects v2. CP5 still required. |
| MIGRATIONS | None added or modified; existing rollback tests passed in the full regression. |
| API / CONTRACTS | Existing modeling routes recognize opt-in schema 2 via generated OpenAPI; v1 preserved. New v2 contract documents implemented subset/limitations. |
| TEST RESULT | Backend 514, adapter 10, frontend 256 PASS; lint/typecheck/build/baseline/lock/boundary checks PASS. |
| DYNAMIC WORKFLOW ACCEPTANCE / S3 FINAL ACCEPTANCE | Not run; not complete. |
| BASELINE VALIDATION | PASS. Only approved A1/A2 additions recorded; no lifecycle proposal adopted. |
| SECURITY FINDINGS | No new action inferred from old grants; unknown relationships/state remain deny. No runtime security or penetration-test claim. |
| FILES | Three backend production files, three new public tests, contracts/index/v1/v2, CONTEXT, three baseline records, this task and CR-S3-002. |
| ARCHITECTURE DECISIONS | A1/A2 approval recorded; old immutable facts and finite grants retained. CR-S3-002 remains proposed. |
| LIMITATIONS | A1 is partial; all runtime behavior and final acceptance pending. Automated regression is not live integration or human visual approval. |
| DEFERRED ITEMS | Original S4/S5/S6/S7/PROD boundaries unchanged; no new dependency, push or PR. |
| NEXT READY | Decide CR-S3-002, then finish the definition contract and proceed through CP2–CP6 in S3 only. |

All 32 protected files were rehashed and match the CP0 snapshot; they remain outside the commit.
Domain-modeling separated declaration, grant
and lifecycle effects; TDD validated compatibility/public seams; Figma design-to-code guidance
required inspecting live formal specifications rather than promoting Mock examples to rules.

## Start gate and sources

- Exact requested base: `89da7b3c4d72030e4f87b8bd72a35b246317fdbe`.
- Branch: `codex/phase4-s3-workflow-runtime`, created from that base.
- Existing modified `docs/PROJECT_STATUS.md`, untracked Phase 3 task records
  `PHASE3-SPIKE2-dsh-runtime-adapter.md`, `PHASE3-SPIKE3-keycloak-platform-user-casbin.md`
  and untracked `spikes/**` are protected. SHA-256 snapshot covers 32 non-ignored files.
  The index was empty. This new report is the only owned change.
- Sources read: AGENTS; baseline README and task-triggered canonical baseline files;
  CONTEXT and protected Project Status; ADR index and accepted ADRs 0001–0007;
  S1 records, S2 modeling/acceptance records, GATE-WF-01 record; contracts index,
  Access Control/Business Modeling/Role Catalog v1 and Business Capability schema;
  current S2 typed definitions and S1 action validation; workflow-adapter runbook/public
  port; relevant Runtime/My Work/Dynamic Interaction code and Figma implementation mapping.
- Authority remains P0 Frozen Baseline/ADR > P1 formal Figma > P2 contracts > P3 code >
  P4 fixtures > P5 assumptions. Existing preview behavior is not production authorization.
- Scope: controlled TEST deployment, stable platform instances/tasks, real REST-backed
  Flowable execution, current S1 authorization, independent states, concurrency/idempotency,
  timers, transactional evidence, shared My Work and existing generic frontend integration.
- Acceptance: all 15 requested real runtime scenarios; procurement, ticket and a third
  dynamic Business; unchanged S1/S2 regression, PostgreSQL/rollback, adapter, backend/frontend,
  baseline and Figma anti-drift checks. No weaker substitute is selected here.
- Exclusions: PROD publication, S4 capability execution, DSH, Agent/Conversation/RAG/plugin/
  channel runtime, new production dependencies, private engine databases, push and PR.

## CONFLICT REPORT — CR-S3-001

### Required decision

May S3 make bounded, backward-compatible extensions to **S2's versioned Blueprint definition**
and **S1's finite task-action authorization contract**? The Epic asks for these runtime
capabilities but separately instructs stopping before changing either core contract.
That explicit stopping condition applies; general implementation authority is not an override.

### Evidence and effect

| Source at the requested base | Observed boundary and requested difference |
| --- | --- |
| `contracts/business-modeling.v1.md`, Domain and mutation rules | Blueprint v1 is closed and typed; complete definitions are frozen with an integrity hash. |
| `apps/api/agent_platform_api/business/domain.py:10–13`, `:160–172`, `:288–302` | Unknown fields are forbidden; schema version is exactly 1. WorkflowNode has role/policy/requirement and precondition references, but no typed assignment mode, designated users, action set, delegation/participant or return configuration. |
| S3 request, Human Task and Task Assignment sections | Allowed actions must depend on Business Version and Node Configuration; designated/rule/pool/multi-person/any-one assignment is required where applicable. |
| `apps/api/agent_platform_api/authorization/catalog.py:42–49` | Human Task catalog contains only read, claim, complete, approve, reject and return. |
| `apps/api/agent_platform_api/authorization/service.py:84–85`, `:146–162`; `contracts/access-control.v1.md`, Decision target contract | Unknown actions deny; policies for unknown actions are invalid. S3 additionally names submit, release, transfer, delegate, add participant, withdraw and cancel. |
| `docs/baseline/DOMAIN_MODEL.md:166–169` | Task assignment, ownership, approval constraints and current checks are authoritative facts; arbitrary UI metadata cannot replace them. |
| `docs/frontend/FIGMA_IMPLEMENTATION_MAP.md`, Runtime approval R02/R03/R09/R11/R12 | Existing examples require same-instance return/resubmit, immutable versions and current task authority. They are not a general multi-person/delegation definition contract. |

The missing fields alone are not proof that BPMN cannot encode assignment. However, defining
new platform semantics inside opaque BPMN extensions would still introduce a **new definition
contract**. Putting them in prompts, generic string settings, frontend fixtures or an unversioned
runtime side table would not preserve the required validated, immutable Business Version authority.
Using `complete` or generic `execute` for every new operation would silently broaden old grants:
permission to complete a task must not automatically authorize delegation or cancellation.

This report does **not** assert a conflict between Frozen and controlled TEST deployment.
S3 expressly authorizes that deployment boundary; Frozen alone still grants no execution or PROD
eligibility. Likewise, new runtime tables, REST operations, pagination, APIs and tests are ordinary
authorized S3 work once the contract boundary is resolved. GATE-WF-01 remains PASS.

### Option A — recommended, approve A1 + A2 together

**A1 — explicit versioned S2 runtime-definition extension.** Permit a new Blueprint schema
version for typed node assignment, applicable action configuration and explicit outcome/status
mapping needed by S3. Preserve all v1 reading, validation, history and immutable hashes. Authoring
an executable definition is an explicit new Draft revision and Frozen version, never a rewrite
of an existing Frozen artifact. Missing mandatory runtime configuration fails deployment readiness;
there is no inferred administrator, implicit permission, arbitrary script or hidden default action.

The typed definition must distinguish assignment selection, task actor relationships, permitted
actions and workflow outcomes. Explicit references bind platform users, existing global Business
Roles, organization scope and policies. Node outcomes/return targets and editable fields must be
validated against the exact workflow and data definition, not procurement/ticket conditionals.
Configurations that cannot be unambiguously interpreted remain non-executable. Approval of this
contract extension does not delegate undefined major product semantics: any genuinely unresolved
cross-module state decision still follows the original stop condition 6.

**A2 — explicit S1 action-catalog extension.** Retain the existing six Human Task catalog actions
and add distinct `submit`, `release`, `transfer`, `delegate`, `add_participant`, `withdraw`, `cancel`
actions for the corresponding requested operations. Catalog membership never grants permission.
Require explicit Business/Version-scoped policies plus current actor/assignment/node/state checks.
No alias to `complete`, wildcard, administrator bootstrap expansion, Platform-to-Business grant,
Service-as-Human or cached ALLOW is introduced. New runtime resource mappings must use the owning
domain and explicit policies; existing `business_resource` read/execute grants cannot be silently
expanded into deployment, cancellation or intervention administration authority.

Keep the existing identity/organization/role DTOs and S1 policy semantics unchanged. If typed task
relationship facts need extension, constrain it to representing the approved assignment modes;
do not relax existing deny rules. Record the exact public contract before implementation and tests.

**Option B — owner supplies a narrower acceptance or alternative contract.** For example, limit
runtime to existing action vocabulary and existing expressible definitions. This is not the full
requested S3 and requires an explicit scope/acceptance change; it cannot receive a full S3 PASS.

Decision requested: approve **CR-S3-001 A (A1+A2)**, or specify B. No option is applied by this report.

### Impact, rollout, compatibility and rollback

- Domain/contracts: after approval update owning baseline/CONTEXT terminology as needed, versioned
  Business Modeling and Access Control contracts, generated OpenAPI, and a runtime contract.
  Record durable decisions in an ADR only where justified. Do not modify protected Project Status.
- UI: retain formal page layouts and generic components, and backend-derived action availability.
  Update integration/gap/mapping evidence after implementation. No Figma edit or redesign authorized.
- Persistence: additive platform-owned runtime migrations, stable platform IDs, exact version/engine
  mappings, retained timeline/audit and atomic Outbox. Do not rewrite old migrations or S1/S2 facts.
- Security: every new action requires current S1 authorization. Explicit grants and configuration,
  rather than aliases, prevent old permission sets from acquiring new authority accidentally.
- Dependencies/operations: existing approved stack and REST adapter only; no new package or middleware.
  Controlled synthetic local TEST validation, no production deployment or credentials.
- Existing versions/instances: v1 artifacts retain their exact identity/content. An incompletely
  configured v1 stays readable but fails runtime readiness, unless an explicit validated compatible
  interpretation already exists. Never backfill semantics into frozen data or migrate running instances.
- Rollout: approved contracts first, then public-seam tested runtime slices, then opt-in real frontend.
  Rollback stops new runtime commands and preserves versions, instances and pending evidence. A reader
  that cannot understand a new schema must reject it, never reinterpret it as v1. Destructive down
  is restricted to guarded disposable databases; unknown references must block down atomically.

## Checkpoints and validation after approval

1. CP1: approved contract/baseline extensions, compatibility and explicit runtime-definition tests.
2. CP2: TEST deployment, stable instance/start contract and exact engine/version mapping; real REST
   tracer bullet, current authorization, idempotent writes and reconciliation of uncertain outcomes.
3. CP3: persisted tasks and assignment, server-derived actions, concurrency/revocation/self-approval
   negatives and atomic evidence. No unresolved assignment may skip a node or acquire extra privilege.
4. CP4: real timers, independent status mapping, failure/intervention/recovery and timeline; restart
   persistence, immutable old-instance pinning and Outbox rollback checks.
5. CP5: existing Runtime/My Work/Dynamic Interaction frontend real API wiring and visible browser QA;
   same task IDs in global and Agent-filtered projections; no Conversation Runtime implementation.
6. CP6: A/B/C dynamic real acceptance, all 15 requested scenarios, unchanged S1/S2 plus adapter/PG,
   migration up/down preservation, backend/frontend full checks, baseline and F9 anti-drift.

Use public Service/Repository, HTTP, migration, WorkflowEnginePort and visible browser seams.
Do not weaken existing tests or substitute Mock behavior for real integration acceptance. Each
checkpoint stages explicit owned paths, reviews the complete staged diff, verifies protected hashes
and creates a local commit. Stop at S3 handoff; do not begin S4.

## Archived pre-approval handoff (superseded)

| Required field | Current result |
| --- | --- |
| TASK / STATUS | S3 Workflow Runtime Epic / FAIL: pending CR-S3-001, not a runtime-test failure. |
| BRANCH | codex/phase4-s3-workflow-runtime |
| COMMITS / CHECKPOINTS | CP0 report-only; enclosing commit supplies the SHA. CP1–CP6 not started. |
| WORKFLOW DEPLOYMENT / BUSINESS INSTANCE | Not implemented; existing GATE-WF-01 is not platform runtime acceptance. |
| RUNTIME STATE MODEL / HUMAN TASK | Required separation recorded; no runtime state machine created. |
| TASK ASSIGNMENT / TASK ACTIONS / AUTHORIZATION | S1/S2 untouched; A1/A2 pending approval. |
| CONCURRENCY / IDEMPOTENCY / TIMER | No new S3 implementation or validation. |
| RUNTIME EVENTS / FAILURE / RECOVERY | No new runtime Outbox or recovery implementation. |
| TRIGGER CONTRACT / TIMELINE | Not created. |
| DYNAMIC INTERACTION / FRONTEND INTEGRATION | Read-only source inspection; no frontend changes or live visual acceptance. |
| MIGRATIONS / API / CONTRACTS | None added, changed or executed. |
| TEST RESULT | Report validation only; S1/S2, adapter, PostgreSQL, frontend/backend and browser suites not rerun at this stop. |
| DYNAMIC WORKFLOW ACCEPTANCE / S3 FINAL ACCEPTANCE | Not executed; S3 is not complete. |
| BASELINE VALIDATION | PASS: tools/validate_baseline.py on 2026-09-23; whitespace check PASS. |
| SECURITY FINDINGS | Aliasing new actions to old grants risks privilege expansion; no vulnerability exploit or penetration test claimed. |
| FILES | Only docs/tasks/S3-workflow-runtime.md. |
| ARCHITECTURE DECISIONS | No new decision adopted. Flowable REST/private-database boundary and TEST-only scope preserved. |
| LIMITATIONS | All S3 implementation and runtime acceptance remain pending. |
| DEFERRED ITEMS | Original excluded Epics, PROD and unapproved dependencies remain excluded. |
| NEXT READY | User decision on CR-S3-001, then resume approved S3 only. |

Domain-modeling was used to distinguish assignment/action/outcome definition from runtime facts
and expose the contract boundary. No baseline, ADR, schema, production code, lock or Figma source
was changed. No new dependency, database operation, push or PR occurred.
