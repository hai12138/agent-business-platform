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

## A2 continuation — separately pinned Linux Gateway TEST target

Base checkpoint: `3dae1c64f4468967a4cb0257e9b932df1bc72893`. This is independent
approved A2 work while CP3 remains pending, not Gate B deployment. No DSH Core,
old Windows build/lock, application image, shared resource or formal design changes.

The new `services/dsh-gateway/forwarding/linux/` build keeps host Git/ZIP packaging
and runs actual esbuild in the approved Node Linux image, with network disabled,
read-only source/tools and a fresh output mount. It verifies clean exact upstream
source and approved tool integrity, bundles the unchanged forwarding sources, and
retains the original 13-package MIT source/license closure. The Linux-only launcher
and separately measured artifact identity do not impersonate the Windows payload.
Two final builds were byte-identical:
- archive `7b905a64af355cc0c61318289b2f41be138c90b3d538b114e095680f72927ba7`;
- content manifest `e12d9dba1c8c28c2fe27a88defbb13383845a4946cf0625af304904d6224f672`.

The approved linux-x64 esbuild archive passed its specified SHA-512; actual SHA-256
is recorded in the target lock. Root source/license inventories reference this
separate artifact. The image digest and all original Windows pins are unchanged.
Trusted dispatchers/workers accept an explicit closed Linux profile; original
Windows forwarding remains their default. No HTTP caller selects a profile/hash.
Both profiles preserve reference-only input, current authorization, correlated
receipt and pending/unknown semantics. Wrong-target payloads fail closed.

Fresh evidence under the same ignored closure directory:
- `a2-linux-red.txt`: missing target build reproduced before implementation.
  `a2-linux-pin-final.txt`: final two-build/pin/install/platform-refusal gate PASS.
- `a2-linux-build-a.txt` and `a2-linux-build-b.txt`: matching final measured hashes.
- `a2-linux-public-tests-final.txt`: **31 passed**, actual pinned Linux image and
  Gateway, HTTP/SSE/signature/closed IPC/cancel/timeout/unknown/replay/process-restart.
  Initial 9 failures were the shared test launcher resolving `node` with no PATH;
  it now uses the exact current Node executable. All assertions remain unchanged.
- `a2-profile-regression.txt`: **49 passed**, Windows and Linux exact profile
  admission at the public HTTP/SSE seam. Initial missing-profile failures retained.
- `a2-linux-pg-flowable-initial.txt`: **3 passed in 22.06s**, actual Linux Gateway,
  Platform HTTP, isolated PG and Flowable: Query receipt, candidate Start, ordinary
  availability/Conversation Start and Task confirmation with shared My Work facts.
  SyntheticVerifier and marker test_adapter remain explicitly test-only. This does
  not establish three-business/H5/SSO/real model or CP3 acceptance.
- `a2-windows-linux-artifact-regression.txt`: **29 passed in 58.50s**, unchanged
  Windows 1.0/1.1 artifacts and public behavior plus Linux build/install. The final
  pin assertion was subsequently added and its owning build test rerun PASS.
- `a2-agent-action-regression.txt`: **37 passed in 119.23s**, real isolated PG
  evidence/dependency/Action/owner/current-authority/atomicity/migration regressions.
- `a2-api-mypy.txt`: strict **500 files PASS**. API and scoped build/integration
  Ruff PASS; baseline PASS; REST-only boundary PASS (892 code files). S0 validator
  retains only its prior organization-mirror and unrelated candidate-pin limits.

The approved Node image's exact runtime binary was copied into the disposable
Python runner for the combined integration test; its SHA-256 matched source and
runner. It uses existing runner libraries. An unnecessary library-copy attempt
failed on Docker symlink resolution before the successful Node check; no package
installation, host runtime, ACL or security setting was changed. This test runner
is not a normal delivery image. A transient exec transport disconnect recovered;
HEAD/ownership/protected hashes were rechecked before continuation.

