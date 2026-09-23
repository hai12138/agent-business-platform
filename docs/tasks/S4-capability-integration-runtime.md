# S4 — Capability & Integration Runtime Epic

## Current handoff — S4 TEST acceptance complete with recorded limitations

- TASK: Phase 4 / S4, complete Capability & Integration Runtime Epic.
- STATUS: PASS_WITH_LIMITATIONS — final evidence and exact remaining limits are in
  [S4 final acceptance](S4-capability-integration-acceptance.md). No S5 work is authorized.
- [CR-S4-002](CR-S4-002-integration-configuration-ui.md) option A (A1+A2) explicitly approved
  on 2026-09-23. Existing I02/I04/I07 dialogs may collect the bounded governed Binding fields;
  no backend DTO/migration, grant, dependency, operator permit or Figma-file changes.
- Date: 2026-09-23.
- Starting commit: `c3004cec1b7095cf289a12a0259e4af25c8bfae0` (completed S3).
- BRANCH: `codex/phase4-s4-capability-integration-runtime`.
- COMMITS: `c3aea82` through `9772d0c` plus the introducing CP7 acceptance commit; complete
  checkpoint index in the final acceptance record. All commits are local; no push or PR.
- Decision: CR-S4-001 option A (A1 + A2 + A3 + A4), **explicitly approved on 2026-09-23**.
- Implementation is authorized within the exact proposal below. The original report/ledger is
  retained as historical start-gate evidence, not current approval status.
- User confirmed public Service/Repository, HTTP API, Provider/Workflow Port, migration up/down
  and browser-visible test boundaries, with unchanged S1–S3 regression suites. That confirmation
  does not approve the changes below.

### CP7 — final evidence reconciliation

Complete API/guardrail/PostgreSQL suite: **822 PASS**, including unchanged S1–S3; affected public
catalog regression after the S4 fixture extension: **1 PASS**. Complete actual Flowable/adapter
suite: **55 PASS / 173.83 s**, including newly authored 采购 / 工单 / 剧场巡演道具交接 through
the same generic runtime. Frontend **285 PASS / 62 files**, lint/typecheck/build PASS; real browser
**10 PASS**; F9 **29 PASS** plus negative guard **1 PASS**. Ruff, mypy (304 files), baseline,
lock consistency and REST-only Workflow boundary (575 files) pass. No pre-S4 test source changed.

Earlier final Workflow attempts had missing owned-container configuration and one five-second
history-read timeout; unchanged narrow and complete repeats pass. The failures and unestablished
transient timeout cause are retained in the final report, not hidden or bypassed. No timeout or
assertion was weakened. All 32 protected SHA-256 values match the task start; index excludes them.

Source-authoritative field ingestion mentioned as pending in earlier checkpoints remains absent:
explicit PlatformOwned result mapping works, external-authority writes fail closed. No generic
sync or complete V1 source-SoT claim. Detailed contract governance remains typed API where the
formal UI has no editor, per CR-S4-002 A2. Human visual approval, owner blind acceptance, customer
integration, PROD/release and performance gates remain distinct. All earlier checkpoint "pending"
and "FAIL" statements below describe their historical artifact, not this current handoff.

## Start gate and protected work

### CP1a — registry/governance and provider transport foundation

Approval has been recorded in owning baselines and the driver's purpose/License Inventory; artifact
pins and lockfiles are unchanged. Implemented a platform-owned capability catalog with stable
ID/exact versions, Detected/Candidate/Review/Test/Published/Disabled/Deprecated transitions,
contract-matching test evidence, immutable published payloads and atomic PostgreSQL Outbox facts.
Migration 0014 has public repository restart, failed-event rollback and restrictive down evidence.
Added independently granted finite S4 actions without expanding ADMIN_ACTIONS, and a separate
tightening-only egress decision over platform/Business/deployment constraints.

A first Provider Port/REST adapter slice runs real loopback HTTP Query and authenticated Action.
It pins reviewed resolved addresses, does not follow redirects, validates closed payload schemas,
uses server-side credential references and treats uncertain writes as unknown without retrying.
This is direct adapter evidence, not yet governed Test/Publish or Workflow end-to-end acceptance.
The current test provider in registry unit tests is explicitly synthetic and never production wiring.

Validation (2026-09-23):

- Full unchanged S1–S3 plus foundation regression: **688 PASS / 242.15 s** (before the two newly
  added HTTP Action cases); the two Action cases and Query adapter case subsequently PASS together.
- All newly added S4 tests together: **14 PASS**, including real PostgreSQL and loopback HTTP.
- Frontend `pnpm run ci`: **265 tests / 59 files**, lint/typecheck/build PASS, existing bundle-size
  warning retained. No frontend code changed and no new browser/visual acceptance claimed.
- CI-form Ruff and mypy: PASS (202 source files); baseline validator PASS; lock check 31 packages.
  S0 dependency validator PASS_WITH_LIMITATIONS for the existing mirror/candidate/DSH artifact gates.
- Historical first full run: 685 PASS, 2 failures, 24 teardown/setup errors. The disposable database
  initially retained S3 Runtime foreign keys blocking S2 down; later fixture lifecycle removed them.
  Windows connection error 10048 also occurred. The unchanged nine-test minimal rerun and then
  full run passed after connection reclamation. No test/OS setting/production code was weakened,
  no CASCADE or Docker volume/container deletion was used. Preserve this failed-run evidence.
- An extra strict mypy invocation from inside `apps/api` reports four pre-existing S3 strictness
  errors (implicit re-export/untyped nested test function); the unchanged root CI command passes.
  S1–S3 test sources remain untouched; this checkpoint does not claim that extra mode passes.

Still pending: Blueprint v3 integration, authoritative sources/bindings/discovery, real governed
contract tests, PostgreSQL Provider, durable invocation/verification/reconciliation/compensation,
current-policy entry facade, callback/dispatcher/consumer, S1 Outbox retrofit, real Flowable A/B/C,
Figma frontend/browser integration and final dynamic-business/security/whole-suite acceptance.
Continue S4 after this local checkpoint; CP1a is not S4 completion or permission to start S5.

The repository is the working Source of Truth: P0 frozen baseline/ADR > P1 Figma formal boards >
P2 contracts/schemas > P3 code > P4 mocks/tests > P5 assumptions. Apply `AGENTS.md` and
`docs/baseline/EXECUTION_PROTOCOL.md`; ordinary missing implementation is not a new architecture.

