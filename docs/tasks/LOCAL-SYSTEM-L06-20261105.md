# L06 — current-local data sources and enterprise capabilities

Status: **PASS_WITH_LIMITATIONS** for current-local connector functionality as of 2026-11-06.
The six submitted new-page screenshots have Human visual approval; full regression remains L09.
Earlier IN_PROGRESS/pending entries below are historical. Branch `codex/local-system-plan-20261104`,
entry `53e1256`.
Authority: the approved [ordered local plan](LOCAL-SYSTEM-COMPLETION-PLAN-20261104.md),
L06, and the Human's continuation and existing-service restoration request. This record is an
implementation/evidence ledger, not another approval gate.

## Scope and preservation

Complete source connection evidence, credential-reference selection, metadata discovery, contract
configuration/mapping, tests/publication, runtime dispatch, reconciliation and callbacks using the
existing local services. Configuration, local specimens and actual provider observations remain
distinct. Preserve exact immutable versions, current role checks and one-shot external effects.
No model calls, PROD, external messages, new Compose stack, volume/database reset, historical S
retry, paused DSH suite, release merge, push or PR. The 20 protected test files and node_modules
remain outside this task's edits and commits.

Sources read: baseline README, CONTEXT, Project Status, Product/Architecture/Access/UI/Frozen UI/
Execution/DoD baselines, ADR 0005/0006, Resource Center configuration record, S4 capability-management
contract and the current integration/capability application, adapters and Web entrypoints.
The approved local plan authorizes necessary bounded contract/storage/UI extensions; no dependency
or historical acceptance state is inferred from local operation. P0–P5 order otherwise remains.

## Current-service restoration

Only Web port 19443 had stopped. The existing API, gateway, platform/identity/workflow databases,
Keycloak and Flowable were still running. Started the existing Web copy with the existing dedicated
HTTPS configuration and a closed environment, detached from the terminal. No source copy, API
restart, migration or container recreation was necessary. Web, proxied API health, direct API health
and OIDC discovery returned HTTP 200. The existing authenticated browser tab rendered the actual
test workspace. Original completed work order is still completed at revision 6; three L05 trigger
starts/occurrences and twelve knowledge commands remain. All 20 protected hashes match.

## Implementation order and acceptance

1. Repair request receipt recovery for discovery and capability tests: exact original actor/target/
   request, read-only recovery after transport loss, preserved unknown lock and no duplicate POST.
2. Connect source qualification and credential references, then actual local REST/PostgreSQL
   discovery and tested contracts. Distinguish saving configuration from successful connectivity.
3. Connect declared capabilities to the same Business's subsequent version and verify read,
   idempotent write, unknown/reconciliation, duplicate callbacks and routing rollback.
4. Run affected tests/types/lint/build, sync reviewed files into the existing runtime, exercise
   changed browser paths, capture visual evidence and checkpoint explicit owned paths.

Stop after L06's stated local acceptance and handoff; L07 is a separate continuation. Whole-system
regression remains L09. No customer system or external channel integration is claimed by this local
connector work. New SQL, if needed, receives current-library backup and rollback verification before
append-only installation; no destructive fixture is pointed at the running database.

## Findings at entry (superseded by the checkpoints below)

The current source editors save immutable bindings, but the running launcher does not compose S4
execution. Credential input is still a manual reference; discovery/test POST loss has no request-ID
read route and the UI cannot recover it. Detailed contract authoring is still API-only. These are
open L06 work, not completed integration. No L06 provider call or product-code verification yet.

## First implementation checkpoint — original receipt recovery

Added authenticated request-ID GET lookups to the existing discovery and contract-test applications.
Current read authority is required before lookup; a different actor/source/capability version gets
404. Recovery only reads existing receipts and cannot enqueue, dispatch or retry. No schema or new
permission is needed. Web saves actor/target/request references in session storage without test
inputs, credentials or provider output. Closing/reopening and reload retain the original lock;
404, mismatched response and account changes preserve it. A terminal receipt exposes an explicit
new-test/new-scan preparation action. Reopened tests do not display a fabricated empty original input.