Required image inventory/security evidence was collected. Installed Docker Scout
1.18.3 indexed 324 packages and reported 131 findings for the approved Node digest,
including 3 critical and 56 high (`a2-node-security.md`, original command log retained).
This is scanner evidence, not an exploitability conclusion or security clearance.
Formal image delivery requires triage; no silent upgrade or acceptance waiver was
performed. No real model/provider call, original service stop or volume deletion.
Gate A/B remain NOT_PASSED; A3, CP3, integrated three-business/Web/H5/anomaly closure,
independent post-freeze input and formal system delivery remain outstanding.

## A2 follow-up — truthful retained target evidence

Post-checkpoint review found a coverage gap in `8323cf1`: the actual transport
validated the Linux pin, but Query TEST result and Action TEST delivery constructors
still inherited the Windows-only retained default. The earlier three engine tests
passed without asserting this field; they did not establish truthful retained target
identity. A new assertion reproduced the wrong pin (`a2-retained-pin-red.txt`).

The workers now persist their closed trusted forwarding profile's exact pin. The
unchanged Windows default remains readable with unchanged JSON/hash semantics.
Approved A2 target admission is extended through additive migrations 0046/0047;
old migrations and every other source/receipt/authority constraint are unchanged.
No existing row is rewritten. Downgrade validates the old constraint atomically and
refuses retained Linux facts. The owning runtime TEST contract records these pins.

Validation in the same labelled isolated runner/database:
- `a2-retained-pin-final.txt`: **2 passed, 5 deselected in 14.96s** — actual Linux
  Gateway/Platform/PG Query evidence followed by ordinary real-Flowable work, and
  Action-only TEST Human confirmation/delivery. Both assert exact persisted pin
  and repository readback. Both exercise idempotent migration, unchanged JSON,
  failed downgrade preserving history, and unknown/null pin SQL refusal through
  copied constraints without immutable-row triggers masking the result.
- `a2-retained-pin-regression.txt`: **25 passed in 32.28s** — existing retained
  claim/dependency/migration/current-authority and both-target profile regressions.
- `a2-retained-pin-mypy.txt`: **500 files PASS**; scoped Ruff, diff whitespace and
  baseline validator PASS. No full-suite or browser rerun is claimed for this
  backend-only correction; prior evidence retains its original source scope.

This correction does not reopen CP3 or pass Gate A/B, real-model, SSO or visual gates.

## A3 continuation — offline configuration admission; client implementation blocked

Base checkpoint: `3e11a4db430b7e9cca7033cbaea9e78b7f69f402`.
`provider_boundary.py` adds an internal, immutable operator configuration boundary:
exact provider/model/policy/destination/credential/approval references, TEST-only
pool/task pairing, explicit egress classification, budget reference/currency/ceiling,
input/output bounds and timeout. There is no environment lookup, credential
resolution, network connection, default supplier or readiness claim. The protocol
label is a candidate closed seam for provider contract testing, not an approved
commercial protocol selection or deployment. No actual configuration is supplied.

Missing configuration, unknown/changed identities, cross-pool context, moving
references, malformed destination, secret/query URL fields and unbounded settings
deny. Revalidation errors are redacted. Exact destination values are not silently
trimmed. These types are preparatory internal admission only: existing Router,
Analyst, retained SQL and old test-adapter hashes remain unchanged. Persisted real
evidence discrimination, HTTP transport, Port composition and their regression
tests are still outstanding; do not claim A3 implementation complete.

Evidence under the same ignored directory:
- `a3-provider-gate-initial.txt`: 67 passed / 1 failed, exposing inherited string
  normalization accepting a trailing newline in an endpoint. Fixed by preserving
  the exact configuration strings before destination validation.
- `a3-provider-gate-final.txt`: **68 passed in 0.16s**, entirely offline metadata
  validation. Synthetic `.invalid` destinations/reference IDs/currency in these
  tests are not operator/provider/egress/budget approval or model-quality evidence.
- `a3-provider-gate-mypy.txt`: **502 files PASS**. Scoped Ruff and whitespace PASS.
  No old full API suite or browser rerun was needed/claimed for this isolated module.