Reviewed the canonical baseline set, ADR index/0001–0007, `CONTEXT.md`, current project status,
relevant S1/S2/S3 task and final acceptance sections, `OUTBOX-follow-up.md`, business modeling,
workflow and access contracts, authorization/Outbox implementations and frontend resource mapping.
Live Figma contract/event/publish context was inspected for file `P3nNWP4bZcvk4AezStR52E`, nodes
`101:1325`, `109:540`, `131:1687`. This is design-source inspection, not browser or visual approval.

The index was empty at entry. Preserve all 32 nonignored protected files byte-for-byte and unstaged:

- Modified `docs/PROJECT_STATUS.md`.
- Untracked `docs/tasks/PHASE3-SPIKE2-dsh-runtime-adapter.md`.
- Untracked `docs/tasks/PHASE3-SPIKE3-keycloak-platform-user-casbin.md`.
- Untracked `spikes/**`.

Do not commit `.local`, credentials, checkouts or generated evidence. No push, PR, destructive
cleanup, production execution or S5 work. This checkpoint changes only this new task record.

## CONFLICT REPORT — CR-S4-001

S4 explicitly authorizes its registry, providers, API, persistence, tests and frontend integration.
Those ordinary additions are not blockers. Four narrower frozen decisions require explicit
extension before implementing the complete requested runtime:

| Item | Current authoritative boundary / implementation evidence | Required S4 outcome |
| --- | --- | --- |
| A1 | `contracts/business-modeling.v2.md`, `contracts/workflow-runtime.v1.md`; closed `Blueprint`/`RuntimeDefinition` in `apps/api/agent_platform_api/business/domain.py`; bounded executable elements in `apps/api/agent_platform_api/runtime/graph.py` | Typed capability inputs/results, exact published bindings, machine principal and external wait/resume through the real Workflow Port |
| A2 | `docs/baseline/ACCESS_CONTROL_BASELINE.md`, ADR 0004 and `contracts/access-control.v1.md`; finite `authorization/catalog.py`, unknown-action denial in `authorization/service.py`; classification/reference fields are not an executable egress policy | Independently granted capability administration/execution, current Service Identity authorization and enforceable data-egress decisions |
| A3 | `THIRD_PARTY_MANIFEST.yaml` Psycopg entry: use only as platform repository/test driver; access only platform-owned schemas. Same limitation in `docs/baseline/DEPENDENCY_BASELINE.md` | A real PostgreSQL Provider Adapter accessing an explicitly configured external data source |
| A4 | `docs/tasks/OUTBOX-follow-up.md` explicitly requires a separate approved S1-01/S1-02 retrofit; `docs/baseline/ARCHITECTURE_BASELINE.md` tracks that exception. Existing role/access/business/runtime Outbox facts are immutable | Close the V1 fact-plus-Outbox gap while adding delivery/consumer state without changing immutable historical events |

These are additive changes, not permission to redesign S1–S3. In particular, adding the dispatcher
is already S4 work; retrofitting older Identity/Organization writes is the separately requested A4.

### Recommended option A1 — versioned workflow capability declarations

Introduce opt-in Blueprint schema v3 and a distinct Enterprise Capability contract. Keep existing
v1/v2 payloads, hashes, frozen versions and running instances valid and unchanged; do not silently
upgrade them. New declarations are authored through a new draft/revision and explicit freeze.

The extension declares exact published capability/version, node input/result mappings, Service
Identity reference, verification and external-wait correlation, plus explicit compensation
references. It contains no SQL, secrets, connection objects or provider-private types. Preserve
the Business Capability Query/Action seam in `contracts/business-capability.v1.schema.json` and
ADR 0007; Enterprise Query/Action/Event is a separate contract, not an Event added to that seam.

Compile controlled capability wait/resume behavior through the existing Workflow Port and public
Flowable REST API. No private engine tables, arbitrary expressions, new workflow engine or machine
impersonation of Human Task completion. Verify real engine behavior before claiming acceptance.

Published payloads remain immutable. Lifecycle is separate: Disabled blocks new invocation and
dispatch; Deprecated blocks new business bindings while existing exact bindings may continue only
when current authorization, provider and policy checks still allow them. Detection, review, test,
publish and business binding remain distinct; none automatically grants another.

### Recommended option A2 — bounded permissions, egress and invocation safety

Extend the finite S1 action catalog additively, with independent explicit grants:

- Platform administration: data source/integration read/create/update/disable/discover; capability
  read/create/update/review/test/publish/disable/deprecate; governed egress-policy read/update.
- Business-scoped execution: exact capability/version Query, Action and Event subscription;
  invocation read/reconcile/compensate. Existing generic `execute` is not an implicit grant.
- Trusted callback receipt has a separately granted service operation, exact provider/capability/
  invocation correlation and current state checks; it is not an anonymous write route.

Retain the S1 permission-domain separation, explicit Business scope, fail-closed unknown actions,
disabled identities and revocation. No new implicit Platform Role, Business Role or bootstrap grants.
Each workflow machine invocation identifies a real S1 Service Identity with explicit current grants;
Human initiation/causation is retained separately, never borrowed as a machine credential. Check
permission at enqueue and dispatch, and before any callback-driven workflow advancement.

Enforce the existing Public/Internal/Sensitive/Restricted classifications independently of access
permission. Governed egress policies match destination/provider/environment and allowed classified
data; intersect all applicable mandatory policies, with denial prevailing. Unknown classification,
missing required policy or unresolved destination fails closed. A frozen binding cannot bypass a
new restriction or revocation. This does not implement Agent, model or Channel Runtime.

Use explicit contract result predicates and/or verification Query references: HTTP success alone
does not establish the business outcome. An uncertain write holds workflow progression pending
verification/reconciliation; never blindly retry it. Bind idempotency keys to request fingerprints.
Callback authentication reuses verified Service Identity and the contract's source/signature and
freshness checks; duplicate/conflicting/unknown events cannot silently mutate business facts.
Retain late observations as evidence without bypassing current authority to advance the workflow.

Compensation is a separately authorized explicit command against a verified effect and a declared
exact compensation capability; retain the original fact. No automatic reversal on cancellation,
timeout or unknown result. Non-compensatable actions remain explicitly non-compensatable.

### Recommended option A3 — extend the existing driver's purpose only

