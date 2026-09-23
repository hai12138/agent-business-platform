# S3 — Final Runtime Acceptance

## TASK / STATUS

Phase 4 / S3 Workflow Runtime Epic — **PASS_WITH_LIMITATIONS**, 2026-09-23.
All 15 requested S3 rows have Automated PASS evidence within the approved TEST-only boundary.
This is not V1 product completion, PROD release acceptance or human visual approval.

## BRANCH / COMMITS / CHECKPOINTS

Branch: `codex/phase4-s3-workflow-runtime`; base `89da7b3` (GATE-WF-01).
Local checkpoints: CP0 `67ecf63`; CP1 `d464b3c`; deployment `4e01675`; start `ea1358b`;
tasks `cd1f015`; actions `78c6694`; management `378c898`; aggregation `27e74bf`;
graph/Timer `1104767`; events `f092d80`; recovery `bd429e5`; queries `78e8075`;
frontend `4e8b34c`. The enclosing CP6 commit contains final hardening/tests and this record.
No push, PR, production operation or next-Epic work is authorized by this handoff.

## SOURCES / RULES / ARCHITECTURE DECISIONS

- Repository AGENTS, canonical baseline/ADRs, S1/S2 records, GATE-WF-01, formal Figma mappings
  and versioned contracts were read. P0 > P1 > P2 > code > fixtures remains the authority order.
- Approved CR-S3-001 A1+A2 permits explicit typed v2 runtime definitions and independently granted
  actions; CR-S3-002 A defines task lifecycle. No additional product interpretation was adopted.
- Platform PostgreSQL owns durable facts; Flowable owns execution and its private database.
  Platform IDs never alias engine IDs. Only WorkflowEnginePort -> adapter -> public REST is used.
- Business Status, Workflow State, Task Status and Integration Status stay independent. Engine or
  task completion never invents a Business conclusion; only explicit pinned event mappings do.
- No new dependency, ORM, private-engine schema access, implicit administrator grant, role alias,
  business-specific production template/table/page or executable source expression was added.
- Existing v1/v2 immutable snapshots remain unchanged. New definitions require new authoring and
  freezing; new deployment never migrates old instances. No Figma source was modified.

## WORKFLOW DEPLOYMENT / BUSINESS INSTANCE

Exact immutable Business Version -> stable TEST Deployment -> exact engine definition -> stable
platform Instance -> exact engine process mapping. Deployment/start enqueue durable intent and
Outbox; HTTP performs no engine write. Current authorization is rechecked before worker dispatch.
Missing/foreign start business-key association yields unknown outcome, not binding or retry.

## HUMAN TASK / TASK ASSIGNMENT / TASK ACTIONS

Persistent task occurrences and participant work survive sessions/restarts and retain completed
facts. Designated, exactly-one typed rule selection, candidate pool/claim, all-required and any-one
use current S1 Human/role/organization facts. Empty/ambiguous eligibility enters intervention.
Complete, Submit, Approve, Reject, Return, Claim, Release, Transfer, Delegate, Add Participant,
Withdraw and Cancel are available only when configured and currently authorized. Delegated results
return to the owner without advancing; explicit added before/after/parallel work must be satisfied.
Return follows the declared graph and original-applicant supplement boundary. Withdraw/cancel
terminate owning execution without deleting earlier facts or compensating external effects.

## AUTHORIZATION / CONCURRENCY / IDEMPOTENCY

The backend intersects current S1 grants, actor relationship, version/node configuration, rules,
task state and expected revision. Disabled/revoked/Service/foreign actors fail closed; Platform
administration grants no Business handling. Confirmed actor-scoped idempotency identifies one intent.
Revision reservation serializes conflicting work, including opposite outcomes; no blind replay of
dispatching/unknown commands. Frontend duplicates share one captured immutable submission.
PostgreSQL concurrency tests are not a distributed engine load or multi-node performance claim.

## TIMER / RUNTIME EVENTS / FAILURE / RECOVERY / TIMELINE

Flowable schedules literal-duration Timers in the controlled graph. Polling observes them; application
sleep does not implement timers. Historic activities must match the pinned graph/process and bounded
page totals. Finished Human activity task IDs must match completed, reconciled platform occurrences.
Unknown history cannot complete an instance. Events, explicit status effects and Outbox commit
atomically. Timeline respects causal ordering even for identical timestamps/reverse UUIDs.
Safe failure categories distinguish correction, conflict, retryable reads, intervention and uncertain
writes requiring read-only reconciliation. HTTP/timeout is neither Business failure nor completion.
Unassigned intervention can resolve from repaired current facts without erasing earlier evidence.
Technical diagnostics remain separate from Business Timeline and general Audit/Trace authority.