Validation: 15 selected API checks (including 12 recovery boundary cases), 42 selected Web tests,
scoped API/Web lint, four-source strict API typing, full Web typing and production build passed.
The existing bundle-size advisory remains. Ten product files match the existing API/Web copies;
the normal closed API restart passed three health checks, preserved credential forwarding and
provider-claim/unknown counts. No migration, provider/model call or historical instance mutation.

Current-service browser synthetic transport cases covered lost POST replies, close/reopen, 404
locks and successful request-ID GET recovery for both operations: exactly two intercepted POSTs
(one per scenario), subsequent recovery reads only. The 390px view has no horizontal overflow;
the reopened test footer is visible. This is browser behavior evidence, **not** real S4 provider
integration. Human visual approval is pending. Full suites remain L09. Current REST/PostgreSQL
execution, actual source credential selection, publication/runtime/callback acceptance remain open.

## Credential, contract and local Query checkpoint

Added a current-authority read-only credential-reference catalog and selection in the existing
REST/PostgreSQL/Event dialogs. Only operator metadata and an availability boolean reach Web;
raw material and variable names stay outside public DTOs. Existing source selection requires read
and update; new source selection requires create. Unavailable/failed reads cannot enable saving a
credential-based binding. Settings remain backwards compatible with unnamed references.

The catalog now exposes complete contract configuration, review, adopting durable passed test
evidence and publication through existing typed commands. Uncertain contract saves retain their
base/content in the browser and read back the exact version; explicit rejection permits correction.
These controls do not publish merely because a connection or test was saved.

Prepared a bounded current-server local HTTP specimen and source-specific test worker, with opaque
synthetic credentials outside the repository. It uses existing localhost API/HTTPS and does not
scan-dispatch historical sources. The normal closed launcher and runtime-only credential forwarding
are preserved. No new Compose, model calls or SQL. Actual loading and browser observations are recorded below. The local specimen is not a customer
system, and Query acceptance does not imply the remaining Action/runtime paths are complete.


### Current-service results

Both exact enterprise capabilities are Published v1, catalog revision 5:

| Source | Capability | Durable test | Actual result |
| --- | --- | --- | --- |
| `38442c64-4d6c-4b4b-9b35-8a2d0642b33a` | `34c4f409-4353-4527-8bfe-483274bfa1b9` / `localConnectorHealth` | `ab8233a8-55d0-4c61-b752-4c74e094e32e` | HTTPS bearer-authenticated local provider returned `{"status":"ok"}`; provider counter remains 1 |
| `64a9ab82-c4dc-4875-a652-de464ecdd32c` | `7c696a83-3a69-471a-9541-b7fcf1b4c21e` / `Query public.connector_records` | `bdfe7925-123d-44ff-9f93-319f7da820fb` | Existing-container PostgreSQL adapter returned one synthetic row (`id=1`, `label=local-fixture`, `status=ready`), `count=1` |

The database specimen has its own non-admin login and owned database in the existing container;
no new Compose, port, volume or platform migration. Two dedicated tables and one seed row were
created there. The write table remains unused. Credential material is private and absent from Git.
All source/configuration, discovery, review, test-adoption and publication commands used authenticated
current-service application routes. The source connection panel joins exact binding revisions and
matching retained contract-test digests; saving a configuration never becomes a connectivity claim.
Historical evidence remains labelled as historical if a newer binding exists.

The HTTP test initially returned 403 because its newly created source was not in the existing TEST
connection policy. A normal UI append preserved the existing destinations/classifications and added
only this source. A lost real PUT reply recovered read-only after close/reopen (one PUT). The original
explicitly rejected test request `2a24d741-65a7-4f3f-82b0-9fde8c15c27b` was resubmitted with unchanged
`{}` through the browser's typed application repository after confirming no run existed; its provider
executed once. Request-ID GET then exposed a missing AccessMiddleware route registration. The fixed
route recovered that same passed run without another provider call. The UI now distinguishes explicit
HTTP rejection from an uncertain enqueue; only the latter retains the unknown-effect lock.