Allow the already frozen Psycopg 3 `psycopg[binary]==3.3.6` for the dedicated governed external
PostgreSQL Provider Adapter in addition to its current platform repository/test purpose. Preserve
the existing lock, artifacts and recorded hashes; no new version, package or download is approved.

Use a separate configured data-source credential and least-privilege external connection, not the
platform repository connection. Allow only reviewed allowlisted contract operations and metadata
for explicitly permitted objects; parameterize all input values. Query is controlled read-only;
DB Action requires explicit reviewed/published capability and current authorization. No runtime DDL,
arbitrary input/LLM-generated SQL, private Keycloak/Flowable tables, ORM, SQLAlchemy, Alembic,
psycopg2 or psycopg_pool. Business Runtime never receives a database connection.

After approval, update dependency-baseline/manifest/license usage descriptions without inventing
hashes, changing dependency pins or weakening reproducible lock/CI checks. This is a usage expansion,
not approval for a new dependency or production data-source access.

### Recommended option A4 — close the historical Outbox exception safely

Retrofit future S1-01 Identity and S1-02 Organization writes so each new committed platform fact
and its versioned Outbox event are atomic. Preserve existing public DTOs, stable identifiers,
memberships and history. Do not fabricate past events or rewrite old business facts.

Add separate delivery/attempt/receipt/inbox records around immutable Outbox facts. Never mutate
existing immutable event rows merely to mark delivery. Define allowlisted versioned consumers,
bounded retry/dead-letter-like state, ordering, recovery and idempotent consumption. Consumer state
and local effects commit atomically; do not promise exactly-once network delivery.

Preserve existing pending events. Historical replay requires an explicit consumer/start policy;
do not automatically dispatch old events to newly configured external destinations. No Kafka or
new middleware. This closes only the specified old-S1 exception and S4 dispatcher foundation.

### Alternatives and decision needed

- **A (recommended): approve A1 + A2 + A3 + A4**, then implement the full requested S4 Epic with
  these bounded contract/security extensions and unchanged acceptance requirements.
- **B: keep the current frozen boundaries** and explicitly revise the affected S4 scope/acceptance.
  Mock-only database access or an unconnected workflow boundary cannot count as the requested real
  integration acceptance. No reduced scope is selected automatically.

Requested response: `批准 CR-S4-001 A（A1+A2+A3+A4）`, or specify which items need revision.

## Impact, evidence updates and rollback after approval

- Domain/API: versioned Enterprise contracts and new Blueprint declarations; update `CONTEXT.md`,
  relevant contracts/OpenAPI and necessary baseline/ADR records only within the approved changes.
- Persistence: additive platform-owned S4 tables plus the approved Identity/Organization Outbox
  retrofit and separate delivery state. Existing immutable facts and S1–S3 public semantics remain.
- Dependencies: A3 changes use restrictions only. No new production dependency, Secret Platform,
  broker, DSH integration or middleware is authorized.
- UI: use existing Figma Data & Integration/Enterprise Capability pages and Service/Repository
  boundaries; connect S4 to real APIs, retain other Mock/Hybrid modules. No page redesign or secrets
  in frontend storage. Figma I06/I07/I08 separate candidate/test evidence from publish/binding,
  require callback signature/correlation and prohibit uncontrolled write retries.
- Operations/security: TEST-only controlled data sources and credentials; separate TEST/PROD
  bindings without executing PROD or duplicating Business Versions. Secrets stay in controlled
  server-side references and never in contracts, Blueprint, logs or committed evidence.
- Rollback: pause new dispatch/admission, preserve invocations, unknown outcomes, idempotency keys,
  receipts and pending facts; do not blindly replay external writes. Keep v1/v2 handling and
  existing instances intact. Destructive down tests are restricted to disposable fixtures; production
  rollback preserves data and uses compatible application rollback/forward repair. No automatic
  destructive migration or infrastructure cleanup is approved.

### CP1b — sources, external PostgreSQL and durable invocation admission

Implemented platform-owned source/configuration contracts separated from driver adapters; exact
immutable binding revisions and current source/binding disable checks. Migration 0015 retains
source/binding facts and atomic immutable Outbox history. Restrictive down preserves all facts
when an unknown downstream reference exists.

The external PostgreSQL provider uses a separately created disposable database and least-privilege
role in integration tests. SELECT is read-only; the bounded INSERT operation has a reviewed column
mapping, unique provider idempotency column and serializable transaction with read-back comparison.
All values are bound parameters and identifiers are validated allowlist entries. No runtime DDL,
private engine tables, platform database connection, ORM, pool or dependency change was added.

Migration 0016 provides durable invocation intent, request fingerprint, exact contract snapshot,
single dispatch claim, optimistic transitions and immutable observation Outbox. Concurrent duplicate
requests share one invocation; changed payloads conflict. Interrupted writes remain unknown, with no
automatic redispatch. A response must pass output schema and the declared result predicate; late
observations remain evidence and cannot silently advance a held or previously verified invocation.

Migration 0017 stores current egress policies with immutable revisions in Outbox. Capability admission
and dispatch reuse real S1 machine facts/Casbin grants plus platform/Business/deployment egress
intersection. The stable exact-version authorization resource is UUIDv5 with the capability ID as
namespace and `enterprise-capability-version:<version>` as name. No bootstrap or implicit grants.
An operator-owned network permit independently constrains source endpoint/address/database settings.
External I/O starts only after the current admission decision and dispatch intent commit; this is
the revocation linearization point, not a guarantee to undo an already in-flight external write.

Evidence: source restart/disable/atomic rollback/restrictive down; real PG Query and idempotent Action;
durable concurrency/restart/late observations; current role revoke, exact-version isolation, Human ID
rejection and egress tightening; real HTTP governed verified/unknown/revoked/disabled/unapproved-target
scenarios. All **32 new S4 tests PASS (11.52 s)** together, including real PostgreSQL and HTTP.
Root CI-form Ruff and mypy PASS (222 source files); baseline validator PASS. Existing S1–S3 and
frontend full-regression evidence remains CP1a; those whole suites have not yet been rerun for CP1b.

Limitations: registry publishing in runtime-focused tests still uses an explicitly synthetic contract
test fixture. This does not yet prove a real governed Test/Publish flow. Workflow, reconciliation,
compensation, events/callbacks, dispatcher, S1 Outbox retrofit, UI and final S4 acceptance remain pending.
No HTTP routes or frontend code have been added in CP1b.