Automatic approval review rejected the separate `provider_http.py` creation:
"This adds a live HTTPS client that resolves credentials and can transmit context
and sensitive evidence to a configured endpoint, while the user explicitly withheld
approval for the provider, protocol, endpoint, credential reference, budget, and
outbound data." The file was not created. No alternate tool or indirect write was
used. A visible request asks for source implementation and completely offline
transport-double tests only; real credential use/network/fees remain excluded.
The proposed client scope is one built-in HTTPS adapter, closed correlated JSON,
explicit hard-budget/egress configuration, bounded timeout/cancellation/unknown,
no retry/redirect/proxy default and redacted faults. Await that approval before
continuing this rejected action; preserve the separate external-model gate.

Gate A remains NOT_PASSED: CP3/CR-S5-CLOSURE-001 is still pending, so final Core
freeze, independently supplied third Business and full three-business Web/H5/error
matrix have not completed. Gate B remains NOT_STARTED under its dependency on A.
SSO, human visual, real-model and PROD are separate unpassed gates. The local Figma
mapping update remains unchanged after its independently recorded review rejection.

## Final-source regression consolidation — fbcb6e5

The coordinator requested only independent validation/evidence while CP3, HTTPS
client source/offline tests and local implementation-map approvals remain pending.
No retry of those writes, new external model call or Gate B startup is authorized
by this consolidation. Production sources remain at
`fbcb6e5a9462adf9647c5984e31168b5f277f430`.

The earlier 1305-test API run predates the Linux profile and retained-pin migration
changes, so it cannot establish final-source API coverage. A full `apps/api/tests`
run completed serially in the already verified task-owned Linux PG runner:
**1379 passed in 764.33s**, no skips or deselections. The raw log is
`fbcb6e5-full-api-regression.txt`, SHA-256
`69455129f6592d0662d45f7268f66d72c412e1ef4f3ff0b43442ae8c661713f8`.
The original label/IDs, exact container namespace, no host-published port, tmpfs PG,
read-only source mount and database/user/port identity were rechecked before it.

Web tree `ad5c971c4bd453e1177f2e598043007c3e943c5c` and the dependency lock are
unchanged from `8b69c7d`. However, `cp45-source.json` predates the last AppShell
identity fix, and the old final lint/test/build/typecheck logs cannot by themselves
prove that final source. Their stronger earlier characterization is superseded by
fresh `fbcb6e5-web-*` logs: lint/typecheck/build PASS, **77 files / 445 tests PASS**.
The build retains its existing >500 kB chunk warning. No browser rerun was needed:
all **296 source hashes** in the final 14-check browser result match current files.
That evidence remains transport-double-only, with no SSO/model/visual acceptance.

Fresh API full Ruff, root guardrail (1 test), baseline and REST-only Workflow
boundary checks PASS. The existing final-code mypy log reports **502 files PASS**;
its source has not changed. `fbcb6e5-validation-source.json` records 1014 relevant
file hashes, Git trees and browser reuse verification. Its SHA-256 is
`0131621dfc1fa835083910f07791a5b1701c7a6bd5554c5fdd15bd897887dc19`.
All raw evidence is ignored under `.local/s5-closure/cp0-20261003-1340/`.

The affected Gateway suites then ran serially: **18 passed in 67.95s** in
`fbcb6e5-legacy-pin-evidence-regression.txt`. These cover Query TEST evidence,
availability/deploy/disable/source borrowing/current authority/outbox failures,
Action TEST and callback admission with real isolated PG and Platform/Gateway HTTP.
The unchanged original Windows-built 1.1.0 artifact (exact `fd1dab...04c05` payload)
ran on the Linux runner's approved Node binary. This validates legacy artifact/pin
compatibility and 0046/0047 behavior; it is not a new Windows OS acceptance claim
or a relabelled Linux artifact. IdP/model/Workflow Ports in these suites remain
explicit substitutes. The previously recorded actual Linux/Flowable two-case
retained-pin gate remains applicable: all of its production/test inputs are
unchanged by the isolated A3 metadata module, so it was not rerun.