PostgreSQL source configuration was saved through the normal form and its source appended to the same
TEST policy (now revision 6). Structure discovery request `ffcdb8b5-9fdb-4e25-a456-aaf31a0d2047`
created job `ca56adec-d680-4677-b15f-25311221ac0f` and observation
`d3f0f5c0-8498-45f1-8f54-70e3eb75b070`. The actual metadata read returned three columns; a deliberately
lost POST response recovered through the original request GET, exactly one POST. The discovered
candidate opened the complete contract editor directly from that page, then passed normal review.
Query test request `2424fa3f-c99e-434f-8c21-2f5f1ce6a8a6` also lost its real POST response. Closing and
reopening the test dialog recovered its passed original receipt with exactly one POST; adopting its
retained result and explicit publication completed in the browser. Reopening/adopting an already
attached result reads its evidence instead of posting another attach.

### Repairs, loading and verification

- Added missing request-recovery route registration and regression coverage for GET-only admission;
  application actor/current-authority/target checks remain in force.
- Connected reference selection, complete contract authoring/review/test adoption/publication,
  TEST connection-policy append/recovery, and source connection evidence to existing resource pages.
  Database discovery now opens the contract editor rather than directing users to hand-call an API.
- Three long dialogs now scroll their bodies with fixed header/footer. Actual 390px page width is
  390px; the repaired test body scrolls and bottom operations remain inside the viewport.
- API 24 selected tests, scoped API lint and strict typing of four integration modules pass. Web
  selected coverage totals 118 cases across 11 files (117 together, then the added attach-recovery
  case and its 25 related cases passed); full Web typing, scoped lint and production build pass.
  Existing large-bundle advisory remains. Baseline validation and diff checks pass.
- Exact reviewed API/Web files were copied to the existing candidate/running Web. Normal closed API
  restarts passed Web/proxy/API/OIDC checks and preserved credential forwarding. One loader attempt
  detected a changed prepared source hash and restored the original service; a fresh exact manifest
  then loaded successfully. Earlier SSL/private-manifest preparation failures also restored service
  and remain recorded privately; no failed load is represented as an acceptance result.
- Current source rows were published, not written by SQL. The original completed work order, Agent
  r9/H5 r6, knowledge processing records and three L05 starts are retained; all 20 protected file
  hashes match. No model call, release merge, push or PR.

The Human accepted the actual desktop connection-evidence page, 390px database evidence and repaired
390px receipt footer on 2026-11-05. Earlier synthetic receipt screenshots remain separate evidence.
Private screenshots/receipts are retained under the existing local-system-completion evidence
folder and excluded from commits. An attempted contract-PUT fault hook did not arm; that save was
normal and is not counted as a lost-response test. Two earlier private files named “passed” captured
the HTTP read-route 403; the later `http-recovered-actual`/adoption evidence supersedes them.

### Remaining L06 work

This checkpoint is **PASS_WITH_LIMITATIONS for local Query configuration→test→publication only**.
L06 remains **IN_PROGRESS**. Same-Business node execution, idempotent Action, unknown external effect,
reconciliation, signed callback/duplicate handling and routing fallback still need current-service
implementation/acceptance. The standard external workflow worker contains an S4 bridge, but the
current in-process WorkflowRuntime does not compose it; that is the next implementation point.
Credential material remains operator-provisioned; this UI selects references and does not create
secrets. Destructive independent fixtures were not pointed at the current database. Full repository
and independent-suite regression remain L09; paused DSH, historical S, real customer systems,
external channels and PROD are not claimed. Preserve the two passed Query receipts; do not rerun
providers merely to recreate evidence.

## Same-Business Query execution and operator entry continuation

The same Business is frozen at r34 (`7146bfff-183b-46b6-a77f-163b954efe5d`), with deployment
`f298b088-d588-456f-8b9a-13006f1161f4`. Explicit designer proposals inserted the two published
Query nodes before the existing submission task; all previous tasks, roles, plugin declarations,
knowledge and seven Business capabilities remain. The existing authoritative binding dialog now
uses the real catalog's usable/version declaration instead of requiring fixture-only provider fields.
No Analyst message was sent.

