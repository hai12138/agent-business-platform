# S5 Remediation and Real TEST Delivery — active task

Continuation on 2026-10-03: user approved the bounded S5 business closure after the
22d3aec review. See [S5 business closure](S5-business-closure.md) for current
environment, CP0–CP7 progress and evidence. Docker-unavailable statements below
are historical checkpoint facts; the existing Linux engine now responds. Gate A/B
remain unpassed until their independent acceptance is complete.

## Authority and current state

User approval: 2026-10-03; WORK-S5-REMEDIATION-AND-REAL-TEST-DELIVERY.md.
Branch: codex/s5-remediation-real-test-delivery.
Start HEAD: 82bdece45b070f322d43242059012eb05f755f9c.
STATUS: FAIL — implementation and both gates incomplete. Gate A and Gate B remain independent.
No push/PR/S6. Local scoped checkpoint commits are authorized.

Read AGENTS, canonical source order, CONTEXT, protected PROJECT_STATUS, complete audit/45-row
matrix, current S5 task/handover, approved CR-S5-001/002, relevant public contracts, UI/Frozen
rules and dependency/architecture/acceptance constraints. Prior accepted baseline/ADR reading
is reused for unchanged sources; task-specific contracts/code and formal UI are read again.
PROJECT_STATUS is a protected historical Phase 3 record; use this activity record for the current
task. Do not overwrite it.

Protect all 34 dirty paths at start: original 32 plus the audit Markdown/CSV. Their hashes and
current source inventory are in ignored .local/s5-remediation/cp0-20261003/. Existing audit evidence
is immutable. Editors were observed; no product file writer or source changes were detected at the
start snapshot. Recheck before each commit; do not stage protected paths.

## Checkpoints and acceptance mapping

| Batch | Findings / matrix | Public seams and completion evidence |
| --- | --- | --- |
| CP0 | All R01–R13, OBS01/02; S5-01–35, D-01–09, BOUND-01 | This plan, initial hashes, CR packet, resource ownership and registry metadata |
| F1a | R04; S5-14/15 | Existing ConversationRuntimeClient + RuntimeFields: preserve type/value/required/readonly/validation and Task comment/target; red/green public client tests |
| F1b | R03/R11/R12; S5-12/16/18/19 | Public action preparation/confirmation service, page-visible lock/snapshot, stable per-offer key, conversation generation isolation; lost response and navigation tests |
| F1c | R13; S5-17; shared S3 authority | Existing confirm/get/receipt public seams; exact retained retry before/after reservation/completion, current revoke/changed hash/key deny; requires isolated PG |
| F2 | R01/R02/R07/R10; S5-03/04/08/09/10/18/33 | Existing formal Agent/Portal/Conversation shared UI with real repositories; only approved new HTTP surfaces from CR packet |
| F3 / Gate A | R05/R06/R08; S5-01–35 | Actual three-business S5 chain, independent post-freeze third input, positive H5, anomaly matrix, full unchanged regressions and API visual checks |
| D1/D2 / Gate B | D-01–09; OBS01/02 | After A + approvals: official application/worker entry, unified persistent Compose, real SSO, target artifacts, restarts and joint readiness |
| D3 / boundaries | BOUND-01 | Real model/provider fees/egress only after explicit operator selection; human visual/SSO/PROD separately reported |

Detailed 45-row mapping: S5-remediation-real-test-delivery-MATRIX.csv (new, not the audit original).
Ordinary test seams remain the previously confirmed Service/Repository/HTTP/migration/Provider Port
and browser-visible operations. Existing S1–S4 assertions are not weakened or rewritten.

## CP0 — consolidated approvals

See [CR-S5-RMD-001](CR-S5-RMD-001-public-surfaces-target-and-model.md).
A1: bounded missing discovery/recovery/Agent TEST management HTTP.
A2: isolated Linux/amd64 test execution and later target images/Gateway verification; preserve
loopback by a shared network namespace, not by removing checks.
A3: minimal real Provider/evidence extension; does not approve any provider credential or fee.
User approved CR-S5-RMD-001 A1+A2+A3 on 2026-10-03. Implement within that exact packet;
supplier/endpoint/credentials/fees/data egress remain unapproved. Linux engine remains unavailable.

### Public interface inventory

