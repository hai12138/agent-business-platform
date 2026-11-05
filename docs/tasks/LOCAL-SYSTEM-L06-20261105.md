# L06 — current-local data sources and enterprise capabilities

Status: **IN_PROGRESS**. Branch `codex/local-system-plan-20261104`, entry `53e1256`.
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