The in-process worker now composes the existing durable capability bridge using the same engine,
store, authorization and governed providers. Mixed Blueprint v5 plugin admission explicitly enables
capability nodes only when this bridge is installed; default qualifications still reject unsupported
mixed execution. Normal role/service UI configured a dedicated execution Service and exact r34 TEST
permissions; normal connection dialogs added the two sources to the Business and deployment scopes,
retaining previous destinations. A lost actual connection PUT was recovered with one PUT and only
read-back afterward. Notifications and SLA were activated for r34; its triggers were not activated.

Applicant A started instance `ebbeb7bf-7806-4baf-b1be-64f32acc7a89`. Both retained invocations reached
verified and their workflow occurrences resumed exactly once:

- `c6ae6f58-3bb5-4024-b122-819877d3e152`: HTTP returned `status=ok`.
- `aba62244-e8d5-4605-8b66-ad745921b32b`: PostgreSQL returned the one retained synthetic equipment row.

The instance entered submission task `4808b1d1-a3e8-46d1-9235-ce8927a63971`; that task has not been
submitted as part of this increment. HTTP counter rose from the prior contract test's one call to
two; reading the results did not call either provider again. The original completed order remains
completed at revision 6 and the three earlier trigger links remain.

Added an instance External Capabilities tab: independent invocation read authority filters output,
separate execution/continuation statuses are displayed, and platform timeline events have Chinese
labels. Current-browser admin sees both actual outputs; A sees no unauthorized invocation output.
Explicit reconciliation requests now join the existing in-process worker, restricted to queued
operations linked to a supported active instance. A durable claimed/unknown operation is never
replayed. A new actor/target-bound request GET and retained Web intent support lost-reply recovery;
real unknown-effect reconciliation has not yet been accepted.

The database form now declares select/insert, input-column mappings, a unique platform-filled
idempotency column and response projections. Insert configurations can reopen for editing. Candidate
registration now has a normal resource-center entry and an actor-derived stable request identity;
read-only recovery does not create another candidate. The existing immutable binding and contracts
remain exact revisions. No schema migration was needed.

A subsequent read-back Query, “本地写入结果核对”, has passed its actual PostgreSQL contract test
`25d8f996-0b6b-468f-b23f-e8c59c09f070` (request `281eddcf-a529-4fba-936b-d38ca745a710`) and was
published through the catalog. Binding revision 2 reads `connector_effects` by request key and maps
the single result to request_key/title/status. Its explicit seed row `l06-readback-fixture-20261105`
is test preparation, not evidence that an Action executed. Original Query binding revision 1 remains.
A candidate-creation fault hook did not intercept the request, so creation was ordinary; it is not
reported as a recovered lost response. That failed private helper observation is retained.

Incremental checks: 79 earlier mixed-profile/bridge checks passed; after adding execution projection,
57 focused API checks and strict typing of five changed runtime modules passed. Candidate creation
added two request/identity cases; six registry/creation tests and 16 creation/recovery checks passed,
with strict typing of three catalog modules. Web 67 execution/configuration/display cases and the
subsequent 85 integration cases passed; full typing, scoped lint and production build passed (existing
large-chunk advisory). Initial fixture/type/signature failures were repaired and rerun, not removed.
Twelve execution files then ten catalog/form files were loaded into the existing copies with normal
closed restarts, three health checks each, no new tables/provider calls and retained unknowns unchanged.
The runtime-only credential forwarding file and protected work remain unchanged. New runtime/form
screens have not yet received Human visual confirmation. Full suites still belong to L09.

L06 remains IN_PROGRESS: actual idempotent Action, unknown-effect/reconciliation, signed duplicate
callbacks and routing fallback remain. No stage-completion, external-system or PROD claim follows.

## Actual Action and original reconciliation continuation

The same PostgreSQL source now has immutable binding revision 3: a parameterized insert into its
dedicated synthetic table, platform invocation ID as the unique request key, and explicit response
mapping. “本地幂等设备登记” `84e67955-2090-5541-80df-8e038add7fa1@1` passed actual contract test
`1ed56d5d-6283-43cb-b0d9-4b5ea730572a` and was published normally. Its declared verification Query is
`ab783155-d0ad-5882-9400-99961d62228e@1`, exact binding revision 2. The original Query remains on r1.