After execution, all 1014 recorded inputs and all 37 protected paths retained their
hashes. `fbcb6e5-validation-results.json` records exact commands, original/reused
logs, SHA-256 values and scope. No source fix, dependency install, browser rerun,
image rebuild, paid/external model call or pending approval retry was performed.
Only this activity record is committed; generated evidence remains ignored.

This independent regression consolidation is PASS_WITH_LIMITATIONS. Overall S5
closure remains FAIL: Gate A NOT_PASSED, Gate B NOT_STARTED; CP3 approval, independent
third Business, final S5 Web/H5/anomaly E2E, A3 transport/composition and the named
external/visual gates remain outstanding. No acceptance criterion was waived.

## A3 offline client and local mapping continuation

The coordinator supplied the user's 2026-10-03 17:32:26 consolidated approval.
One retry each successfully created `provider_http.py` and appended the already
implemented CP4/CP5 route/evidence facts to the local implementation map. No Figma
tool/file or product design was changed. A separate CP3 patch was rejected by
automatic approval review, which treated the relayed approval as untrusted and
continued applying the earlier pending-CR restriction. The entire CP3 patch was
not applied: no My Work service/endpoint/auth routing/CR status change exists.
The coordinator requested direct user confirmation and explicitly instructed no
CP3 retry; only independent A3/mapping verification continued.

The A3 client now has explicit configuration admission, exact canonical evidence,
non-secret credential references, HTTPS-only destination, bounded input/response,
correlated request/context/evidence hashes and closed Router/Analyst output checks.
It performs one attempt per call, with no redirect/retry/proxy default. Cancellation,
elapsed read deadline, malformed/unknown response and post-dispatch failure cannot
be promoted to success. Credential faults and cleanup diagnostics are redacted;
invalid header tokens, duplicate JSON keys and non-finite JSON fail closed.

This is an offline-tested transport implementation, not production composition:
no route/worker imports or installs it, no real secret or operator model configuration
was read, no model endpoint was contacted and no fee/egress approval was inferred.
The candidate `s5-structured-json/1` seam is not a claim of supplier compatibility.
Budget metadata/limits are transmitted and returned usage is checked; real upstream
hard-budget enforcement remains unverified. Caller-owned durable claims and current
authority remain necessary before any future potentially billed dispatch. Existing
test_adapter serialization, stored evidence and SQL constraints remain unchanged;
full persisted real_provider discrimination/Port composition is still outstanding.

Fresh evidence under the same ignored closure directory:
- `a3-http-offline-red.txt`: **7 failed / 21 passed**, exposing missing task-output
  validation, EOF cancellation/deadline races and credential/cleanup diagnostic leaks.
- `a3-http-header-red.txt`: **2 failed / 3 passed**, exposing Unicode/DEL header tokens.
- `a3-http-offline-final.txt`: **103 passed**, 35 HTTP-boundary and 68 configuration
  checks. HTTP tests replace HTTPS with in-memory doubles and make any DNS/socket
  attempt a test failure. All credentials/data/usage figures are synthetic.
- `a3-http-offline-regression.txt`: **130 passed in 1.77s**, including unchanged exact
  model-policy and absent-runtime-composition HTTP checks at final client source.
- `a3-http-lint.txt`: full API/tests Ruff PASS; `a3-http-mypy.txt`: **504 files PASS**.
  Baseline, whitespace and REST-only Workflow boundary (901 code files) PASS.

All 1014 inputs recorded for the prior 1379-test API/445-test Web/18-test Gateway
validation still match. The added isolated client/tests have the fresh evidence
above; existing production paths did not change, so costly suites/browser/build
were not repeated. No new full-suite combined count is claimed. The current 37
protected paths remain unchanged and unstaged. Only verified client/tests, the local
mapping appendix and this task record are included in the checkpoint.

## Product-wide progress — bounded implementation versus acceptance