Already available, no CR needed to consume:
- Agent CRUD/draft/revisions/exact versions; exact runtime-configuration PUT/GET/history.
- Owner Conversation list/get/revisions/archive; messages GET and POST, exact Turn GET/cancel.
- Current interaction GET including AssistantResponse and plural projections.
- Query invocation prepare/current receipt; Action prepare/confirm/current receipt.
- Published Business Capability catalog/testing/publication interfaces.

Missing:
- End-user authorized Agent/entry discovery (administrative agents list is not an ordinary-user directory).
- Retained offer/confirmation/query-invocation recovery listing after browser state loss.
- Agent TEST request/status and explicit availability management/readback HTTP (public Services exist).
No new permission, grant, schema or migration is required by A1. Current execution authorization
remains independent from discovery and administration.

### Environment and isolation

Docker client 28.5.1, context desktop-linux. Engine pipe unavailable at CP0; server OS/CPU and cached
images cannot yet be inspected. Do not infer a working engine or change Docker mode/global config.
Existing Vite/other processes remain untouched.

Proposed disposable acceptance project prefix s5rmd-<run-id>. Runner and platform-test PG share a
private network namespace: inside it 127.0.0.1:55432/s1_identity_test, preserving the hard guard.
No host 55432 publish. The runner must first verify namespace ownership, labels, DB name/user/host,
and that no host/shared volume is attached. Flowable and its DB, Gateway journal, browser profile,
synthetic Gate-A identity data and evidence are task-owned; target ports are namespace-local.
No existing 5173/18083/18090/shared DB is reused. Approved write operations include up/down/up only
on that verified disposable PG, process/task/browser operations and fault/restart tests there.
Resource destruction requires exact run labels/volume ownership checks and evidence retention.

The necessary test runner Linux image is the same approved Python base with existing uv.lock
dev packages. Do not add a privileged VM, WSL install or new middleware. If additional browser
system packages/image are necessary, report the exact item before acquisition.

### Target inventory (metadata queried only, no pulls/downloads)

- Official node 24.13.0-bookworm-slim linux/amd64:
  sha256:46feb5752989c05b8606e6323fbbc3db667d14ade1c24f5d0d44d9ca9909d607,
  compressed layers 79,059,306 bytes. Node MIT plus image bundled Debian/package notices.
- Official python 3.12.7-slim-bookworm linux/amd64:
  sha256:1c44018d7eb40488f29e7c6ad4991d3200507e14dca71b94fe61011815e98155,
  compressed layers 45,174,585 bytes. Python PSF-2.0 plus bundled notices.
- @esbuild/linux-x64 0.28.1, MIT; npm published integrity
  sha512-u/anNYF2mmVOEDwLtnQ1wOr3EZ9sTNGLWrsYGYwHWzGA3Si84IOkHXlbWTD1NB+9/1lcnweYKO54uhxZydNzfA==;
  unpacked 11,407,985 bytes. Actual download SHA256 only after approval, then manifest/license update.
- Existing pinned PostgreSQL/Keycloak/Flowable images remain unchanged, no latest.
- Existing Gateway Windows 1.0.0/1.1.0 pins remain unchanged. A Linux build/validation is separately
  identified; no fabricated ZIP hash. Same DSH source/payload protocol, separate OS/CPU provenance.

Sources: Docker official registry manifests and npm registry metadata; source repositories
nodejs/docker-node and docker-library/python. Initial manifest parsing caused false 404 on an
empty target digest; decoded OCI response correctly, recorded actual digests above. No artifact
was acquired. Python 3.12.7 image is old: target license/security inventory must be reviewed;
approval does not claim production security, and version bump would require a separate decision.

### Real model configuration

Both Router intent and Analyst structured proposal Ports require exact model policy references,
explicit provider/model/endpoint/credential reference, TEST-only budget and allowed data/egress.
Current evidence is test_adapter only; A3 proposes a separately labelled real_provider path.
No paid endpoint, key, customer data or external model call is authorized by this CP0 plan.
Missing config must fail closed and report the specific gate; normal Gate B has no mock substitute.

## Evidence ledger

- CP0: read-only inventory/registry queries, engine unavailable; no deployments, dependency pull,
  DB reset, engine writes or source fixes yet.
- Live Figma before F1 UI work: U01 36:807 and G06 366:90, Design Context + screenshots retrieved.
  Reuse existing RuntimeFields/component tokens/assets. Portal/H5/Agent nodes are read before F2.