Designer proposal `77b0e39f-f6c5-49a2-a29d-02ab486450ad` inserted this Action after the two Queries
and before submission, without Analyst generation. The same Business r36 freezes as
`96368c4f-8692-4d92-a60a-f078a35e37c9` (snapshot
`6d67dc891d62ce2d058c127cd1e3792b7db69a8c4a9dda5459630de6eab75940`) and deploys to
`a0409852-4ecf-45b4-8a9d-e4b1db711ccd` through command `fd647b14-6f05-4aa2-a287-76e49c8c5201`.
Normal UI appended 17 exact-r36 TEST rules to the existing connector, notification-worker and
applicant roles (6/6/5), retaining old rules/members. The two sources were added to the new deployment
connection scope; Internal classification was appended to the existing TEST platform/Business and
new deployment allow policies because the mapped title retains its original Internal classification.
These policy objects apply that classification to their retained destination sets, not only the
last selected source. Notifications/SLA were enabled for r36; triggers were not activated.

A started one new instance `f71ec863-c4fe-4bd0-a14c-42912543c77d`, command
`2fa5c6ec-693a-4efd-954e-857207280d59`, with title “L06 当前服务写入回执丢失复验”. Its two Query
invocations verified normally. An exact-contract/input, one-shot private adapter fault discarded
the Action response **after the real PostgreSQL commit**. Invocation
`9b8b9079-237c-4335-a52d-4b7d94c59f33` stayed result_unknown at revision 3 and the workflow waited;
the dedicated table contained exactly one matching row. This is adapter response-loss injection,
not a claim of physical network packet loss. A subsequent normal API restart retained the same
unknown invocation and did not dispatch the write again.

The actual page exposed a stale integration summary: it showed successful workflow startup while
the external Action was unknown. Added a read-only, association-checked aggregate for Runtime and
capability-enabled Business query composition. The same held instance then displayed “结果待核实”.
No stored startup outcome, instance revision or Business state was changed by this projection.

Admin used the existing instance page's explicit result-reconciliation dialog once: request
`b76e21fb-c339-4bde-abae-2799a2839579`, operation `c30dcb33-428a-495f-b508-a120d8a3e09b`.
A verified main-world browser hook discarded this actual POST's successful reply. Closing/reopening
the capability panel retained the request and recovered by GET. Exactly one UI POST occurred.
The worker dispatched only verification Query `e07a571b-d75f-43b7-bb94-3344f49ddf82`; correlated proof
advanced the original Action to verified revision 4 and resumed its workflow occurrence. The
dedicated row remained unique, and the private repeat-dispatch detector remained empty.

The first recovered page kept its old top summary until a whole-page read. The operator panel now
refreshes the authoritative parent summary after terminal recovery and restores its retained receipt
read-only after remount; the same original request passes this browser recheck. The summary displays
success and the Action displays verified/resumed together. Uncertain reply copy directs users to
read the original result instead of suggesting another submission.

Validation: 59 focused API tests (18 new projection cases included), strict typing of four changed
API sources and scoped Ruff/diff checks pass. Initial import-format/line-length lint findings were
fixed. Web full typing, scoped lint and 21 Runtime/execution tests pass. Four reviewed API sources
were loaded via the normal closed restart; two Web sources were synchronized separately. Three
health checks, runtime-only credential forwarding and protected hashes remain verified. The 390px
page has no horizontal overflow. New screenshots are retained privately; Human visual review of
this increment is pending. Signed callback/duplicate and routing-fallback work remain open, as do
L09 full suites. L06 is still IN_PROGRESS.

Final readback for this increment: A sees submission task
`1ba50bb4-c70f-4311-9303-c11e00aae30c` assigned on the same instance (instance revision 5), while
detailed invocation outputs remain hidden without their independent read grant. The three workflow
occurrences are resumed; four invocations total comprise the two node Queries, one Action and one
verification Query. A separate intentional HTTP idempotency replay of the exact original reconciliation
request returns the same completed operation revision 3 and adds no invocation. This replay is distinct
from browser recovery, which used one POST and subsequent GETs only. The selected adapter fault is
now disarmed, with its evidence retained. The new submission task was not submitted. Final Web
production build, baseline validation (using available python3) and diff checks pass; the existing
large-bundle advisory remains. No model call, new schema, historical-order mutation or release merge.


