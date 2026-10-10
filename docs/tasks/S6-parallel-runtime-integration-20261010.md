# S6 parallel product integration — 2026-10-10

Status: ACTIVE. Integration branch `codex/s6-c5-runtime-20261008`; common committed
baseline `6ec23b3fc7ab6891a8c041ae9b1ddcf8e7b23470`. V1 is not accepted.

## Authority, sources and stopping boundary

The Human continuation of 2026-10-10 asks to complete remaining product work with
quality and parallel windows. Apply AGENTS, baseline README/P0 ordering, CONTEXT,
the protected historical PROJECT_STATUS, V1 DoD, architecture/access/dependency and
execution baselines, S6/S7 and V1 reuse-first plans. The latter's authority section
permits recorded ordinary interface/data design within existing product scope;
historical per-technical-CR approval wording does not block that work. Existing
product, permission, candidate qualification and real-operation gates remain.

Preserve the original 42 dirty snapshots, 41 protected paths, nine archives, five
locks and two backups. In particular the untracked 0060 notification SQL/domain
drafts and PROJECT_STATUS are not this task's outputs. No push/PR, old-volume
conversion/deletion, real credentials, paid model calls, external notifications,
PROD changes or automatic grants. New contract/schema decisions require exact
reviewable differences, compatibility, validation and rollback evidence. Stop the
dependent slice for protected overlap or new authority, continuing independent work.

## Ownership and integration protocol

| Owner | Exclusive slice | Shared seams |
| --- | --- | --- |
| Main integration | API composition, local startup, model/knowledge integration, final validation | `main.py`, `authorization/http.py`, `agent/composition.py`, public contracts/migrations, App/shared HTTP/access/service |
| Organization/security window | RealRoleViews, GranularRolePolicyEditor, role-policy-editor data/tests, new security_directory service/repository/tests | Exact four-directory GET router/middleware/contract patches supplied to main |
| Business/Agent TEST window | RealBusinessPublication, business-test-publication, BusinessDetailWorkspace/BusinessWorkspace, RealAgentBuilder, RealAgentRuntimeTest, agent-assembly/agent-runtime-test and own tests | Shared assembly changes supplied as exact proposals; no edits to root composition |

Both implementation worktrees start from the common committed SHA, without copying
main dirty files. Each delivers explicit owned paths, fixed commit SHA, tests and
remaining limits. Main integrates serially after independent review and repeats
combined validation. Disposable platform DB port 55433 is reserved to main's serial
tests. Other windows use distinct named databases/containers/volumes and ports.
The existing manual database is metadata-read-only during this development slice.

## Verified starting facts

On 2026-10-10 the main branch is unchanged and the protection checker passes.
The manual PostgreSQL and Keycloak services run; Web/API ports do not listen.
A bounded read-only metadata query finds only the original 25-policy TEST role,
still assigned to administrator and tester. The proposed fixed 111-policy sole-admin
role has not been submitted. Policy version is 2. Credential generation and Provider
claim counts are zero. The old model remains disabled at revision 2 and its
replacement enabled at revision 1. These are observations, not new grants or supplier
readiness. Ignored evidence: `reconnect-grants-20261010.json` and protection reports.

## First implementation slice

Production wraps EnterpriseResourceCatalog with Channel/Plugin authoring catalogs
before building publication services. The publication factory only recognizes a
top-level enterprise catalog, losing registry, persisted test and governed-provider
dependencies. Exact published Capability references therefore fail current-runtime
validation even with valid stored evidence.

Decision: explicitly inject the existing RuntimeDependencyValidator from the API
composition where enterprise dependencies are known. Preserve the factory's existing
fallback for direct callers and keep both authoring wrappers. Do not recursively
unwrap arbitrary catalog objects. No public API, permission, schema or dependency
change. Validate the actual create_app graph against real isolated PG and exact
published capability facts, including disable/stale test/network-permit rejection.
Rollback is reverting the scoped composition change; stored state is unchanged.

Follow-on: compose existing empty-policy Agent management services without starting
a worker or manufacturing model/availability evidence, then close independently
implementable knowledge lifecycle gaps. Engine/model execution qualification remains
separate. Completion requires fixed-SHA review, suitable tests and an honest remaining
acceptance inventory; a static page or synthetic transport is not business acceptance.

## Composition checkpoint

Implemented the explicit validator injection and opt-in local Agent management graph.
`create_app`/`create_production_app` default remains off; the existing local HTTPS launcher
explicitly enables it. Admission requires authenticated TEST and one exact DB DSN for
access repository/directory and the newly composed services. Mixed DB, PROD/default,
missing authentication and simultaneous externally injected graph reject construction.
Empty model policies cannot yield runtime evidence. No worker/network lifecycle starts.