### CP2a — controlled discovery/mapping and A4 event delivery foundation

Added bounded OpenAPI operation discovery and a separate read-only PostgreSQL metadata adapter.
Discovery creates Detected candidates only, deduplicates the source digest and records an atomic
discovery run/Outbox (0018). It never follows remote references, reads sample rows or publishes.
Request/response mapping is an explicit bounded projection with identity/trim/phone masking;
missing required fields fail rather than fabricate values. Optional mapping fields are omitted
when absent so existing binding payloads retain their representation.

Approved A4 retrofit (0019) captures only future Identity/Organization changes, atomically with
the fact. Events contain minimal stable IDs/status/relationships, not raw subjects, names or secrets.
Verified request actors and the authorization audit share one trace. Calls without verified
context remain explicitly unattributed; no authenticated history is fabricated. Restrictive down
failure rolls back the entire migration, preserving both existing events and future capture.

Separate delivery/inbox/attempt tables (0020) and an installed immutable local event journal (0021)
provide a real asynchronous-consumer foundation. New subscriptions skip visible history by default;
legacy replay requires an explicit subscription. Event IDs, not a high-water sequence alone, track
pending facts. Local effect and receipt commit together, concurrent dispatch deduplicates, retries
are bounded, dead deliveries prevent later entries overtaking, and explicit recovery preserves all
attempts. Conflicting payloads for a known journal event ID are rejected. Original Role, Access,
Business and Workflow event readbacks remain unchanged across explicit replay. The journal does
not grant access, change Business state or claim to implement the Business Timeline.

Evidence to date: discovery 3 PASS (including real external PG metadata); mapping/HTTP projection
4 PASS; future S1 capture/attribution/restrictive rollback 3 PASS; dispatcher/replay/concurrency/
retry/recovery/restrictive rollback 6 PASS. A full backend run before the latest trace propagation
and dispatcher additions was **715 PASS / 367.42 s**. The complete CP2a rerun is now
**723 PASS / 353.49 s**, including unchanged S1–S3 suites. Root mypy PASS (242 source files),
Ruff PASS and baseline validator PASS. All 32 protected-file hashes are unchanged.
S1–S3 tests remain unmodified. Frontend evidence remains CP1a, not a new browser acceptance.

Limitations: delivery is an installed local-consumer service, not yet an HTTP/worker deployment
entry point; callbacks, Workflow continuation and UI are still pending. No production dispatch,
broker, replay of external writes or S4 completion is claimed. Real governed Test/Publish and
verification/reconciliation/compensation remain next implementation slices.

### CP2b — durable verification, explicit reconciliation/compensation, bounded Query retry

Implemented exact versioned verification Query input/output/correlation declarations without changing
older absent-field serialization. Verification derives context from the held invocation and requires
correlated durable Query evidence; mismatched instance/version/correlation and unfinished proof fail
closed. Inconclusive reads retain the original unknown effect. Explicit read attempts are separate
from Action retries, with proof IDs in immutable invocation events.

Reconciliation uses independent S1 invocation permission, current original/Query capability state,
the real machine's exact Query grant and tightening-only egress, checked before read-back and before
resolution. Real loopback HTTP applies an effect but returns 503; reconciliation reads actual external
state without another write. Missing/revoked grants, disabled capability and tightened egress deny.
Query-only transient retries consume a durable bounded budget and recheck current admission; exhaustion
preserves the unresolved original effect. No automatic Action resend was introduced.

Explicit compensation derives a separate exact Action from the verified original and its declared
mapping. It requires both the operator's independent compensation permission and the machine's target
Action grant. Repeated requests reuse one durable child; unknown compensation is not resent. Real
external fixture state confirms one counter-effect; original verified facts and causation are retained.

Focused invocation/verification/reconciliation/compensation/runtime checks pass. Full S4 combined
validation: **64 PASS / 46.89 s**, including real HTTP/PostgreSQL; root Ruff and mypy PASS
(247 source files), baseline validator PASS. No new migration or dependency is required for these optional typed JSON
declarations and immutable event links. S1–S3 public DTOs/tests remain unchanged.
Limitations: real HTTP tests deliberately use synthetic catalog Test/Publish setup; that governance
gate is not claimed. Public HTTP routes, callbacks, Flowable and UI still remain pending. CP2a's
723-test full regression is the latest complete old-suite evidence, not a CP2b full rerun.

### CP2c — real candidate testing and evidence-backed publication

Added manual catalog Test execution using current exact-version platform grants, TEST-only provider
bindings and mandatory platform egress. This is candidate fixture testing without fake Business or
Deployment IDs; it does not weaken Business runtime's machine identity or three-scope egress checks.
Migration 0022 stores immutable test snapshots, idempotent intent, optimistic transitions and atomic
Outbox observations. Test history references the exact catalog version. Operational rollback retains
runs and unknown effects; restrictive down is verified only in the disposable database.

Real Query and authenticated Action observations are required before attaching evidence. Publication
uses a separate grant and checks the persisted passed run and current candidate digest. HTTP 200 with
invalid output cannot publish; an Action that writes but returns 503 remains unknown without resend.
Revoked grants/disabled egress reject queued work; changed contracts cannot attach stale evidence.
Concurrent dispatch has one durable claim. Explicit interrupted-run recovery holds unknown outcomes;
late provider results remain immutable observations without promoting the recovered run to PASS.
Test-run events are included in the allowlisted dispatcher and explicit replay journal.

Governance scenarios: 11 PASS / 20.95 s before late-observation addition; late observation plus passed
Query/Action focused rerun: 3 PASS / 6.79 s. All 751 existing/CP2c cases passed in four serial file
batches, together with two upcoming callback transport checks: **404 + 156 + 122 + 71 = 753 PASS**
(120.39 / 91.60 / 83.23 / 123.26 s). No test was skipped or weakened. Root Ruff, mypy and baseline
validator PASS; CP2c-only mypy covered 251 files, current callback work-in-progress 258. All 32
protected-file hashes are unchanged. No S1–S3 test source was edited.

Historical monolithic attempts are retained: **750 PASS / 1 failure / 445.08 s**, Windows 10055
while creating an asyncio socket before the old machine API assertion; then **750 PASS / 1 setup
error / 399.39 s**, Windows 10048 while opening a PostgreSQL connection for an old task-effects
fixture. The first failing case passed unchanged alone (1.45 s). Read-only inspection showed 3,181
then 2,868 TIME_WAIT connections. The separated complete runs above allowed connection reclamation;
no OS configuration, pooling dependency, automatic assertion retry or production code workaround
was introduced. The failed monolithic runs are not reported as passes.
Limitations: Event/callback and verification-Query-based candidate testing, exposed HTTP routes,
worker wiring, real Flowable continuation and frontend integration remain pending. No S4 final PASS.