This summary follows the current S1 closure, S2/S3/S4 acceptance records, S5 active
closure and frozen baselines. Historical deferred entries superseded by later
phases are not treated as current defects. No percentage or whole-product PASS.

| Module | Implemented / verified | Remaining boundary |
| --- | --- | --- |
| Engineering foundation | Repository, locked dependencies, build/test baseline and isolated engines implemented and checked | Organization mirror, image security triage and normal persistent system delivery remain external/delivery work |
| Identity / organization / roles / permissions (S1) | Core identities, bindings, roles, current authorization/data scopes and scoped UI implemented; staged PG/API acceptance exists | Customer SSO/realm/browser acceptance and full Audit Center are not established |
| Dynamic Business modeling (S2) | Generic Draft, structured proposals, Human confirmation, dependency requirements and immutable Frozen versions implemented; PG/API/browser vertical verified | Real-language/model quality and complete product editor/catalog coverage remain limited |
| Workflow / Tasks / Instances (S3) | Shared Runtime facts, task actions, events, exceptions and fixed-version workflows implemented; isolated real Flowable/PG acceptance exists | Production release, capacity, persistence/backup/restart and complete cross-entry product acceptance remain separate |
| Capability / external integration (S4) | Governed API/DB capabilities, bindings, TEST evidence, callbacks/reconciliation and Outbox paths implemented; controlled HTTP/PG/Flowable tests passed | Customer-system acceptance, general external-source synchronization and complete admin surfaces are not claimed |
| Agent / Analyst / Web-H5 (S5) | Assembly, TEST availability, conversations, confirmations/recovery, global My Work/H5 navigation and exact Agent TEST implemented with scoped evidence; model HTTPS boundary offline-tested | Agent-scoped My Work CP3 remains blocked; real-provider persistence/composition, independent third Business and final three-business/Web/H5/anomaly E2E remain incomplete |
| Later stages (S6/S7 and related V1 gates) | Some design/preview surfaces exist; no complete runtime or production acceptance claim | Full knowledge/RAG/model governance, generic plugin/multichannel runtime, release/PROD and complete cost/quota/audit capabilities are future scope, not this checkpoint's regression defects |

Overall S5 closure remains FAIL. Gate A is NOT_PASSED and Gate B NOT_STARTED.
Next required decision is trusted direct CP3 authorization; independent third-Business
input is requested only after Core freeze. Real provider/protocol/endpoint/credential/
budget/data-egress, SSO and human visual acceptance remain separately gated.

## CP3 direct authorization and scoped checkpoint — 2026-10-04

Direct human approval of CR-S5-CLOSURE-001 A supersedes the earlier CP3 pending /
relayed-approval blockage in this record only. Actual start HEAD was
`53b70c2f5236996e80f9d6bb1956c30200958902`, on the same task branch; no rollback.
The prior writer was idle and ceased writes/tests. Original 37 protected files plus
four current model-adapter dirty files were snapshotted, preserved and hash-rechecked.
Model adaptation/testing remains paused; those four files are excluded from this commit.

CP3 adds the approved exact-configuration Agent My Work GET, ordinary authentication
routing, current entry/source/dependency checks and server-side intersection with
shared Task/Instance permissions. Original IDs, completed histories/receipts, fixed
100-row cursors and independent Task Action authorization remain. GET does not call
a model, enqueue/dispatch execution or write business facts. Typed frontend reads
ordinary exact configurations, rejects metadata drift, isolates Agent/version/identity
switches and reuses the shared Web/H5 Runtime UI. Global My Work is unchanged.
No schema/migration/dependency/grant/state/Figma/DSH Core change or next phase.

Fresh evidence root `.local/s5-cp3-20261004/` belongs to new independent labelled
PG/runner containers, not previous/shared resources. Namespace, tmpfs/no shared volume,
readonly source, no host ports and loopback database identity were verified before
fixture migrations. Previous containers and host Vite remain untouched. No image
build/pull, existing service stop, container/volume deletion or shared DB reset.