- Approval status and each red/green checkpoint will be appended here with exact commits/run IDs.

## CP1 — F1 client confirmation / dynamic fields (partial, not Gate A)

CP0 commit: 92c59100c5f2e90ac4625da52cb87d6a03ba145e.
CR-S5-RMD-001 A1+A2+A3 explicitly approved; no supplier/key/cost/data approval was inferred.

Implemented in existing public Conversation client and a shared formal action panel:
- Reuse the S3 RuntimeField decoder/RuntimeFields renderer; preserve declared type/value/readonly/
  required/validation, editable defaults (including false), Task reason and eligible target.
- Reject invalid/readonly/unknown input at this feedback seam; server remains final authority.
- Require the prepare response's exact Conversation/Turn/revision/request correlation. Present
  the detached server-verified input, not a mutable editor. Explicit edit drops the local offer
  before preparing another; confirmation locks further edits. UI cancellation never deletes facts.
- Stable per-offer confirmation key, single-flight concurrent clicks, same-key explicit retry after
  lost response and immutable detached snapshot. No token or full business input browser persistence.
- Conversation ID + authentication generation isolate mounted state. Closed submission refuses
  another write; late send/prepare/confirm/poll results cannot populate the new page. A submitted
  business fact is not compensated by navigation. Durable server recovery is still pending A1/F2.

Tests and raw evidence (ignored, originals retained):
- .local/s5-remediation/f1-*-red*.txt: tracer failures; matching green/final logs retained.
  The first field-validation red log was truncated; f1-field-validation-red-full.txt is the complete
  rerun before implementation. Earlier unrelated transport assertion masking was corrected at the
  public seam, and its original failed output retained, not counted as the behavioral reproduction.
- Web lint/typecheck: PASS. Whole Web suite: 71 files / 400 tests PASS. Web build: PASS with existing
  >500 kB chunk warnings, not a performance acceptance claim.
- Strict API mypy from apps/api: first 10 type errors, then 491 files PASS with --no-incremental.
  Original audit/CI root invocation did not load the nested strict config; do not conflate them.
  Corrections are annotations/explicit exports only. The empty-prefilter assertion is split into
  two equivalent empty assertions, not weakened. Runtime or permission behavior was not changed.
- API Ruff, baseline and REST-only boundary: PASS. Public Context/callback-provider/compilation/
  graph tests: 47 PASS with S1_TEST_DATABASE_URL absent. PG/migration/engine tests NOT_RUN.
- Browser run f1-browser-fixture-20261003102513283-23729061: PASS at public UI/Service transport-double
  seam; records actual HEAD + dirty paths/source hashes, Node target, owned server PID/port and checks.
  No personal dotenv/proxy/shared endpoint. Owned server/browser closed; existing services untouched.
  Earlier f1-browser-fixture evidence remains unchanged and is superseded for source provenance.
  Checks: A locked, explicit B reprepare, readonly exclusion, lost response same key, A late prepare
  cannot populate B. Synthetic receipt is NOT API/SSO/Workflow/real-model evidence.

R03/R04/R11/R12 now have scoped implementation/unit/transport-UI evidence, not full S5 acceptance.
R13, durable refresh recovery, formal F2 structure/identity, Query/clarification, three-business/H5
real-engine chains and full integration remain OPEN. Do not mark them limitations or claim Gate A.
No normal delivery Dockerfile/Compose/images were made. Engine unavailable remains a real gate.

## CP2 — approved discovery/administration transport and ordinary UI (partial)

Base checkpoint: 10174a7e96c673c9ad69f7403f4b1f3ba905fed6. User approved CR-S5-RMD-002 A
(two read interfaces) on 2026-10-03. Seven approved method/path surfaces are implemented as listed
in contracts/agent-remediation-http.v1.md. They reuse existing independent authority/services and
DTOs; repositories add bounded parameterized reads only. No schema/migration/dependency change.
OpenAPI registration/closed-request/503 tests do not stand in for positive PG/HTTP integration.

Frontend changes:
- Typed AgentAssemblyClient consumes existing draft/freeze/history DTOs and the approved published
  Business directory. Whole-Business hydration uses exact source/version, never Enterprise or
  preview records; oversize/source changes fail closed. Response Agent/revision correlation rejects
  wrong-object results. Formal Agent Builder UI is still pending; client tests alone do not close R10.
