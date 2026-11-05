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

## Findings and evidence still outstanding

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