### CP2d — signed callbacks, durable receipts and current-authority correlation

Added the configured inbound Event provider and independent async Action callback binding. The
bounded signed envelope checks current Service Identity, exact source/capability/version, freshness,
unique JSON keys and closed output. Existing absent-field hashes are retained. Credentials remain
operator-controlled server-side references with no representation/log disclosure.

Migration 0023 records immutable receipts and Outbox atomically with the invocation observation.
Independent receive-event grants, original machine authorization/egress and source lifecycle are
rechecked. Wrong association cannot reserve a legitimate event key. Duplicate events share one
receipt; conflicting, unknown, expired, unauthorized and out-of-order messages are quarantined.
Unknown Action and inconclusive result states do not advance or resend; trusted late evidence is
retained without rewriting the original outcome. Receipt replay uses the installed local journal.

Callback checks: **22 PASS / 37.44 s**, including real authenticated HTTP 202/503 effects, real
PostgreSQL, independent permission removal, source/capability disable, egress tightening, atomic
abort, restrictive migration rollback, concurrency and restart readback. The additional dispatcher
replay check and all S4 tests pass together: **97 PASS / 105.85 s**. Root Ruff/mypy PASS (258 files),
baseline validator PASS. Complete old-suite evidence remains the four CP2c batches above, not a new
monolithic rerun. S1–S3 test sources remain unchanged.
Blueprint/Flowable, HTTP route composition, Event candidate governance and UI still remain pending.
No workflow continuation, end-to-end HTTP callback entry or S4 final acceptance is claimed here.

## Planned implementation checkpoints (partly implemented)

### CP3a — opt-in v3, exact tested bindings and real Workflow continuation seam

Added explicit v3 capability node declarations while preserving known v1/v2 snapshot hashes.
Controlled source capability nodes compile to owned receive waits, never Human completion or
provider expressions. Exact catalog versions resolve independently; readiness verifies the persisted
passed candidate test, published contract digest, current reader and real enabled Service Identity.
The new authoritative catalog composes with existing Role/Service resources; no synthetic catalog
or direct requirement write is used in the new real publication/freeze fixture.

Migration 0024 links each unique historic activity occurrence to one immutable invocation identity.
One-shot continuation intent, explicitly mapped typed PlatformOwned results and Timeline/Outbox
commit together. Unknown resumes cannot be claimed again. Recovery requires exact process/definition/
business-key association, finished occurrence and unique atomic command marker. Machine permission,
capability/source lifecycle and egress are rechecked before continuation. Provider dispatch additionally
checks current platform instance context under its admission transaction. Already-advanced engine
waits are rejected before new Provider I/O; this guard's failing red test was observed before correction.
Platform completion requires reconciled capability history, not merely an ended engine process.

Real engine evidence: **6 PASS / 13.59 s** on the explicitly reused owned TEST gate, whose retained
containers match the frozen image digests. Cases cover v3 wait/end marker, distinct same-node loop
occurrences, actual governed HTTP Query/Test/Publish/Business freeze/Flowable continuation, lost
resume response recovery, revoked machine permission and foreign premature engine advancement.
The full green rerun followed red completion-gate and pre-provider-wait checks; those development
red runs are not acceptance passes. No image pull, infrastructure deletion or private engine SQL.
Adapter unit HTTP regression: **23 PASS / 15.59 s**. Unchanged affected S2/S3 modeling, status,
observation and diagnostics regression: **85 PASS / 66.60 s**. Root Ruff and mypy PASS (270 files),
baseline and REST-only boundary/self-test PASS; lock check remains 31 packages, unchanged pins.
All 32 protected-file hashes remain unchanged and no S1–S3 test source was edited.

Combined S4 + old compiler/graph run: **137 PASS / 1 failure / 135.88 s**. Failure was Windows
10048 opening a PG connection before the existing action-inconclusive callback assertions. The
database container was healthy and that unchanged case passed alone (**1 PASS / 2.01 s**).
Read-only inspection found 2,262 TIME_WAIT connections and a 16,384-port dynamic range; this supports
a connection-reuse-pressure hypothesis but does not prove complete port exhaustion or an OS fix.
No pooling dependency, OS change or assertion retry was added. A fresh complete split S4 rerun is
**103 PASS**: **58 PASS / 60.54 s + 45 PASS / 40.82 s**, with no skipped tests or weakened assertions.

Limits: this checkpoint proves the public service/Port seam with real TEST infrastructure, not final
S4 A/B/C or deployed HTTP/worker/frontend composition. Full PostgreSQL Query Workflow, API Action
Workflow, Event candidate governance/callback Workflow, source-governed external-field ingestion,
three-business acceptance and Figma/browser integration remain pending. The initial result mapper
fails closed for ExternalReference/Snapshot/ControlledSync rather than changing their SoT; results
can be retained as invocation evidence or explicitly mapped to PlatformOwned fields. Continue S4.

### CP3b — real Query/Action/Event Workflow chains and candidate Event evidence

Expanded the real platform/Flowable fixture to govern TEST PostgreSQL Query, authenticated HTTP
Action and signed Event using the same public registries, contract tests, modeling service, machine
authorization, occurrence bridge and runtime observer. The database Query uses its own disposable
database, read-only role and exact database/network permit; no platform/private database credential
is borrowed. Action checks observable external effect counts (one candidate test, one invocation),
an explicit result predicate, and no repeated effect when Workflow dispatch repeats. Event remains
at the engine wait until an independently authorized signed runtime callback is accepted; an absent
receive-event grant quarantines it, and a duplicate returns the same receipt without another resume.

Candidate Event testing now verifies a distinct signed `purpose=contract_test`/`test_run_id` specimen
under the existing Human Platform test grant. Current source Service Identity, exact provider,
contract, signature/freshness, output schema, result predicate and egress are required. No Business
IDs, runtime permissions, synthetic invocation or callback receipt are invented. The specimen and
runtime envelopes cannot substitute for each other. This reuses migration 0022's existing states and
immutable Outbox; persisted evidence includes a body hash, not raw specimen/signature/secret. Current
source identity is rechecked for attach/publish. No new migration, dependency or permission catalog.