Validation:
- CP3 real isolated PostgreSQL + real TCP HTTP/OpenAPI: **16 passed**, including
  exact Business/version union/isolation, revocation, original completed history /
  receipt, independent denied Action POST, sparse pages and no business side effects.
  Identity, trusted availability and external Workflow ports are explicit doubles.
- Existing S1-S5 non-model regression set: **1300 passed**; four dedicated paused
  model modules explicitly excluded. Final strengthened CP3 assertions reran as the
  16-test suite. No aggregate including the paused model work is claimed.
- Web: **78 files / 456 tests PASS**; lint, typecheck and build PASS, existing bundle
  warning retained. Browser actual App/API-mode + public transport double: **8 groups
  PASS**, with Web/H5 screenshots inspected, Agent/version late-read isolation,
  global compatibility, exact Portal links and GET-only refresh.
- Ruff and strict mypy PASS on non-model direct targets; baseline, dependency policy,
  original root guardrail, uv offline lock check and REST-only boundary PASS (existing
  dependency mirror/candidate limitations unchanged).

Full sources, owned files, test boundaries, resource IDs, raw evidence and limitations
are in `S5-CP3-agent-my-work-verification.md`. Empty drafts retain the frozen prohibition
on becoming available Agents; positive persisted available-empty HTTP is NOT_RUN,
while empty projections never fall back to global work. Existing audit/matrix/evidence
remain untouched, not rewritten as fixes or new acceptance.

CP3: **PASS_WITH_LIMITATIONS**. Overall S5 remains **FAIL**, Gate A **NOT_PASSED**,
Gate B **NOT_STARTED**. Real model, real SSO, complete browser-to-API/Flowable/Gateway,
unified-image readiness/restart, human visual and PROD remain NOT_RUN. Independent
third Business/final S5 acceptance and model/delivery gaps remain outside this checkpoint.
Stop after the bounded local CP3 commit; no push/PR/S6/S7/PROD or automatic continuation.

## Non-model continuation after CP3 — 2026-10-04

The user approved CP3 verification, bounded non-model S5 closure and a read-only
S6 implementation/acceptance plan at 03:55:14 UTC. Product development and final
real-model integration may proceed in separately approved stages; this does not
waive S5 evidence or authorize S6/S7/Gate B in this checkpoint. All model adaptation
and model tests remain paused; the original 37 paths and four paused model drafts
are preserved as 41 protected files.

Actual start HEAD `85663cc8dfec1c784430b806e9232ec724623268` and its 25-file hashes
match the CP3 final checkpoint record. The prior final eight-group browser source
manifest also matched. No CP3 patch was retried or reapplied. The current read-only
boundary and contract were independently inspected, then 45 existing targeted
PG/HTTP/Runtime/recovery tests reran successfully in the verified isolated CP3 DB.

A new browser regression exposed stale rows during a pending refresh. The shared
Runtime reader now binds data to refresh revision as well as current identity and
reader, hiding old data immediately and rejecting late results. No DTO, permission,
migration, dependency, Figma or backend product code changed. New CP3 browser run:
9 groups PASS; existing recovery browser: 14 groups PASS, both transport doubles.
Full Web lint/typecheck/build and 456 tests PASS; existing bundle warning retained.

The existing model configuration pages are present, with preview persistence,
synthetic credential references and verification. Their formal API/persistence/
runtime gaps, alongside Knowledge/Plugin/resource bindings, are mapped in
[S5 non-model closure and S6 readiness](S5-nonmodel-closure-and-S6-readiness.md).
It contains proposed S6 batches, concrete acceptance and required CR boundaries;
none of those batches was implemented. Raw current evidence and hashes are under
ignored `.local/s5-nonmodel-20261004/`; original evidence remains unchanged.

This checkpoint is PASS_WITH_LIMITATIONS. Overall S5 remains FAIL, Gate A
NOT_PASSED and Gate B NOT_STARTED. Real-model work, complete system journeys,
independent third Business, SSO, human visual and delivery recovery remain explicit
pending gates. No automatic next phase, push or PR.