- Ordinary Portal reads current authenticated Human session, channel entry discovery and owner
  runtime conversations. No hand-entered configuration query parameter is required. Explicit entry
  selection opens a runtime conversation; ordinary and candidate TEST modes remain separate.
- RuntimeEndUserFrame removes preview actor/department/footer lookups from these two real routes.
  Static assets and existing user tokens/slots are reused. Portal My Work metrics/Business Timeline,
  Agent-scoped My Work and the complete Figma visual conformance are not yet closed.
- Assistant text/clarification is escaped React text, never trusted instructions or business facts.
  Exact Router capability reference/kind is correlated with current interaction projections; plural
  targets require explicit selection. Query prepares/reads its own correlated retained receipt and
  renders readonly S3 facts, not an Action confirmation or fake success. A sole Start projection can
  present its editor without executing; prepare/independent confirmation remain required.
- Existing F1 locked snapshot, readonly exclusion, same-key lost-confirmation retry and late-result
  isolation remain. Persistent message/turn/operation refresh, R13 retained confirmation and finite
  worker/error recovery are still pending; no durable recovery acceptance is claimed.

Fresh Figma: U07 365:52, U10 150:953, U13 150:1041, A03 28:343, A05 121:511; high-fidelity
context plus screenshots inspected. U01 36:807 remains the conversation target. A01 9:4 was fetched
for the next Agent UI slice; its returned code was truncated in the tool output and must be fully
read before editing that slice. No Figma changes. Visual inspection of ordinary Portal and Query
screenshots confirms composition only, not full formal fidelity or human visual approval.

Validation at this partial checkpoint:
- Web suite: 74 files / 412 tests PASS (.local/s5-remediation/f2-web-full-tests.txt).
- Web lint/typecheck/build PASS (f2-web-lint.txt, f2-web-typecheck.txt, f2-web-build.txt).
  Build index-1Fr_XpJ0.js; existing >500 kB chunk warnings remain, not performance acceptance.
- API Ruff PASS; strict mypy --no-incremental 495 source files PASS (f2-api-ruff.txt,
  f2-api-mypy.txt). Baseline and REST-only boundary PASS; all 34 protected hashes unchanged.
  Safe public Context/callback-provider/compiler/
  graph plus new HTTP registration checks: 48 PASS (.local/s5-remediation/f2-api-safe-tests.txt).
  An initial invocation used a nonexistent callback test filename and did not run; the corrected
  actual paths produced the 48-test result. It is not counted as a product test failure or pass.
- New red/green traces exist in the task tool transcript. Earlier full Web red exposed both the
  new reference substitution failure and an existing Portal explanatory-text regression. Behavior
  was fixed; no existing assertion was removed or weakened. Only browser logs below are persisted
  raw red/green evidence; no missing log file is invented.
- Browser f1-browser-fixture-20261003112243023-fc6becae: PASS. Five checks: no-parameter discovery,
  current platform-session chrome, F1 lock/edit/readonly/lost-response, A late prepare vs B, visible
  clarification without execution, explicit Query selection/retained receipt without Action.
  Result/source hashes/screenshots in .local/s5-remediation/<run-id>; owned browser/server closed.
  Earlier runs and the clarification red run remain unchanged. All are public UI/Service HTTP
  transport doubles, NOT formal API/SSO/Gateway/Flowable/real model evidence.

Docker Linux engine pipe remains unavailable at 2026-10-03 CP2. No shared DB/service was touched,
no images pulled/built, no new deployment or migration run. Gate A and Gate B remain NOT_PASSED.
Required PG/HTTP/revocation/three-business/H5/engine/full integration tests are NOT_RUN, not waived.
Next: formal Builder API UI, approved TEST/operation reads, retained confirmation/history recovery,
then isolated execution once the existing Linux engine is restored. No S6/PROD work.

## CP3 — formal create/Builder, finite reads and TEST readback (partial)

Base: b47d77e1fee35299d1efc5881d88f87ac332a987. CR-S5-RMD-003 A explicitly approved on
2026-10-03. Its bounded A04 readonly exceptions are implemented and recorded in the owning
assembly contract/frontend mapping. No new field/schema/migration/permission/dependency/Figma.

