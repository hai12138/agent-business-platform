# S5 business closure — active continuation

User authorized the bounded S5 closure on 2026-10-03 at 13:28:35 UTC; the
coordinator supplied the explicit approval transcript. This continues, rather than
repeats, S5-remediation-real-test-delivery.md and approved CR-S5-RMD-001 A1+A2+A3,
CR-S5-RMD-002 A and CR-S5-RMD-003 A.

Branch: codex/s5-remediation-real-test-delivery.
Start HEAD: 22d3aec25cfd9733be22e8ea523665dddd31036a.
Status: FAIL — closure incomplete; Gate A and Gate B not passed.

## Scope and stop boundary

- CP0: protect all 37 existing dirty paths, including the original 34; record
  source/resource provenance and verify task-owned isolated Linux test resources.
- CP1: R13 exact retained confirmation retries after Task reservation/completion,
  preserving current owner/entry/capability/target authority and changed-input denial.
- CP2: restore retained Conversation messages/turns/operations after browser state
  loss, with reads only and no automatic model or business execution.
- CP3: Agent My Work derives its exact scope from authoritative assembly and uses
  shared Runtime facts.
- CP4: legitimate H5 My Work navigation across supported entries.
- CP5: Agent tests use exact configuration/version/claim/result, not unrelated S3
  deployment selection.
- CP6 / Gate A: affected full regressions and three-business Web/H5/anomaly chains;
  third Business input must be independently supplied after Core freeze.
- CP7 / Gate B: only after A, approved persistent application/worker/Gateway/system
  composition, current authority, joint readiness and restart recovery.

No push/PR/S6/S7/PROD, DSH Core changes, broad S1-S4 redesign, shared resource
reuse or protected-path edits. No secrets are read or recorded. Real model
supplier/endpoint/credential reference/budget/data egress remain separately gated.
New frozen semantics/contracts/schema/permissions/dependencies require a bounded CR;
continue independent authorized work while awaiting those decisions.

## Sources and rules

AGENTS.md, baseline README/Execution Protocol and task-triggered baselines,
CONTEXT.md, protected historical PROJECT_STATUS.md, current S5 task/CRs/matrix,
22d3aec review and relevant Conversation/Runtime contracts govern this continuation.
P0 > P1 > P2 > P3 > P4 > P5 remains unchanged. Historical 82bdece findings are not
assumed current. Existing `.agents`/`.agents/skills` directories are absent.

Protected files remain unstaged and hash-checked before checkpoints. Evidence is
retained under ignored `.local/s5-closure/`; commits stage explicit owned paths only.
Do not weaken tests or the isolated PostgreSQL loopback/port/database guard.

## CP0 execution

Docker readback on 2026-10-03 at 13:37 UTC: desktop-linux, Engine 28.5.1,
linux/amd64, no running containers. Earlier engine-unavailable records are historical.
No Gate result follows from restoring the engine. The pre-existing Vite processes
remain untouched. No new code checkpoint or integration pass exists yet.

The approved test topology uses a unique labelled PostgreSQL namespace owner,
internal loopback port 55432, no host port binding and no host/shared data volume.
The Linux runner joins that exact namespace. Verify ownership, mounts, network and
database identity before running fixtures that can reset their disposable database.

Validation will retain original red/green output, exact source revision and dirty
hashes, image IDs/digests and bounded resource identifiers. Public seam tests precede
broader regressions; transport doubles are not real-engine/SSO/model evidence.

Coordinator reports formal Figma A08/A10 D-01 complete. Use current formal design
when relevant; that report neither expands code scope nor supplies human UI approval.

### CP0 resource evidence

Run `s5closure-20261003-1340` created a uniquely labelled network, PostgreSQL
namespace owner and Python runner. Isolation checks PASS: exact shared namespace,
no published host ports, tmpfs PostgreSQL data, no shared data mounts and readonly
source mount. Database identity is `s1_identity_test`, user `s1_identity_test`,
loopback port 55432. Actual PostgreSQL is 16.15; Python target is the exact approved
3.12.7 Debian 12 image. Both digest pins matched the approved records.
Locked dependencies restored using a frozen offline export and binary-only hashed
installation; pip check PASS. No package/version addition or host installation.
An initial Python pull had a mistyped digest length and was rejected before download;
the successful command extracted the exact approved digest directly from the CR.