Validation: **112 S4 tests PASS**, in serial batches **67 PASS / 90.23 s + 45 PASS / 47.61 s**.
Real Flowable **9 PASS / 27.85 s**, including all prior CP3a cases and the new three chains. Focused
governance/callback/modeling regression **42 PASS / 72.40 s** preceded the final predicate case; the
complete split rerun includes it. Event-only final development rerun: **8 PASS / 18.42 s**. Observed
red tests exposed missing candidate predicate validation and rolled-back denial auditing; both were
corrected and are asserted through public service/repository interfaces. Earlier missing-fixture
keywords and one nonexistent selected test path were harness failures, not acceptance passes.

Root Ruff, targeted adapter Ruff and mypy **271 files PASS**; baseline validator PASS; REST-only
boundary **527 files PASS**; lock remains 31 packages with unchanged pins. All 32 protected file
hashes are unchanged. S1–S3 test sources and frontend are untouched; this is not a fresh full
S1–S3/frontend/browser rerun or final S4 A/B/C HTTP acceptance.

Remaining: authenticated HTTP/worker composition (including candidate-test dispatch boundaries),
verification-Query-based candidate tests, source-governed external-field ingestion, Figma real S4
repositories/browser flows, three-business acceptance and final full regression. Keep overall S4
in progress; this service/Port checkpoint does not authorize S5, PROD execution or remote push.

### CP4a — authenticated management, signed HTTP receipts and opt-in workers

Added closed source/binding, exact-version catalog/governance, durable candidate-test, invocation
read/callback and egress-policy HTTP contracts. Current S1 Human control-plane authority is checked
independently; runtime callback uses the actual issuer/subject-to-Service Identity mapping plus its
independent invocation grant. Filtered collections check each row, and denial decisions survive the
outer HTTP rollback. Expected revisions, immutable evidence and independently controlled permits
remain enforced. A valid PROD binding was initially accepted under the TEST management grant; the
observed red test now rejects it in the facade and limits binding reads to TEST. No PROD execution.

API/runtime composition is explicitly opt-in with bounded closed operator settings containing only
permits and credential references. Query/Action HTTP testing queues durable work; the new bounded
candidate worker claims and dispatches outside the authenticated transaction and skips Event runs.
Inbound signed Event specimen verification performs no external Provider I/O and can commit in the
HTTP transaction. Runtime callbacks acknowledge durable accepted/quarantined receipts with 202;
quarantine does not advance facts. Malformed/anonymous pre-boundary input is rejected, not claimed
as a durable callback receipt. The API exposes no direct external dispatch command.

The existing Workflow worker now optionally composes S4 bridge/history readers. Actual subprocess
tests prove Query continuation and Event wait → authenticated signed HTTP callback → continuation,
including repeated worker passes. Red testing exposed a legitimate pending wait incorrectly treated
as unreconciled terminal history; non-ended processes now permit waiting links while ended processes
still require every exact occurrence resumed. Unknown/foreign advancement still fails closed.

Validation: **120 S4 PASS** in serial batches **65 PASS / 87.39 s + 55 PASS / 52.93 s**. The final
TEST/PROD facade correction then passed with unchanged affected S1/S3 HTTP, production guard,
observation and diagnostics regression: **48 PASS / 84.46 s**. Real Flowable complete suite:
**11 PASS / 40.30 s**; actual worker-process Query/Event are new, all previous cases remain. Earlier
focused HTTP/governance/callback run **43 PASS / 83.47 s** preceded the final worker/egress additions.
Root/adapter Ruff PASS, mypy **288 files PASS**, baseline validator PASS, REST boundary **544 files
PASS**, lock check remains **31 unchanged packages**. All 32 protected-file hashes are unchanged.
No new migration/dependency/permission catalog; S1–S3 test sources and frontend remain untouched.

Limitations: collection filtering currently scans the stored catalog; no scale claim. The API holds
external I/O out of its transaction; discovery/reconciliation/compensation remain public service
seams pending operator/API intents. Verification-Query candidate tests, source-governed field
ingestion, Outbox operator wiring, Figma real repositories/browser flows, final three-business and
full S1–S3/frontend acceptance remain pending. No final S4 PASS, human visual approval or S5 work.
Contract: `contracts/capability-management.v1.md`; existing capability contract and worker README
are synchronized. Continue S4 after this local checkpoint.

### CP4b — candidate Action read-back and authenticated bounded OpenAPI discovery

Candidate Action tests may snapshot an exact published, durably tested synchronous Query. The
worker requires an independent current Query test grant, current source/provider and both original
Action and Query data classifications at the Query destination. Mandatory test-run correlation and
closed mappings establish evidence without inventing a Business invocation. Dispatch performs one
Action and one read-back; foreign, unavailable or revoked observations remain unknown with no
verified output and no blind resend. Attach/publish recheck current governance and the immutable
Query snapshot. Event read-back and recursively verified Query tests remain deliberately rejected.

Authenticated source discovery now exposes bounded local OpenAPI submission/history through the
same current source/creation grants. It persists digests and detected descriptors, not uploaded
examples/credentials, follows no remote references and does not publish candidates. PostgreSQL
metadata discovery still needs an external-I/O worker boundary, not the authenticated HTTP transaction.

Validation: **128 S4 PASS**, serial batches **71 PASS / 98.68 s + 57 PASS / 52.86 s**. New cases
cover correlated success, foreign correlation, Query disable/revocation/unavailability, destination
classification tightening, post-read-back revocation, immutable snapshot and HTTP discovery denial/
deduplication. Observed red tests exposed raw unverified output and missing original classification
propagation; both were corrected. A reused policy-ID fixture caused one intermediate failure
(31 PASS / 1 failure); corrected fresh focused runs passed, without weakening assertions.
Root Ruff PASS, mypy **291 files PASS**, baseline validator PASS; lock remains **31 unchanged
packages**. No migration, dependency or old S1-S3 test changes. This is not a fresh real Flowable,
full S1-S3/frontend/browser run or final S4 acceptance. Continue the remaining approved checkpoints.

### CP5a — explicit installed-local-consumer process