- Formal API Agent centre/list/create uses current verified Human and AgentAssemblyClient, not
  unsupported generic repositories or preview data. A04 keeps name/purpose and creation/cancel;
  unsupported slots show approved readonly facts. Exact initial configuration has no implicit
  model/knowledge/publication references; creation does not TEST/freeze/enable/grant. Returned
  stable Agent ID opens A05. Rejected/cancelled inputs remain; uncertain create outcome cannot
  automatically or repeatedly POST because existing create has no idempotency guarantee.
- A03/A05 explicit whole-Business selection/save and fresh-component readback use exact published
  source/version IDs. Unknown references fail closed instead of disappearing; cancel does not
  PUT. The auto-open chooser restores saved selection on re-entry. Full Agent detail/model-policy,
  versions, runtime configuration/TEST/availability administration and directory paging remain OPEN.
- Lost save response: read the same Agent, require exactly expected+1 and identical normalized
  closed configuration; never blindly replay PUT. Unchanged/different/later revision is unproven
  or conflict, not success. Whitespace normalization follows existing Definition, not new semantics.
  Create/get/save/version responses are source-correlated; Conversation/Turn/send/receipt reject
  foreign IDs. These checks do not replace current backend admission or PG integration.
- Conversation reads current Turn before interaction, displays failed/cancelled states, stops
  terminal/error polling, and uses sequential bounded reads (30 attempts). Explicit readonly
  read retry never re-sends a message/model or business Action. Query selection clears the old
  result before a new request. Receipt terminal/unknown status stops polling, retaining original
  invocation; full anomaly matrix, durable history and R13 server retry remain OPEN.
- Approved GET /agent-runtime-tests/{identifier} is registered with a closed derived read DTO.
  It checks existing owner/read authority, current configuration/Turn and correlated retained
  evidence. Passing result additionally reads currently visible Query receipt and exact coverage.
  Routing/dispatch alone never count as pass. No Worker/Gateway/model is run by GET. Positive
  PostgreSQL/HTTP/revocation/lifecycle tests remain NOT_RUN, not replaced by route/static checks.

Evidence and verification at this partial checkpoint:
- Web full suite 74 files / 421 tests PASS; lint/typecheck/build PASS. Latest build/static rerun
  after final scoped CSS/readback changes is recorded in the tool transcript at commit time.
  Existing >500 kB chunk warning remains; not a performance acceptance claim.
- API Ruff PASS; strict mypy --no-incremental 496 source files PASS; existing safe public
  Context/callback/compiler/graph/HTTP checks 48 PASS, without S1_TEST_DATABASE_URL or
  PLATFORM_DATABASE_URL. No PG/migration/engine test has run in this task.
- Browser f1-browser-fixture-20261003123604950-eb1f945b: 8 checks PASS, dedicated port 52841,
  blocked non-own origins, existing bundled Edge/Playwright, no dotenv/proxy. Source hashes,
  actual HEAD/dirty paths and raw result/screenshots are retained in ignored .local. Own fixture
  server/browser closed. This is PUBLIC_UI_SERVICE_TRANSPORT_DOUBLE_ONLY, not API/SSO/Gateway.
  Failed Turn, A04 creation, horizontal geometry and restored-choice red runs were retained;
  assertions were not weakened. Client whitespace/create-source reds and greens are in the tool
  transcript; no missing persisted red log is invented.
- Scoped visual inspection: A04 horizontal label/control rows, readonly source facts and error
  preservation inspected; fixture has no AppShell and is not full formal conformance or human QA.
  Protected original audit/45-row matrix/evidence untouched; the remediation matrix conservatively
  retains OPEN/partial rows until the fuller required verification exists.
- Baseline validator PASS; REST-only Workflow boundary PASS across 876 code files; all 34 protected
  hashes unchanged. A first boundary invocation used a nonexistent filename and did not execute;
  the corrected existing tools/validate_workflow_boundary.py produced the recorded PASS.

Docker Linux engine still unavailable (missing dockerDesktopLinuxEngine pipe) at CP3. No shared
DB/service/volume touched; no image acquisition, deployment or migration run. Gate A/B NOT_PASSED;
overall task incomplete. R13, approved owner operations recovery, persistent message/turn/receipt
restoration, A3 real-provider/evidence composition, three Business/H5/anomaly/full PG integration
and later real TEST delivery remain required. Resume there; operator restoration of the existing
Linux engine is needed for isolated PG/Flowable/Gateway validation. Supplier/key/fees/egress remain
unapproved. This checkpoint is not task acceptance or permission to start S6.