Evidence directory: `.local/s5-closure/cp0-20261003-1340/` contains protected snapshot,
`isolation.json`, hashed requirements, install log and installed package inventory.
Baseline validator PASS. Original 37 protected paths remain outside task changes.

## CP1 progress — R13

Real isolated PostgreSQL reproduction: six cases failed at matching confirmation
after reservation/completion because routing's current executable-choice check
rejected the retained Action. Raw evidence: `r13-red.txt`.

The confirmation service now delegates existing execution associations to the same
current-authority/original-command-source validation used by execution receipts.
Unexecuted confirmations retain original executable-offer checks; recovery never
enqueues, dispatches or recreates commands. No public DTO, migration or permission
changes. Exact request hash/key/revision, owner and current entry/capability/Task
authority remain required.

Six R13 cases PASS (`r13-green.txt`): reserved/completed retained references,
unchanged command/task/effect counts, changed request denial, wrong-owner denial,
revoked capability/entry denial and disabled-user denial. First green attempt
passed four; two disabled-user fixture setups hit the existing last-administrator
guard. The fixture now explicitly creates a legitimate recovery administrator
through public services; that guard and every assertion remain intact.
Affected Action regression: all 30 tests PASS, including existing Start/Task
confirmation/execution, HTTP, authority revocation, source integrity, atomicity,
restrictive migration and pre-existing Start compatibility. Raw evidence:
`cp1-action-regression.txt`. Strict mypy PASS on 496 source files, Ruff PASS,
REST-only Workflow boundary PASS on 876 code files.
This is real PostgreSQL with explicitly synthetic Workflow/identity ports, not
Flowable/SSO/model evidence or a Gate A pass. No checkpoint commit yet.

CP3's missing authoritative Agent My Work transport requires an additional bounded
public interface decision. `CR-S5-CLOSURE-001-agent-my-work-read.md` contains the
reviewable proposal; approval was requested. Do not implement it while pending.
CP2/CP4/CP5 continue within existing approvals.

## CP2 checkpoint — retained Conversation recovery

Continuation verified HEAD `4d4d8816d93925731097744543c00876c5dde7af`, the 17
existing implementation paths, and all 37 protected hashes unchanged. The CP1
checkpoint is `4d4d881`; its earlier "no checkpoint" sentence is historical.
The original PG/runner IDs, run labels, namespace, readonly source, tmpfs data,
no host ports and database/user identity were rechecked before fixture writes.
No shared process, container, volume or security setting was changed.

Approved A1 owner Turn operations now reads retained offers, confirmations, Query
invocations and current receipts with current owner/entry/capability/target checks.
Executed Task reads retain original command/Task identity and current authority.
The ordinary Conversation restores persisted messages/latest Turn after remount,
reads older Turns explicitly, and requires Human confirmation for an unconfirmed
retained offer. Recovery GETs never send messages, call models or execute Actions.
No schema, migration, dependency, permission or Figma change.

Fresh evidence in `.local/s5-closure/cp0-20261003-1340/cp2-resume-*`:
- Real isolated PostgreSQL: 18 recovery/confirmation/execution/HTTP tests plus
  15 original atomicity/integrity/migration/Start compatibility tests passed.
  Workflow and identity ports are synthetic; not real Flowable or SSO evidence.
- Web full suite: 75 files / 428 tests passed; lint, typecheck and build passed.
  Existing large bundle warnings remain. API strict mypy: 499 source files passed.
- Ruff passed after correcting one existing uncommitted test's line length.
  The first Ruff command could not cache on the readonly source mount; the rerun
  used `--no-cache`. No mount or security setting was relaxed.