Validation: 92 tests pass on the owned ARM disposable PG, including actual production
factory/HTTP, direct and wrapped enterprise publication, dependency disable/current
network permit/mismatched persisted test evidence, Agent evidence/entry/revocation and
real-adapter synthetic Provider regressions. Explicitly verified no-model repeated TEST
requests produce no claim/attempt/result/availability, absent deployment result rejects,
entries are empty and revoked reads deny. Existing passing evidence/disable semantics
are retained; this checkpoint does not claim a new full Gateway/Flowable business run.
Scoped Ruff, three-source mypy and baseline validation pass. No frontend source changed
in this checkpoint. Logs are ignored `runtime-composition-final-20261010.*`,
`runtime-composition-types-20261010.*` and first-stage composition logs. Independent
fixed-SHA review follows the checkpoint; parallel UI integration remains active.


## Fixed main checkpoints and integration holds

- `7893fd0`: production dependency composition and opt-in TEST management; 92 backend
  tests and independent review passed, without a live model/worker claim.
- `9791a57`: exact scoped role editor, cherry-picked from security owner `18a0112`.
- `0b944b2`: existing Knowledge journal register/read/cancel/receipt UI and HTTP,
  72 backend tests and 43 focused frontend tests. Main Web suite: 118 files / 1451 tests;
  nonincremental TypeScript, full ESLint, Vite and baseline checks pass. Independent
  recovery-loading P2 was fixed and re-reviewed before commit. This is not engine readiness.

The fixed directory submissions `a617a02` / `277bb3a` and Business/Agent submission
`8409fef` are not yet integrated. Independent follow-up review found two P2 blockers:
raw directory source offsets reveal denied row counts; Business task-action recovery
can disappear after a successful lost response when the task's current SELF read denies.
The owners are fixing these before integration. Prior no-finding reviews do not override
these reproducible findings. Main has prepared actual production-composition tests,
including response invariance after insertion of denied directory rows; not yet run
against the pending repair. A synthetic directory shim is not production evidence.

Continuation ownership: the security owner may develop separately authorized Human
contact profile and organization/unit versioned metadata, with new migration number
0065 exclusively reserved for that slice. Existing 0060 protected drafts and 0061–0064
remain untouched. Shared main/authorization/catalog/contracts/runner changes remain
main-owned precise patches. Profile work is paused behind the directory privacy repair.
The Business owner prioritizes recovery and isolated browser regression; Action-only
Agent TEST coverage remains unresolved. S7 release/channel work is design-only in its
own task record, with no PROD action or new channel authority.

## Recovered executor and integrated repair checkpoint

The Mac executor recovered and actual commands verified HEAD/dirty before resuming.
`c22f71a` fixes the parent-reported processing native Modal P2: pending cancellation
cannot close via Escape/backdrop, and definitive 409 permits close/reopen. All 32 focused
tests, TypeScript/lint and two actual Chrome native-dialog cases pass; synthetic HTTP
only, with source hashes and screenshots. No credential or engine execution is implied.

The holds above are historical and superseded for these exact repaired submissions:

- Business `8409fef` + recovery fix `655c4ac` are integrated as `79e41ff` + `1324897`.
  Independent fixed-source review verified original-key recovery despite completed-task
  SELF 403, digest/session guards and storage-failure recovery. The first combined Web
  run passed 122 files / 1559 tests.
- Directory `a617a02` + `277bb3a` + privacy repair `3d506ca` are integrated together as
  `3014d4c` + `ac052c6` + `e50ca42`. Independent fixed-source review found no confirmed
  P0/P1/P2. Main then applied the exact four-GET/response-privacy factory composition,
  authorized-sequence contract and five real directory page mounts.

Actual `create_production_app` plus isolated PostgreSQL and synthetic authentication
now verifies four GETs, root-only results, private 401/403/422/503, current revoke,
and unchanged response pages after adding twelve denied organizations. The middleware's
existing malformed-selector behavior remains safe 403; invalid query remains 422.
The first test template incorrectly expected selector 422 and was corrected against
`_route`/`_admit`, without changing production semantics. The old App placeholder assertion
was replaced with five exact directory type/view/Human-ID dispatch assertions.
Review-identified evidence gaps gained explicit tests: all prefilter policy IDs and
inactive/future membership ancestors remain in E; same-version policy-content drift
rejects the whole page. All 122 directory/service/HTTP/composition cases pass.

Joint Web validation passes 124 files / 1616 tests, nonincremental TypeScript, full ESLint
and Vite build (existing chunk-size warning). Directory plus shared Python sources pass
Ruff/mypy, and baseline validation passes. Evidence is ignored under
`.local/s6-c5-runtime-20261008/directory*20261010.*`; native dialog evidence is under
`.local/content-processing-modal-browser/`. Dedicated directory Chrome evidence remains
the owner's synthetic HTTP run; the production-factory PG test is separate, not a new
Chrome-to-PG claim. Query index proposals are retained for a separate additive migration;
no new migration or bootstrap grant was applied during integration. 0065 remains reserved.

After shared assembly, all 60 existing access HTTP/mount/PostgreSQL and processing HTTP
regressions pass on the main-owned disposable 55433 database. The directory tests use the
same existing guarded S1 down/up fixture with synthetic records, not manual acceptance
data. Independent shared-diff review confirms credential-only limits/redaction, exact
routes and the added tests; no confirmed P0/P1/P2. Protection hashes remain unchanged.