## TRIGGER CONTRACT / DYNAMIC INTERACTION / FRONTEND INTEGRATION

Controlled API and Admin/TEST starts use one service, exact deployment, authority, idempotency and
evidence boundary. Conversation/Event/Schedule source vocabulary is reserved; adapters are disabled.
Server Interaction projects pinned summaries, visible fields, editable sets, actions, target choices,
confirmation and failure states; projection grants nothing and submission rechecks everything.
Existing Runtime/My Work/TEST/H5 surfaces use typed Repository/Service in explicit API mode.
Default Mock/Hybrid preview remains complete; real operations never silently fall back to Mock.
Global and explicit Business-filtered Agent-context views share task IDs, not copied stores.
Datetime accepts explicit ISO-8601 timezone input; it does not infer a user's timezone.

## MIGRATIONS / API / CONTRACTS / FILES

Runtime schema bundle: 0008 workflow runtime, 0009 fact guards, 0010 Human task facts,
0011 task commands/reservations, 0012 event context, 0013 diagnostics. Apply after S1/S2;
guarded disposable down reverses the bundle and preserves prior S1/S2 facts. Unknown foreign
references block rollback atomically. Real-installation rollback stops new dispatch and keeps all
facts, intents and evidence; destructive down is not an operational recovery procedure.

Public API families: `/v1/workflow-deployments`, `/v1/business-instances`, `/v1/human-tasks`,
`/v1/runtime-commands`, plus start/task Interaction, detail, Timeline and keyset list queries.
Deployment/start/task-action writes return durable 202 receipts. Read authority is independently
enforced. OpenAPI is generated from typed routes and tested through public HTTP seams.
See [Runtime contract](../../contracts/workflow-runtime.v1.md),
[versioned modeling extension](../../contracts/business-modeling.v2.md),
[lifecycle approval](CR-S3-002-human-task-lifecycle.md), and [Epic checkpoints](S3-workflow-runtime.md).

Primary implementation: `apps/api/agent_platform_api/runtime/`, platform-owned persistence and
migrations, `services/workflow-adapter/`, frontend `data/workflow-runtime*` and generic `RealRuntime`,
`RealRuntimeTest`, `RealUserRuntime`, `RuntimeInteraction` views. Public regression tests live in
`apps/api/tests/test_runtime_*`, adapter tests and `tools/workflow-runtime-browser.mjs`.
Frontend gap/map and CONTEXT were updated. Protected PROJECT_STATUS, Phase 3 task docs and spikes
remain untouched/unstaged. Generated evidence, local credentials and external checkouts are excluded.
Final preservation check: all 32 protected-file SHA-256 values match the initial snapshot.
Owned preview/browser helpers and Flowable services are stopped; retained evidence and database
volumes remain recoverable. The pre-existing disposable platform PostgreSQL service is left running.

## DYNAMIC WORKFLOW ACCEPTANCE / S3 FINAL ACCEPTANCE

Real-engine tests are in `services/workflow-adapter/test_platform_runtime.py`. Its generated A/B/C
case uses random field/node IDs and public S2 authoring/freezing, not preloaded production templates:
procurement has integer input/two designated steps; work order has text input/three claimed steps;
sample borrowing has text input/two all-required multi-person steps. All use identical Runtime Core.
This third generated S3 case is not the owner-supplied blind third-Business release gate in V1 DoD.

| # | Requested result | Automated PASS evidence |
| --- | --- | --- |
| 1 | Dynamic version deploys to TEST | Real A/B/C and worker journey; exact version/hash/definition association. |
| 2 | Starts instance | Real A/B/C plus visible TEST form and durable receipt. |
| 3 | Human Task created | Real observer persists stable task/participant facts; browser My Work. |
| 4 | Assignment correct | A/B/C designated/pool/all-required; real 12-case aggregation/add-work matrix; public rule/org tests. |
| 5 | Unauthorized actor denied | Real unrelated Human rejection; public HTTP/Service current disabled/revoked/Service/Platform negatives. |
| 6 | Authorized actor acts | Real task management, declared completion, return/applicant supplement and visible approval. |
| 7 | Concurrent/duplicate safe | Real duplicate dispatch/stale rejection; PG parallel opposite outcomes/reservation and claim tests. |
| 8 | Timer fires | Real observed Timer job, automatic continuation and completed history; browser Timer event. |
| 9 | Business Status maps | Real A/B/C and return/Timer explicit mappings; absent mapping preserves independent status. |
| 10 | New version leaves old instance intact | Each A/B/C deploys newer Frozen version while running; old definition, labels, version and result stay pinned. |
| 11 | Restart preserves execution | A/B/C procurement restarts owned Flowable; exact process/task survive and then complete. |
| 12 | My Work/API consistent | Real global/Business-filtered identical IDs; visible Agent-context route uses those tasks. |
| 13 | Timeline retains facts | Real returned task occurrences, actions, timers, status changes and Outbox; causal PG regression. |
| 14 | Instance completes | All A/B/C plus actual Timer journey; completion waits for reconciled Human work. |
| 15 | Unprepared third configuration needs no Core change | Generated sample borrowing runs the same complete path with no special Core/table/page/template. |