- Baseline validator and REST-only Workflow boundary passed (881 code files).
- Browser `f1-browser-fixture-20261003144328373-2a551308`: all 10 checks passed,
  including refresh GET-only recovery and explicit confirmation of retained input.
  Source hashes/result/screenshots retained; dedicated port 52863, owned browser
  and server closed. Scoped recovery screenshot inspected. This is explicitly
  PUBLIC_UI_SERVICE_TRANSPORT_DOUBLE_ONLY, not formal API/SSO/Gateway/model proof
  or human visual approval.

CP3 remains pending CR-S5-CLOSURE-001. Next authorized work is CP4 and CP5;
Gate A/B remain NOT_PASSED, and no third Business or model configuration is invented.

## CP4 / CP5 checkpoint — H5 navigation and exact Agent TEST

CP2 commit: `148be49dbe4f86425fde31f49c4753ba632b428f`.

CP4 reuses `/my-work` with `channel=h5` as presentation context, not an authority
or scope filter. The H5 header exposes the existing My Work destination because
desktop sidebar/context links are hidden. Shared Task links use the existing
`/h5/instances/:id`; instance/task return links preserve mobile composition.
Global My Work still uses the original current-authorized Runtime readers.
No route, primary menu, bottom bar or Figma edit is added.

CP5's API Builder TEST link carries the current draft revision. Existing `/testing`
selects that Agent's exact Frozen version and reads its approved configuration;
absence is explicitly unavailable. An explicitly selected older version is labelled
historical. Confirmed submission sends only the existing TEST request fields with
a stable key. Retained claim ID/version in the URL supports GET-only refresh;
input and credentials are not stored there. Reads do not start a Worker.
Requested, routing, unproven and passed are distinct. Passing evidence is scoped
to selected_query and its retained source chain; configuration drift cannot
inherit a current pass. No unrelated S3 deployment is selected, no Business
instance is started by this page and no test automatically enables an Agent.
This API page's existing shell shows current verified identity.

Validation / raw evidence under `.local/s5-closure/cp0-20261003-1340/`:
- `cp2-full-api-regression.txt`: full existing API suite, **1305 passed in 806.05s**,
  real isolated PG. Engine/model/IdP ports retain their declared synthetic scope;
  this is not full Flowable/SSO/Gateway browser acceptance.
- `cp5-real-pg-http-final.txt`: **15 passed**, including one new public HTTP test
  for exact H5 claim/configuration, same-key recovery, owner-only reads, rejected
  caller success, configuration drift and current read-grant revocation. No model
  call or Runtime Outbox effect. Initial fixture removed its tested H5 channel and
  correctly got 403; it now preserves H5 to separately assert revision-conflict
  409. No product check or assertion was weakened.
- `cp45-web-tests-final.txt`: **77 files / 445 tests passed**; lint and build's
  typecheck passed; existing large-chunk warnings remain. API Ruff and strict
  mypy passed (499 source files). Only the new test fixture changed after the
  full API run, followed by the complete owning 15-test suite.
- Browser `f1-browser-fixture-20261003152507187-3072637e`: **14 checks passed**,
  exact final source hashes, dedicated port 52871. H5 Portal/Conversation -> actual App
  My Work -> same Task/Instance -> mobile return; Agent Builder -> missing-version
  gate or exact configuration claim -> unknown/pass readback -> GET-only refresh.
  H5 and TEST screenshots inspected. PUBLIC_UI_SERVICE_TRANSPORT_DOUBLE_ONLY;
  no real API/engine/SSO/model or human visual approval is inferred.
  Final lint/typecheck/build and browser rerun also cover the identity source guard
  that hides a retained preview actor while the verified session is loading.
- Earlier browser failures exposed hidden H5 links, missing synthetic fixture
  authentication and fixture refresh fallback; original logs remain. Product
  authentication was not relaxed; only the browser double owns a synthetic bearer.
- Existing F9 negative guard passed with installed Chrome:
  `.local/frontend-f9-antidrift/2026-10-03T15-14-11-163Z-49320/report.json`.
  Edge CDP startup/profile cleanup failed first; only processes carrying that
  run's unique temporary profile were stopped. Original Vite 40840/43320 remained
  running; no ACL, browser security or Docker setting changed.