Remaining execution work is concrete: install an explicit TEST Workflow/Task lifecycle
using existing dispatchers and their current security latch, then resolve Agent Gateway
topology and bounded pending queues. Management graph construction does not start those
workers. v5 additionally lacks concrete plugin runtime admission and qualification flow
through S5 publication/actions; absent ports must continue to reject. Knowledge processing
HTTP remains journal governance: live RAGFlow lifecycle, model/credential/budget/egress
qualification and Agent exact Knowledge execution are still absent. Extra Knowledge UI
retains its current closed boundary until that actual backend port is available.

The protection checker after `0b944b2` confirms all original 41/42/9/5/2 groups unchanged.
No real policy submission or credential/model operation occurred. Full Calendar/RAGFlow,
real Provider and V1 acceptance remain outside these passing bounded checkpoints.

## Unicode integration, Workflow lifecycle and parallel S7 continuation

Directory/shared composition is fixed at `021a0a2`; S7 design `977d5a4` is integrated as
`f35e693`, and independently reviewed Unicode Action normalization `af21dda` as `513e660`.
Main joint Web now passes 124 files / 1666 tests, typecheck/lint/build, plus 16 lifecycle tool
fixture cases. These checks do not turn the owner's synthetic Workflow evidence into live
Flowable qualification. The separate UTF-16 length correction is queued for its own checkpoint.

The explicit TEST Workflow lifecycle implementation and 97 passing tests are recorded in
`S6-workflow-lifecycle-composition-20261010.md`; this is actual background production-factory
composition with current S3/S5 admission, not only management graph construction. Its default
remains off and v5/Agent Gateway/Knowledge execution gaps remain closed and visible.

S7 normal implementation is now assigned immediately in `S7-A0-coordination-20261010.md`.
The Business window owns new release-governance source/domain/persistence/UI and additive
0066, while the security window owns 0065 metadata. Main retains shared contracts/catalog/
authority/runtime/assembly seams. No PROD operation, actual grant, external Channel or dependency
promotion follows from these design assignments. Security `903cf01` plus five exact shared
patches passed independent review and is next for serial integration; its connection cleanup
patch is required before claiming the delivered deferred-commit/PG evidence.

## Human metadata and shared production composition checkpoint

Security `903cf01` is integrated as `31a93d8`; Unicode code-point correction `165dcc0`
is integrated as `563bd7e`. The five reviewed security patches are now applied to the
shared factory, exact authenticated routes, independent profile catalog/facts, connection
ownership, migration registration and contract. Directory and processing privacy headers
remain combined with maintenance; credential-only body limits and redaction are unchanged.
The fixed 111-action initialization plan still grants no profile read/update. Additive 0065
is pinned to the security owner's fixed commit; protected 0060 is still excluded.

The connection context now closes owned psycopg connections even when deferred commit
raises; borrowed ownership, transaction latch and LastAdministrator error mapping remain.
No existing data was backfilled, no real grants were applied and no actual user profile
was written. Human contact profiles are optional; the required phone is enforced only
when an authorized Human explicitly creates/edits that separate profile.

Four new tests use actual `create_production_app`, its real middleware/services and fresh
random databases on main's owned synthetic PostgreSQL server. Authentication is the
existing synthetic verifier, not live SSO. They verify independent profile grants, exact
revision receipts/history and contact-free Outbox facts, metadata CAS against legacy
writes, six private GET/PUT routes, safe 401/403/422/503, and unconfigured failure. A legacy
enabled no-op increments revision and invalidates stale metadata; disabling an organization
rejects even a current revision with 403. The initial test incorrectly expected 409 after
disable, was rejected by independent review, then corrected without changing product gates.
A new route-loop name collision was also corrected, preserving file line endings.

After those fixes, combined backend validation passes **270 tests**, with **14 explicitly
skipped** security-owner PG cases reserved for separate port 55438. This includes new
production composition, metadata service/authority/HTTP/cleanup, migration registration,
directory composition, processing HTTP, existing access HTTP/PG and Workflow lifecycle PG.
The skipped cases are not reported as main-run successes; owner 903cf01 retains its earlier
14 real-PG evidence with the same closing patch. Shared/source strict mypy (13 files),
scoped Ruff and baseline validation pass. Joint Web passes **126 files / 1810 tests**,
nonincremental TypeScript, full ESLint and Vite build (existing chunk warning only).

Evidence lives in ignored `maintenance-joint-backend-20261010.*`,
`maintenance-production-composition-fixed-20261010.*`,
`maintenance-composed-types-fixed-20261010.*` and `metadata-joint-*-20261010.*` logs.
The Mac transport interruption retained the exact HEAD and dirty state; actual commands
verified both before continuation. Independent shared-source review found no remaining
confirmed P0/P1/P2. The 41/42/9/5/2 protection groups remain unchanged. Next is the security
owner's Chrome-to-real-PG run from the fixed integrated source; this checkpoint does not
claim that browser run, real IdP login, real Flowable/model/Knowledge execution or V1 acceptance.