## Event configuration and Service identity continuation

Checkpoint `3f497ac` retains the completed r36 Action/reconciliation increment. The earlier three
connection/query pages were accepted by the Human; this does not approve the new runtime/Event UI.
L06 remains in progress. Added normal Event source/configuration/candidate entries with a separate
retained stage for each command, source request GET recovery, Service login binding and a signed
candidate-specimen form on the existing queued test. No migration or model call was required.

A real current-service source POST succeeded but its response was deliberately discarded in the
browser. Reopening recovered the same source by GET (one POST), then explicit continuation saved its
binding and candidate. The first helper failed after arming but before POST; that is retained and is
not counted as a failed application command. Source `189957ce-df1a-5456-a515-1b7cd29858ad`, binding
`4e07847b-9797-48c3-ba48-6eef5f5c1761@1`, capability
`52c0fc72-d0ac-5968-baa0-75de0c44cbe8@1` pin `equipment.report_received` to the existing connector
Service. The platform TEST connection allow policy was appended, retaining old destinations/classes.

Normal full-contract save/review and test preparation created original run
`c5d2facc-b3a6-4f61-a5b2-ec186ad5e286`, request `918d07f2-07b2-4c4c-b979-7f5e0c8661ad`.
The new browser specimen entry submitted one explicitly synthetic local signed sample, preserved
its raw bytes and obtained passed revision 3. Its text explicitly states this is a contract sample,
not runtime work-order execution. Normal adoption and publication then made the exact Event v1
Published. Runtime signed callback acceptance is recorded separately below when completed.

The Service login panel initially used an unsupported legacy provider collection; actual browser
verification exposed it. Replaced that read with the paged Security Directory provider client and
retested on the same page. A dedicated current-realm service-account client was created and mapped
through the normal binding UI to existing Service `634ae01f-990c-4e23-b93d-7687226ec820`, provider
`85f04fa7-27ba-4db7-b79f-ffd714bae96d`, subject `7b60a209-d518-49c3-a764-bef62a3962ba`.
Real client-credentials authentication resolves this Service at the current API; no Human Task
identity or realm admin authority was granted. New secret/signing material remain private.

Same-Business proposal `eb14cd9a-844b-43cc-9e02-a1d5a843aa48` inserts one Event after the existing
Action and before submission. Requirement `2c72a218-7d52-504a-978f-dabf4a10916c` binds Event v1.
Frozen r38 `25220ee2-c336-46cd-9775-39aeb43766ed`, digest
`9a0701e48a9e76698485a6fccf7b2d8fa40c68e56b0a5821f6b63b8510421050`, uses workflow artifact r7;
all three existing capability nodes, task roles, knowledge, seven Business capabilities and plugin
configuration remain. TEST deployment `dd624015-79b2-46e3-baf7-66c5d5550ae5` is ready through command
`c72be5ea-8938-4b2b-b654-d72f90ee0048`. Exact-r38 execution rules were subsequently appended normally
as recorded below; no existing member/rule or older version was replaced.

Checks so far: API 28 related source/recovery/machine checks, strict integration typing and scoped
Ruff pass. Web 64 configuration/binding cases, subsequent 52 provider-directory cases and 66
specimen/HTTP/session cases pass; these overlapping runs are not summed as one unique suite.
Full Web typing/scoped lint and final 758-module production build pass; existing bundle advisory
remains. Eleven reviewed files were loaded with the ordinary closed API restart, followed by two
and four Web-only updates. Health, retained unknowns/provider claims, runtime-only credential
forwarding and protected files were preserved. L09 full regression is still unrun.

## Actual r38 signed callback and retained closeout — 2026-11-05