Added an opt-in Outbox worker for explicitly configured existing subscriptions, bounded to 100
attempts and 32 subscriptions per pass with rotated continuous observation. It composes only the
installed local journal and never registers, grants, replays history or recovers dead deliveries.
Original immutable facts and transactional consumer/inbox effects remain unchanged. Server settings
and logs reveal no credentials. Existing scan behavior is retained; no large-volume throughput claim.

Validation: **12 PASS / 10.48 s** through the real subprocess and public dispatcher/repository,
covering disabled startup, per-pass bound, retained skipped history, restart/deduplication, invalid
configuration, disabled/uninstalled consumers, retry/dead recovery, concurrency and restrictive
migration rollback. The new subprocess test failed before the entrypoint existed, then passed.
No migration/dependency or S1-S3 changes. API operator intents, field ingestion, Figma integration
and whole-Epic acceptance remain in progress; continue S4, not S5.

### CP4c — durable authenticated reconciliation/compensation operations

Migration 0025 adds platform-owned immutable operation intents and atomic append-only Outbox,
with restrictive links to original invocations. HTTP accepts only request ID and original expected
revision; authenticated actor, exact machine/contract and mapping come from current platform facts.
One-shot worker claims commit before external I/O. Current independent operator/machine grants,
source lifecycle and egress are checked again. Operation completion is not external/business success;
the original/child invocation and its result state remain distinct. Claimed/unknown work is not
automatically retried. Repeated compensation retains one counter-effect and never erases its original.

Validation: **141 S4 PASS**, serial **73 PASS / 115.84 s + 68 PASS / 80.67 s**. Focused public
operator/repository/real HTTP tests **15 PASS / 95.23 s**, then operation replay plus existing event
delivery/worker **14 PASS / 12.07 s**. Actual authenticated HTTP queues work without external reads;
the actual subprocess performs read-back once. Tests cover separate read/compensate grants, sealed
actor DTO, request conflicts, post-enqueue operator/machine revocation and source disable, explicit
real compensation, original retention, immutable intent, abort atomicity and restrictive down/up.
New operation history joins the installed explicit replay journal without changing historical facts.

Red-before-green evidence includes absent repository/service/HTTP/worker/stream entrypoints.
One additional negative-case run failed because a fixture used the wrong source-disable method
(3 PASS / 1 fixture error); the corrected complete runs above passed. Root Ruff PASS, mypy
**298 files PASS**, baseline PASS, REST boundary **556 files PASS**, unchanged lock **31 packages**.
No old S1-S3 tests, dependencies, permissions, v1/v2 definitions or protected paths changed.
This is not final S4, fresh real Flowable or full S1-S3/frontend/browser acceptance. PostgreSQL
discovery intents, field-source ingestion, real Figma repositories and final cross-business evidence
remain in progress. No S5 or remote publication.

### CP2e — durable governed PostgreSQL metadata discovery

Migration 0026 adds exact-binding/request/actor discovery intents and immutable Outbox. Authenticated
HTTP queues without external I/O; the opt-in worker claims before reading metadata with the existing
separate least-privileged PostgreSQL adapter. Current discover/create grants, source lifecycle,
reviewed binding and network permit are checked both before reading and before persisting results.
Metadata observation, Detected candidates, completion and their events commit together. No business
rows, raw credentials, arbitrary SQL, implicit publication or automatic retry of claimed jobs.

Validation: **146 S4 PASS**, serial **78 PASS / 120.38 s + 68 PASS / 77.18 s**. New public
HTTP/Repository/Provider/subprocess cases cover completed discovery, operator revocation, source
disable, unavailable credential and revocation after an actual metadata read. Job idempotency,
immutable actor/binding, independent read access, explicit journal replay and restrictive migration
down/up are checked; unknown references prevent rollback and existing DiscoveryRun evidence survives.
Focused discovery tests **9 PASS / 14.51 s** preceded the replay addition. Red tests demonstrated the
missing job seam and missing event stream before implementation. Ruff PASS, mypy **303 files PASS**,
baseline PASS, REST boundary **563 files PASS**. No new dependency or old S1-S3 test changes.

This checkpoint is not final S4 acceptance. Field-source ingestion, real Figma frontend integration,
fresh real Flowable/full S1-S3/frontend regression and final cross-business acceptance remain pending.
Continue the approved S4 Epic; no S5, PROD execution or remote publication.

### CP6a — real catalog, exact mapping and confirmed TEST receipts

Opt-in source/capability repositories now use S1 authenticated transport, stable IDs/exact versions,
current lifecycle and separate test evidence. Existing Figma I08 Test intent confirms one real TEST
call, coalesces duplicates, retains uncertain request IDs and refreshes by GET only. It cannot
auto-Review, attach evidence, Publish or bind a Business. I06/I09 reads the pinned response mapping;
explicit save preserves security metadata while creating immutable binding/contract revisions.
Newer binding revisions block historical configuration revival. Sample preview remains local and
never produces governance evidence; partial save retains the first immutable receipt.

Validation: frontend **276 tests / 60 files PASS**, lint/typecheck/build PASS; existing bundle-size
warning retained. Root Ruff PASS, mypy **304 files PASS**, baseline PASS. Fresh real Flowable
capability suites **11 PASS / 41.53 s** after CP2e. Actual browser **5 checks PASS**, evidence
`.local/s4-browser/2026-09-23T09-14-05-991Z`, with isolated new PostgreSQL database, real API/REST
worker, synthetic external OIDC only. The fixture never resets shared S1/S3 facts; databases and
ignored screenshots are retained. Browser confirms exact mapping/reload, no sample upload, no
preview writes, TEST receipt, non-publication and unrelated-Human denial. Reauthentication after
full reload preserves the existing memory-only access-token boundary.

Observed red-before-green: missing exact mapping API; missing safe sample transform; mapping page
not hydrating bindings; long schema text horizontal overflow. A later reload test exposed a harness
assumption about persistent authentication (401), fixed by explicit visible login, not token storage.
Chrome F9 anti-drift **29 PASS** and negative guard **1 PASS** before the last mapping change;
fresh anti-drift and unchanged S1-S3 regression remain pending. Edge's owned browser attempt failed
on a locked temporary journal; no cleanup or browser security/OS change was used to bypass it.

CP6a is not final S4 acceptance. Source/discovery/event frontend completion and full regression /
dynamic-business evidence remain pending. No dependency, backend contract, migration, protected
path or old S1-S3 test changes in this checkpoint. Continue S4 only.