Automatic approval review rejected a combined task-record/frontend Figma mapping
documentation patch because it interpreted the mapping update as prohibited
Figma-related work. That patch was not applied. The safe continuation updates
only this authorized task record; the Figma mapping and all formal boards remain
unchanged. No security configuration or approval boundary was bypassed.

CP3 remains blocked on the already-requested CR-S5-CLOSURE-001; no duplicate
approval request or implementation. Gate A is NOT_PASSED: authoritative Agent
My Work, three-business real S5/Web/H5/anomaly chains and independent post-freeze
third input remain. Core is not yet frozen for that independent input.
Gate B is NOT_PASSED and has not begun because it follows Gate A. Official
images/Workers/Gateway/SSO/readiness/persistent restart evidence remain required.
Real model supplier/endpoint/credential reference/budget/egress, human visual and
PROD gates remain separate. No S6/S7/PROD, DSH Core, dependency or migration work.

## Independent Gate A regression checkpoint after CP4 / CP5

CP4 / CP5 commit: `8b69c7d9ae514489343da4bd90b8fe7e0e68f4f1`.
The working tree after that checkpoint contained only the original protected work.

- `gate-a-gateway-offline.txt`: **28 passed in 43.41s**. Existing frozen Gateway
  artifact/HTTP/adapter and forwarding build/HTTP/adapter tests, exact existing
  offline source/tools, Windows Python 3.12.7 and Node 24.13.0. No PostgreSQL or
  external provider in this run; callback substitutes remain explicit. Original
  Windows artifact pins and frozen DSH Core are unchanged. This does not validate
  the separately approved Linux Gateway target or its PG/Flowable chain.
- Approved Flowable image digest `85fdcc11ef434cd49a4e5e101054390caa740096c5f75feeeecb26bdcc2f81d6`
  was acquired and reports engine 8.0.0. The task-owned Flowable process shares the
  existing PG/runner namespace and listens only within it at port 18090. Its new
  separately owned PG database uses the original approved PG pin and tmpfs data.
  Run labels, container IDs, network, database/user identity, empty host port
  bindings and absence of shared data mounts were verified before tests.
- `gate-a-flowable-regression.txt`: **17 passed, 3 deselected in 71.38s**. Existing
  public Runtime/Flowable cases cover return/supplement and real Timer, required
  work aggregation, fixed-version deployment/Start, lost-response recovery,
  capability waiting/resume markers and distinct loop occurrences. Real isolated
  PostgreSQL and Flowable REST were used. No engine-private SQL was accessed.
  The three legacy dynamic-Business cases were explicitly excluded: one assumes
  an earlier Compose restart owner, and none is the required new independent
  third S5 Business. No assertion or fixture was weakened.

Exact raw commands/results and sanitized ownership metadata are retained under
the same ignored closure evidence directory. Owned Flowable/database containers
remain available for continuation. No shared container, old volume or original
Vite was stopped; no Docker mode, ACL or security setting was changed. This tmpfs
test setup does not establish Gate B persistence or restart acceptance.

The coordinator clarified that local implementation-state documentation was within
the intended scope. One retry of the same mapping update was still rejected by
automatic approval review, which treated the relay as insufficient to override
the original Figma restriction. `docs/frontend/FIGMA_IMPLEMENTATION_MAP.md` remains
unchanged. Pending mapping text would record only CP4's existing H5 destinations,
CP5's exact Agent TEST route, checkpoint and transport-double limitations. Direct
confirmation was requested for this documentation item; no alternate write tool
or indirect execution was used to bypass the rejection.

Remaining work is still substantive, not waived: CP3 awaits its existing CR;
Gate A requires the integrated S5 chains/anomaly coverage and independently
supplied third Business after Core freeze. A3's real-provider seam is not yet
implemented: current Python evidence types and retained SQL checks in 0035/0036/
0040 accept only test_adapter. Preserve old hashes and migrations when completing
the approved additive boundary; do not relabel existing evidence or select a
provider/protocol/credential/budget/egress implicitly. Missing operator composition
continues to fail closed. The approved Linux Gateway target is also still pending.
Gate B has not started, and real model/SSO/human visual/PROD gates remain separate.