Normal UI appended 19 exact TEST/r38 rules: connector role 8, notification worker 6 and applicant 5.
Current TEST connection policies retain previous destinations/classifications and include the Event
source and new deployment. Notifications and SLA are enabled for r38; triggers were not activated.
The Service's real client-credentials session resolves the intended Service, not a Human identity.

Applicant A started instance `0640f036-4b8e-4b9e-a26e-e50c1b82a749`, command
`a6e72b13-e041-4a7e-91e0-684f6109ac4a`, with title
“L06 当前服务签名回调与重复投递复验”. Both Query nodes verified. Action
`3bcd6d47-bcab-426a-a2c2-bd62c911654f` wrote exactly one row; its normal response still requires
the declared read-back verification. Explicit reconciliation request
`91e0010d-e8fe-4aaa-bae7-2c29f3af0dc4` verified revision 4 and resumed the node without a second write.
This run did not re-arm the prior r36 response-loss fault.

Event invocation `0b10d1e1-7267-49e9-87ad-ebda51045a51` waited at revision 3. Actual current-API
callbacks authenticated as the Service and used the source's HMAC protocol:

| Input | Actual retained result |
| --- | --- |
| Invalid signature | HTTP 202, quarantined `invalid_callback_signature`; invocation still awaiting_event r3 |
| Valid event `ebc9b29c-e3b7-48e4-804d-5fe2c0485b5f` | HTTP 202, accepted `callback_verified`, receipt `408adfa6-caad-4a36-b63a-82801d10ea7b` |
| Identical duplicate | Identical original accepted receipt; no second accepted effect |
| Same event ID, changed content | HTTP 202, quarantined `callback_idempotency_conflict`; original verified output retained |
| Final original invocation GET | HTTP 200, verified r4; all four workflow capability occurrences resumed r3 |

Verified output is `received=true`, message “当前本地连接器运行回调已接收；继续人员提交。”.
There are three callback receipts: one accepted and two quarantined. The current instance is r6,
workflow running, Business 待提交, with exactly one assigned submission task
`672eb66d-cf09-4628-9ef5-8de806934136`. **This task has not been submitted and this instance is not
completed.** Admin browser shows verified outputs and resumed nodes. Applicant browser readback
of this new task remains a closeout item; the earlier r36 applicant readback is separate evidence.

Published Event direct navigation exposed two UI errors: Event used the Action response-mapping
route, and status copy could call Detected “已发布” or Published “未启用”. Event now has a read-only
signed-contract view and a catalog “查看事件契约” action which never creates a version. Detected and
Published state copy follows actual status. Before this fix, one old UI click created Event **v2
Candidate** and then failed mapping; v2 is retained, untested, unpublished and unused. Do not delete,
publish or replace it to hide the failure. Original v1 remains Published and r38 still binds v1.
Both the original v2 route and normal v1 catalog entry passed actual browser rechecks. Detected
copy passed its unit check; actual Detected browser recheck remains. The original passed test GET
now says “契约测试已通过”; it does not incorrectly say that the capability is unpublished.

The retained routing-rollback evidence is the same Agent Web r5→r4→r5 acceptance in
[release-center local acceptance](RELEASE-CENTER-LOCAL-ACCEPTANCE-20261104.md): new conversations
follow the selected immutable version and existing conversations retain their version. It is not
automatic provider failover or replay of an unknown write. That unchanged path was not rerun here.
Business r38 is Frozen and TEST-deployed, **not newly Published or assembled into the Agent**.
Current Web Agent r9 and H5 r6 remain unchanged.

Validation for this increment: selected API 31 passed / 20 skipped (callback tests require their
separate database fixture; it was not pointed at the current runtime database); selected Web
9 files / 106 passed, followed by 2 affected files / 36 passed after the final route/copy fix.
These overlapping runs must not be added as one unique suite. Full Web typing, scoped API/Web
lint and integration typing, production build (758 modules), baseline and diff checks passed.
The existing large-bundle advisory remains. Latest two Web files were synchronized with backups
and matching hashes. No schema installation, model fee, historical-order mutation or release merge.