Post-checkpoint: F9 anti-drift **29 PASS**, evidence
`.local/frontend-f9-antidrift/2026-09-23T09-18-01-628Z-55568`. Real creation/configuration cannot
silently invent the reviewed addresses, database username/columns or callback Service Identity
missing from frozen form inputs. CR-S4-002 records the exact sources, bounded existing-dialog
extension and alternative operator-only configuration scope. Implementation is stopped for that
product/security interaction decision, not an unavailable ordinary backend endpoint. No S5.

1. CP1 — approved versioned contracts, finite permissions/egress policy and additive migrations;
   compatibility, migration rollback strategy and fail-closed public-contract tests.
2. CP2 — Data Source/Registry, controlled discovery, review/test/publish and immutable exact bindings.
3. CP3 — Provider Port, real REST/PostgreSQL adapters, credential/environment isolation and egress.
4. CP4 — invocation persistence, idempotency, result verification, unknown/reconciliation and
   separately authorized compensation through public interfaces.
5. CP5 — atomic Outbox retrofit, dispatcher/consumer, callback dedup/correlation and real Flowable
   Query/Action/external-wait continuation; preserve old immutable Outbox history.
6. CP6 — existing Figma S4 UI to real Service/Repository APIs; browser-visible flows and anti-drift.
7. CP7 — real A/B/C integration, generic procurement/work-order/third-business acceptance, all
   S1–S3 and frontend regressions, security/rollback evidence, final local acceptance checkpoint.

Test via the user-confirmed public boundaries, not private implementation details. Real external
state fixtures must prove writes and verification, not merely mocked provider responses. Include
timeouts, duplicate/conflicting requests, unknown/late results, invalid/duplicate callbacks,
disabled capabilities, revoked permissions and unavailable credentials/providers. Run PostgreSQL
resetting harnesses serially. Do not prune retained integration infrastructure to make a gate pass.

### CP6b — approved real configuration and durable discovery UI

CR-S4-002 A1+A2 is implemented in the existing I02/I04/I07 forms and I05 discovery surface.
Platform-owned configuration intents save explicit TEST sources/bindings, API-document Detected
candidates and Event machine/signing references. They neither create secrets/network permits nor
infer classification/authorization/contract semantics. Partial receipts survive errors; uncertain
writes are never automatically replayed. Detailed contract authoring/governance stays on the
existing typed API per A2. No production backend schema/API/migration/dependency changes.

The real I05 surface reads latest immutable bindings and metadata history; explicit rescan queues
one exact-binding job, then refresh only reads its receipt/history. No business rows, inferred
relations, fake sensitivity labels or sample query success. Detected is not Candidate/Review.
New service tests use public Repository/Service seams; browser uses actual PostgreSQL/API/REST
worker and a separate external metadata database with its own generated read-only role/credential.
All browser fixture databases/roles and generated evidence are retained locally, not committed.

Validation before checkpoint: frontend **285 tests / 62 files PASS**, lint/typecheck/build PASS
(existing bundle-size warning); focused configuration/discovery **9 PASS**. Real browser **10
checks PASS** at `.local/s4-browser/2026-09-23T10-00-50-988Z`; the separate read-only-role rerun
is recorded at final acceptance. F9 **29 PASS** at
`.local/frontend-f9-antidrift/2026-09-23T09-55-08-145Z-10712`; negative guard **1 PASS** at
`.local/frontend-f9-antidrift/2026-09-23T09-57-30-674Z-58320`. Ruff PASS, mypy **304 files PASS**,
baseline PASS, dependency consistency remains 31 packages. All 32 protected hashes unchanged.

Red-before-green: missing configuration/discovery service seams; ignored REST security fields;
document operations omitted by real discovery; parent catalog reload remounted the saved dialog,
losing receipt and duplicate-submit lock. The latter is fixed by refreshing on receipt close, not
by token persistence or backend changes. Browser verifies a real saved Binding with its response
deliberately lost: source receipt/input retained, no false completion, no second write. A wrong
catalog navigation and a local-preview name mismatch were harness failures, not product evidence.

Whole-Epic acceptance is still pending the fresh full regressions and dynamic-business evidence.
This checkpoint is not S5 authorization, owner blind acceptance, production readiness or human
visual approval. Earlier CP6a conflict-stop text above is preserved as history and superseded by
the explicit CR-S4-002 approval at this task's current heading.

## Historical start-gate handoff / evidence ledger (before approval)

| Requested field | Current evidence |
| --- | --- |
| DATA SOURCE / CAPABILITY REGISTRY / CAPABILITY CONTRACT / DISCOVERY | Proposed scope only; no new runtime implementation |
| PROVIDER / ADAPTER / API CAPABILITY / DATABASE CAPABILITY | Not implemented in this checkpoint; A3 pending |
| EVENT / CALLBACK / WORKFLOW INTEGRATION | Not implemented; A1/A2 pending |
| IDEMPOTENCY / RESULT VERIFICATION / RECONCILIATION / COMPENSATION | Proposed safety rules, not acceptance evidence |
| OUTBOX | A4 pending; existing immutable facts unchanged |
| SERVICE IDENTITY / AUTHORIZATION / DATA EGRESS | Existing S1 unchanged; A2 pending |
| ENVIRONMENT BINDING / FRONTEND INTEGRATION | No environment or frontend changes |
| MIGRATIONS / API / CONTRACTS | None changed or applied |
| TEST RESULT | S4 runtime tests not run; S1–S3/frontend regressions not rerun for report-only change |
| INTEGRATION ACCEPTANCE / DYNAMIC BUSINESS ACCEPTANCE | Not run; no S4 PASS claim |
| S4 FINAL ACCEPTANCE | FAIL — approval gate prevents completion |
| BASELINE VALIDATION | PASS — `python tools/validate_baseline.py`; report whitespace check PASS; all 32 protected file hashes unchanged |
| SECURITY FINDINGS | Frozen driver-purpose, independent authorization/egress and immutable-event boundaries identified; no security fix claimed |
| FILES | Only `docs/tasks/S4-capability-integration-runtime.md` |
| ARCHITECTURE DECISIONS | No proposed decision adopted before approval |
| LIMITATIONS | No implementation/integration/browser evidence in this checkpoint; automated third-business coverage will not imply owner blind acceptance |
| DEFERRED ITEMS | All implementation checkpoints pending CR; S5/release promotion/PROD execution remain outside S4 |
| NEXT READY | Owner decision on CR-S4-001; then CP1 without starting another Epic |