## TEST RESULT / BASELINE VALIDATION

- Backend `pytest apps/api/tests tests -ra --tb=short`: **676 PASS in 217.04s**, zero failure/skip,
  including unchanged S1/S2, real platform PostgreSQL, up/down/preservation and negative rollback.
  Ignored evidence: `.local/s3-backend-final.xml`.
- Adapter public HTTP regression: **22 PASS**. Ruff API/tests/tools and adapter PASS; mypy
  **178 files PASS**. Baseline validator PASS; REST-only workflow boundary **409 files PASS**
  and negative self-test PASS. Offline uv lock consistency **31 packages PASS**.
- Frontend `pnpm run ci`: lint/typecheck/test/build PASS, **265 tests / 59 files**.
- Engine gate: `.local/workflow-gate/wf-gate-7e20ebcbbabd/result.json` PASS (real REST/Timer,
  engine version isolation/restart, pause timeout and controlled unavailable/invalid responses).
  Strengthened platform rerun in the same inspected isolated project:
  `platform-runtime-final.xml`, **18 tests / 0 failures / 0 errors / 0 skipped, 85.917s**.
- Final real browser: `.local/s3-browser/2026-09-23T00-03-07-391Z/result.json` PASS. Visible input
  correction, explicit datetime offset roundtrip, return/reason/supplement/approval/Timer/terminal
  status/Timeline, global/scoped identity, unauthorized empty work, desktop/H5 and no page errors.
  Only external OIDC is synthetic; API, PostgreSQL and Flowable are real.
- F9 anti-drift: `.local/frontend-f9-antidrift/2026-09-23T00-04-12-817Z-68564/report.json`,
  **29 PASS**. Negative guard at `2026-09-23T00-04-19-842Z-70136`, **1 PASS** (not product acceptance).
  Formal U08/R01/T01/R09/R11/R12/H10/H12/H17 sources were inspected and existing UI reused.
  Final desktop confirmation and H5 completed screenshots inspected; Human Visual Approval Pending.

## SECURITY FINDINGS / HISTORICAL FAILURES

CP6 public red/green regressions reject unverified engine start association, NUL/overflowing runtime
input and unaccounted Human history before persistence effects. Existing authorization, current
eligibility, immutable version, parameterized SQL, REST-only and no-secret boundaries remain.
No penetration test, production load/HA or complete third-party vulnerability scan is claimed.

The earlier full suite had 672 passes and two Windows 10048 fixture-connection failures. After
connection churn subsided, the unchanged full regression passed; no retry/pool/OS tweak was added.
Fresh Compose project `wf-gate-a5bbeaacd9f1` failed before tests because retained networks exhausted
Docker default address pools. Reproduction confirmed the exact daemon error; reusing the inspected
owned project passed. No network/container/volume was deleted and no global Docker setting changed.
The earlier browser datetime regression rejected offset text in a datetime-local control; the same
visible test passes after using an explicit timezone-preserving generic input.

## LIMITATIONS / DEFERRED ITEMS / NEXT READY

- TEST-only bounded controlled graph (start/end/Human/exclusive gateway/literal Timer). Unsupported
  executable extensions, arbitrary expressions/capability nodes fail readiness; not full BPMN support.
- Timer execution-fault negatives use public engine fault injection with real platform persistence;
  actual engine Timer execution failure was not induced. Successful-write response loss is injected;
  actual health timeout was independently verified by container pause. No external compensation claim.
- Agent-context requires explicit Business filter; authoritative Agent assembly/Conversation belongs
  to S5. Stable user IDs remain visible where profile queries are missing. File input requires the
  future approved attachment capability, not fake upload. Datetime uses explicit text, not calendar UX.
- No fresh full Keycloak browser login, customer integration, human visual signoff or pixel-identity
  claim. Existing build chunks over 500 kB remain a performance warning, not a test failure.
- Retained local test networks/volumes consume resources; cleanup requires separately scoped approval.
- S4 capability execution/compensation, DSH, Agent Router/RAG/plugins/channels, SLA/Calendar,
  generic Event delivery/Audit Center and PROD release/backup/HA/load gates remain excluded.

NEXT READY: S3 handoff for owner review; a separately authorized next Epic may build on these
contracts. Do not start S4 automatically. No unresolved new architecture decision remains in S3.