New Event/runtime/Service/configuration screenshots are retained privately; Human visual approval
is pending. Previously accepted connection/query screenshots remain accepted. On the 390px Event
runtime view document width equals viewport width; modal scrolling and footer placement were
inspected automatically. This does not substitute Human approval. Full repository/independent
suites, real network packet loss, customer-system integration and final combined Agent acceptance
remain unrun in this increment.

The Human requested a remaining-work document and Agent handoff before quota exhaustion. Feature
work stopped at this point. L06 and the whole plan remain **IN_PROGRESS**. Resume from
[the handoff](LOCAL-SYSTEM-AGENT-HANDOFF-20261105.md), closing the few listed L06 checks before L07.

## Continuation and bounded closeout — 2026-11-06

The Human requested continuation after checkpoint `479055d`. Read the handoff, current task/plan,
AGENTS, baseline index, CONTEXT, Project Status, execution/UI/frozen UI/DoD and applicable capability
contract. Applied the approved current-local exception without reopening old security approvals.
The 20 protected file hashes and all 16 product-runtime hashes match; Web, proxy API, API and realm
OIDC discovery each return HTTP 200. No restart or product-code edit was needed.

Both remaining functional browser checks passed on original objects:

1. Admin opened existing Detected Query `bedc9d73-aae3-410b-9099-e73f99e31baf@1`
   (`uiResourceLookup`) through the actual catalog/mapping entry. It displays “已发现 · 字段映射只读”
   and no Published-readonly claim. Add mapping, mapping verification and save are disabled; the
   full-contract return entry works. No revision/test/publication command was submitted.
2. Applicant A read original r38 instance `0640f036-4b8e-4b9e-a26e-e50c1b82a749` and its Tasks tab.
   Exactly one submission task `672eb66d-cf09-4628-9ef5-8de806934136`, assigned r1, is visible.
   The original title/location/description agree with the retained inputs; Business 待提交,
   workflow 运行中, task 已分配 and integration 已确认 remain distinct. No Submit action was taken.
   An initial helper looked for “处理待办” as a button; DOM inspection identified it as a link,
   and the existing Tasks tab was used. This helper miss is not a failed Business command.

A read-only database transaction agrees: original completed order r6 remains completed; r38 is
running r6 with the one assigned task. Callback receipts still comprise accepted/callback_verified,
quarantined/invalid_callback_signature and quarantined/callback_idempotency_conflict, one each.
Event v1 remains Published r5, v2 Candidate r1; the Query remains Detected r1. No original write,
callback, source creation or permission grant was repeated.

Native screenshot window enumeration no longer matches the Apple Events target tab. A requested
390px resize did not change the target's measured 1440px viewport, and native capture targeted an
unrelated window. Those new captures were excluded and removed; they are not product/visual
evidence. Current DOM readbacks are retained separately. The prior actual screenshots remain
unchanged and were inspected before submitting a concentrated Human visual request covering
reconciliation, narrow Action/Event results, Service binding, Event configuration and corrected
contract-test copy. The Human replied “可接受” on 2026-11-06, approving those six retained
screenshots. Previous three connection/Query approvals remain valid. This does not approve the
excluded captures or add a new 390px run for the applicant/Detected closeout views.

This continuation changes documentation only. Baseline validation, documentation links, diff and
protected-file checks pass. Product tests/types/build from `479055d` remain the applicable results;
they were not redundantly rerun. The existing 20 fixture-dependent skips, full-suite deferral,
customer-system/physical-network/PROD limitations remain. No paid call, schema change, release
merge, push or PR. Current browser is Applicant A on the original r38 Tasks view.

L06's stated current-local functionality is handed off as **PASS_WITH_LIMITATIONS**, with the six
submitted new-page visuals approved. The whole plan remains IN_PROGRESS. Next ready is L07 under the
approved plan. Read-only preparation confirmed that search/asset/policy routes are explicitly
blocked in real mode; existing preview dependencies infer references from arbitrary fields.
L07 must supply authoritative, versioned resource/relationship projections and source audit links,
not merely remove `RealCapabilityState` guards or enable preview inference. No L07 implementation
or new acceptance claim is included in this checkpoint. Stop at this L06 handoff boundary.
