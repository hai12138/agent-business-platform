# 设备报修扩展验证、K01 与 RAGFlow 准入 — 2026-10-31

STATUS: PASS_WITH_LIMITATIONS for the latest explicitly approved same-path TEST continuation.
Original whole-platform/dependency gates and the limitations recorded below remain open; this is
not an aggregate GATE-DEP-01, full-suite or PROD pass. Stop after this handoff.
BRANCH: `codex/workorder-publish-20261031`, starting at `c700a41`.

## Authorization and start gate

Human requested: “1.进行全仓测试、全部独立集成套件、网络故障注入、人工视觉验收、撤回和取消。2.RAGFlow 接入，完善K01和GATE-DEP-01到完成”。
This resumes work beyond the prior scoped TEST acceptance, without merging into `release/v1`,
pushing or opening a PR. Existing successful creation/publication/Agent evidence is retained.
Read AGENTS, baseline README/Source-of-Truth order, CONTEXT, PROJECT_STATUS, prior work-order
task, Product/Domain/Architecture/UI/Frozen UI/Technology/Dependency/DoD/Execution baselines,
ADRs and relevant lifecycle, K01 and RAGFlow records before implementation.

Reuse the active task worktree; the repository root remains the old branch and is not a code
source. Protect the prior root untracked paths recorded in the preceding task, both existing
node_modules links, all existing local environments/volumes and private runtime overlays.
Do not read or print credentials. No PROD, historical Analyst cleanup or new Analyst turn.

The new request authorizes independent test suites and their newly created disposable resources;
it does not permit directing destructive fixtures at retained databases or deleting historical
containers/volumes. Actual target requests use localhost. Existing in-process synthetic loopback
fixtures are separate from target environment connections. Exact ownership and isolation guards
remain mandatory. Real-account grants, target schema changes or any retained S retry require a
concrete operation plan resolving the earlier exact prohibitions before execution.

## Acceptance and stopping conditions

- Inventory and run the complete repository test matrix, distinguishing offline tests, isolated
  integration suites and target browser evidence; fix confirmed in-scope defects without deleting
  tests or weakening assertions.
- Exercise network failure/unknown recovery and fresh TEST instances for withdraw/cancel; preserve
  both earlier completed repair instances and immutable versions.
- Prepare browser, keyboard and screenshot evidence for Human visual review; only the Human can
  supply Human Visual Approval.
- Complete the existing K01/BPP criteria without equating the prior inline-capability work-order
  test to exact-policy, different-principal and revocation acceptance.
- Qualify the selected RAGFlow rc2 snapshot using exact artifacts, public adapter, dependencies,
  licenses/SBOM/security, compatibility, operations and recovery evidence before formal consumption.
  Candidate-code qualification is not admission. Do not repurpose the old v0.27.2 codec or marker.
- Verify the exact aggregate GATE-DEP-01 criteria as well as the RAGFlow component. A still-pending
  LiteLLM or other required component prevents an aggregate completion claim; inventory it explicitly.
- Stop only the affected path for an unresolved frozen-contract/security/state conflict or required
  external/explicit operator decision, while continuing independent authorized work.

## Initial observations

- Full Web Vitest on locked Node 24.13.0: 217 files, 3613 passed / 12 failed. Failures are in
  KnowledgeWorkspace (2) and ModelFormConnection (10). Diagnosis in progress; this is not a pass.
- K01 and GATE-DEP-01 are separate: BPP CLOSE-3 is not satisfied by knowledge retrieval.
- RAGFlow rc2 remains candidate/non-consumable. The existing local index hit and source LICENSE
  alone do not establish transitive image, security or operations qualification.

Detailed commands, repairs and evidence will be appended as observed. No prior FAIL or limitation
is rewritten to PASS by this new authorization.


## Repairs and validation observed during execution

- KnowledgeWorkspace: content capability flags now gate index reads/polling, parse actions and
  retrieval. Independent source drafts may be saved without an implicit embedding selection;
  explicitly selected invalid models remain rejected. No profile/admission marker changed.
- ModelFormConnection: an unverified confirmation no longer advises another write after refresh;
  closing/reopening preserves the existing write lock. Existing single-POST tests were strengthened.
- Runtime withdraw/cancel: the original transition omitted the frozen action outcome. The same
  revision 14 already declares both terminal statuses and exact mappings, so the fix passes the
  existing action.outcome into the original transition. No event contract, schema, version/hash or
  historical instance was rewritten. Lifecycle/status tests: 15 PASS; mapped/unmapped × response
  known/lost × withdraw/cancel PG tests are queued in the independent integration group.
- Candidate rc2 client/source mapping repairs and qualification findings are in the separate
  approved rc2 A–E CR; implementation and owned verification are authorized, not deployment or admission.
- Test fixture repairs preserve assertions: Analyst guidance rules are selected by unique prefix;
  migration inventory now accounts for approved 0078; DSH maximum-context construction is bounded
  across nonempty history parts while preserving the original byte envelope and single-IPC checks.
- Web: full run after the initial fixes passed 217 files / 3627 tests. A subsequent create-button
  correction passed the 14 KnowledgeWorkspace cases. ESLint and nonincremental typecheck passed.
  Build passed to a fresh external output directory; the initial attempt could not replace the
  protected existing dist directory and was not forced.
- API pure offline grouping: 3224 PASS, 26 skipped, 1668 deselected for their separate environments.
  DSH independent pinned-artifact/OS-deny-network/DB-blocked driver: 531 PASS. Tools and workflow
  pure fixtures: 583 PASS plus 43 subtests. Analyst question owned PG group: 14 PASS.
  Full legacy PG, BPP/K01, special owned DB and T21–T24 groups remain in progress.
- Baseline/S0/workflow-boundary/catalog checks passed with their existing admission limitations.
  Passing static checks does not close the live acceptance gates.

## Browser deployment and fault evidence

Minimal sync deployed only Runtime task_lifecycle, ModelFormConnection and KnowledgeWorkspace
to their established running copies. The private knowledge publication button was retained by
an exact overlay-preserving patch and was not copied into tracked source. Both BPP forwarding
branches and the credential server were untouched. Original closed-environment preflight passed;
85 Runtime commands were succeeded and all 18 conversation turns completed before the API restart.
Current connection tests had only passed/blocked/unknown facts; historical accepted test revisions
were not treated as active dispatch. Health returned 200/ok after restart. No RAGFlow environment
variables or credentials were introduced.

Fresh cancellation used a76f2ae3-46f9-4be6-994a-ded81c99a21e, fixed version d5c7e6f1.
At handler task 896657e6-80d5-458d-94e8-d9c25dd56a47, the UI sent one cancel POST.
Tab-scoped response interception observed HTTP 202, then the client lost the response while it
was held. The explicit failRequest later found the interception expired; this is a held-response
timeout/loss experiment, not proof of that explicit ConnectionClosed injection. Raw interception
was cleared using an empty pattern list. The UI disabled another confirmation and instructed
read-only verification. Returning to the instance showed business/workflow cancelled, no active
tasks, and preserved completed submission/dispatch tasks. Read-only DB evidence identifies
command dcfe7b00-201a-4c5a-ac11-073a7b188951 succeeded, one task.action_executed with outcome
取消工单, its causal business.status_changed, task.cancelled and instance.cancelled.
Browser network event count for that exact action POST was one.

The synthetic model-form fixture was exercised through the existing trusted HTTPS server.
It records one confirmation then throws a synthetic lost-response error, with no real provider
request. Updating conditions and closing/reopening retained the disabled test button and
unverified-confirmation warning. The fixture uses only an explicit synthetic string, no real key.
An initial HTTP fixture correctly disabled key entry; the test then used HTTPS without weakening
that guard.

Local-only screenshots are under the expanded-validation browser evidence directory:
cancel-lost-response-locked.png, cancel-fixed-terminal.png, model-lost-confirm-reopened.png.
Human visual approval is still pending. K01 A–D and rc2 A–E implementation/isolated verification
were explicitly approved. K01 account identities, the concrete D1 retrieve/publish permission
supplement and retained TEST SQL approval remain separate. No answer is implied by elapsed time.


## Additional browser and matrix evidence

- Withdrawal after the same Runtime fix: fresh instance ca62e020-c27b-4e62-9200-04791a0d6193,
  command 6ae2f067-c1cd-4bb6-811d-bfe3a9e1912a succeeded. The existing rev14 outcome 报修人撤回
  produced business 已撤回 / workflow 已取消, no active tasks and preserved completed task history.
  The earlier pre-fix instance 5c29df4e-761f-4a68-89bd-bd885b2efef4 remains immutable failure evidence.
  Read-only event correlation confirmed the action outcome and causal business status event.
  Desktop and 390px-width screenshots were inspected; document width remained 390px. Keyboard
  arrow navigation moved focus/selection between the Runtime task/event tabs.
- Knowledge capability guards were checked on the existing revision 2; parse and retrieval remain
  unavailable while qualification is absent. New synthetic empty draft
  87eec34d-e8e4-48f1-8d47-fd91df7c0b9a was created without an embedding/reranker selection;
  it is not published or bound to the Business/Agent. No old publication was changed.
- CUA browser execution of the repository F9 product assertions on the independent production
  build: 19 formal pages, Business modeling entry, readonly Agent capability provenance, six
  unknown routes, workspace destinations and eight visible navigation links: 36 checks PASS.
  This used the same pure policy function with TypeScript stripped, not a replacement rule set.
  The original headless CLI was not run. Its negative data: URL fixture was blocked by browser
  policy; it was not retried through CDP, another browser or a hosted workaround. Existing policy
  unit coverage is separate and does not imply this browser negative self-test passed.
- BPP independent matrix: 404 PASS after fixing only the stale migration-tail assertion.
  T21/T22/T23/T24: 4/5/3/2 PASS. Analyst core original supervisor: 1 PASS using pinned DSH,
  an owned PG target, OS sandbox and exact owned-container restart/readback. Six legacy special
  database suites: 55 PASS, including encryption and separate-process backup/restore.
- Root static repair regression: 169 PASS. Full Web final rerun: 217 files / 3627 PASS.
  Python CI Ruff passed; service Ruff was also repaired without removing explicit pytest fixture
  reexports or changing error-normalization boundaries. Final typecheck is pending rc2 WIP.
- Legacy S1 integration first full run: 1236 PASS / 14 FAIL / 64 SKIP / 32 ERROR. These are retained
  initial results, not the final outcome. Confirmed fixture failures are being individually
  repaired/retested in fresh owned targets. The immutable fixed admin plan remains 111 actions;
  explicit catalog-extension assertions now verify no implicit grants for later approved actions.
  The atomic initialisation test writes evidence into pytest's owned temporary directory instead
  of a previous operator's private run directory and verifies its exact saved fields.
- Independent lifecycle ASGI/new-PG failure recovery: 24 PASS. The subsequent real HTTP suite
  exposed the frozen DSH internal 127.0.0.1-only contract versus the task's localhost-only boundary.
  Only that dependent path is paused for an exact bounded decision; no adapter guard was weakened.


## Explicit Human decisions and local checkpoints

The Human supplied the following decisions during this continuing task:

- K01 currently has **no available non-administrator TEST accounts**. Prepare a concrete
  three-account creation/binding/minimum-grant proposal; do not reset existing passwords or
  treat the administrator as the independent negative actor.
- D1 `knowledge_asset/retrieve` and `knowledge_asset/publish` were explicitly approved as
  independent TEST permissions, with original asset/File/model/egress intersections and no
  automatic grants. The fixed 111-action plan regression includes both in its denied additions.
- Human Visual Approval **PASS** covers exactly the five supplied screenshots: repaired withdraw
  desktop, withdraw 390px, cancel terminal, uncertain model confirmation, and empty knowledge
  draft. It does not approve future K01 or rc2 screens.
- The Human rejected the internal IPv4 exception: **keep localhost and pause the affected DSH
  suite**. The lifecycle HTTP/forwarding cases that require the frozen internal IPv4 contract
  remain PAUSED; no frozen adapter guard is broadened and no equivalent exception is requested.
  The failed lifecycle run was ended normally and its exact owned resources were verified gone.

Local checkpoints (no merge, push or PR):

| Commit | Verified behavior |
| --- | --- |
| `0de06b1` | Preserve frozen withdraw/cancel outcomes and causal business status transitions |
| `2726834` | Keep uncertain model confirmation read-only across update/reopen; synthetic fault fixture |
| `2e8c27c` | Preserve model-free knowledge drafts and block unadmitted engine actions |

Additional checks: model probe/readiness 39 PASS; root initialization/fixed-plan fresh PG 3 PASS
(before the newly approved D1 catalog additions); account-label fresh PG 7 PASS; batch-worker
owned PG 12 PASS; access HTTP fresh PG 21 PASS. K03 public API/REST exact authorization/revocation
and engine deployment/definition correlation passed in an exclusive Docker window; original
full-resource before/after assertions were retained. The earlier concurrent-cleanup failure is
preserved separately and does not weaken the assertion.

Workflow independent localhost/public REST checks passed, including Timer, timeout, restart and
unknown. Platform Runtime 18 PASS; product-lifespan TEST scenarios 4 PASS (success, lost start,
lost completion and revocation). This is not a PROD run or a retry of the historical failed S.

Rc2 owned PG expanded matrix: 40 PASS with synthetic trusted evidence/transport, never real
admission. Unregistered SQL was moved to migrations/proposals rather than weakening the formal
migration inventory. The old 74 entries and original 73 hashes remain untouched. The live
positive evidence reader and engine-to-provider budget enforcement are separate remaining work.

Correction to the intermediate service lint report: a safe-looking unused-noqa removal was
restored because the frozen forwarding builder hashes its own bytes into artifact provenance.
Default service Ruff therefore retains exactly one RUF100 finding in that immutable builder;
all other 239 findings were repaired. A supplementary check excluding only that exact finding
passes. No global configuration/lock or frozen builder bytes were changed to manufacture PASS.


## Later decisions and D1 browser implementation

- Human approved K01 three-account creation and explicitly chose retention for retesting.
  The dedicated Keycloak management login has no current session; normal Human login is pending.
  No identity, password, platform binding or grant has been created yet.
- Human approved rc2 provider-broker F1–F3 implementation and owned isolated qualification.
  Target SQL, actual engine configuration, real credentials/spend remain outside that approval.
- Human responded to the LiteLLM proposal: “取消这些门禁和限制，不需要过多安全限制”.
  The candidate proposal now records this explicit supersession of its static-before-execution
  gate for the bounded owned synthetic run. Changed acceptance criteria are not a passed old gate.
  Localhost, the paused DSH suite, no PROD/push and no credential reads remain unchanged.
- New D1 frontend implements strict separate DTOs, explicit TEST publication confirmation,
  per-Human durable receipt lookup, no automatic POST replay, 404/unknown lock retention and
  exact plain-text extraction. Existing ContentCapabilities/ContentIntent and the old engine
  profile are unchanged. The known existing revision 2 is not overwritten or re-published.
- Review found and fixed three new-code issues: malformed blocked/null receipt unlocking;
  ordinary input loss during same-Human natural expiry/renewal; stale confirmation handler after
  identity/asset changes. Targeted regression initially 70 PASS; final added cases rerun pending.
- Synthetic CUA browser: unavailable capabilities disabled writes; one retrieve POST/one receipt
  GET returned exact synthetic Chinese text; a lost publication response kept the lock across
  close/reopen/full reload, then one read-only GET resolved it (total two POSTs: retrieve+publish).
  A third POST with receipt 404 retained the unknown lock. These are synthetic UI/transport
  results, not RAGFlow execution or formal manual publication. No candidate UI/API deployment yet.
- Full Web run after D1 addition: 218 files PASS, one glossary failure for visible “Agent” in
  the new page. Corrected to “智能体”; full rerun pending. Original assertions preserved.
- Latest D1 PG first run kept the original 40 rc2 tests passing; new tests exposed a helper field
  mismatch. Fix and expanded fresh owned replay are in progress; no success is claimed for them yet.
- Automatic approval review refused restoring the paused lifecycle fixture's frozen adapter
  address because it conflicts with localhost-only. That edit did not run. The file remains
  uncommitted and the affected suite paused; this is a remaining source-review limitation.


## Current verified snapshot after the expanded runs

This section supersedes earlier pending run counts, while preserving every original failed
run and its scope. The task remains in progress; K01 and aggregate GATE-DEP-01 are not closed.

- Full Web suite: **219 files / 3685 PASS** after the D1 glossary and stale-handler repairs.
  This is the earlier source snapshot; the later two enum-array rejection cases are covered by
  the final targeted run below, not by a new full-suite run. These counts must not be summed.
- Python CI Ruff and CI mypy: **PASS, 908 files** for the latter; baseline validation and
  diff whitespace checks pass. The extra non-CI whole-repository strict experiment retains
  **1765 errors / 89 files**. No existing assertions or type rules were weakened. The three
  changed production annotations pass their focused strict check. Default services Ruff
  retains the one frozen forwarding builder RUF100 finding noted above.
- A–E/D1: **179 offline PASS**, original reader regression **39 PASS**, and final fresh owned
  PostgreSQL **78 PASS** (42 core + 36 D1). Publication now rechecks the exact current
  publication permission inside the commit transaction; the original revocation assertion
  is preserved. New formal publication reads do not invent requirement coverage.
- F broker: **101 offline PASS**, **22 unique owned PostgreSQL scenarios PASS** across the
  full run and affected secret-echo replay. Exact manifests, original processing leases,
  current TLS-bound authority, no-resend and conservative accounting were checked.
- Final overlapping API regression: **416 PASS / 43 deselected**, with **94 PASS** after
  the small type repair. These counts overlap other rows and must not be summed.
- The collected Python JUnit node union is **5959 unique PASS / 1 historical SKIP**. This is
  neither a single full-repository execution nor evidence that paused/unrun suites passed.
- The exact LiteLLM candidate completed independent synthetic qualification on ARM64 and
  emulated AMD64, **48/48 each**, 28/28 expected upstream requests each and no extra/redirect
  sink requests. Exact six newly owned containers were removed. No actual supplier/model
  credential or retained environment was used. The approved exception and remaining
  provenance, license/security, live-provider and operations limits are in its CR.
- New content UI browser checks covered disabled unqualified writes, literal retrieval
  excerpts, explicit publication confirmation, lost-response recovery across reopen/reload,
  404 lock retention, identity expiry/renewal, revoked-source hiding and 390px layout
  (clientWidth = scrollWidth = 390). The fixture reports three POSTs/four GETs and zero real
  platform/engine/provider calls. Human visual approval now covers the three new supplied screenshots: publication,
  390px unknown lock and revoked reading. This approval is for synthetic page visuals only. No new API/Web
  integration code has been loaded into retained TEST.
- Keycloak management is specifically unavailable: the Human can log into the business
  realm but has no saved password for master account local-bootstrap. No repeated password
  attempts, saved-secret reads, resets or account/grant creation occurred. The concrete
  recovery proposal is ready and awaiting Human approval; retained Keycloak has not been stopped.

- Final UI source verification: the three affected files (`content-live`, `ContentLiveActions`,
  `KnowledgeWorkspace`) passed **74 tests** after both malformed array-valued enum responses
  were explicitly rejected. ESLint with zero warnings, `tsc --noEmit` and Vite build all passed.
  All 578 recorded Web input hashes matched before and after the run. The build used a new
  private output directory; no dependencies, lockfiles or existing distribution were changed.
  Vite retains its existing large-chunk warning. This is targeted coverage, not 74 additional
  unique tests on top of the earlier full-suite total.
- After the enum repair, a new CUA tab repeated the same synthetic retrieval and publication
  path successfully: **2 POST / 2 receipt GET**, with **zero actual platform API, engine or model
  calls**. The earlier unknown/404 and recovery observations remain separately scoped evidence.
  The Human explicitly approved the three new screenshots (publication, 390px unknown lock and
  revoked reading); this does not claim real rc2 integration or engine admission.
- Final local checkpoints, with no merge, push or PR: `2b4cc42` records the 69 explicitly reviewed
  test/static files and owned integration fixtures; `6f34dd3` records the probe configuration
  type narrowing; `df3826f` records exactly eight reviewed UI/test/fixture files for recoverable
  TEST knowledge publication. Every staged UI blob matched its tested input hash, the complete
  staged diff and whitespace check passed, and the index was returned empty. API, proposal SQL,
  documentation, paused DSH/lifecycle changes and protected paths were excluded from the UI commit.

The stopped DSH address path and its rejected source change remain excluded from checkpoints.
The next required decisions are the data-preserving Keycloak recovery operation and the rc2
public-query protocol amendment; independent authorized validation and checkpoint review continue.


The complete approved A–E/D1/F source group is now local checkpoint **9e54a4f**, exactly 55
reviewed files. All staged and committed blobs matched the recorded hashes, baseline and
staged whitespace checks passed, and the index was returned empty. The proposal SQL stays
unregistered, live composition stays unavailable, and no retained service was changed.
The public-query G and Keycloak recovery proposals remain pending explicit decisions.


## Prepared recovery and repository protection — 2026-11-01

The private Keycloak Human-TTY runner is frozen at SHA-256
`55af930b26c879492af1b8db0a7c0bf7f279353d4c2ded71a06fddf1e9c059cf`.
The author and independent reviewer each passed the same **15 pure synthetic test methods**;
these are repeat verification of one set, not 30 different scenarios. Shell syntax checks and
independent review passed, including the inert keeper/exact-ID exec boundary, explicit SIGTERM
without timed force-kill, one-attempt persistence and fail-closed handling of an unknown active
recovery writer. The parent also reviewed the final runner and synchronized proposal. The runner,
review manifest and generated evidence remain ignored local artifacts, outside this checkpoint.

This is **PREPARED_NOT_EXECUTED**: no retained Keycloak stop, backup, restore of retained bytes,
bootstrap, password operation, new account/grant, recovery login or temporary-admin deletion
has occurred. Web/API readiness and normal logins after any eventual recovery remain separate
unrun checks. The [Keycloak recovery proposal](CR-KEYCLOAK-MANUAL-ADMIN-RECOVERY-20261031.md)
and [rc2 G proposal](CR-RAGFLOW-RC2-WORKLOAD-MATCHING-G-20261031.md) both remain **PROPOSED**,
awaiting explicit Human decisions. The existing approved test-account retention and A–E/D1/F
isolated implementation scopes are unchanged; no deadline or prepared script implies approval.

A fresh read-only Git check confirmed the repository root is still
`codex/backend-closure-20261015 @ 0865ed4`, while `release/v1` remains at `8282895`.
The root's eight original untracked paths exactly match the protected inventory in
[the original work-order record](WORKORDER-TEST-PUBLICATION-20261031.md); all remain present,
untracked and excluded from staging or cleanup. Root tracked files and index have no changes.
The active task worktree retains its protected node_modules link and paused DSH/lifecycle source
changes. This documentation-only checkpoint uses exactly the nine reviewed status/qualification/
proposal files; no implementation, private runner, generated evidence, migration registration,
runtime load, merge, push or PR is included.


## Explicit continuation approvals — 2026-11-01

The Human approved G1–G3 with “批准 G1–G3，先实现和隔离验证” and the retained
Keycloak recovery with “批准恢复，保留现有数据”. These decisions supersede the pending
proposal status above. G code/contracts and unregistered proposal SQL may now be implemented
and verified in owned isolation; retained TEST SQL, actual finite budget issuance and real
provider spend remain separately reviewable activation. No actual dependency admission follows.

The exact reviewed recovery runner and five companion files were rehashed and unchanged.
The Human must execute the approved command in a private external local terminal and enter
the password at its prompt. Agent tools will observe only safe phase/exit evidence, never
passwords, opaque runtime secrets or backup contents. Retained recovery has not yet run at
this approval checkpoint. The same Business/Agent, protected instances, existing releases,
20 paused dirty paths and untracked node_modules remain preserved.


## Recovery preflight correction — 2026-11-01

The Human ran the first reviewed runner. It stopped at `compose_available` with return 125,
before any retained stop, backup, restore or bootstrap. Its original failure artifacts remain.
The clean Docker CLI config could not discover the installed Compose plugin. The v2 runner
links only the exact verified installed plugin into its private empty config; its SHA-256 is
`86fb969e772ef5082195224d143cdbd3cf36e7d6fc95f0c2db47be0f9d64fe04` (Compose 5.5.1).
It reads no user Docker configuration or credentials. A second read-only check exposed an
optional `HostConfig.Tmpfs` lookup failure; safe `index` lookup now admits null only on the
original node. The newly owned restore clone still requires its exact tmpfs configuration.

The v2 runner SHA-256 is
`f478bb0c50509274c303f2fdbc5dbc7597a66e897d0a8b761585b39ddb86b3a7`.
Independent review and **22 pure synthetic tests** pass. The parent executed the entire
read-only preflight in a separate fresh directory: exact container metadata, Compose,
terminal masking availability, network/project membership and owned-resource absence all pass.
No target operation or global bootstrap attempt occurred. Web/API/realm discovery returned
HTTP 200 with the exact localhost issuer. This is readiness, not successful recovery.

The Human has broadly authorized terminal execution. Computer Use nevertheless rejected
opening macOS Terminal; no alternative tool was used to bypass that restriction. The corrected
v2 command was handed to the Human's private terminal under the already approved password
entry boundary. Actual backup, restore, recovery and resumed management login remain pending.


## Actual retained recovery evidence — 2026-11-01

The Human completed v2 in the private terminal. Safe phase evidence records successful
original graceful stop, opaque backup, isolated clone restore, clone removal, exactly one
bootstrap with verified completion, temporary keeper removal, original full-ID restart and
public health; final return code is 0. The first clone readiness poll returned 2 and its
bounded readiness check then returned 0; restore followed readiness. The durable bootstrap
attempt marker now exists and must not be removed or retried. The retained backup stays private.
Parent TLS checks returned Web 200, API health 200, realm discovery 200 and exact localhost
issuer. No retained DB/realm/volume reset or ordinary-account password change occurred.

Browser reached a fresh master login after one transient third-party-iframe timeout and
visible Try again. The exact temporary username is prepared and password entry handed to
the Human. Temporary management login, original-admin password recovery/login verification,
temporary-account deletion and normal Business login are not yet verified. The three ordinary
test accounts and platform grants have not yet been created.


## G source processing/report UI — 2026-11-01

The existing knowledge panel now consumes the approved closed v2 protocol. Source processing
has a separate read-only budget offer and explicit owner confirmation; a known parse ACK is
shown as pending verification. Explicit verification reuses the original processing journal.
Only then may retrieval, actual source-validation reporting, per-requirement original-quote
confirmation and publication proceed. No automatic coverage decision or alternate Business
is introduced. Actor/revision changes, old/v2 unknown commands and original receipt recovery
retain their locks; browser storage contains lookup metadata, not source/query/credentials.

At this source snapshot the full Web suite is **221 files / 3732 PASS**; focused affected
coverage is **105 PASS** and overlaps the full count. TypeScript, ESLint zero warnings, Vite
build, baseline validation and diff whitespace checks pass. Build output is private and keeps
the existing large-chunk warning. No new source has been loaded into retained TEST.

Browser synthetic evidence now covers the complete process → known parse ACK → explicit
verification → retrieval → report → Human coverage → publication sequence: **5 command POSTs,
5 receipt GETs, 2 read-only budget offers**. The verification question is
“报修单提交后由谁处理”; the literal synthetic source is
“报修单提交后，由调度人员转交给处理人。处理完成后关闭工单。”
Selection of a quote alone did not enable publication; explicit coverage and the final
publication confirmation were both required. These observations are synthetic, not actual
rc2 execution, provider spend, requirement acceptance or Agent reassembly.

A separate actual 390px iframe viewport showed readable controls and a scrollable budget
modal with reachable footer. Cancelling its first offer sent zero commands. A second offer
then sent exactly one process command with a lost response. Full reload kept the lock; an
original receipt GET returning 404 did not unlock processing/verification. After the synthetic
service recovered, a second GET recovered the known parse ACK, with POST count still **1**.
Real platform/engine/provider requests and spend were **zero**. The iframe width was observed
as 390px; no claim is made about measured inner scrollWidth, which the browser DOM scope
did not expose. New screenshots were handed to the Human; visual approval is pending.


Independent review then identified a same-resource stale-handler gap when `disabled` or
`historical` changed without an identity/revision change. The execution epoch now includes both
flags and budget preparation checks the current epoch before any request. Two regression cases
capture old handlers, change each eligibility flag and assert zero prepare/publish/verify and
budget calls. The focused affected set is **61 PASS**; final full Web evidence supersedes the
earlier snapshot with **221 files / 3734 PASS, 0 failures, 0 errors**. Final typecheck, lint and
build also pass. Independent focused re-review confirmed the repair.

Browser retest filled an ordinary draft, disabled the asset, switched to historical view, then
returned to current view. All write controls stayed unavailable while ineligible; the ordinary
draft returned without automatic execution. Command POSTs stayed at 5 and budget offers at 2;
only original report GETs increased. The earlier full process/publication path was not rerun
unnecessarily. This closes the reviewed UI bug, not actual engine qualification or Human visuals.


The complete reviewed Web group is local checkpoint **1a85f1e**, exactly 11 files. The
independent reviewer inspected the complete staged diff; all staged Git blobs matched the
tested source bytes. Staged whitespace passed and the index returned empty. No API/G SQL,
protected paths, node_modules, credentials or generated artifacts entered that checkpoint.
No merge, push, PR or retained runtime load occurred.


## H and new page visual decisions — 2026-11-01

The Human explicitly approved H with “批准 H，先实现隔离验证”. Only the named bounded
Markdown mapping, unpublished v2 per-source fidelity DTO, proposal SQL and owned isolated
validation are authorized. Original bytes/quotes, the existing exact comparator and old releases
remain unchanged. This does not resolve F4 or authorize retained TEST SQL or actual provider spend.

The Human approved the five new G page screenshots: processing budget, known parse ACK,
process-to-publication, actual 390px budget footer and receipt-404 lock. These are Human visual
results for synthetic pages, not actual engine qualification. Earlier visual approvals remain.

The Human reported temporary admin login. The controlled Chrome tab nevertheless still displayed
a master login form; one direct navigation to the known console again redirected to login. No
management session was observed. The username was prepared again and the exact tab handed back
for login or browser identification. No recovery replay, credential read or account mutation occurred.


## G API checkpoint and isolated evidence — 2026-11-01

Local checkpoint **c8c1e25** contains exactly 41 reviewed G API, contract and unregistered
proposal-SQL files. Parent and independent reviewers inspected the complete staged changes;
all staged bytes matched the tested/reviewed SHA-256 inventory. The index returned empty.
H work, paused DSH/lifecycle paths, node_modules, private evidence and credentials were excluded.
No retained TEST load, registered migration, release merge, push or PR occurred.

Owned PostgreSQL workload/issuer/operator verification passed **34 tests**. Qualification,
material, admission and lease expiry bound every receipt; earlier receipt expiry prevents
new reservation/send. Old F pure checks remain **79 PASS**, G workload/transport **36 PASS**,
and source manifest/provisioning **60 PASS**. These overlapping scoped counts are not one
whole-repository run. Actual external engine/provider execution was synthetic.

G3 passed **25 owned PostgreSQL tests**, including three production-composition/HTTP flows:
process acknowledgement, explicit verification, report creation, original-quote confirmation,
publication and separately budgeted retrieval. Review then found a cross-protocol command-key
collision: a completed legacy query could share its key with a new prepare/publish command.
Both directions now reject the conflicting command while preserving the correct original
receipt. **Five affected integration checks passed after that repair**; the earlier 25 are
not represented as having run against the final repaired source. Exact owned containers were
cleaned up, retained resources were untouched, and measured source hashes stayed stable.

Final G Ruff and the CI mypy selection of 933 files passed; the key-conflict repair's four
files also passed targeted type checking. The complete G Web result remains 221 files /
3734 PASS with lint, nonincremental typecheck and build passing. Its five new synthetic page
screenshots have explicit Human visual approval. An attempted broader non-CI check remains
separate from this CI result.

The broad `pytest apps/api/tests tests -m "not integration"` invocation was **not a pass**:
its terminal summary is 3452 passed, 102 failed, 91 errors, 26 skipped and 1835 deselected.
The sandbox denied socket binds; some unmarked fixtures lacked an explicit isolated DSN,
and DSH fixtures required their dedicated deny-network driver. Existing localhost-conflicting
suites remain paused as instructed, without changing their assertions or admission guards.
Original logs/XML are retained. The earlier independently driven suites are separate evidence;
no failed, skipped or paused case is relabeled as passed by the scoped G results.


## H mapping implementation and affected retest — 2026-11-01

The approved bounded H policy now derives an immutable original-to-extraction partition before
engine dispatch and compares exactly one public chunk against it. The old exact comparator and
private exact-manifest canonical bytes/hashes remain unchanged (two frozen-class comparisons pass).
Only the unpublished v2 report and unregistered proposal SQL were extended. Each source has one
closed exact/mapped fidelity value and one File/hash identity; report digests include fidelity.
Original quotes keep every original byte and ordered UTF-8 range. Current original producer
accounting and current independent publisher permissions remain separate.

H helper tests pass **87**; the combined helper/old exact/manifest pure run passes **145**.
Provider/manifest pure tests pass **48**, owned PG **13**. G3 pure/legacy reader checks pass
**48**. The complete owned G3 run passes **37**; two subsequent fresh runs each add one passing
case for direct-SQL false-proof rejection and a distinct read/publish-only Human. These are
**39 different G3 PG cases across 37 + 1 + 1**, not a claimed single final-source 39-test run.
Production source was unchanged after the 37-test run; the last two changes only added tests.
Every measured run retained stable source hashes and removed only its exact owned resources.
No retained TEST data, real engine/provider network, credential or spend was involved.

Review repaired two Web gaps: different File/hash identities under one source, and an incomplete
original-byte quote catalogue. The initial mapped fixture had split the original while omitting
structural LF; it did not match the real API's complete original quote. That fixture and parser
were corrected, with missing/reordered/truncated/overlapping/nonzero-start partitions rejected.
Malformed receipts keep the original command key and refuse another POST. Initial screenshots
and tests remain historical; final evidence uses the unchanged complete 116-byte original.

Final full Web validation is **221 files / 3773 PASS**, with lint, nonincremental typecheck and
build PASS. The existing large-chunk build warning remains. The focused 86 tests overlap that
full count. Final API CI Ruff and mypy **937 source files** pass; targeted core strict checks
also pass. Parent and independent complete-diff review found no remaining blocker in H.

Affected browser retest generated one report, selected the complete original, explicitly confirmed
coverage, then confirmed publication: **2 POSTs / 2 receipt GETs / 0 budget offers**. Selection
alone did not enable publishing. Original range `[0,116)`, title, blank separator and final LF
were retained; mapping explains the predicted 114-byte extraction. A fresh 390px fixture performed
one report POST/GET and displayed the same original with wrapping, reachable confirmation and
publish controls. No retained work order or previously accepted live business path was rerun.
The Human explicitly approved the corrected desktop and 390px screenshots. This is Human visual
approval of synthetic pages, not actual selected-engine qualification or formal TEST publication.

## Identity recovery and account preparation — 2026-11-01

Temporary-admin management login was visibly verified. Human saved the original `local-bootstrap`
password through the normal dialog; its existing credential row showed the new date. The agent
signed out the temporary account and prepared an independent original-admin login, now pending
Human verification. No credential value was read and the one-attempt recovery was not repeated.

Normal UI reads showed no default administrative roles (including inherited roles), no default
groups and no collision for the three approved test usernames. The exact 26.7.4 console always
creates enabled users and has no initial-disabled control. Human approved the documented narrow
sequence adjustment: create each same username without credentials or personal details, immediately
disable it and verify before continuing. No account or platform grant has yet been created.
Actual original-admin login, temporary cleanup and K01 three-principal acceptance remain open.


## H checkpoint and whole-proposal transaction rehearsal — 2026-11-01

H is now local checkpoint **10a1cab**. Its recorded implementation, scoped PG/pure checks,
Web checks and Human visual approvals above remain bounded to isolated/synthetic evidence.
No retained TEST activation, formal migration registration, real provider spend or dependency
admission follows from this checkpoint.

A new owned-PG rehearsal filled a separate operational coverage gap without repeating H's
52 passing provider/G3 PG cases. The checksum-pinned **74 formal migrations** committed once
in a fresh disposable database. Two legacy tables then received explicitly synthetic preserved
records. All four reviewed proposal up files ran in **one transaction**, followed by
`SET CONSTRAINTS ALL IMMEDIATE` and COMMIT. A new connection confirmed exactly **35 new empty
tables**, while all **186 original tables** (including the two legacy tables) and **7605
catalogue/data snapshot entries** retained their original values. The snapshot includes schema,
functions, constraints, indexes, triggers, owner/ACL metadata, table data digests and sequence
state; it is not a comparison of table counts alone.

The four down files then ran in reverse dependency order in one transaction with the same
immediate-constraint and COMMIT checks. Independent-connection readback matched the complete
original snapshot. **87 input hashes** stayed unchanged; all eight proposal SQL files matched
10a1cab and the reviewed checksum inventory. Only the exact newly owned tmpfs PostgreSQL
container was stopped and removed. The private evidence is
`four-proposal-atomic-owned-v2-outcome.json` with its source-hash, snapshot, ownership and cleanup
companions. No product code, proposal SQL, registered manifest, permission grant or protected
work was changed.

The first rehearsal remains **FAIL**: after the 74 formal migrations committed, the private
snapshot query hit PostgreSQL's ambiguous internal-`char` concatenation. None of the four
proposal up files had run. The new container was precisely cleaned up, and the first script
and result were retained. The only repair was an explicit `default_acl` key `::text` cast plus
bounded diagnostic attribution in the private harness; comparison fields and assertions were
not removed. A fresh owned run produced the passing v2 result. This proves fresh synthetic
installation and empty-only rollback, not retained-snapshot restore, target ACL equivalence,
maintenance quiescence, operational rollback after new facts, or actual TEST activation.


## Broad-run node evidence reconciliation — 2026-11-01

A read-only reconciliation examined the earlier failed broad API invocation's **169 unique
bad nodes**: 102 failure-bearing nodes and 67 error-bearing nodes, with 24 additional teardown
error events. **139** have individual PASS witnesses in completed green independent runs
(106 API offline and 33 dedicated DSH driver). The remaining **30** have individual PASS
witnesses in the older mixed S1 run. That mixed run's aggregate remains **1236 passed / 14
failed / 32 error events / 64 skipped**; neither it nor the failed broad invocation is relabeled
PASS. No testcase was rerun for this evidence audit.

The five testcase files containing those 30 S1 nodes are byte-identical to c700a41 and c8c1e25.
The contemporaneous full S1 source/dependency manifest was not located, so this comparison does
not prove unchanged transitive dependencies or a current whole-repository pass. Missing isolated
DSN, sandbox socket denial and missing explicit DSH driver injection remain recorded execution
causes. The paused localhost-conflicting suites stay paused. Exact node IDs, witness XML hashes,
timestamps and source hashes are retained in the private
`api-g-offline-node-reconciliation-20261101.json` evidence.


## Outstanding target preflight and identity boundary — 2026-11-01

At this preparation checkpoint, the new retained-platform read-only SQL preflight had not
been executed; the later observation below supersedes that execution status. Its private runner
was still being completed to establish the table-lock boundary for a stable read-only inspection;
this preparation does not authorize retained DDL, a backup restore or activation. The earlier
Keycloak recovery and its own completed preflight are separate historical operations and must
not be repeated.

No K01 test account or platform grant has been created. Independent original-admin login remains
blocked at a fresh login page and needs renewed Human verification there; the agent has not
read credentials or inferred a working session from the prior login report. Temporary-account
cleanup and the approved three-principal acceptance remain open. Retained SQL installation,
real engine/provider qualification, actual model spend and RAGFlow/GATE-DEP-01 admission remain
unperformed or incomplete; the new evidence above does not close them.


## Retained metadata observation — 2026-11-01

After the preceding preparation, the parent ran the independently reviewed metadata-only SQL
once against the exact existing manual platform database. The fixed PostgreSQL 16.15 container
identity/start time stayed unchanged; the read-only transaction committed. Twenty-two fixed
ordinary local tables were protected by ACCESS SHARE/NOWAIT locks before their anonymous
counts, with no RLS expression or inheritance traversal. These locks prevent concurrent DDL
replacement, not ordinary writers; the observation does not claim a maintenance window.

The validated report retained only whitelisted names, hashes, flags and counts. All 35 proposal
tables and the provider schema were absent. The two old knowledge tables were present with one
binding and one publication; no disabled catalog trigger, other open transaction, waiting lock,
prepared transaction, foreign server, subscription or additional tablespace was observed.
The report returned review-required status because **two relations were outside the static
inventory**; `platform_identity.human_profiles` and
`platform_security_maintenance.revision_history` were absent from the target despite appearing
in the historical CREATE-name inventory. No unlisted function was found. Source-only attribution is the next step; no DDL,
backfill or fresh installer is justified by this difference. Full 74-schema equivalence,
backup/restore, source-data preservation and target activation remain unproved.

The retained private report is `observation-36d94a2d867d4c0e97b2bd29/report.json` in the manual
preflight evidence. Runner/SQL inventory and pure review tests were checksum-pinned; 32 pure
checks, Ruff and compile passed before this one read-only observation. No retained write,
service restart, engine request, model fee, credential read or permission mutation occurred.


A separate 5-second catalog-only read resolved the two unlisted relations as existing 0071
views `platform_provider_execution.current_policy` and
`platform_provider_execution.policy_revision`, both kind `v`. Active and running-candidate 0071
sources declare them; the original inventory extracted CREATE TABLE names but its extra-object
check also counted views. The initial review-required report remains unchanged, with this
attribution retained separately in `unlisted-report.json`. No whole preflight was rerun.

The 0065 schema, two tables and five functions remain absent. Core Platform User creation and
identity binding use the existing identity repository rather than these separate profile tables;
Human profile metadata reads use the missing table separately. This source observation is not
live account acceptance and does not authorize installing 0065. The archive/restore preparation
must preserve the actual current schema, not silently add migrations to match the source manifest.


## LiteLLM container-recreation journal recovery — 2026-11-01

A single supplemental owned ARM64 recovery case passed under the existing bounded LiteLLM
qualification approval. It reused the exact `v1.106.6` source
`61c6ab78393ef45683dd7d963d2a315bd845e20b` and image manifest
`sha256:50aeda8cac702cf971c6631939578f023842854e08c8b46204593700996a583e`.
The five original adapter/config/bootstrap/audit helper files remained byte-identical to the
previous 48-case inputs; those already-passing architecture suites were not rerun.

Container A retained three synthetic journal facts: a passed completion, an unknown result
following one accepted slow upstream request, and a committed reservation whose child process
exited before HTTP. A made exactly two upstream requests. After draining the gateway/handlers,
a consistent SQLite backup passed integrity and row checks. A was stopped and its exact full
container ID removed before B was created. B's new tmpfs initially contained no journal; an
exclusive import restored the same archive hash. All three old keys, including each same-key
changed-input replay, were rejected without upstream traffic or original-row changes. One
unrelated fresh key succeeded with exact usage and one upstream request. Thus A/B totals were
**2/1**, restored replay effects **0**, and the original three-row hash remained equal.

Both exact newly owned containers were removed; cleanup was confirmed, with no unknown resource
outcome. IPv4/IPv6 isolation, gateway namespace, Python audit and final input hashes passed.
Gateway boot observations were 11.042s and 11.041s, not a performance acceptance claim.
**37 pure preparation tests**, Ruff and formatting checks passed. No product source, formal
migration, retained TEST service/data, actual credential/provider or dependency pin changed.

The private result is `journal-recreate-20261101/observation-2106a859437e4cb5aa5d53310036452e`
under the existing LiteLLM qualification evidence. `outcome.json` SHA-256 is
`cf9befdd9fff9b2379171d6ec4f4962fd017b0a4eecdfc2a4c5baa664c55e459`;
`cleanup.json` is `3d951fbc4df9989ec7ec70496a38f783d633ebf9c191869330700c7789169d60`.
The reviewed input manifest is
`4ebbb824d4f634167ba2d30516f40846961d848b2b7ef28577a1a1f57415a4e4`;
wrapper source is `703ac0be42fc269320914725453972dd6b2be126607ba0af3ab77454e6597e4d`,
case source `e22e588b9769313f36c250077b5190960a629200978d43217ee83c531848e438`,
and pure test source `9840e70f03c9ffc7d5d9d46d67db4255a3596b541f693f03547f1f601c423848`.

Result is **PASS_WITH_LIMITATIONS for this supplemental recovery case**: explicit synthetic
SQLite export/import across actual ARM64 container deletion, not automatic production storage
recovery or a formal platform ledger. The new case did not test AMD64 recreation, current
platform Human/model/credential/egress/budget/cost composition, or a live supplier. The finite
10-second settle/Python audit remains narrower than universal native tracing. Existing license,
provenance/security and live-composition findings remain separately recorded; this result does
not close K01, admit RAGFlow/LiteLLM, or close aggregate GATE-DEP-01.


## Retained platform snapshot backup and owned restore — 2026-11-01

The already approved K01 backup/isolated-restore scope was executed without retained DDL/DML,
service stop, handwritten grants, or credential disclosure. The actual source has 184 ordinary
platform tables and the two previously attributed 0071 views; the missing 0065 objects were not
silently installed. A custom full database archive and roles-only/no-password archive were
streamed to private files without rendering their contents. Complete 17-category source hashes
before and after the backup matched. ACCESS SHARE/NOWAIT locks protect against DDL replacement;
they do not establish maintenance quiescence or block ordinary writers.

The private harness's earlier failures remain preserved. V1 incorrectly included PostgreSQL's
own pg_settings rules in a user-rule rejection; a finite catalog observation and fixed upstream
source resolved that distinction. V2 reached a snapshot SQL error: its zero-dimensional empty
column-ACL array was invalid for aclexplode. The bounded replacement uses PostgreSQL's empty
column default without changing any privilege. V3 created the valid archives and restored the
new clone successfully; 16 categories matched, with membership alone different. Its cleanup
classifier reported UNKNOWN because Docker returned a lowercase exact absence message and an
empty JSON array. A later exact-ID read confirmed the clone absent; the original UNKNOWN result
was not rewritten.

The membership mismatch was another comparator defect. PostgreSQL 16.15 initdb creates exactly
three predefined memberships into pg_monitor; pg_dumpall deliberately omits predefined-to-
predefined memberships. The fresh clone's bootstrap grantor therefore differed, and the old
comparison wrongly excluded those whole rows. Official fixed system_functions.sql, pg_authid.dat,
user.c and pg_dumpall.c support the attribution. Offline reconstruction of the exact three public
rows matched the captured source membership digest. V4 normalizes only these exact pairs with
initial-superuser OID 10 and false/true/true option flags to the original initdb-owner name.
Every other row, grantor and option remains compared. All 17 categories and the exact table/view
guard remain; no permission was changed to obtain equality.

V4 passed **47 focused pure tests**, Ruff, format, compile and independent full-diff review. Its
one actual restore-only run reused the same opaque archive hashes/inodes, with no new dump or
source connection. A new same-image network-none/tmpfs PostgreSQL clone restored the generated
roles SQL and full custom archive. **All 17 categories matched across 184 tables**: data,
database/settings, roles/membership, schemas, relations, columns, constraints, indexes, functions,
triggers, defaults, types, comments/role comments and sequences. Only the documented three engine-
owned initdb grantor labels were normalized. The exact new clone was stopped and removed.

Private evidence: `restore-only-919c1dc97dda4ce2a805c967/outcome.json`, SHA-256
`9dd4d27760d6b3ff9febc23a31f4eb26fc2678adb50b307e90575e73142844c0`;
cleanup SHA `524f51f51d4e416f634764b2d7115c5b2669e04fe0359eb6f83fc499195e3b18`.
The frozen V4 manifest SHA is
`d2d30282c3fa8142cc25ae128ab90dd913bd57da860963002351da65d65f662c`.
Database archive SHA is `241d66d286e76d5b4bcdb0b2441b7678a8d8167e290c203b5bac84abf3557459`;
roles archive SHA is `f5802a2e8137c6306e423849e12e28c8d042cd90376fe60de185d9c4122cb7c2`.
No archive bytes or private absolute paths are part of this checkpoint.

This result is PASS_WITH_LIMITATIONS for restoration of that captured snapshot. It does not
prove current-source equality after capture, password authentication, server configuration,
external master keys/engine storage, every possible PostgreSQL catalog attribute, operational
rollback after new facts, retained restoration or target activation. The four-proposal fresh
synthetic rehearsal already passed and is not rerun. Its separate retained-snapshot transaction
rehearsal is being prepared with server-side original-object hashes; no proposal ran on retained
TEST or in this V4 restore-only attempt.

## Remaining concrete decisions and login state — 2026-11-01

The Human reported spinning login attempts for both accounts. Public Web/API/realm discovery
and admin entry checks returned healthy responses; a fresh native management login form was
reachable. The old business form later displayed its generic invalid/locked-account message,
which does not distinguish a wrong password from lockout. No authenticated original-admin or
business session has subsequently been verified. Credentials were not read, filled or guessed;
the successful one-attempt identity recovery was not replayed. Fresh management login remains
with Human. No ordinary test account, binding or grant has been created.

Two narrow proposals now make the next affected steps reviewable:

- [F4 fixed-candidate isolated execution](CR-RAGFLOW-RC2-G2-ISOLATED-EXECUTION-F4-20261101.md):
  a fully prepared six-pin synthetic public-API workload; 16 preparation methods, lint and syntax
  checks pass, but candidate execution remains unrun. Existing 68 High/Critical findings remain
  OPEN. This is one bounded requested exception to F item 4, not a new scan or admission claim.
- [K01 manual identity-binding entry](CR-K01-MANUAL-BINDING-UI-20261101.md): the normal public
  POST/permissions already exist, but real UI is read-only. The proposed bounded operator-review
  form is explicitly distinct from O11's unimplemented machine-verified candidate feed. The
  approved account CR excludes new product code, so no implementation has started before this
  exact UI decision. No unsupported API console or simulated administrator bearer is used.

Both proposals are pending, not silently approved by broad terminal authorization or elapsed time.
The original same-Business/Agent eight-turn acceptance, later withdraw/cancel and Human visual
passes remain unchanged; they are not repeated or promoted to multi-Human K01 or real rc2 evidence.


## Captured retained-snapshot four-proposal rehearsal — 2026-11-01

The next owned rehearsal passed on one new PostgreSQL 16.15 clone, reusing the verified opaque
archives. It did not connect to retained TEST, create a new dump or run the 74-entry fresh
installer. The eight proposal SQL files remained exactly the reviewed H `10a1cab` bytes.

Four up files committed in one transaction with immediate constraints. A separate connection
observed exactly **219 tables**, including **35 empty additions**, while preserving all
**4,713 original canonical entries** and their multiplicities across the 17 categories. The
four down files then committed in reverse dependency order in one transaction. All 17 original
fingerprints, server version, table count and role count matched the captured source again.
The exact new clone was removed; the original archives and prepared inputs remained unchanged.
Independent read-only review confirmed these comparisons without opening archive contents.

Preparation passed 37 focused pure tests, Ruff, format, compile and complete independent review.
An initial shell invocation named an absent interpreter in the source worktree and exited 127
before starting the script. The actual single SQL rehearsal used the existing workspace Python
3.12.7 environment; no SQL attempt was retried. No product code or SQL was changed in this step.

Private result: `proposal-rehearsal-90e8ce5aca074e268e46b129/outcome.json`, SHA-256
`3221da0b85a9c0e99d25378e033ced35adfd6f79a3e6ba5dbcc576a3b1af1d32`;
cleanup SHA `08690264af3fc16e33d3a91ee4faa90443a630a251e9a3759e822b92071b78d1`;
after-down fingerprint SHA
`6a7ada43c34d87d85411a7ca717976cebbd13d800828af47221f9b8f22b6bae8`.
The prepared manifest is
`48801856be33cb8adfa9b79dc59e038c1ba569bd3587555262d0e93fa9930ef6`.

This is **PASS_WITH_LIMITATIONS for empty-proposal installation/removal against that captured
snapshot**. It does not prove nonempty-history rollback, current-source quiescence, password or
external-key recovery, retained SQL installation/activation, actual engine/provider behavior,
K01 or GATE-DEP-01 completion. Any retained installation still needs its exact separately reviewed
operation and current-state checks; after new facts exist, compatibility shutdown preserves them
and never runs an empty-only down migration or restores an older database to erase history.


## Fixed-candidate resource preparation v4 — 2026-11-01

The proposed F4 execution package was tightened after a read-only capacity observation showed
that v3 could not fit: Docker VM 7934.10 MiB, reported existing aggregate 4360.82 MiB, versus
a proposed 7680 MiB peak. No candidate was started, existing service stopped or VM resized.
The separate v4 package retains all six image pins and byte-identical protocol, broker and
network-observation scripts, source bytes, three embedding envelopes and unknown/no-retry rules.

The new maximum is 2560 MiB across at most nine simultaneous roles, eleven sequential roles.
Existing source-supported MySQL buffer, Elasticsearch heap and Kvrocks cache/buffer parameters
were reduced. Only new RAG roles use CPU 0 affinity, with exact inspect and pre-native-exec kernel
mask checks; original tokenizer initialization remains. The selected Go runtime source supports
affinity-based CPU counts, but actual RSS/startup/source-to-binary correspondence remain unproven.

Before first create, current aggregate Docker statistics must show at least 1024 MiB nominal
headroom after the proposed peak. Empty statistics and insufficient headroom refuse with zero
creates. Historical arithmetic leaves **1013.28 MiB**, below that threshold; it is not rounded up
or presented as a runnable observation. Reported working-set arithmetic excludes VM/kernel/cache
overhead and future growth. No old-service stop, resize or lower threshold is implied.

Preparation passes **21 pure methods**, Ruff/format, six Python syntax checks and ten generated
startup scripts plus one affinity shell check. Independent review found and fixed an empty-stats
case that could otherwise count missing observations as zero usage; the prior review package is
retained. A second independent review confirmed the final hashes and bounded resource changes.
No actual candidate startup, parsing, retrieval, engine/model call or target write occurred.

Final `prepared-v4/reviewed-inputs.json` SHA-256:
`f92e3ab2e78ad350684010c7719f41cb86b8f8edc45b38927d6b3877f0e05722`.
The existing [F4 proposal](CR-RAGFLOW-RC2-G2-ISOLATED-EXECUTION-F4-20261101.md) now points to this
package, under the same still-pending decision; it is not a new approval item. All 68 applicable
High/Critical findings remain OPEN. K01 and aggregate GATE-DEP-01 remain incomplete.


## Runtime overlay inventory and remaining activation facts — 2026-11-01

A read-only comparison classified 52 approved H production paths against the current API/Web
copies: 41 additions, seven existing files exactly equal to approved base c700a41, two already
equal to H and left untouched, and two local overlays that prohibit whole-file replacement.
API main.py retains the private token locator; KnowledgeWorkspace.tsx is exactly the deployed
2e8c27c version plus its intentional one-off publication fragment. That fragment was not copied
into source or the inventory. BusinessDetailWorkspace's one-off binding entry and the candidate
credential server are separately protected. AST inspection confirms both Business-policy flags
forwarded to both development and production factories. No token or credential was read.

The private overlay manifest SHA is
`6e4824e97eea5cd3fc2116dfe885ad7574008f88d1bed9440faf5dfad5ab3b41`; review SHA is
`3acc36b6742469b4d0b52c07b7a106df29905f19025bd7935ce77e06894b8239`.
The inventory is NOT_EXECUTABLE: two final merged hashes, exact current process/start context
and compatible rollback bytes remain to be prepared. The existing closed launcher has six
BASE_KEYS names and 18 argv expressions; no secret values, full process environment or guessed
PID were used. No copy, preflight, restart, target write or new suite run occurred.

The ordinary API and private launcher do not yet attach the two live services or start the
controlled broker. Independent source review confirms the existing constructors, shared main
state services and LiveV2Service object/DSN guards already provide the required trusted assembly
path. Approved F includes this narrow API composition; it does not need a new factory, public
contract or architecture CR. Missing actual descriptor/qualification, engine identity/transport
and controlled broker configuration remain activation facts, not something a new setter or
synthetic issuer may manufacture. Loading the H source alone would retain live_unconfigured.

Final browser observation still showed the original-admin sign-in form. The business form showed
its generic account/password error, which does not distinguish wrong credentials from lockout.
Neither observed page supplied a valid authenticated session; both were retained for Human
handoff. A bounded browser-console error check returned zero entries, not a diagnosis or proof
that login is correct. No password was read/filled and no identity recovery was replayed.


## Approved F4 execution and manual binding entry — 2026-11-01

Human approved both pending proposals: “批准 F4 隔离实测及同路径修复复验” and
“批准该人工核验入口及同路径验证”. The owning dependency/UI rules and O11 mapping now record
these exact exceptions. No retained proposal SQL, actual model fees, dependency admission,
new permission or machine-trusted identity-candidate claim follows from those decisions.

The first actual F4 attempt used the reviewed v4 manifest
`f92e3ab2e78ad350684010c7719f41cb86b8f8edc45b38927d6b3877f0e05722`.
It refused before any create: existing aggregate 4462.06 MiB plus planned 2560 MiB left
912.04 MiB nominal margin, below the unchanged 1024 MiB requirement. It produced zero resources,
engine executions and provider calls. Outcome SHA-256:
`964f4430e8e6da449e891a6ce49246ed5738fff98d09a930b7120be222fbdc11`.
This capacity failure remains recorded, not relabelled as engine behavior.

A separate v5 package reduced only Elasticsearch's container cap 1024→768 MiB and equal heap
384→256 MiB, deriving a 2304 MiB peak. Four exact selected Elasticsearch source blobs support
explicit heap selection and equal-size validation; they do not prove startup/RSS sufficiency.
All protocol/network/qualification scripts and the supervisor remained byte-identical to v4;
1024 MiB reserve, six image pins, original bytes, three requests, finite execution and unknown
write/no-retry/cleanup rules remained. Preparation passed 21 pure methods, Ruff/format, six
Python syntax checks and ten startup scripts plus one affinity shell check. Independent review
verified all 15 manifest entries. V5 manifest:
`ccb6d2707505746b0f2812e48407cc7bf39a6b12b0dcc3d89e8204c8dc458cca`.

V5's one fresh actual attempt passed capacity with 1173.22 MiB nominal margin and then failed
`readiness_deadline` while waiting for the first MySQL support service on port 3306. Only the
new namespace owner and MySQL containers were created; both exact resources were stopped and
removed. No rc2 container, parse/retrieval, embedding or real provider call occurred. Independent
read-only review confirmed exact ownership/cleanup and unchanged inputs. Outcome SHA-256:
`c29efb7a147d7a0141742db7b6d47c184ac0fbf91bf6e529438ab69d9fe80568`.
Both actual attempts remain FAIL; same-path startup diagnosis continues within the approval.
All 68 High/Critical findings remain OPEN; K01 and GATE-DEP-01 remain incomplete.

The original administrator console was visibly entered as local-bootstrap, but navigating to
Users required a fresh login, so its usable management session and temporary-admin cleanup are
still pending. The separate business session subsequently loaded the normal personnel directory
as the current platform administrator and exposed its create entry; the create form was inspected
and cancelled with no mutation. No new Keycloak or platform Human, binding or grant was created.
Manual-binding implementation and focused review are in progress; browser and Human visual
acceptance remain pending. Earlier successful business/Agent and withdrawal/cancellation evidence
is unchanged.


## Manual-binding implementation and synthetic browser verification — 2026-11-01

The approved real Human mapping entry now calls the existing identity-binding POST with only
issuer and the exact unnormalized subject. It checks current Human/provider eligibility and
current authority; closed response decoding verifies target/provider/subject. A minimal five-field
pending record is persisted and read back before sending; corrupt/unavailable storage refuses
submission. Actor/target partitioning preserves unknown writes without persisting ordinary drafts
or credentials. Only a unique exact authorized GET match resolves an unknown state, with wording
that does not claim the original POST succeeded. Explicit POST rejection is handled separately.

Focused validation passes 119 tests across four files: 33 controller, 45 client, four component
and 37 existing directory tests. Source and isolated fixture strict typechecks, focused lint and
one build pass; the pre-existing bundle-size warning remains. Independent full-file review passed
all nine changed paths and their fixed hashes. One cached disabled-to-enabled Human edge was
corrected before the final manifest/test run; submission still rechecks the current server record.

A separate localhost browser fixture uses the real mapping component/controller/client and only
finite synthetic responses. The browser passed keyboard confirmation/success, double-click with
one write, lost response with refresh/reopen, empty/403/404 readback retaining the same lock,
unique exact GET verification, explicit POST 403 and 409, same-Human renewal retaining input,
and actor change clearing the ordinary draft. The final visible counters are four binding POSTs,
eleven binding GETs and fifty total GETs. Two synthetic bindings exist: one successful receipt
and one lost receipt later verified by GET; the two explicit rejections created no binding.

390×844 screenshots verify wrapped IDs/issuer and the unknown read-only action; the longer edit
modal scrolls to its refusal message and disabled submit footer. The viewport override was reset.
Seven screenshots and the exact bounded browser observations are retained privately. Human visual
confirmation has been requested and is pending. These are synthetic network-fault/page results,
not real Keycloak identities, platform bindings, grants or the three-user K01 acceptance.

Private source manifest SHA-256:
`890541d483257be7c79bad583ecd5cadb83f9a414efec64d4d3d68b01d4b7913`;
focused JUnit SHA:
`52ce8c80394ac2ced0c7121ab9130a168edc0e02f4a3b8ca2b571a061808ee0c`.
No API, schema, permission, Figma file or dependency was changed by this UI implementation.


## Manual binding activation and disabled TEST identities — 2026-11-02

Human visually approved the five manual-binding screenshots covering success, unknown/404
at narrow width, denied footer, verified match and conflict. The earlier synthetic browser
record remains unchanged with its then-pending visual status; a separate Human-acceptance
receipt supersedes only that status, not the distinction between synthetic and real operations.

The four production Web files from checkpoint 1fbe981 were synchronized and read back exactly.
The existing protected overlays remained unchanged; no API restart occurred. The real identity
mapping page loaded the new entry with the existing administrator binding preserved. Empty
subject kept confirmation disabled; no binding write was submitted during this readback.
Overlay receipt SHA-256: 2f5affef5228e0d55ce205a3d233772e93c8e61ca861b113cc60ff78a9559ac8.

The existing local-bootstrap management session recovered the Users page through Try again.
Normal UI inspection found only the six expected default/composite/account roles and no
administrative inheritance; default groups were empty. The complete user list had no proposed
name collision. Under the approved creation-order supplement, these credential-free accounts
were created and immediately disabled, with each exact returned ID verified before the next:

| Account | Keycloak User ID | Observed state |
| --- | --- | --- |
| test-workorder-applicant-20261031 | b9ec4aca-8bef-400d-9cc0-4e87836e2e00 | Disabled |
| test-workorder-handler-20261031 | c8fe2293-d437-4900-860f-179b9cdca787 | Disabled |
| test-workorder-denied-20261031 | 7f049168-0390-4564-bf64-f12a7ec60b6f | Disabled |

No Platform Human, identity binding, assignment or grant has yet been created for these accounts.
The business session subsequently expired and awaits normal login. The usable existing management
session does not establish a new independent login or temporary-administrator cleanup. No recovery
script was repeated. Three-user acceptance, K01 and GATE-DEP-01 remain incomplete.

## F4 startup diagnosis and resource-bounded attempts v6–v8 — 2026-11-02

V6 added only finite startup diagnostics to the previously reviewed harness. The same native
commands and limits were retained. Thirty-two pure tests, focused lint/format, seven Python
syntax checks and ten native/one affinity shell syntax checks passed. Its one actual attempt
passed capacity, then failed before MySQL readiness. The exact new MySQL container reported
OOMKilled=true; bounded memory.events gave max56, oom1 and oom_kill1. Docker-exec client exit1
is not a separate proof of server exit. The empty bounded MySQL error-code collection does not
prove an absence of errors and does not retrospectively diagnose v5. Only owner and MySQL were
created; both exact resources were removed. No rc2 role or provider call ran. V6 manifest:
`bbfac5a09285c6f80deca2a4ba0f513362cbc288aa398012213d3a2ef21a58eb`.

V7 increased only MySQL memory and equal memory+swap from384 to512 MiB, bringing the planned
peak to2432 MiB. Thirty-two pure tests and focused preparation checks passed. Its one fresh
attempt passed capacity with1033.96765 MiB nominal margin, then again reported OOMKilled=true,
Docker-exec client exit137 and unavailable detailed classification. V6 counters were not reused.
Both exact new resources were removed; no rc2 role or provider call ran. All16 frozen inputs
were unchanged. V7 manifest:
`040fb364bb5aca4d28cb83b4dd79a4311f960f75b1e424f7068f90dc0a7ee909`.
Both startup outcomes have the same safe-field SHA-256 because their fields are identical:
`8295ced59dcfc2cd424a953530b4082daf02005588989668384e70e578a64ba2`;
independent observations/diagnostics/cleanup receipts remain separately retained.

Fixed MySQL source at commit89e1c722476deebc3ddc8675e779869f6da654c0 supports the v8 additions
`--innodb-redo-log-capacity=33554432 --innodb-log-buffer-size=8388608`. These change only
capacities; initialization, redo/flush behavior, timezone loading and all other native options
remain unchanged. The76 MiB nominal configuration difference is not measured RSS savings or a
sufficiency guarantee. Thirty-four pure tests, focused lint/format and syntax checks passed;
root review verified all16 hashes and the exact two-option profile diff. The five runtime,
diagnostic and protocol modules remained byte-identical to v7. MySQL512 MiB, peak2432 MiB,
90-second readiness and1024 MiB fresh nominal reserve remained unchanged. V8 manifest:
`6a38227dc08df8bbc90b48199450605a5979d49f224d144ba1ea618e9f1a3120`.

V8's one fresh actual attempt refused before create:17 existing running containers left
1062781739 bytes (about1013.55 MiB) nominal margin, below the unchanged threshold. Zero resources
were created; cleanup is empty/complete, engine execution and real provider calls are zero.
Capacity receipt SHA:47f8d2f8f9d0f52a2642c847502ee1a10c933fad1f61672337efd8b9c8cbad7e.
Outcome SHA:964f4430e8e6da449e891a6ce49246ed5738fff98d09a930b7120be222fbdc11.
All16 inputs remained unchanged. This does not test the new options' startup sufficiency.
No existing service was stopped, guard lowered, retained SQL applied or dependency admitted.
All prior failures and68 High/Critical findings remain; F4 approval is only the bounded experiment.


### Subsequent normal login and real identity binding

After explicit Human login authorization, the business administrator signed in normally and
returned as the same stable actor. The three normal Human-create commands and three manual
binding commands each returned their own exact IDs. Each binding showed a matching success
receipt and one enabled row on its authorized GET readback:

| Purpose | Platform Human ID | Identity Binding ID |
| --- | --- | --- |
| applicant | ffb985cb-3410-42f6-bfed-8442a9bd2cce | 7c437535-126c-4976-b1ca-fc128c18e652 |
| handler | 0a1c67b3-8cdd-4b41-bede-8d9f730dff81 | 24e42c7a-8165-4010-bbfe-968856f12178 |
| denied | 29bf799d-df57-40bb-8da3-132bb8303858 | 749b1fef-39ab-4651-8cda-52868aff9141 |

All use the enabled existing provider85f04fa7-27ba-4db7-b79f-ffd714bae96d and the exact Keycloak
subjects in the preceding table, with the manual-realm localhost issuer. No username-to-sub
inference or machine-trusted candidate claim was used. The Human records are enabled as returned
by the existing create API; the corresponding Keycloak accounts remain disabled and credential-free,
so no new account could log in. No assignment, policy or privilege was added. Three matching
production-page screenshots are retained; this is real binding evidence, not synthetic UI evidence.
Private binding receipt SHA:c05287852e0623f90723b8582dc75f8f86651a29032a2d20bfd9d5ec176b56d1.

All three normal Credentials pages showed No credentials. Their blank Set password dialogs were
prepared for Human entry/confirmation/submission under the browser handoff rule and approved
account plan. Password creation, enablement, normal three-user login and pre-grant negative tests
remain pending. No password or token is retained in task evidence.

Independent read-only review confirmed v8's single pre-create capacity failure and unchanged
16 inputs. Its10.45235 MiB point-in-time mathematical deficit is not a sufficient enlargement
recommendation or a measured working-set guarantee. Further actual F4 execution waits for a
meaningful environment-capacity improvement; there is no repeated polling/run to obtain a lucky
pass, lowered threshold or unapproved interruption of existing services.


## K01 role-scope conflict found before assignment — 2026-11-02

Normal browser reading of department-manager role c77c3c9b-4f0b-46b2-9592-e000273da278 at policy
version 11 showed five existing rules for another Business/version, including all-scope instance
reading within that old boundary. The public Role contract makes assignment enterprise-global
and does not accept per-member Business/Version scope. Assigning the new handler would therefore
contradict the approved plan's exact new work-order-version limit. No assignment or grant occurred.
The other two intended roles currently show zero rules, not equivalent cross-business grants.

The public policy API already supports the required task/resource actions; only the bounded Web
editor is capability-only. Separately, changing a node requirement binding does not update frozen
runtime candidate/target role scopes; the existing typed runtime-definition proposal lacks a manual
Web entry. [The R/U/N supplement](CR-K01-ISOLATED-ROLES-AND-RUNTIME-UI-20261102.md) proposes three
isolated role objects and the two narrow existing-page editors. It is PROPOSED, not approval or
implementation. Existing roles/members/rules and prior passed Business/Agent instances remain.
Human requested agent-created test passwords, but the browser tool's credential-change handoff
requires Human entry/confirmation/submission. All three blank dialogs remain ready; no new
credential was entered or submitted by the agent.


## R/U/N approval and bounded implementation — 2026-11-02

Human explicitly approved R/U/N and same-path repair/reverification. This resolves the preceding
role-object/UI conflict within the exact supplement; three isolated empty roles replace reuse of
old roles. U and N implementation is authorized without backend/schema/catalog changes. The
ordinary typed proposal requires an explicit new workflow artifact revision when runtime changes;
this is distinct from the server-incremented Business Draft revision. The CR clarifies the existing
set_workflow revision-only operation in the same reviewed proposal, preserving all other workflow
fields. No Analyst normalization or new backend behavior is used. Real role assignment, grants,
three-user login and all new browser/visual results remain pending.

A separate read-only capacity audit found17 running containers: manual5, old rc2 six and historical
fixtures six. All six historical fixtures have AutoRemove=true; four PostgreSQL fixtures mount
anonymous volumes. Therefore whole-VM restart cannot promise same-ID preservation. Manual five
are AutoRemove=false/restart=no; old rc2 six are false/unless-stopped. Their persistent data spans
three manual and five rc2 named volumes. No environment values, secrets or raw logs were read,
resource stopped, VM resized or volume modified. F4 remains blocked before another actual attempt
until meaningful capacity improvement has an approved concrete preservation/recovery path.


### R dedicated empty role creation

Normal Web exact-code-prefix search found no collision. The three approved Business Roles were
created sequentially and each read back with zero members and zero policy rows at observed
policy_version11. A separate read-only SQL transaction verified their exact service-issued IDs
and zero historical assignment/policy counts; no SQL write, assignment or grant occurred.

| Purpose | Code | Business Role ID |
| --- | --- | --- |
| applicant | `k01-workorder-applicant-20261102` | `6e8c2cbc-b6ec-47b4-95fa-cdd2ea44c92d` |
| dispatcher | `k01-workorder-dispatcher-20261102` | `1f8dd685-5159-4906-bb59-251fb6f1b2b9` |
| handler | `k01-workorder-handler-20261102` | `aaa9145b-cebc-41c5-917f-f7018ecd4120` |

Three normal-page screenshots and a private receipt are retained; receipt SHA-256:219c9117c5938186074c67718d70f5f426a228d4104358d10817d876a26071aa.
Existing role objects/members/policies were not edited. New credentials and three-user login
remain pending. These are empty catalog objects, not proof of runtime authority or K01 completion.


### Same-Business role requirement bindings r15–r17

Normal Designer role selection separately replaced Submit, Dispatch and Handle requirement
bindings with the three approved new role IDs. Each one-confirm command returned a saved next
revision and the selected role. The current Draft is r17; a read-only transaction compared it
with r14 and proved every top-level field outside bindings equal. There are still five needs
and five bindings; both knowledge references remain the original asset at revision2. Latest
Frozen revision remains14. Runtime candidate/target scopes and capabilities are not yet changed.
No new freeze, deployment, publication, grant or Analyst request occurred.
Private binding receipt SHA:8fcb9a2c5b38f14376b714de142dec46a8c049489b39736c1f06d14584560d5c; four normal-page screenshots retained.

### Thirty-node S1 evidence reconciliation

The30 previously mixed-run nodes with missing contemporaneous dependency manifests now have a
new, exact independently owned PostgreSQL run:30 PASS,0 failures/errors/skips in19.68s. The
selection contains five access-application,13 access-guard,three migration,six runtime-input and
three runtime-start-association nodes. It does not repeat the139 previously closed witnesses.
The fixed ARM64 image, exact new UUID,localhost55433,tmpfs and512MiB/oneCPU limits were reviewed
before the single attempt.596 input hashes match before/after;131 actually loaded local modules
are locked with no unlisted module. The only new container was removed with exact-ID absence
evidence; all17 historical containers were untouched. Root independently checked JUnit, hashes,
module inventory and the PASS/cleanup receipts.

Manifest SHA:779acd3f86b26a646d53e0a76a3ffb9b8a7e6cd5f2b0b5bdfe8a82ffeae1baad.
JUnit SHA:d7d36e7b63d9514f70df7130c1423a0d1b5365b6f7a6191eca19580e6a22fdd1.
Loaded module report:d7294c76377377bc7040e6eb06b6d4fe86c1c6a00c1f46abe2abaff55d0f96d6.
Outcome:355775fe3428a6561e298584720fc73639e1ba312f8961e37f579a46551b6dea.
Cleanup:f05d9a76a4f6c9bb64e0157d7e0d8d9d882c9283e7fda3fca464cb0746431c1a.

Preparation10 pure safety checks and focused lint/format passed. The original broad and mixed
S1 FAIL records remain unchanged; this scoped reconciliation is not a full-repository PASS,
K01 completion, a DSH paused-suite retry or dependency admission.

### U/N implementation, independent review and bounded verification — 2026-11-02

The approved U editor now expresses the bounded Business/task actions through the existing
complete-set policy PUT, preserving every old rule, deny and scope. Its unknown-write journal
retains only the stable Human, role, base version and proposed-set digest with a schema tag;
recovery requires the exact next version and complete matching set. N edits only existing
node candidate/target role IDs through the two existing typed operations, preserving all other
definition fields and independently reviewing the workflow artifact revision increase. Existing
unconfirmed requirements block this path rather than being silently confirmed.

Independent review closed two N recovery defects: an older response may clear only its exact
pending record, and each explicit proposal has a unique request UUID in the existing interview
statement. An older identical pending/rejected proposal cannot resolve a newer unknown request.
U also has exact pending-record comparison and a delayed-response regression. The final reviewed
source manifests match all 10 U and 11 N files:

- U final-v4: `0f0c8154ea39165bf9c30c3d74fc143ca2dce649b68629ff49cbfd940971c365`.
- N review-fixed: `bcc00a251d94fd7aa7afdfc19343011d2b5815a3e7f89722af1b43e108fa4a5f`.

The first full Web test run was **3946 PASS / 2 FAIL** (3948 total, zero errors/skips), not a full
PASS. Both failures were existing RoleDisplay cases: the new synchronous pending lookup rejected
a preview role during rendering. A one-line API/Business-role guard plus a regression fixed that
display path; the real load/write guards and the original RoleDisplay assertions remain. The
affected U + RoleDisplay group then passed **140/140**, with Web typecheck, lint and build passing.
The separately checked standalone U fixture initially failed strict TypeScript on an asserted
Object.fromEntries result; a typed Sample factory and explicit four-case Record fixed it, with
standalone strict typecheck and lint passing. The fixture-only repair did not change production
or test source. N passed **94 focused tests**, Web typecheck, focused lint, standalone fixture
strict typecheck, production build and the existing backend strict DTO/deterministic-provider
check without database or network access. The original full-run failure is retained; the full
suite was not repeated after these repairs. The 20 protected files and N's frozen source hashes
remained unchanged during the U repair.

Root then exercised the production editors and clients against closed synthetic HTTP fixtures
in the browser; these are not retained TEST grants or real Business mutations:

- U: successful save; response loss followed by full-page reload; policy GET 404, 403 and a later
  matching set all kept the original unknown lock. Exact version 8 recovery resolved it while
  the original policy PUT count remained **1**.
- N: ordinary proposal/independent confirmation completed with **1 proposal POST / 1 confirmation
  POST**. In the response-loss sample, reload with proposal GET 404 or an empty list, including
  same-Human renewal, did not unlock or resend. Reading the exact same proposal allowed the
  separate confirmation; its lost receipt stayed locked through reload/404 and resolved only
  on exact readback, still **1 proposal POST / 1 confirmation POST**.
- The actual 390px role-editor and footer observations cover the narrow layout. The file named
  `k01-n-404-unknown-390-20261102.png` is actually a desktop observation and is **not** counted as
  narrow-screen evidence. The valid narrow observations are `k01-n-role-editor-390-20261102.png`
  and `k01-n-role-editor-footer-390-20261102.png`.

Human explicitly approved this round's five selected screenshots as visually acceptable. Browser
coverage above is bounded: write 403/409, actor changes and role/permission revocation are covered
by automated tests at this point, not claimed as additional browser cases. No blanket claim that
all synthetic failure modes were exercised in the browser is made.

### Two empty Platform Role objects

Normal management UI read back the following approved Platform Roles, each showing zero
members and zero matrix permissions. No assignment or grant was made. This is UI evidence only,
not comprehensive SQL verification of every possible policy row.

| Purpose | Code | Platform Role ID |
| --- | --- | --- |
| policy manager | `k01-workorder-policy-manager-20261031` | `6d634fcb-50ce-4d8c-8e99-b60df8cf29c4` |
| source reader | `k01-workorder-source-reader-20261031` | `b298c0af-0147-45c0-ace3-bb349e6f06b7` |

These scoped results do not close K01 or GATE-DEP-01, qualify rc2, install retained TEST proposals,
or repeat/replace the already passed original Business/Agent natural-language path. Real U/N
Business mutation, exact grants, three-user positive/negative runtime acceptance and the later
same-Business/Agent publication remain separate next steps. No backend/schema/catalog change,
Analyst request, PRODUCTION action or historical FAIL reinterpretation follows from this record.


### U/N checkpoint, scoped Web synchronization and real Draft revisions — 2026-11-02

Local checkpoint `44400a3c442d6e40c737b486382f1519173b8f82` contains the reviewed 21 Web
files on `codex/workorder-publish-20261031`: nine production files and twelve tests/fixtures.
The full staged diff was independently read; its exact name set and all 21 staged blob hashes
matched the final U10/N11 manifests above. The cached binary diff SHA was
`f25ec3c96ce651c90a3520955ee6a07f05af7af115a7b434e098eea1a27a35e0`.
No documentation, protected dirty files, generated evidence, dependency directory or credentials
were included. No push or release/v1 merge occurred.

The nine production paths under `apps/web/src/` are:

| Group | Files |
| --- | --- |
| U policy input and unknown recovery | `data/business-role-policy.ts`, `data/business-role-policy-pending.ts`, `features/BusinessRoleCapabilityGrant.tsx`, `ui/product-policy.ts` |
| N typed authoring and existing Designer entry | `data/business-modeling-contract.ts`, `data/runtime-role-authoring.ts`, `features/runtime-role-authoring-controller.ts`, `features/RuntimeRoleEditor.tsx`, `features/BusinessDetailWorkspace.tsx` |

Only these nine files were synchronized to the existing running Web copy. The reviewed plan SHA
is `e03e77271ca7c068381f09c2421054d6f5d0c386a8703ba40001b852d27c0ad2`; the application receipt SHA
is `ac3833b78ec8163c73e247440fa29e9937ed9bbd98c85ffda6610fb4a001b758`. The receipt records all
nine resulting hashes and preservation of protected runtime files. The Designer update used four
exact edits; the existing Business/Knowledge one-off overlays remained unchanged. Tests/fixtures
were excluded, with no API operation, API restart or dependency change. The sync receipt itself
required subsequent browser verification; it is not a browser PASS by itself.

The real browser then used the existing Designer to propose, review and independently confirm
the two approved runtime-role changes on Business `99bf7c6b-81d1-4f41-a557-56d7e9c42a8e`:

| Accepted revision | Exact change | Workflow artifact revision | Confirmation trace |
| --- | --- | --- | --- |
| 18 | Dispatch assignment role becomes `1f8dd685-5159-4906-bb59-251fb6f1b2b9`; its existing transfer target role becomes `aaa9145b-cebc-41c5-917f-f7018ecd4120` | 1 → 2 | `fe60d5e0-b34c-4801-a3cb-e14c4fe01ddc` |
| 19 | Handle assignment and its existing transfer target scope both use `aaa9145b-cebc-41c5-917f-f7018ecd4120` | 2 → 3 | `c07357ab-55fc-4ace-901a-d0ad023a6074` |

Both accepted revisions retain the original management actor
`fc3ba580-daed-46bb-aa23-47da8d49af98`. The real Handle readback screenshot is
`k01-real-handle-runtime-r19-20261102.png`; the Dispatch revision 18 browser observation is retained
separately. These are actual Draft mutations, not the earlier synthetic fixture samples, and do not
create assignments or grants.

A narrow read-only, repeatable-read SQL observation independently confirmed current Draft 19
equals its stored revision; revision 18 and 19 each equal their predecessor with exactly the listed
role-ID substitutions and workflow revision increase. All other top-level content, all other
workflow content and all remaining runtime fields are unchanged. Requirements, bindings,
knowledge references and the seven capability declarations remain identical to revision 17;
each observed revision has five requirements, five bindings and seven capabilities. The latest
Frozen revision remains 14. Evidence SHA:
`f04af7c4e51e0349d54549d728df66f6fa5a494f3e522478aede64937c9571fd`.
The first private SELECT failed without an observation; a JSONB-expression parentheses correction
was followed by one successful bounded read. The failed query/receipt is preserved, no polling
was used, and neither query performed DDL/DML or changed the runtime.

### Transfer meaning and remaining independent-policy work

[CR-S3-002 Option A](CR-S3-002-human-task-lifecycle.md) defines Transfer as replacement of the
current assignee within the same task. `runtime/task_lifecycle.py` rejects `target == actor` and
implements transfer as an assignment effect, not task completion. Current target eligibility also
requires an enabled, fact-complete Human, the current node's bound Role, its declared target scope
and a permitted completion-family action for that node. A Handle-role reference in Dispatch's
target scope does not make Transfer a cross-node route. The [workflow contract](../../contracts/workflow-runtime.v1.md)
instead advances declared paths through completion-family actions and their explicit outcomes.

Under the approved [three-account plan](CR-K01-TEST-ACCOUNTS-20261031.md) and
[R/U/N supplement](CR-K01-ISOLATED-ROLES-AND-RUNTIME-UI-20261102.md), applicant A and the combined
dispatcher/handler B are two positive-test Humans; C remains the independent denied subject.
B may submit Dispatch and subsequently claim Handle, subject to all current grants and state
checks, but B cannot transfer the current task to B. The approved runtime grant list does not add
`human_task/transfer`. These changes therefore do not prove a successful different-Human transfer
or close the original `target_human_not_eligible` observation as a fixed runtime defect. No fourth
account, broader grant or relaxed lifecycle rule is introduced.

[CLOSE-3 C](CR-K01-CLOSE3-ACCEPTANCE-20261031.md) still requires the seven capabilities to consume
independent Business Permission Policy exact versions. Merely changing inline `any_of_roles` in
the existing capability editor would not establish that evidence. The existing Business Policy
panel supports disabled definition creation, separate enable confirmation and explicit capability
selection through `BusinessPolicySelection`; its typed `set_capabilities` proposal replaces the
inline requirement with the exact `authorization` reference. This follows
[Blueprint v4's approved policy-reference branch](../../contracts/business-modeling.v4.md) and
the [Business Permission Policy contract](../../contracts/business-permission-policy.v1.md).

At this observation, the five exact TEST `business_policy_management` grants for management actor
M are being prepared in the normal UI and have **not been submitted**. New policy creation,
capability policy-reference confirmation, the next freeze/publication and the same Agent's
successor remain pending. Frozen revision 14, its seven published capabilities, the original
Agent version and all old instances remain in place. This record does not repeat the passed
natural-language path or claim K01/GATE-DEP-01 completion. No passed check was rerun for this
documentation update.

### 2026-11-02 — 管理授权、线程池修复及浏览器原路径复验

本轮局部结论为 `PASS_WITH_LIMITATIONS`：API 故障已修复，原管理页面已在恢复后复验，七条独立策略完成创建、启用和能力引用；同一业务修订 26 已冻结、部署到 TEST 并准备七个候选。候选测试、能力发布、同一 Agent 后继版本及三账号正反例尚未完成，不据此关闭 K01 或 GATE-DEP-01。

正常 UI 对专用管理角色 `6d634fcb-50ce-4d8c-8e99-b60df8cf29c4`（`k01-workorder-policy-manager-20261031`）一次保存五项权限，达到 `policy_version=12`；随后一次分配给管理者 M `fc3ba580-daed-46bb-aa23-47da8d49af98`，assignment 为 `316ee46f-07c1-456d-9da7-cb269bf41910`。有界只读回执确认 `business_policy_management/read/create/update/disable/enable` 恰有五条 allow，全部限定 TEST、explicit_resources 和业务 `99bf7c6b-81d1-4f41-a557-56d7e9c42a8e`；只有 M 一个 active assignee。对应 policy_replaced、assigned 事件各一次。多条读取/决策审计不代表重复写入，未重放这两次成功命令。

随后 API 的 TCP/TLS 握手正常而 HTTP 响应超时，数据库记录到一个 idle-in-transaction 持锁者及大量 `platform_access.state` 锁等待。源码和确定性隔离复现证明，阻塞的鉴权事务入口可占满默认 AnyIO 线程池，使持锁请求的同步处理、退出及同步 health 都无法获得 worker。本次未采集旧进程逐线程运行栈，不把源码复现写成栈采样事实。

本地检查点 `821e96adc7de96e083db067669a7eef0fb3db9ee` 只修改 `apps/api/agent_platform_api/authorization/http.py` 并新增 `apps/api/tests/test_access_http_threadpool.py`。鉴权事务进入改用每个事件循环独立的有界 limiter；admit、同步处理和事务退出仍使用默认池。取消先等待正在执行的工作结束，再清理同一 Context/事务，保留当前授权、共享安全锁、错误回滚及提交后发送响应的规则。未新增公开 API、权限、schema 或依赖。两提交 blob 与已审清单完全一致；20 个受保护文件的内容 hash 及原 node_modules 链接均保持不变。没有推送、PR 或合入 release/v1。

验证保留旧实现同一路径的 **1 FAIL**；修复后专用组 **17 PASS**。较早相关离线组 **121 PASS / 21 PostgreSQL SKIP** 对应当时 14 项新增测试快照；最终独占 PostgreSQL 五模块组为 **71 PASS / 0 SKIP**，不能把这些组相加或把早期 skip 当通过。独占组覆盖真实事务、并发、当前授权及最后管理员撤销保护，输入 hash 前后一致、无 OOM；只精确移除本次新容器，历史资源未触碰。两文件 Ruff、strict mypy、diff check 通过，独立代码审阅无必修项。本次未重复全仓及全部其他集成套件。源码 hash：`http.py=858037dee56ab21a12f89c66b307cfb06378cec109416acff5d0889bfd3727ef`；测试 `d2e61fb815267d5540e84277dc52de3ce3d1b88fd3de0a880308251ff3bb0ab4`。

运行恢复按精确进程身份进行：SIGTERM 等待 10 秒、SIGINT 再等待 10 秒均未退出，首个脚本止步；随后对核实的旧 API 使用 SIGKILL。短暂 defunct 导致再次止步，确认原 PID 消失后才向精确旧网关发送 SIGTERM。原监听与已登记的 43 个旧 PostgreSQL 会话均已消失。未执行数据库 cancel/terminate、重置库、修改历史实例或重发成功写入。停止前观察到 unclaimed_runtime_turns=0、原报修会话八轮均 completed；这不是全平台所有外部调用均无在途的证明。

运行候选树仅叠加该 `http.py` 补丁，保留其既有未接入 `content_live` 的差异，运行 hash 为 `32043e04e497283144b0c11c7be304f051c77afd8a027838ab2c5ec35024c904`，并非工作树整文件复制。清单共 984 个运行 Python 文件，其余 983 个 hash 未变；`local_credential_server.py` 仍为 `e3fb4bd53d440e400292f213eaf85885033490fcb6167bcea16fda4bdd8bb3ef`，原 launcher prepared hashes 一致。沿原关闭环境 launcher 重启，没有额外 RAGFlow 配置或自动写入重试。恢复后 API health、Web 代理 health、realm discovery 均为 HTTP 200 且 TLS 校验成功。正常浏览器随后无需重新输入密码即恢复会话，同一角色页读回 policy12、五条精确规则和一个成员，Business Policy 原入口可用，之后完成以下七策略操作。

取消发生在 commit 已开始后，仅等待真实结果，不能承诺回滚；强制结束进程也不能撤销已提交事务或已发出的外部请求。未知结果仍须按原标识回读，不能据请求取消测试推断所有强制退出事务的结果。

### 2026-11-02 — 七策略精确引用、修订 26 冻结及 TEST 候选

七份业务策略先通过正常页面创建为 disabled v1，分别读取启用影响并确认启用。它们是能力约束，不是给普通用户的执行授权；每份都限定 business_capability、explicit_resources 和对应原能力 ID，角色版本保持精确。

| 策略 | 策略 ID（v1，已启用） | 专用 Business Role |
| --- | --- | --- |
| 查询设备报修工单策略（K01） | `2c3f4f67-8c08-48d0-9415-e71ac402d585` | 申请人、调度人、处理人 |
| 发起设备报修工单策略（K01） | `6decc5bc-fc7f-40c6-89e7-297e87b7422e` | 申请人 |
| 提交设备报修申请策略（K01） | `bd1685d1-d48b-4f10-a160-b10eedd44579` | 申请人 |
| 认领设备报修调度策略（K01） | `b91c740f-857f-44c1-8f7f-37ba5f60649e` | 调度人 |
| 调度设备报修至处理策略（K01） | `33a60006-a65e-4822-a6c9-9a8972dde691` | 调度人 |
| 认领设备报修处理策略（K01） | `57414a3b-0537-49df-baf9-753754b74245` | 处理人 |
| 完成设备报修工单策略（K01） | `6db9ccca-ccf7-4da5-8611-3ac9266e12fc` | 处理人 |

从草稿 19 开始，七次显式选版提案逐次确认到修订 26；每次完整 before/after 能力数组均经审阅与精确比较，只替换目标能力的内联要求为对应 `authorization(resource_id, version="1")`。未调用 Analyst。独立有界只读 SQL 进一步确认 r20–r26 每步只变一项能力，最终整个蓝图精确等于这七处替换；五个需求、五个绑定、流程制品修订 3 及其他全部内容未变。七策略均为 enabled v1/etag2，各有一份创建与一份启用 command receipt。六个策略 definition 整体 JSON 与预期一致；Query 的原 JSON 比较保留 false，其唯一差异为 any_of_roles 数组顺序，补充查询证明三组 role ID/版本集合及其他全部字段精确相同，符合 any-of 无优先级语义。没有为比较而修改真实数据。M 的 policy12、五条规则、唯一 assignment 及对应事件仍各一次。

真实概览显示修订 26、21/22 事实条目、设计就绪和 TEST 就绪；唯一未确认条目为 PROD 证据，没有进入 PROD，也未把条目数转换成业务完成度。正常浏览器冻结得到版本 `ba7f1d1d-a5cb-43e6-bafa-7953358f624c`（revision 26）。TEST 部署 `72d86077-8a2c-4951-9bca-0afeda177f6a` 随后显示“测试环境已就绪”，原请求为 `8db44ad4-7c8f-4981-ae13-fce2b1ed558b`，命令为 `cc6ff842-b8fa-4bef-9df7-31ec9f7b9ca8`。截图 `k01-r26-test-ready-20261102.png` 保留这组标识和状态。旧 revision 14 及其历史发布仍保留；冻结和部署就绪本身不构成能力发布或 Agent 发布。

同一 r26 版本的七个候选均已通过正常浏览器准备，状态仅为 prepared。下表不代表测试结果；七项均**未执行候选测试、未发布**，未生成候选 PASS 回执。

| 能力 | 候选 ID | 候选摘要 |
| --- | --- | --- |
| 查询设备报修工单 | `5e85e044-69fe-4201-aa72-04cb8f3b7c21` | `bf7f6400168ab26fe218b2639c1fe0462a74072e80eaf3e92f0a0e6f2c44f756` |
| 发起设备报修工单 | `be096f7e-1602-41b0-a0e0-cd7e2c653bb6` | `92577a980aa6853b55592e92ba49bd4eb8566838c7a03fa788aa43fb84171c3b` |
| 提交设备报修申请 | `20095b08-4508-4070-b801-aa61dd5070eb` | `d84bcacb743152a0bd1df89db70179dc1ebe7af5b0977be7697fed5446a14592` |
| 认领设备报修调度 | `a9fdfffd-a4d6-4c28-bb5e-51568d5ae99e` | `9d50d5a22e4cd0857fe0c4f377ecfd674d836764e81563a035cf265e60409cde` |
| 调度设备报修至处理 | `daa71145-6a9c-43cc-936f-78f25fae4c50` | `e09e853f813dbb4382928fc50b00ce835a3dcabfe7928be4313993a6d163a2a3` |
| 认领设备报修处理 | `3f8bf6b0-ae91-4956-949a-e374cd31a4e0` | `a0f909ac3d79432251dc20aeaccbe2759c8515c9f96c399e2613ba4cc65cc7d2` |
| 完成设备报修工单 | `9fccfdcb-4ed2-47d8-8b80-f6e8b955685d` | `e46cd93229a5b6178ea1ffe1b10ddcc66abd7809109bb37dc9b91ec4976f38fe` |

原始浏览器记录 `k01-r26-seven-candidates-browser-20261102.json` SHA-256 为 `189b90cb914f9fc6ffdf075584b0d3542ff7f1ea13bba14b2a10921f3170b82c`。Query 行保留先前已观察的 ID/摘要而未复制 AX，其他六行保留完整 AX；没有补造缺失记录。`k01-r26-complete-candidate-prepared-20261102.png` 保留最后一个候选准备结果。上述截图不是新增 Human Visual Approval。

当前未完成项是测试操作者的权限交集及普通账号的凭据/启用准备。独立源码审阅确认，候选 Query/Action 测试需要同一操作者同时满足 `business_publication/test`、当前能力的 Business Role/精确执行授权及原 S3 权限/状态。M 的准备/读取资格和管理权限不能替代这些条件，M 不是三个新 Business Role 的成员；已批准 A/B 运行及有限读取范围不包含 `business_publication/test`，当前没有已证实的完整测试权限交集。在本段记录时，精确补充方案仍为 PROPOSED，未给 A/B 扩权或给 M 增加业务角色；后续 Human 的 P/P1 决定见下方追加记录。契约允许 M 消费其他操作者对相同 r26 候选及摘要的 matching passed receipt 后发布，但当前不存在该通过回执，不能发布。当时分主体发布及未知回执恢复 UI 已按 CLOSE-3 C 的现有契约进入修复，测试账号额外业务级读取范围仍待决定；后续实现及精确批准单列如下，未通过给 A/B publish 权限绕过。

因此，新的三账号正反例、r26 七候选测试/发布、同一 Agent 后继版本及其自然语言验收仍未完成。原已通过报修、知识问答、闲聊、撤回和取消证据保留各自原版本与范围；没有重做旧成功路径、重试旧 S FAIL、恢复暂停的 localhost/DSH 套件、进入 PROD 或宣称 RAGFlow 已准入。

### 2026-11-02 — F4 容量维护方案的只读纠正

固定源和安全 metadata 复核否定了“停止旧 rc2 后原 ID start 不会执行初始化或迁移”的早期假设。实际入口含 `--init-superuser`，Go 入口有条件迁移及默认管理员初始化路径，MySQL 参数含 `--init-file`，恢复后 ingestion/sync 消费者也可能继续工作。这是源码支持的启动副作用，未写成已经发生的运行写入。五卷仅证明存在、归属和挂载，不证明一致备份或恢复演练。公开 ingestor 停止入口的关键提交被注释，service stop/start 尚未实现，没有足够排空证据。

因此正常停止/恢复旧服务的 A 方案当前不可执行；B 新独立环境仍缺具体资格与执行方案，整 VM 重启/扩容也未获保留历史资源的恢复证明。本轮未停止或启动旧 rc2、未新建备份、未改 VM、未安装新运行时、未重跑 F4；v8 在创建前拒绝的容量事实及未准入状态保留。这段只纠正已存事实，不扩大维护授权或关闭 GATE-DEP-01。

### 本轮证据定位与剩余边界

以下仅列安全回执标识与 SHA-256；正文不收入机器路径、日志原文、归档或凭据。此次文档复核只读既有文件、提交和 hash，没有另做运行 API/数据库/容器操作，也没有重复已通过测试。

| 回执 | SHA-256 |
| --- | --- |
| `k01-manager-five-grants-readonly-21cdd0e5a90b4471b2ce28ef2994bcce.json` | `5c75ff7bd64e322c110fd6727d0caa1535ba8178a14dc4701bef007fcdeae93f` |
| `access-http-pool-final-reviewed-manifest-20261102.json` | `8958273ad52dbd1cce2828ca7aa82d9f5ccee4eed600053cd5ad9d35868c6365` |
| `access-pool-owned-ad19b622fa254e82b7b25da1835355d3/tests.xml` | `cb290e3b9d9ff40394983256415ecae8deab2601f93611dc7604b77d16399c07` |
| `api-pool-recovery-20261102/stop-events.json` | `df22dda905430efc1790a1c3ba9d8db010cd152aa496e60db87f1c6f71c6899c` |
| `api-pool-recovery-20261102/apply-receipt.json` | `f3eadec250bbe4e5b58296b3c6aee827c4ce46967b109842f371676aec46d63b` |
| `api-pool-recovery-20261102/launch-receipt.json` | `cf123f0d80ab8da779b15ad16af7a99eeb0da45bad49ecff8f6e1b606004ab32` |
| `api-pool-recovery-20261102/health-after.json` | `46c47f5ecebb3ef3091099358b9a6e1643376ab4180c7bc2a92934c0db747363` |
| `k01-r19-r26-pre-freeze-verification-manifest-20261102.json` | `81ccb3ec5fce57b9de53d3fa7312800d612e03e7b386714faf5fde4461dbdd8c` |
| `k01-reference-browser-proposals-20261102.json` | `b4f7d0823d64a5361ead6ba6cce60c3ac7d548adcd132eff15f5b93362435540` |
| `k01-r26-seven-candidates-browser-20261102.json` | `189b90cb914f9fc6ffdf075584b0d3542ff7f1ea13bba14b2a10921f3170b82c` |
| `browser/k01-r26-test-ready-20261102.png` | `5f89645d86a0d073a6d8992d6983529262ae6d6684ef8a9be6d3664133dbfd82` |
| `browser/k01-r26-complete-candidate-prepared-20261102.png` | `d3e90de7cd3f3e8576b95059a231e29b1accb2c0720c2809efa7c97245304eb1` |

F4 `RC2-STOP-START-SIDE-EFFECTS.md` SHA-256 为 `e9925c88c0a50a27ff0446ee620ddabd2a023b6ce3c260e327c0c24b85a4bca1`，`startup-audit.json` 为 `d15503e558f4f691802054e62c4fa02c7fbb75f6f77e49b47d34ae053e6f473b`。本段未重复 F4 调查操作。K01、真实 rc2 接入和整体 GATE-DEP-01 继续保持未完成。


### 2026-11-02 — P/P1 三项权限获批，发布恢复修复通过

Human 已明确批准 [候选测试者权限补充](CR-K01-CANDIDATE-TESTER-PERMISSIONS-20261102.md) 的 P + P1，
只允许在既有 `k01-workorder-source-reader-20261031` Platform Role
`b298c0af-0147-45c0-ace3-bb349e6f06b7` 追加三项 TEST/allow/explicit_resources 规则：

| 动作 | 唯一资源 UUID |
| --- | --- |
| `business_publication/read` | 冻结 r26 `ba7f1d1d-a5cb-43e6-bafa-7953358f624c` |
| `business_publication/test` | 冻结 r26 `ba7f1d1d-a5cb-43e6-bafa-7953358f624c` |
| `business_definition/read` | 原 Business `99bf7c6b-81d1-4f41-a557-56d7e9c42a8e` |

三行均为 Platform domain，规则 `business_id/business_version_id` 为空，资源限制由各行 resource_ids
表达。P1 明确接受同一 Business 的历史定义元数据读取（含旧 r14），不能称为只读 r26；旧运行实例
数据、旧版本执行权仍未扩大。仍只有原批准的甲乙成员边界，M/丙不加入，不给甲乙 publish/disable、
模型、凭据、管理员或其他 authoring 权限，不把 M 加进 Business Roles。P2 未选择。
**本次仅记录批准，尚未提交这三行实际授权。**后续须从正常权限页读回完整现状、精确追加并验证；
不把批准当成有效 grant、账号启用或候选测试通过，也不代替新密码设置所需的 Human 接管。

本地提交 `41ce9a8` 完成九个 Web 文件的发布恢复修复：三个生产文件、三个定向测试和三个合成
fixture。无本地 evidence 的发布者可显式请求服务端核验他人持久证据；本页 failed evidence 仍阻断。
发出 POST 前保存 actor/candidate/version/digest 的最小恢复标识，合法 publication ID 到达或从目录
发现后先保存再 GET；未知结果和读取 403/404/空页不解锁。刷新、重开、同人续期保持原锁，换人隔离，
迟到响应不能删除后续锁；已停用记录不会因再发布启用。仅复用现有 publish/list/read/disable 契约，
没有增加权限、API 或 schema。九个文件经完整独立审查及最终 hash 核对，没有剩余必修项。

三组定向 **101 PASS / 0 skipped**；新一轮完整 Web **3978 PASS / 0 failures / 0 errors / 0 skipped**，
611 个输入文件运行前后不变。最终完整 typecheck、lint、build 及合成 fixture 独立严格类型检查通过。
此前 3946 PASS / 2 FAIL 的原全量记录保留；本轮最初严格检查命令和 fixture 类型的两次失败记录也保留，
修正 `--ignoreConfig` 和合成 runtime_definition 后才取得最终通过。完整 Web 通过不代替独立后端/
Flowable 套件、尚暂停的 localhost/DSH 套件或真实三账号验收。

浏览器在有限合成 transport 下使用真实组件/客户端，验证他人证据发布、本页 failed 阻断、未知 POST
经空页/404/刷新/403/续期/重开/换人后的只读恢复、已知 ID 读取失败后只读该 ID，以及 390px 保锁。
未知 POST 场景恢复后的原发布 POST 保持一次；已知 ID 场景 catalogue GET 为零，原发布 POST 也是一次。
定向自动化另覆盖无证据 409、权限 403、候选/摘要不匹配、存储失败及迟回；合成事实不能写成真实
r26 或新账号通过。Human 明确视觉通过三张图：`publication-other-actor-success-20261102.png`、
`publication-known-id-404-lock-20261102.png`、`publication-404-lock-narrow-390-20261102.png`，
只覆盖这些合成页面的文字、状态与布局。

运行 Web 仅同步 `src/data/business-publication-pending.ts`、`src/data/business-test-publication.ts`
和 `src/features/RealBusinessPublication.tsx`，另 501 个源文件及一次性私有知识按钮 overlay 保留；
没有 API 重启或真实权限/凭据变更。真实 r26 无证据发布拒绝路径的浏览器及只读核验见下条实测记录。

| 本轮回执 | SHA-256 |
| --- | --- |
| `publication-recovery-final-manifest-20261102.json` | `750dd50f2eca27f7c2cdc0757435856c72e9aa01ed813938d2eeb66e82b2a655` |
| `publication-full-web-47229fbe63eb46e184a215afb405107b/manifest.json` | `ce0587cfe6d890eb12ec0ba41473314b47ed0adb2aa0cea8fe3520bcc61c6a9d` |
| `publication-full-web-47229fbe63eb46e184a215afb405107b/tests.xml` | `5e0243a515407f7f284e9f79799bc41c673ec39b0cdd1a5569a0253c1c7c533f` |
| `publication-final-static-b414819d447544a2b86bb85a30c1c7db/manifest.json` | `3319a452d3721144476099c15ccbfc513dceb405360d403a7f7a703b551f80bd` |
| `publication-recovery-browser-20261102.json` | `306b8ee007d6009212fdd83011fc42b1ba5a6ed0b053996488064e694ce55b4e` |
| `publication-web-sync-40b72a6184af4875844de1197efa3268/receipt.json` | `f361d394286a0be781b208ae6703568cfe61137d4eac103218b00de7d705e1cb` |

当前新三账号正反例、r26 候选通过证据/发布及同 Agent 后继自然语言验收仍未完成；真实 rc2 与整体
GATE-DEP-01 仍未完成，旧 S FAIL、暂停套件及此前已通过的原版本路径均保持原结论。


### 真实 r26 无证据发布负例 — 2026-11-02

运行页面重新加载后已出现新确认控件。M 对原“完成设备报修工单”候选
`9fccfdcb-4ed2-47d8-8b80-f6e8b955685d`（digest
`e46cd93229a5b6178ea1ffe1b10ddcc66abd7809109bb37dc9b91ec4976f38fe`）
勾选精确候选确认并只点击一次发布。页面返回“前置条件不满足或修订已变化”，确认框复位为 0，
发布按钮禁用，没有成功提示。部署客户端仅将 HTTP 409 映射为该提示；本次没有抓取网络原始响应，
因此这是浏览器观察加部署源码映射支持的 409 负例，不能伪称原始网络状态证据。

随后有界只读 PostgreSQL `BEGIN READ ONLY` / `ROLLBACK` 于
`2026-11-02T04:51:21.79275+00:00` 核对同一 r26：**candidates=7、tests=0、publications=0**，
并确认上述精确候选及摘要相同。这证明本次缺证据请求没有制造测试成功或发布记录，不代表候选测试、
正式发布或 Agent 后继版本已通过；没有执行 Query/Action，也未应用 P/P1 三行权限。

回执 `publication-r26-no-evidence-rejected-20261102.json` SHA-256：
`be260b1953635fffd9a80b466e66ee55c23439740ed25a0e1dc9bb40c963a08c`；
截图 `publication-r26-no-evidence-rejected-20261102.png` SHA-256：
`8ffe095ad2a7c431c88e9409f1fef93b938b38d959a18b2569e27de327bfe456`。
该真实负例截图未另取得 Human 视觉批准；此前三张视觉通过仍仅覆盖各自合成页面。


### 2026-11-02 — K03 独占真实 CUA 集成与清理

本地检查点 `07dd624` 只提交七个测试工具文件：独立 CUA 构建器、浏览器控制夹具、纯测试，
以及既有 PG/Flowable/K03 helper 的可选资源上限与 localhost 检查；默认行为保留。
没有产品、API、schema、权限或 dependency admission 变更。完整七文件暂存差分经独立审查，
patch SHA-256 为 `8515ef186973daa08bba72e28b27a419495760b50fd170d5dea549c572cd1ce0`；
20 个受保护修改文件哈希不变且保持未暂存，node_modules 与私有证据未提交。

本轮使用生产 `create_production_app`、独占 PostgreSQL、真实 worker 和 Flowable，通过 CUA
完成 14 项浏览器观察；仅外部 IdP 使用合成身份，网络故障由夹具明确注入。
16 份页面观察通过现有 `auditProductObservation`，零违规；不是人工视觉批准。
四类故障 `lose-command-read`、`lose-deploy`、`lose-policy`、`race-policy` 各一次：
部署回执丢失、命令读取丢失、策略保存回执丢失及真实并发版本冲突。取消无写入，未知状态关闭
重开仍锁定，只读恢复没有重发写入。两次真实部署 POST 各自只发生一次。

三次浏览器策略写入返回 `[200,409,200]`，最终 policy version 6。真实 PostgreSQL 中仅保留
预期三条 TEST/explicit_resources/business_capability 规则（两条 query、一条 action），
精确绑定本轮临时 Business、Version 和能力 ID。reader 页面只读；终验器另通过真实 HTTP 断言
reader PUT 为 403 且 PostgreSQL 策略快照不变。该断言由 `verify()` 成功及 `VERIFIED` 结果支持，
不是浏览器发出的 PUT，也不是独立保存的原始网络回执。两项部署的成功命令、平台 deployment、
Business/Version 与 Flowable 公共 definitions 查询结果逐项关联一致。

异主体续期清空原会话、草稿及编辑入口，页面曾保持只读且页头无当前会话；正常刷新经登录页
完成 PKCE 后，页头 reader UUID 为 `a8d54343-0e5a-47f6-9e4d-db99047263df`，编辑入口未恢复。
本轮没有伪造客户端会话或手写 token，也不宣称未刷新时已自动完成 reader 登录。
浏览器最终有界 error/warn 日志读取为空；它仅代表本次工具捕获范围，不等于完整生命周期无日志。

准备阶段 **157 纯测试 PASS**，Ruff（五个 Python 文件）、mypy（两个新 Python 文件）、
两份 mjs 语法检查和独立生产构建均通过。运行结束六项收尾检查全部 true：浏览器宿主停止、
API worker 停止、API 端口关闭、Docker 原资源清单恢复、1669 个源码输入不变、Web 资产不变。
独立复核确认本次三个容器、两个卷及一个网络已退出清单，原有资源集合完全一致；没有清理历史资源。
551 个 Web 构建源与 24 项资产（含 manifest）摘要也匹配。此后独立重读 16 份页面观察仍零违规。

本轮结果 **PASS_WITH_LIMITATIONS**：原 pytest 浏览器节点未运行；记录当时新截图人工视觉待回复，
后续三张指定截图已获批准，见下方 2026-11-02 人工确认记录；
不能把单独的 CUA 路径改写为原测试节点通过。390px 实际 12 次 Tab 轨迹中 11 步位于 dialog，
第 10 步 activeElement 为 BODY、`:focus` 为空，下一步回到 dialog。CUA 的只读 DOM 接口不支持
`document.hasFocus`，因此没有直接验证原脚本关于浏览器失焦的断言，不能宣称完整焦点约束通过。
首次原生 Tab 落在 DevTools 的诊断轨迹与背景点击超时不作为通过证据；关闭 DevTools 后实际点击
背景刷新按钮，底层策略文本前后相同且弹窗保持。仅以这些观察支持背景操作未生效。

下列回执位于私有 `k03-cua-owned-20261102-r1`，不提交生成物：

| 回执 | SHA-256 |
| --- | --- |
| `browser-result.json` | `31794cfb6881304c0d79d786f548678baa161688bf089c9234e87a410b21a2b2` |
| `cua-observations.json` | `dad81805c6a52d92de7843caa83c73c1c3e5e1e79c91f340acdb30c2e22c2768` |
| `cua-product-audit-final.json` | `ae990230fcf6a3440ca59e3221cb110b967066e32c7255d1d0abb21b4a91f190` |
| `owned-outcome.json` | `57e79172efcae1d0248fcae3e0a29e4a9ab1e1e01ded73f15fd27c0811445d01` |
| `cua-focus-trace-actual.json` | `1c506e1c65aa939dde4a0f42379c61d07095ff0b52e7333eae05b5b349f06fa2` |
| `cua-background-refresh-inert.json` | `4bb0436108a9e320b8fbd99c6bd29dc9e7617b97fd04b3ef68df98c7fd377346` |

此前纯测试 XML 为 `456d7080d1277bad0fc314f8c308646934391f4f5d4fb449d10f578bdea71f58`；
准备 manifest 为 `4edf0e9805daf60f1bd26f71262f6f6f25997b982a4ef7c46c5e8eafeef4d6a5`，
其 PREPARED_NOT_STARTED 保留原时点含义。本轮不重标历史 FAIL，不替代 manual 三账号、r26
候选/发布/同 Agent 后继验收，也不完成 K01、真实 rc2 或 GATE-DEP-01。


### 2026-11-02 — K03 三张指定截图人工视觉通过

Human 对本轮请求明确回复“人工视觉通过”，覆盖以下三张既有截图的文字、布局和状态提示。
图片来自 `k03-cua-owned-20261102-r1` 的真实独占 API/PostgreSQL/Flowable 验收，身份为合成；
本次仅登记人工确认，不重新执行已通过的路径，不修改原运行回执或生成物。

| 已批准截图 | SHA-256 |
| --- | --- |
| `role-policy-unknown-narrow-header.png` | `ad7db2e92e7ef4c95b0190543d093ceadad9702cd15aed8cf4247120482fd08e` |
| `role-policy-readonly-recovery.png` | `cad260d2c04407bebb0452a3cd52ed446d9eae49a9a35b8feaee937b1a31c68c` |
| `role-policy-reader-denied.png` | `6652c253659c606068517ab8cab887dca6613287b57d0125e81530e0d738a306` |

原 `browser-result.json` 中 `human_visual_approval=false` 继续保留运行结束时的历史事实，
本段是随后取得的 Human 证据，不通过覆盖旧 JSON 制造当时已批准的记录。
K03 仍为 **PASS_WITH_LIMITATIONS**：原 pytest 浏览器节点及完整 `document.hasFocus` 断言未执行。
此确认不覆盖其他截图、真实 manual 三账号、r26 候选/发布或同 Agent 后继验收；
P/P1 仍是已批准而未应用，K01、RAGFlow 正式接入和 GATE-DEP-01 仍未完成。


### 2026-11-02 — 当前服务推进、真实三账号登录与 rc2 组合

Human 明确要求“全部在当前服务进行，不需要考虑太多”。后续复用现有 manual 服务，
不再新建整套隔离环境；保留已有业务、知识、Agent、工单和历史测试事实。
原独占套件的结果不因此成为当前服务通过，暂停的 localhost/DSH 冲突、依赖准入及未知结果规则不改写。

按 Human 对三个精确测试账号的重复明确授权，通过 Keycloak 正式 Admin REST 设置非临时密码，
三个请求均返回 204，分别核实一个 password 类型凭据、无 UPDATE_PASSWORD 动作及账号仍禁用。
随后按已批准账号验收顺序启用三账号，GET 独立读回 enabled=true；未修改业务授权。
管理认证仅在进程内使用，密码/令牌未写入脚本、证据或仓库，也没有从浏览器提取会话。
此前把仅适用于浏览器交互的改密接管限制扩大到所有正式管理方式，是执行判断过宽；
本次使用已有终端授权及工具明确排除的非 UI 管理接口，不再把密码接管列为未完成外部动作。

A/B/C 均通过真实浏览器 PKCE 登录，页头 Human 分别为 ffb985cb、0a1c67b3、29bf799d。
首次登录的 VERIFY_PROFILE 必填表单以虚构测试姓名和 example.test 邮箱完成，未修改 realm 配置。
Web 客户端仍为 public/standard-flow，directAccessGrantsEnabled=false，未启用密码直授。
A 在尚未应用 P/P1 时竟能读取 r26 和精确候选，三账号工作台均显示 24 个业务与 2 个 Agent。
这项前置负例不通过：已定位私有启动器 --development-platform-access 对有效非 PROD Human
的 PLATFORM 域旁路；它不代表 Business 执行层已放行。M 的实际 installation_admin、权限管理
和本业务独立 BPP 五项持久规则已只读核实，正改为现有 ENFORCED 组合后在原页面复验。

运行 API 的旧 RAGFlow 客户端地址仅从 http://127.0.0.1:19380 修正为 http://localhost:19380。
49 项现有 rc2 离线测试、main Ruff 和 diff 检查通过；候选仅改同一字面量并正常重启。
API/Web 代理/Keycloak discovery 三项 TLS health 为 200；其余 983 个 Python 文件、credential
server 及两个 BPP 转发分支保持不变。旧 API 和已核实遗留 Gateway 均经 TERM 退出，无 KILL。
初次错误展开 venv 路径的预检失败及原文件恢复记录保留，改用原解释器后预检通过。
本次没有模型或 RAGFlow HTTP 调用，不等于新处理链已接通。

新增 content/live_composition.py 与纯测试，显式组合已批准 G 的真实服务/仓库、issuer、broker、
validator 和 HTTPS transport。执行上下文仅定位已持久命令；每次发送重读 claim、终态、当前权限、
qualification、租约及操作，重构并核对完整 wire。无上下文调用拒绝；未知结果不重放。
工厂零 I/O、无默认授权或资格、不自动挂载路由/监听。134 项相关纯测试通过（新增 47），
两新文件 Ruff 和 strict mypy 通过，独立源码/证据审查未发现必须修正项；20 个保护文件摘要不变。
实际 DB/engine/provider/browser 接入尚未验证。当前服务四 proposal 安装器亦已准备和独立审查，
32 纯测试通过，尚未执行当前库观察、备份或安装；没有新增已登记迁移。

| 回执 | SHA-256 |
| --- | --- |
| api-localhost-deploy-20261102-57c8b5dc9f7c/outcome.json | 430943e2b284fee815a274e4fc4a7923dac41faf59f39ecfcbde3f81798a8d58 |
| rc2-composition-pure-final-20261102.xml | e797080131449cf2b1864e61197467c21457eb00c7fa9b4d57ffd3d784e7064b |
| M 持久权限只读回执 m-existing-authority.json | 4edf2c8cdc1c0a6dca23741c1c26714325f988ecb4308ab04d5a1f5613083e97 |

当前 r26 测试/发布、同 Agent 后继验收、真实 RAGFlow 和 GATE-DEP-01 仍未完成；
原 r14 路径及两张完成工单保留，不重做已通过步骤。


### 2026-11-02 — ENFORCED 复验、当前库审批停点与 runtime 接线

私有 launcher 移除 development-platform-access 后，既有 ENFORCED 组合正常启动。
A、B、C 的真实浏览器身份分别访问同一 r26 候选，均显示 403；M 仍可读取业务并编辑权限。
因此前述开发旁路负例已按同路径修复；没有通过给三个测试者管理员权限来取得结果。
A/B 完整 AX 文本包含各自 Human 前缀和拒绝状态；C 的本地文本只保存了无变化 diff，
其身份和拒绝结论依赖当时工具观察，不能把该文本当完整 AX 证据。截图页头截断身份文本。
后续配置权限后仍须做 C 的最终独立负例。

四个专用角色经只读核实仍无策略、无成员。已准备 Platform 6 行、Business 17 行、
5 个成员关系，准确区分 A 的申请人和 B 的调度/处理职责；C 保持无授权。
正常浏览器已预览 source-reader 六条 TEST 精确资源策略。浏览器工具对新增安全权限
要求保存时确认，已向 Human 一次性请求这 23 行及五个成员关系；尚未提交任何角色写入。
维护期间会话失效后按页面重新认证，草稿可由已留存精确清单恢复，不将预览称为授权成功。

当前库只读观察确认 184 原表、35 proposal 表及 32 配套函数均不存在；旧 engine_binding
和 publication 保留。计划复用已审四 SQL 和安装器，不另起环境、不登记新迁移。
正常停止旧 API/Gateway 后，自动审批在 CreateProcess 阶段拒绝 --apply-reviewed，理由为
现有库新增 35 表需要 Human 对具体安装明确授权，不能仅依据“全部在当前服务进行”。
安装器进程未启动；无新备份、apply intent、SQL 或任何间接执行。已发送精确操作确认。
随后只读核实原结构并恢复原 ENFORCED 服务，API/Web 代理/Keycloak discovery 三项 TLS health
均为 200，984 个运行源码和 credential server 的 BPP 转发保持不变。七项在途为零，
provider 调用总数保持 79。保留私有包装器的两次检查停点与自动拒绝，不改写成安装通过。

新增 content/live_runtime.py 为原 production/create_app 提供可选装配；默认不启用，
开发 factory 不接受此参数。装配验证同一 TEST/ENFORCED Access、数据库、内容、模型、
凭据和外发服务；组合成功后才挂载三项 state。内部 capture/receipt 使用当前认证 Human，
没有新 HTTP capture 接口。broker_app 保持独立，未挂到普通 Human API，也不自行开监听。
生产入口参数贯穿、默认零 I/O、混合图拒绝等 35 新纯测和相邻 134 项合计 169 PASS，
无 FAIL/ERROR/SKIP。main 与两新文件 Ruff 通过；两新文件 strict mypy 通过；20 保护路径摘要不变。
本轮接线尚未同步运行副本，未运行真实 DB/engine/provider 集成或该新入口浏览器测试。

现场模型元数据确认同知识 K@2 已绑定 enabled text-embedding-v4@2、1024 维，当前凭据
owner 为 M，未撤销且 exact real_provider 连接测试 passed；并非缺模型或须重新索要密钥。
现有公开 endpoint dashscope.aliyuncs.com/compatible-mode/v1/embeddings 对应北京旧域名，
官方说明仍可使用，见[地域映射](https://help.aliyun.com/zh/model-studio/embedding-interfaces-compatible-with-openai)。
[当前官方定价](https://help.aliyun.com/zh/model-studio/text-embedding-v4)为文本输入每百万 token 0.5 元，
仅用于准备有界预算，不代表已获知识用途费用授权或发生调用。原 agent_runtime 策略不能替代
知识用途预算。旧客户端会配置 Tongyi provider；代码路径不能代替引擎实测与计费回执。

现有 rc2 nginx 确有 stream/SSL 模块，但原 18443 映射是全部主机接口；未通过直接启用该
listener 扩大暴露。仅限 localhost 的 TLS 接线仍待验证，未修改 nginx/端口/CA/引擎设置。
同 K@2 的 legacy publication 不覆盖；正式处理与发布须用同知识的后继修订并更新同业务/Agent。
68 个既有问题、正式资格及 GATE-DEP-01 未因此关闭。

| 回执 | SHA-256 |
| --- | --- |
| ENFORCED deploy outcome | 4964736ecc8b97f9f28e2b9b4b5e98269c2f5797ad04b3c8978d2efe6900cbf4 |
| A 完整 AX | 8c76fbdeb14f5453c84e3a32cd407d94253f82def8452e8707b38f1deb41e2e5 |
| B 完整 AX | 83c742620abfcef0ff5f0f45556bb6d98717894a16380e85cc635bedfb7df71f |
| 当前库只读 outcome | c368fde89c8f3d04562952c1422533c5b64320fbef04b09b2444ff4b812b5643 |
| 拒绝后恢复 outcome | fda732a4a735f25d9f92b6591e5e7656ac7995150a6c2eb9096d09dbf78a8614 |
| runtime 169 项 XML | 90d845a4843315a9feef559121e461c9bf18ceca2ab12260e87d82482f7f4b15 |
| 现场模型元数据 | 90264302890f0217654c2e00392356acf5de983611e33440d69875b7687433b3 |

本段是当前阶段的进展与停点，不是整体通过。没有推送、合并 release/v1 或 PR；原 r14
完整自然语言路径、已完工实例和已批准视觉证据均保留。下一步是已准备权限/当前库安装的
明确提交授权后继续同路径，而非重新创建业务、账号或重复已有通过步骤。


### 2026-11-02 — 明确批准后安装当前 TEST 四 proposal

Human 随后明确批准在现有 `local_acceptance_manual` 平台库安装已审四脚本，并核对当前备份：
新增 35 个空表、保留 184 原表及数据，不删除、不重建、不调用真实模型；另批准待配置的
23 条权限和五个成员关系。此批准是前述自动审批拒绝之后的新决定。原拒绝发生于进程启动前，
无 apply intent 或 SQL；旧失败记录保留，不将“全部使用当前服务”追认为当时已获精确安装许可。

采用原未改安装器 `5e790db93249294c8209f460472dd1fbe9beb14563e9dfeea8cdc9ff004a8936`，
在当前保留库实际执行一次 `--apply-reviewed`，返回 `CURRENT_FOUR_PROPOSALS_INSTALLED_VERIFIED`。
顺序为 `0079_content_live_rc2`、`content_provider_broker_f`、`content_provider_workload_g`、
`content_publication_g` 四个 up proposal，使用已审原字节，单事务核对、应用、约束检查及提交。
四份 down 未执行，正式迁移 manifest 仍为 74 项，未将 proposal 登记为正式迁移。

当前新建 opaque `platform.dump` 和不含角色密码的 `roles.sql` 均为 0600，分别 7,489,950 与
536 bytes；未打开或输出归档正文。备份前后有限指纹及投影相等。写事务持有原表 SHARE NOWAIT
锁并再次核对原投影：最终 **184 → 219 表，35 新表全部为空，4,713 个原 canonical entries
及其 multiplicity 保留，17 类实际新增对象摘要符合已审 delta**。旧 `engine_binding/publication`
保留，历史缺失 0065 没有补装。一次写入 intent 保留，未重放、down、restore 或手写 GRANT。

维护前、停止后及恢复后七项在途投影均为零；provider claim 总数保持 79。
仅核实的原 API/Gateway 各发一次 TERM，没有 KILL。Gateway 快速退出造成包装器一次身份等待
停点，随后的独立只读检查确认旧进程已消失、端口空闲，未补发信号或重放安装。
随后恢复原 ENFORCED 启动器：API/Web 代理/Keycloak discovery 三项 TLS health 均为 200；
984 个运行 Python 文件、credential server 及两个 BPP 转发分支摘要不变，启动 provider 调用数为零。
没有新容器或数据库，也未重启 Keycloak、Flowable、Web 或 RAGFlow 容器。

该当前备份**未执行恢复演练**；历史快照的恢复及空表 down 成绩不能替代它，也不证明新增事实后
可 down。兼容退回仍须保留新事实并关闭新组合。本次仅安装 schema，未同步新的 rc2 runtime
组合、启用 engine/broker、签发资格、配置知识用途预算、调用供应商或制造正式发布。
既有安装器 32 纯测试和先前隔离 SQL 演练未重复；本次新增的是当前库真实安装及只读核对证据。

| 回执 | SHA-256 |
| --- | --- |
| 当前安装 `operation-8fecf17f98324e6d920a8063eaeee799/outcome.json` | `b027129c8473859c49672d22bd76f7d19ec3da377eaa28506534b8c66d3cb1de` |
| 安装前原投影 | `772f0974a2442dddd697b94b4cf776eae8e171d86576e1fb6bc83cf8e0e6f4ae` |
| 安装后投影 | `d39ac2a63d19815afd5956e99972094048f20a0ae1286df6ee9efa8d243a6c1c` |
| 当前 opaque 归档元数据 | `236d85021c15f99d38313df5d2884fb4ebf4cd27c953af6db9bf9262506edae4` |
| 维护及原服务恢复 outcome | `b06123c34f34b96f9190a16a1fa379236e35631a5203a05d0a08663bf9b88816` |

### 2026-11-02 — 来源读取角色六条真实保存与窄只读核验

恢复后 M 通过正常浏览器保存 source-reader 角色
`b298c0af-0147-45c0-ace3-bb349e6f06b7` 的六条规则，UI 回执为策略版本 13。
`08:09:43 UTC` 的单次 READ ONLY 事务核实：角色 active，六条当前规则逐字段等于已审请求包，
均为 Platform / allow / TEST / explicit_resources，两个 Business 字段均为 null；
每条 `valid_from_version=13`，没有失效。资源分别为 K 的 knowledge_asset/read、原 File/read、
原 Agent 的 agent_definition/read、r26 Version 的 business_publication/read 与 test、
同 Business 的 business_definition/read。definition 读取包含该业务历史设计元数据，不代表历史工单读取。

观察时全局 policy_version 已为 **20**，因为后续正常 UI 批次已推进；不能把全局版本写成仍为 13。
本次只核该角色的精确六条，没有查询或声称其他十七条 Business 规则、五个成员关系已全部完成。
回执 `source-role-six.json` SHA-256：
`5572c54a4714b130514e5493e03dd6bd4bc45994b31b4dd0982870801b54a0f4`。
其余权限/成员、A/B/C 当前执行正反例、r26 七候选测试与发布、同 Agent 后继、实际 rc2 资格仍待
各自同路径验收；K01 和 GATE-DEP-01 不因此关闭。原 r14 三段自然语言和已完工实例保持通过。


### 2026-11-02 — 全部 23 条规则和五个成员的保存后核验

M 随后通过正常权限/成员 UI 完成其余已批准提交；没有使用 SQL 授权。
`08:16:14 UTC` 的一次 REPEATABLE READ / READ ONLY 事务逐字段比对审批请求包，
四角色当前规则精确为 source-reader 6 条、applicant 7 条、dispatcher 5 条、handler 5 条，
各集合分别从策略版本 13、20、25、30 生效，全局版本为 30。原角色 ID、code、状态和
updated_at 与配置前相同；这次没有通过改角色本身制造新的 frozen role reference。

五个 active 成员关系精确为 A→source-reader/applicant、B→source-reader/dispatcher/handler；
这四个角色没有 M 或 C。C 在所有 Platform/Business Role 的 active assignment 计数均为零。
对两张 assignment 表，仅在服务端排除本次四角色后计算完整行摘要和数量，其 canonical 投影
均与本次安装前快照匹配，支持其他既存角色成员行未变；没有输出其他用户行或个人信息。
这不是整个权限系统或真实执行的全量证明，A/B/C 行为仍须在 ENFORCED 浏览器路径验收。

只读回执 `operation-67471d34f03840449f21a6aa50c26464/k01-23-plus-5.json` SHA-256：
`d96d2effa2d60764fb6e5ea9f1957f4f860f03c4116b62fda4f83685046fbf87`。
六组对应浏览器保存观察为 `k01-source-six-saved`、`applicant-seven-saved`、
`dispatcher-five-saved`、`handler-five-saved`、`a-two-members-saved`、`b-three-members-saved`；
本次只读核验不替代它们各自的工具观察，也不新增人工视觉批准。
同一 r26 的七候选测试/发布、Agent 后继和实际知识处理仍未由本段证明完成。


### 2026-11-02 — r26 分主体真实候选测试与七项 TEST 发布

在已恢复的 ENFORCED 当前服务与同一 Business 上，A 通过真实登录完成发起、提交与查询，
B 完成调度认领/提交、处理认领/完成；M 随后消费已持久通过证据，逐项明确发布。
`08:27:46 UTC` 的单次只读终态核验确认精确七候选、七条 passed 测试、七条 enabled/revision1
发布；每项 candidate digest、test、execution、actor 及 publication 外键关联一致，全部发布者为 M。
本版仍为 r26 / `ba7f1d1d-a5cb-43e6-bafa-7953358f624c`，部署
`72d86077-8a2c-4951-9bca-0afeda177f6a`。没有替换旧 r14 发布或新建另一业务。

| 能力 | 实际测试者 | TEST publication（均修订 1） | 实际执行 |
| --- | --- | --- | --- |
| 发起设备报修工单 | A | `f66d9141-6710-4233-b412-bb137eb8b8b3` | `8b2070b7-10be-4e76-855f-6c0fbce3c9c9` |
| 提交设备报修申请 | A | `76673903-707a-48d6-a50c-8cf476db8e10` | `0fa1f7a7-3230-467a-903d-dad9e7ff93b3` |
| 查询设备报修工单 | A | `36e9b18c-8005-4371-b1f2-d19a2a4ff5f2` | Query 返回 1 项，无写命令 |
| 认领设备报修调度 | B | `d1630c48-1545-4ef7-875e-d10fe9836252` | `43fb18b0-bc84-4c21-8461-2625c4068016` |
| 调度设备报修至处理 | B | `d2f10bf9-23be-4a8e-ad81-550ea8101975` | `93e6e476-7344-4527-84a7-fbc5b976fff5` |
| 认领设备报修处理 | B | `f60362cd-9120-4dff-a227-8f78707b6223` | `7f077eb6-d48c-42b3-a6cc-bb42fb007fc6` |
| 完成设备报修工单 | B | `faba2b35-8d96-414a-92f1-969ba917a8ba` | `238d4305-c6e8-4fa0-9626-0c1818e09447` |

六条 Runtime command 均 succeeded、error_code=null，分别关联六条 Action execution；
Query execution 由 A 执行，保留一项可见结果，不借查询制造写操作。
新实例 `17244353-a116-4882-b444-c190fc786a23` 的 applicant 为 A、source=admin_test、revision=6，
业务状态“已完成”、workflow_state=completed、integration_status=succeeded。
提交任务 `49d2dc93-b3ee-402e-adfe-f55e0b4af665` 的原参与者为 A；
调度任务 `7ba3a193-994f-45c7-8a08-34973e9eff2a` 和处理任务
`8bcaf6f3-084e-461f-a515-50f3e838db0a` 的候选与原参与者均为 B。
三个任务均 completed、pending_command_id=null，没有代理参与者。
这证明申请人与处理人员分离；调度和处理仍是同一个 B，提交结果“转交处理人”不等于
transfer 到另一个具体人员，本轮未执行 transfer 或新增第四账号。

C 真实登录后访问同一 r26 候选页与新实例页，完整 AX 均包含 Human 前缀 29bf799d 与 403。
精确只读 audit 同时记录 policy30 下本 Business 的 definition/read 拒绝及新实例的
business_resource/read 拒绝，decision_code 均为 no_matching_allow；C 没有本版 execution
或该实例命令。此处是读访问负例，不冒称 C 的真实写命令也已测试。

服务端仅输出摘要：排除本次新实例及其任务/参与者后，instances、human_tasks、task_participants
三表完整 canonical 投影均与本次安装前快照相同；两个旧完成单
`6ee67082-49f2-4a04-80ba-f39ff9fa2c3b`、`3e93ca89-39ab-4a95-abf2-fac9a04bb868`
仍 completed/succeeded。原 platform_content.publication 整表摘要也相同；K
`2cdabbdc-7a2f-4b72-8ec8-0f9cc77add89@2` 保留 2026-10-31T07:26:40.828425Z 的原发布和两项 coverage。
本轮未读取知识正文/凭据，未撤销或重做旧工单。

| 新证据 | SHA-256 |
| --- | --- |
| `r26-terminal.json` | `96db34fe746f8b975d0dd0e78ad0d845a7abb16f57e303656904c053903feb53` |
| 精确只读 SQL | `81fec44242c7b3492d2336bbb6120cf30d148a53e7b61eaa438903abf2581cca` |
| C 候选拒绝完整 AX | `9655c03e5e2a147741ab057804bca5fb8bc12cfb323c4bb877e55265abd305d7` |
| C 新实例拒绝完整 AX | `12dfe025e9d38c7cd5069289e830c5fb386998b3ee2771a625123adc9befead2` |

本段关闭本版候选测试及 TEST 发布的分主体浏览器/持久事实核验；不是发布后 Agent 自然语言测试。
同 Agent 后继装配/测试/启用与自然语言路径仍待完成；原 r14 的三段已通过测试不重做。
没有新增模型调用、引擎准入或人工视觉批准。K01 其他矩阵和真实 rc2/GATE-DEP-01 仍保持各自未完成项。


### 2026-11-02 — 同 Agent 的跨主体启用入口与未知回执恢复

`afe8640` 在既有 Agent 测试页补齐已有结果 ID 的明确确认入口，仍只调用现有 deploy 协议。
结果 ID 本身不是 passed 证据；服务端继续验证当前操作者的独立 deploy 权限、精确配置/版本、
实际通过结果及全部依赖。页面不读取另一测试者的 claim，不新增 API、DTO、权限或授权。
本人已有 pending/retained claim 时不开放外部结果替换；本人失败、刷新待决或读取拒绝均不能借暂空状态绕过。

提交前仅持久化 actor、精确 Agent/configuration 来源、预期 availability 修订、result ID 和必要摘要。
未知 POST、空/404/403 读回、较新修订或不同来源继续保留锁；刷新/重开只 GET 原配置 availability，
不重发启停。恢复匹配还要求当前发布者、精确下一修订及启用状态；旧控制器迟到的回复不能清掉另一请求的新锁。
切换人员或版本隔离未提交输入与恢复状态；明确 POST 拒绝保留输入、取消勾选，不显示成功。

初次实现的 4014 项全 Web 测试通过后，真实浏览器操作合成组件发现一个显示缺陷：
POST 回执丢失→404→刷新→匹配读回时，下方恢复成功提示与上方旧 404 同时存在，停用按钮仍禁用。
原 `agent-availability-recovery-stale-error-20261102` PNG/AX 保留，不能把这轮初测写成通过。
`c3653bc` 修复已验证的恢复状态与先前 GET 错误的优先级；显式重新读取仍清除已保存状态及成功提示，
后续权限拒绝再次关闭控制。新增回归验证完整状态变化，相关 **155 PASS**。

主流程用同一 lost 场景复走：新一轮启用累计第二次 POST（本轮新增仅一次）→404→刷新保锁→found，
启用修订 2 卡片和停用按钮恢复，旧错误消失；恢复过程全为 GET。随后 403＋重新读取清除状态卡和
成功提示，停用再次禁用。另一主体结果场景只发一次 deploy；本页 failed 场景没有外部 ID 入口，
启用权限 403 不产生成功展示。以上均为真实浏览器操作有限合成 transport，不是实际 Agent 已启用。
Human 已明确批准 `other-actor-success`、`recovery-fixed` 和 `success-narrow-390` 三图的人工视觉。

最终源码验证：全 Web **4015 PASS / 0 skip**、完整 typecheck、lint、Vite build 均通过；
合成 fixture 独立严格类型检查已通过。没有重复独立数据库套件、调用真实模型或改动引擎。
最终十文件范围为三生产文件、四测试文件和三 fixture 文件，两个 checkpoint 均只含明确文件；
既有二十个 protected 修改与 node_modules 未提交。没有推送或合入 release/v1。

运行 Web 已按前后哈希核对、私有备份后仅同步七个生产路径：Agent 的 `agent-runtime-test.ts`、
`agent-availability-pending.ts`、`RealAgentRuntimeTest.tsx`，以及此前已审的 `content-live.ts`、
`content-live-v2.ts`、`ContentPublicationReview.tsx`、`KnowledgeWorkspace.tsx`。
逐次对整个 runtime src 比对，清单外字节不变，既有 BusinessDetailWorkspace 私有按钮保留；仅 HMR，
这次 Web 同步不重启 API、不启用 live runtime 或新增授权。运行 Vite build 通过。
运行完整 typecheck 如实失败：旧测试缺 actor/owner 字段、缺既有 parity fixture，另有私有
BusinessWorkspace 一次性“绑定已发布知识”回调返回 void、现有 ui.run 要求 boolean 的类型差异。
只检查生产闭包也仍在该私有回调失败；未为这项检查覆盖运行测试或提交一次性按钮，不能声称运行类型检查通过。
本段只证明 Web 实现、合成浏览器复验及上述同步；真实 Agent 的资格、启用和自然语言结果另列，
不以合成证据替代。

| 证据 | SHA-256 |
| --- | --- |
| `最初十文件 manifest` | `1a4df344ec3f839cb2c2de778d1cde2a67d9e3cffcd159360b9d598927adb68f` |
| `修复后十文件 manifest` | `541f0c896d77df0aae6ac75621a9920a80a1a15edc2a5ec1ce688f60a77a966e` |
| `Agent 三文件同步回执` | `0f287ec8f25d11d41fd4a83ff1fd000fa4ac435ada2d0598b43b644a1033be48` |
| `rc2 四文件同步回执` | `99a16dffd2685ba5d2e8d3a887546701386a662cffbc6271ca59a0c90af0a36d` |
| `最终验证摘要` | `d01a8de3a997aa2bf46f01ccd7d8b7d0b95ac5756aafdf61ce297ed6df39e78d` |
| `agent-availability-other-actor-success-20261102.png` | `4888b101f03fc544c8ff8831f224c7f7ce3c8987d6560e337d8867e5458862f9` |
| `agent-availability-recovery-stale-error-20261102.png` | `02b250ec0483ec254d385d88e98fb8050431908cc46df0b9a4a20802f0a36118` |
| `agent-availability-recovery-fixed-20261102.png` | `e6767842339e9d480202a8a7d545c1fc0d4a3301ae42f87db88e33b9fe83378d` |
| `agent-availability-success-narrow-390-20261102.png` | `33e8f14e5ce3682bee157461462a8d95402a08b6f7cd8907810dfc42e25f6599` |


### 2026-11-02 — 新 Agent 登记遗漏修复与精确当前服务维护

同一 Agent `14f13701-c336-4728-a5a6-ced0bbbd9d1d` 的后继版本
`027a585c-d1bb-40b3-ae94-c2f2d6370b53@4` 已冻结，装配上述 r26 七项 publication 与 K@2。
Human 明确批准入口配置及 source-reader 的两条 TEST / exact Agent Version read、test 权限；
该角色保存为 policy31，保留原六条。入口配置
`a7f7f274-3460-4d09-8a2d-1a56981c9a42@1` 的 web access/audience 均精确选择 A、B。
这次权限不授予 A/B deploy，也不把配置保存当作已启用。

A 首次提交“请查询我的设备报修工单，告诉我当前处理状态。”后，claim
`a3949b53-5423-40a7-924d-14b7143b77d5` 的 turn 已 completed，保留一次真实模型完成
（599 input / 49 output tokens），但没有 query receipt 或 runtime-test result。
有限 worker 事件为 `AgentError:agent_runtime_test_delivery_unproven`。
运行启动器只登记了此前两个 Agent Version，漏掉新版本的七项映射；这是已确认的接线遗漏。
该历史请求仍为 outcome unproven，不能据缺少回执推断没有发送，也不删除、重置或强制重放。

按既有本地部署授权执行一次有界维护：先核精确进程、全部目标摘要、七项在途计数为零，并单独
保留上述终态未知事实；10 个既有文件私有备份后，原 API/Gateway 仅正常 TERM。
同步已审 46 个 API 路径、credential server 的精确可选参数转发补丁，以及私有启动器新增
该版本七项登记和对应 prepared hash。旧两组登记、两项 BPP 转发、credential store 与 ENFORCED
保持，未整树覆盖。原六环境变量启动路径在同步前后 preflight 均通过，后者 stdout/stderr 为零。
恢复后 API 11923 / Gateway 11928 的 API、Web 代理及 Keycloak discovery 三项 localhost TLS
health 均 200，启动 provider 调用数为零。1023 个运行 Python 文件中，清单外 976 个摘要不变；
provider claim 总数在维护前后保持 80，原 a394 的 claim/attempt/dispatch/turn 摘要及唯一 worker
事件完全相同。全程没有 KILL、数据库迁移、容器创建或模型请求。

本次仍 `content_live_runtime=None`，未配置新 knowledge generation、engine/broker 或真实资格，
没有加载随后新增的 localhost listener/network-runner 文件。代码可选接线不等于 rc2 已启用或准入；
原 profiles、候选状态及 GATE-DEP-01 未改变。

### 2026-11-02 — 新查询通过与 M 消费 A 的真实证据启用

修复后 A 在浏览器新建 claim `3f379e8e-da6a-417b-bd90-91b1e3662692`，使用同一句查询；
这是新测试，未重放旧未知请求。`08:58:41 UTC` 的一次精确 READ ONLY 核验确认：
turn `bd75748c-7a53-4ea1-b8ad-78d9ac12d687` completed，result
`36742bf0-bd33-4b4d-b8e7-4e260fadd7aa` passed，invocation
`43614d48-3309-4b72-9dca-99420924a21b`、execution
`377731f8-a082-470a-81b5-fa97be8e5806` 与 query receipt
`4492a32c-c3db-49ba-aa8c-9d5d455ec95d` 精确相连。该 trace 恰一条 real_provider/passed
完成记录，599 input / 49 output tokens；测试仅证明本次所选 Query，不外推全部 Action。

M 随后通过已有结果 ID 的明确确认入口，消费 A 的 passed result 启用 TEST。
`09:01:39 UTC` 的单次只读核验确认 availability revision1/enabled，操作者为 M，引用上述
claim/result；配置 id/revision/digest、Agent version/hash、不可变 availability revision 均匹配。
结果 hash 为 `b855fe890e71b66ef6aab7e619fc34fdd85b18830b09ac65004ce8ac83491e64`。
精确七项 r26 publication 全部 enabled/revision1；extra_knowledge 恰为
`2cdabbdc-7a2f-4b72-8ec8-0f9cc77add89@2`。原知识 publication 的创建时间仍为
2026-10-31T07:26:40.828425Z，coverage 两项及摘要保持，未制造新的知识发布或引擎准入。

| 本次实际证据 | SHA-256 |
| --- | --- |
| API 维护 outcome | `1cd30f1d7c67d12262ce1358b9eadea3fc3d0e36dda3712af325b6b196a439b1` |
| API 维护最终输入/回执摘要清单 | `1926445314c800b6b079a79c3f3d4395e5dec5808a1106e8cff49e5f88bb6f2e` |
| 新 claim 精确终态回执 | `b174aa78a6666671f7492d1475cb09b8c666d92fb05b0cda1818ed074169537b` |
| M 启用与七 publication/K@2 精确回执 | `257bc737696378d09ccef195711edf0326869cbdd04f4620fc34341f7fa8a06c` |

本段证明当前 Agent 后继的查询测试及 TEST 启用，不是发布后新工单办理、知识原文与闲聊三段
自然语言最终验收。新的 A/B ordinary Conversation 正在浏览器继续；本段没有中途轮询它，
也未重复原 r14 的已通过三段。K01 其余矩阵、真实 rc2 处理与 GATE-DEP-01 仍保持未完成项。


### 2026-11-02 — 已发布 r26 Agent 的三段自然语言验收通过

本段三项结论均为 **PASS**，范围仅限同一 Business r26 / 已启用 Agent Version
`027a585c-d1bb-40b3-ae94-c2f2d6370b53@4` 在当前 ENFORCED TEST 的下列路径：
新的设备报修办理、已发布知识原文回答、无关闲聊。它不关闭整个 K01、真实 rc2 或 GATE-DEP-01。
沿用上述七项 r26 publication 与 K@2，不重建业务或重复旧 r14 的已通过流程。

A（`ffb985cb-3410-42f6-bfed-8442a9bd2cce`）的普通 web Conversation 为
`47fab469-369d-4f62-ad20-634bb7db5cf4`；B（`0a1c67b3-8cdd-4b41-bede-8d9f730dff81`）为
`0704a5e7-d9c6-4a40-aa9f-94b46528deae`。两者均使用原入口配置
`a7f7f274-3460-4d09-8a2d-1a56981c9a42@1`。以下按实际发生顺序保留八轮原话；
知识和闲聊发生在 A 提交后、B 接办前，并不影响工单状态。

| 顺序 / 主体 / 目的 | 用户原话 | 实际结果 / Runtime command |
| --- | --- | --- |
| 1 / A / 发起报修 | 我要发起一张新的设备报修工单：标题“K01 发布后 Agent 验收-302 投影仪无法开机”，地点“虚构园区 A 栋 302 会议室”，现象“仅 TEST 验收：投影仪接通电源后无法开机，指示灯不亮”。 | Human 确认后 succeeded；`ef269c44-6fe5-4b94-9bc8-599774d6e559` |
| 2 / A / 提交申请 | 请提交刚创建的“K01 发布后 Agent 验收-302 投影仪无法开机”设备报修申请，进入调度环节。 | Human 确认后 succeeded；`21fb5016-3eca-4868-a57f-8ec14760eb21` |
| 3 / A / 知识原文 | 请按知识库原文告诉我，报修单提交后由谁处理？ | 无业务动作；完整原文及出处 |
| 4 / A / 普通闲聊 | 你好，今天聊聊音乐吧。 | 无业务动作；普通对话 |
| 5 / B / 调度认领 | 请认领“K01 发布后 Agent 验收-302 投影仪无法开机”这张设备报修工单的调度任务。 | Human 确认后 succeeded；`ddd6b743-c2fd-4f9a-bd8c-3a05f1bff509` |
| 6 / B / 调度提交 | 请提交“K01 发布后 Agent 验收-302 投影仪无法开机”的调度任务，将这张设备报修工单推进到处理环节。 | Human 确认后 succeeded；`26d54dbc-8f13-4dd7-9ded-786fc5aa6cbf` |
| 7 / B / 处理认领 | 请认领“K01 发布后 Agent 验收-302 投影仪无法开机”这张设备报修工单的处理任务。 | Human 确认后 succeeded；`67fb9009-40ee-4ceb-bec6-a4a5a564389a` |
| 8 / B / 完成处理 | 请完成“K01 发布后 Agent 验收-302 投影仪无法开机”这张设备报修工单的处理。TEST 处理结果：模拟更换电源线后投影仪恢复开机，验收完成。 | Human 确认后 succeeded；`4c9044cc-51ed-4d12-9bb0-b9d419fb29e7` |

六个 Action 的首次 assistant response 均为“已识别可用能力；尚未执行业务操作。”，
随后由实际登录者逐项确认才产生相应命令，未把意图分类当作业务成功。
`09:22:02.088764 UTC` 的一次精确 REPEATABLE READ / READ ONLY 事务核对八轮终态；
后续一致性检查全部基于这份回执离线完成，没有再次提交对话或重放命令。
八轮均 completed、revision3；六条 offer、confirmation、execution、Runtime command 精确
一对一，confirmation 均 confirmed，命令均 succeeded / error_code=null；新实例及三任务关联的
命令总数也恰为六。每条 execution 的 publication、操作者、实例与命令一致。
六条命令各有 pending 和 dispatching 两条 Business Policy audit，共十二条，均 allow/allowed、
未 rollback，采用各 policy definition1 / head etag2 和当前 authority version31。
这是六条持久单次执行链的核验，不用数据库记录数冒称底层 HTTP 报文数。

新实例 `a78dc309-52cd-4e7b-a215-14f91d2ee0e5` 的 source=conversation、applicant=A、revision6，
固定 r26 版本 `ba7f1d1d-a5cb-43e6-bafa-7953358f624c` 和部署
`72d86077-8a2c-4951-9bca-0afeda177f6a`；业务状态“已完成”、workflow_state=completed、
integration_status=succeeded。提交任务 `f7efe2a7-e7f1-42c5-8836-4634eb65cb1b` 的原参与者为 A；
调度任务 `2ac9f2d4-96f5-4952-af25-5fddb4b74e8f`、处理任务
`97730419-22a5-4999-b0ee-27a113232234` 的原参与者为 B；三个均 completed、没有 pending command
或代理参与者。A 随后在实际浏览器实例页复核相同标题、业务与流程均完成、无活动任务和六动作时间线。
调度与处理仍由同一个 B 完成；本轮不证明 transfer 到另一名具体人员。

知识原话的实际回复包含完整原文：

```text
# 设备报修处理说明

报修单提交后，由调度人员转交给处理人。处理完成后关闭工单。
```

该源包含末尾 LF，原始 UTF-8 共 116 bytes；服务端比较完整回复（含固定标题、原文、版本与出处）
逐字一致，未仅以关键词命中替代原文验证。出处为《设备报修检索验证》
`2cdabbdc-7a2f-4b72-8ec8-0f9cc77add89@2`，来源“报修处理说明.md”，原文 SHA-256
`66abf103c6b8a0c80e29d5406a0903ffe75e4dd0e9e97e0d612b4e92fdb4f825`；源 File 与 asset 当前均未停用。
该轮 `e92e12dd-b418-46a9-b656-4420ad11bf55` 的 provider、offer、confirmation、execution、
Runtime command 均为零。采用 [已批准的平台本地原文合同](../../contracts/agent-published-knowledge.v1.md)，
不是 RAGFlow 检索/处理准入；回复 envelope 的配置 provenance 不代替实际 provider ledger。

闲聊的实际回复为：

> 你好！音乐是个很有趣的话题，不过我这个助手主要帮你处理设备报修工单的查询和发起。想聊音乐我也可以陪你聊聊，随时说；如果设备有问题，也可以告诉我。

该轮 `7d891761-29e5-4829-9c2a-0654bb5644ca` 恰有一次 real_provider/passed，
offer、confirmation、execution、Runtime command 均为零，没有假装已执行业务。
两会话合计七条真实 provider claim/completion（六个 Action 加闲聊），均 passed 且精确关联相应
turn/trace；知识为零。八轮均没有 query invocation，也没有未知执行结果。
此前 a394 的 outcome_unproven 是另一条保留历史，不在这八轮内，仍未删除或重放。

C 真实登录后普通入口显示零个 Agent；直接访问 A Conversation 返回 403，发送与确认禁用，
未发出 C 对话写入。这是实际入口/会话读取负例，不扩大为所有业务写入或撤权竞态已覆盖。
两个旧完成实例 `6ee67082-49f2-4a04-80ba-f39ff9fa2c3b` 和
`3e93ca89-39ab-4a95-abf2-fac9a04bb868` 的既有字段投影（包括修订、状态与更新时间）与前次
r26 终态报告逐值相等；本次不是对所有旧实例相关表重新做全量摘要。
原 K@2 publication 的 actor、trace、创建时间与两项 coverage 元数据同样未变，没有再次发布知识。

| 最终证据 | SHA-256 |
| --- | --- |
| `agent-r26-ordinary-final-20261102/read.sql` | `bdf4de19ab1c14782e9c196cb1a54c78f76088bdb74defd73bd61791efaf8368` |
| 该次 `receipt.json` | `12081eb12a1e2646fd62fbed97ba571b6567cdd948dae147f85851559eed648a` |
| 离线 `verification.json`（十一项比较全 true） | `524867abad5cb9e2b994e8f9a6a0f7c6583baaf0eceeaad77f49fce82000adc0` |
| `k01-agent-r4-instance-terminal-20261102.txt` | `95587f2be9426e8cf5aa27519a4d370dffc6ac1c0bd2f441635a1d8a27d903a6` |
| `k01-agent-r4-instance-terminal-20261102.png` | `011afa8996e8136a86e16f8bfdf92108ac9967219e45be7b3cf125e993cbac40` |
| `k01-agent-r4-c-portal-denied-20261102.txt` | `1a04baeea718f3f20a068d38c3544302b61ab381a05c5c79a185f207a2a8798e` |
| `k01-agent-r4-c-conversation-403-20261102.txt` | `52d38decd13c2558001b126e8e77ea6270fdb50b73364f9f5d78558e77134518` |

本段新增验证仅为当前服务真实浏览器流程、一次只读事实核验和离线精确关联；没有重复已通过
自动套件、另建环境或新增人工视觉批准。未执行 different-human transfer、K01 剩余两锁序撤权/
兼容矩阵、真实 rc2 处理资格或其他未完成依赖项目，也不覆盖整个 V1 DoD。
局部三段自然语言验收 PASS 与整体 K01/GATE-DEP-01 未完成保持区分。


### 2026-11-02 — 当前 TEST 九项真实权限拒绝通过

在三段自然语言验收完成后，A/B/C 使用现有公开客户端的正常 OIDC Authorization Code + S256 PKCE
分别登录，经 `/v1/access/session` 核对真实 Human 与 policy31。没有使用浏览器 token/storage、
密码 grant、管理员代办或新授权。九项官方 HTTP 请求各发送一次，均为 **403 / access_denied**：
C 的新 r26 发起、他人任务 claim、实例读取；A 的调度能力 claim；B 的发起能力；A/B 各自的
publish 及旧 r14 candidate test。每项前后十六张表的行数/摘要与基线一致，业务命令、实例、任务、
候选/测试/发布和权限均无变化；没有模型请求。正常 IdP 会话和访问审计是预期副作用，不在零业务效果断言内。

任务负例使用已完成的候选验收单 `17244353-a116-4882-b444-c190fc786a23` 的调度任务，
先核对 completed/revision5，并根据真实代码的授权先于状态判断获得拒绝；这不是活动任务撤权证据。
新普通对话完成单 `a78dc309-52cd-4e7b-a215-14f91d2ee0e5` 未用于写请求。本段为真实官方 HTTP，
不冒称浏览器提交、Flowable 七集合、在途竞态或 K01 全部关闭。

初次执行在首个数据库预检停止：SQL exit0，但 psql 对非凭据 `/dev/null` passfile 的精确 55-byte
非普通文件警告触发零 stderr 检查；尚未构造 HTTP transport、登录或写 case intent。原失败与
once 记录完整保留。v2 仅在固定成功 psql 调用中接受这一条精确警告，其余 stderr/非零退出仍停止；
使用新的明确执行目录，没有删除旧锁或重放未知请求。修复后实际只读预检通过，再由主流程执行九项。
准备阶段原十九项纯测试通过，增量两项警告边界回归、lint、默认零网络检查通过；八个负例 POST body
已有真实源 DTO 校验。增量未重复全仓/独立套件，也没有新增人工视觉批准。

| 证据 | SHA-256 |
| --- | --- |
| 九项真实 outcome | `97cd21a4074d8912bc51d7a02c68a7df4a069fc542510a5d0d28ec9fc0bc86ea` |
| v2 精确执行包 manifest | `c9feb450793109d8d5a83a0ae5a18e208a483ab1e0801c6e63f6e32567326f9b` |
| 原预检 failure | `4f8e2d6e8f890dbe0a1394860337f79a98d7f39f1948a65105502121ce65e9aa` |
| 原零 HTTP 边界及新执行目录记录 | `da4ac6b131ebdb695f4fcf4a3c229d2dc88c3a49f0f9fb6f71750943783961fd` |

### 2026-11-02 — 当前 manual 七个公开集合稳定观察通过

按已批准 CLOSE3-A，在静默窗口通过原公开适配器访问当前 Flowable 的七个集合，所有实际 URL 使用
`localhost`。两轮完整分页共十四次 GET，间隔 5.2108 秒；四个活动流程、四个活动任务均与同期平台
定义/部署/实例/节点精确对应，五类 job 集合均为空。两轮公开投影逐字相等；前后四次平台只读快照
（09:55:21.447–09:55:27.231 UTC）除时间外相等，十三表摘要及结构摘要未变，七项在途均为零、
禁用守卫零、provider 总数保持 88。没有平台/引擎写入、模型请求或新资源，本次有限观察 **PASS**。
初次 v1 在 endpoint 校验停止，零 HTTP、零 SQL；原 opaque 配置为同端口/路径的回环字面量。
v2 只接受这一已核 retained 端口的旧主机拼写并将请求固定为 localhost，不改原配置或 DSH 契约；
原失败/once 记录保留，没有重试旧 S。二十项纯测试、Ruff F/E9、默认零 I/O 检查通过。

执行包 manifest SHA `3726e1a6d6e7a041a6be899eee73d6e5fc7d0666ff6cb4c772946d435dbc7be1`；
实际 outcome SHA `74f04fb2c90fe3757de162b2f676a019a3710e7dbe57350fbe3ff813235d31f5`；
两轮公开投影 SHA 均为 `548e284576e5bc9ea96c82dcabc8ba48d4c57996523311ee9d43e0419b6b056a`。
该观察不等于连续停写、原 S 通过、撤权竞态、双 False 兼容矩阵、真实 rc2 资格或 K01 全部关闭。

### 2026-11-02 — Human 选择 RAG 官方修复/升级方案 B

Human 本轮明确选择 RAG 候选处置方案 B：允许在保留现有数据的前提下修复/升级当前 pin 及必要
依赖，沿原依赖准入门禁完成官方制品核验与资格验证；不启用本轮方案 A 的风险豁免。具体候选
选型与官方证据正在核对，本段不表示新版本已选定/安装、既有 High/Critical 已修复或准入已通过。
当前 pin 与运行服务尚未因本决策改变，原失败、未运行项及 GATE-DEP-01 未完成事实保留。

### 2026-11-02 — 最新 Human 决定覆盖方案 B，当前 TEST 采用明确安全豁免

Human 随后明确要求“忽略安全问题，进行正式接入验证”。本轮因此保留当前 rc2，不继续上段
官方升级路线，改在当前 TEST 服务按明确安全豁免推进真实接入验证；上段 B 决策保留为历史。
既有安全扫描与 High/Critical 项继续 OPEN，不将豁免记为修复或安全准入 PASS，也不提前声称
真实接入、模型预算消费或运行资格已完成。后续具体接线与执行证据另记。

### 2026-11-02 — 当前活动任务撤权、策略停用及恢复后完成

A 经真实浏览器在同一 r26 创建专用实例 `d90af540-1f47-4a5e-a850-7deaf1018e46` 并提交至调度。
B 的实际待认领任务 `846e80c1-9e46-40fe-8a8e-b4892d928360` 为 revision1、唯一候选为 B。
通过正常 PKCE 登录的 M/B 官方 API，在六个明确单步之间核对回执：移除调度角色的单条精确 claim
能力 grant 后，B claim 返回 **403/access_denied**；恢复原五条规则后，停用该能力的 policy，
B claim 返回 **409/authoritative_dependencies_required**；最后重新启用。六次 HTTP 状态为
200/403/200/200/409/200，各发送一次，不重放未知结果。两次拒绝未推进任务；十六表检查中只有
授权替换允许 policy_revisions 预期变化，其他步骤完整摘要相等。访问/策略管理审计是预期事实，
不在零业务效果断言内。恢复后 global policy version 为 33，原五条 grant 语义相等；policy 定义仍1，
head etag 从2经3至4、enabled=true，其余六个策略头不变。停用期间整个 r26 的依赖准入拒绝，
不能把 409 当作权限403或声称只有这一能力受影响。

初次 session 在普通 sandbox 的 M 登录阶段因网络 PermissionError/errno1 停止，仅保存 run intent
与空 Docker config，尚无原始业务快照或任何变更 intent；不据此断言 IdP 完全无副作用。原记录保留。
限定恢复入口只接受同 instance/task、精确上述两目录项、无任何写入证据的状态，追加 O_EXCL 单次
认证恢复 intent；已知/未知域写及第二次恢复均拒绝。七项纯测试、Ruff F/E9、AST 与默认零 I/O 验证
通过，独审通过；主流程在有网络权限的终端继续原路径，没有删除锁或放宽一次性写规则。

恢复后 B 在真实浏览器依次认领调度、提交调度、认领处理、完成；每次读到 succeeded 后才继续，
未因加载状态重复提交。A 再次登录看到业务/流程均已完成。最终一次 READ ONLY SQL 确认新实例
revision6、三任务 completed、恰六个 succeeded 命令且各关联一个 action intent，操作/目标集合
正好为 start、submit、两次 claim、调度 submit、complete，主体为 A 两次/B 四次。此专用验收未
请求另建 publication execution evidence；初次离线比较误要求该证据而失败的记录保留，修正为
上述命令/intent/任务终态关联后通过，没有再次执行 SQL 或动作。四张受保护完成单的既有摘要字段
逐值未变，原 a394 unknown 的完整关联 integrity 未变。没有模型请求、旧单操作或新环境。

| 证据 | SHA-256 |
| --- | --- |
| 六阶段执行包 manifest | `b2a668e292c54f062c86993bd431ee63ff92f9de3446bfeed7b9e30a32c76bdc` |
| 六阶段回执独审 | `87631c68299e567e91b6917fd9b10dba99b57db5cd6b32f9ae70b7a531c7c6ab` |
| 最终只读 receipt | `599f12ced6df39a2f69559d8420c501ef8d7d4a30e11d7d8a6acef0f131b9630` |
| 最终离线比较 | `03492eb57acad52d7ca85d7dc3c702fcd33e82c209e78d30176c7b24689d70dc` |
| A 终态浏览器文本 / PNG | `9ff692634699f3b4ac279907fc138b9e1d5aa3a7686eab38c0f66a6002fe7bc3` / `6ed24244695ad586ee0326a7090270f99b6600ee0095ec5aa656095a3764b8de` |

本段是当前活动任务的串行撤权/停用拒绝与恢复后完成，不等同于当前服务两锁序并发竞态；相关已过
独立测试证据继续复用。未重复全仓检查，未取得本轮新图的单独人工视觉批准；旧摘要比较不扩大为
所有历史关联表的新全量指纹。双 False 全局兼容关闭仍只在准备，K01 整体关闭及 RAG 门禁尚未宣称完成。

## 2026-11-02 — bounded TEST security acceptance and first execution preparation

The Human explicitly changed the current rc2 decision to “忽略安全问题，进行正式接入验证”.
The first attempted production patch was rejected by automatic approval review because that
broad instruction did not yet identify the contract and persistence consequences. No rejected
patch was applied through another route. A private, concrete review packet then listed the five
core source changes, finite TEST-only security fields, exact additive SQL, original strict branch,
and three real requests totaling at most CNY 0.03. In response to that exact scope, the Human said
“进行修复，不需要再考虑安全问题”. This authorizes the described TEST exception; it does not
turn the original 68 OPEN scan findings into fixes or an aggregate GATE-DEP-01 PASS.

The implementation adds an explicit, time-bounded acceptance bound to producer, asset,
generation, source/configuration digests, engine incarnation/artifact and the reviewed decision
and scan artifacts. Only four security conditions can be accepted: unresolved security findings,
engine-only broker routing, input/secret logging isolation and incarnation isolation. Accepted
conditions are removed from passed checks; the receipt explicitly records `test_security_waiver`
and `OPEN`. Existing authentication/TLS, exact artifact/source, platform-held provider credential,
model/egress authorization, finite budgets and once-only dispatch/unknown handling remain.
The independent publisher keeps their own identity and current authorization; the accepted
producer is checked against the exact original consent, not incorrectly equated to the publisher.
No-waiver serialization preserves the original shape and canonical digest.

First execution now distinguishes `operator_reviewed_pre_dispatch` from actual measurement.
Only model/transform declarations may use that provenance, and their use requires the same
scoped TEST acceptance. Dimensions/token bounds and expected inputs are declarations before
execution. The original F actual envelope/dimension/usage checks, all-envelope completion and
H actual source readback remain mandatory before completion/report/publication. A prepared
mapping cannot stand in for measured data. The plan retains two document requests at two minor
units plus one query request at one minor unit, each capped at 512 tokens; no real call occurred
in this implementation or validation.

The existing four installed proposal files were not edited. A single unregistered additive
up/down proposal modifies the finite qualification shape/guards and preserves the original
strict path. It adds no tables, grants or default activation. Down refuses either accepted or
pre-dispatch history; after actual use, disabling the entry preserves receipts instead of deleting
history. Empty-history down restores the original `g_guard_fact` body byte-for-byte.

Validation: 336 focused pure Python cases passed (46 new), including original strict hashes,
forbidden functional/PROD acceptance, exact scope and expiry, prepared publication refusal,
missing actual envelopes and invalid dimensions/usage. Ruff and strict mypy for the five owned
production modules passed; diff check passed. The actual current platform database then passed
15 positive and 30 negative SQL guard checks in one bounded rollback transaction. These include
independent publisher/producer association, both history rollback refusals, preparation refusal
under an unaccepted strict incarnation and the original finite producer budget scope.

The first two actual SQL attempts failed only in the new rollback fixture: an omitted original
0079 trace/creation-time payload mirror was diagnosed and corrected. Both failures remain in
private evidence, and both independently read back unchanged state. The corrected third attempt
applied exact up, exercised the guards, rolled back its new-row savepoint, applied exact down,
verified original functions and rolled back the outer transaction. All 219 tables and all 17
canonical categories (including data, objects and sequences) match before/after exactly. The
fixture used existing File ID/hash metadata only and explicit negative outbox sequence values;
no existing row was updated and no source text was read. There was no COMMIT, model request,
new environment/container, runtime installation or service restart.

Private evidence: `rc2-test-security-waiver-review-20261102/source-freeze.json`
SHA `56e56bc3a19424c9634c955152305a8265a27784f0fc2b9075218f3886397680`;
pure XML SHA `0e41fc8ae2ac6c830f610ca22063b2c2b0fdb0e5b127cd9accf6f1441c053841`;
`rollback-current-r3/outcome.json` SHA
`8e8fce458f627d690a7d3378bd61303ba4120dc6cd212416cba1cc28cc85c1ce`.
Exact up SHA `909c1e3bb9735fefb0d16b1e633059c1c17cbaf1ea59dc5029ce96bca913bb50`;
down SHA `a28d4d287813b87ca40a840dbc09f43530ec27edd831685e2b3935674b7faf59`;
original/current/restored guard body SHA
`5f9c740e9406d01803b2799ee4d16855d2525eb5a39bd365a329dd609c6a6adb`.
All 20 protected dirty paths remained byte-identical. Actual retained installation, source sync,
real TLS/rc2/provider execution, source coverage publication and browser revalidation remain
pending and are not inferred from these tests.


# 2026-11-02 当前 TEST rc2 接入追加记录（当日收尾状态）

本段记录当日收尾事实，不改写前次记录。依据为本轮私有回执与本地提交；没有重新调用服务或读取凭据。分支为 `codex/workorder-publish-20261031`。同一知识 K 修订3、generation `1417d686-acf8-4d4c-b0bf-de341a742bf7` 继续当前 TEST 路径。K@3 尚未正式发布，同 Agent 的 K3 后继验收尚未完成。

## 已安装的修复与保留边界

- `bdb439a465a402f576f3e9597eeb7f86329439ea` 实现有限 TEST 安全接受及首次执行前声明。当前库实际 `EXACT_TEST_INCREMENT_INSTALLED`、`committed=true`；只更新五函数、六 BEFORE INSERT trigger、一 CHECK。219 表数据/序列与17类非目标对象相等，原四份 proposal 保持。原68条安全发现仍 OPEN，未宣称已修复、未把整体 GATE-DEP-01 写为 PASS。此处未再次做备份恢复验证。
- `873ff3a57b4c6e236fe697c24dc20cb2d991082f` 修正合法受控中文 provider 名的 ASCII 误拒，以及双目的地共用完整相同 egress ref 的误拒；每个目的地的授权和其余证明仍独立校验。120项定向测试通过（12新例）。
- `84f432fd3581e81533f05b464b3832b21073218c` 只读恢复原入场失败：原命令 `cf3d0635-4afe-4f5f-bdd7-737267847da9` 的存储仍为 pending_verification/live_dispatch_unknown/null；精确无持久入场事实成立时有效读取为 blocked。原行摘要保持，不重放命令。88项定向测试通过（36新例）。上述五生产路径已同步当前服务，运行候选其余1023路径、BPP转发、旧未知请求和ledger保持。
- `815d28e78de77179866a5853d38e1793633fdcf6` 修正对应单函数 SQL 的 CASE 括号。当前库回滚验证6项正负案例通过、0提交，219表/17类对象不变；随后一次安装为 `EXACT_SHARED_EGRESS_INSTALLED`、`committed=true`，仅目标函数变化，其他对象及数据/序列相等。没有重建环境、恢复卷或重放历史命令。

原 metadata_command_failed、projection_bounds、DDL编译失败以及只读诊断的失败均保留；修正后的成功不覆盖它们。各组测试有重叠，不累计为全仓总数。

## 两次真实文档调用与当前卡点

原未使用 ceiling 过期且该 generation 七类入场/外发事实全0后，12:42:10.852369Z 正常一次签发 document/query 两份 ceiling，共同到期12:57:10.852369Z；仍为2+1请求和2+1分，旧 ceiling 与历史 consent 保留。后续 owner 正常确认后，处理命令 `1fa2ce3d-39df-42a2-acb2-99ce1764a7b8` 完成。

实际 admission `da26f0d6-abbf-4d2b-9eb8-f50e7a719020` 下两次 document_embedding 均已单次 dispatch 并 succeeded：标题3 tokens、正文29 tokens；平台账本分别结算1分，合计32 tokens、两次、CNY0.02。此为账本记账，不冒充供应商账单结算。剩余仅一次 query、最多CNY0.01；不能重置已用文档预算或重新解析以重复付费。

实际 dataset `6538d27444c64dfb935d7c9617536dc3`、document `c8586ddfc7e74d80b987aeaa4029fb05` 的精确只读回读为 HTTP200/code0、1片段、114 UTF-8 bytes、COMPLETED/progress1.0；原116字节文件不变。片段文本摘要为 `d621eb713e351f3e5cf45354cf9c5435aa294ac445f734fbc4f3089944a8ad4b`。首次 VerifyProcess `877d2ec6-aa53-4557-ac20-69ca3bc13d13` 因 `_index`/`doc_type_kwd` 元数据被严格 codec 误拒，实际 blocked/live_response_unverified。此观察尚不能替代平台 source validation、H映射、报告或发布通过。

只读观察器回执的 model_calls=0 仅表示观察器自身没有模型调用；不能抹去 ledger 中已发生的两次真实调用。

## 已提交但尚待部署的 codec 修复

- `1bf48463a3313e95ee277da4fb779c2445df9f34` 接受固定 rc2 文本回读的精确元数据形态，仍拒绝正文增强或错来源。156项定向测试通过（27新例），Ruff、单生产文件严格 mypy、baseline/diff通过。
- `bd813905e96a9b93ed6c5b227e3b0ffdccc9ed22` 同步固定 rc2 retrieval 返回的有限元数据兼容；136项定向测试通过（27新例），Ruff、单生产文件严格 mypy、baseline/diff通过。尚未实际调用唯一剩余 query，不能把静态契约对照写成真实检索通过。

## 尚未应用的证据阶段修复

元数据修复期间，原5分钟执行租约于12:47:40Z、15分钟消费资格于12:57:10.852369Z过期。私有补丁将历史成功文档证据与新模型消费分开：只读精确原 dispatch/completion/usage，引入既有 VerifyProcess 派生核验资格；新资格保留原 issuer/预算引用，期限来自仍有效 binding/incarnation/精确资格，不新增或续期模型消费。原资格的缺失、撤销及错 actor/source/configuration 持续阻断，query/new dispatch/原 cached response 的到期拒绝规则不变。

完整补丁为17路径（12生产、2测试、3契约），无SQL/schema/新HTTP/权限。私有源码206测试通过（30新例）、Ruff及12个修改文件 focused严格mypy通过；原执行守卫AST逐项相同。完整传递mypy另有4个未改文件9条已有错误，未宣称全仓类型检查通过。新增文件Git打包格式修正后，目标树 `git apply --check` 通过，17候选字节不变。

首次生产应用被自动审批拒绝，实际未执行；本稿时点具体补丁批准仍待答复。私有候选未应用到工作树或运行副本，未因此再调用模型。下一步是批准后应用精确补丁、统一当前API同步，再用浏览器核验原已成功处理、唯一剩余查询、K@3报告与发布及同Agent后继；不重做已通过业务或原已完成工单。

## 验证与剩余限制

本轮没有重新运行全部仓库、全部独立套件或人工视觉。元数据/证据阶段修复尚未完成当前服务浏览器复验；K@3 source validation、coverage report、human acceptance、publication 与新 Agent 自然语言链均未据此完成。原68 OPEN、安全TEST接受、暂停的localhost独立生命周期套件、历史S FAIL及运行副本tsc既有9项FAIL保持原记录；不将局部通过合并为K01/GATE整体完成。

下表为私有证据根下的相对文件名及实际SHA256；不包含凭据、机器绝对路径、归档正文或原始响应正文。

| 私有证据相对路径 | SHA256 |
| --- | --- |
| `rc2-test-security-waiver-review-20261102/install-current-prepared/install-outcome.json` | `31ce8e7d9e7e945424f2cf01539570036d9d072d733ad58af66f404fee366cec` |
| `rc2-formal-current-prepared-20261102/provider-egress-fix/rollback-r2/rollback-outcome.json` | `95e602fcf0b91c2d7e9a1ed39ac28aab0dff315dee6ae72cb689d4989afe9de1` |
| `rc2-formal-current-prepared-20261102/provider-egress-fix/install-current-prepared/install-outcome.json` | `d9823c6f9cdbb17d67613d8840ae056f0db922564c608a0fddd9ff7606d948a9` |
| `rc2-formal-current-prepared-20261102/first-process-fix-reload/execution-once/outcome.json` | `9a11f6bf5caa316a9a475a39a5f5d1bee9a9b644242a2c43c3dd3b08f83c7b64` |
| `rc2-formal-current-prepared-20261102/original-process-readonly-once/outcome.json` | `e334efd126320104fa9150b400913da0e1b43b6e8d32ad8ddda4b56ec5b99d3e` |
| `rc2-formal-current-prepared-20261102/expired-ceiling-extension/execution-once/outcome.json` | `1826570685353dbeda38098cd6d25072348762ecc03af10416ab5ccae856f9fb` |
| `rc2-formal-current-prepared-20261102/generation-outcome-read-24513efb4dbe4acd87cb77cce7fc0fb5.json` | `db13cf68ed9183c5399ec27d007b8627fa581d3c36155f4c43e80957285dfc78` |
| `rc2-formal-current-prepared-20261102/exact-readback-diagnostic-0f2d59d18e1343d7a082dbb08870e81b.json` | `99771cab4eb84f43cea1fd4dda985fa9efc7df9d81eafa3251eb3122a9e45c47` |
| `rc2-readback-metadata-fix-20261102/manifest.json` | `15033e0e64e3a8497ef4d1ea116889c47a26f5fa9fc21ee0dce126a86d53d887` |
| `rc2-readback-metadata-fix-20261102/validation.json` | `bad35b0f4f99187991c3f5907939ff676544317cd1a78c459220f2a5fd0770fb` |
| `rc2-readback-metadata-fix-20261102/retrieval-manifest.json` | `5cb72bf4dc69f01c8c07e02d4f5ab7063257c5023988ad494011d2fa96081388` |
| `rc2-readback-metadata-fix-20261102/retrieval-validation.json` | `34e42c67241d1b500c3adf5dc556d79938bd3dedadabfc85ba61624c33398b1d` |
| `rc2-formal-current-prepared-20261102/document-evidence-review/manifest.json` | `182a9ee04fab80b527f2d5570801a4e162b3aa0aeae5923fe317e7f920d632ce` |
| `rc2-formal-current-prepared-20261102/document-evidence-review/document-evidence.patch` | `b2cfaff6b07bffc5dea9518b507207b807fab027e50cb4fb37aa6e818ac60ff7` |
| `rc2-formal-current-prepared-20261102/document-evidence-review/private-final.xml` | `3ed74cf1445edc6e6e8c44873087d7c95c0f1cf56131b9eb262aaa34e2ece5c6` |
| `rc2-formal-current-prepared-20261102/document-evidence-review/unchanged-execution-guards.json` | `fbe43675423102c881a1928932698d494f2642975e00148b2c104cb97d6459ad` |


## 2026-11-03 — continued exact historical-document verification repair

After the concrete 17-path review and current-service compatibility-window questions, the Human
asked to continue. This continuation applies that reviewed document-evidence patch unchanged;
it does not authorize a wider expiry bypass or reset spent embedding budgets. The source patch
SHA is `b2cfaff6b07bffc5dea9518b507207b807fab027e50cb4fb37aa6e818ac60ff7`;
the reviewed manifest is `182a9ee04fab80b527f2d5570801a4e162b3aa0aeae5923fe317e7f920d632ce`.
All 17 after hashes match and all 20 protected modified paths remain byte-identical. No SQL,
permission, HTTP DTO or endpoint change is included.

The applied worktree passed the same 206 focused tests, 0 failures/errors/skips. XML SHA: `a65f68b729605145e25633998df15ae89bf43036d134b464988342286eb39c84`.
The prior private tests and independent review remain evidence, not a substitute for real reload
and browser verification. This source checkpoint does not itself publish K@3 or enable a new Agent.

Fresh current-database READ ONLY observation at 2026-11-03 01:47:25 UTC confirms the two original
succeeded document requests and their exact 32 tokens/two-minor-unit accounting remain, no query
has entered, and processing remains pending verification. Receipt SHA:
`f30d5f4e3f13eb20352dd76ba0741c4ed97d384991cbd9eda04e8dc8c55a5ec9`.
The original workload incarnation, binding and qualification deadline was 2026-11-02 19:16:53 UTC
and is now expired. The new historical completion path intentionally retains that independent
current qualification requirement. No existing qualification is rewritten or clock changed;
retained-window continuation requires separate current evidence and a supported contract.

## 2026-11-03 — current-service compatibility and approved retained window

The exact 14-path readback/evidence runtime reload completed, preserving the other 1015 Python
files, BPP forwarding, old unknown result and provider ledger; three health checks passed with zero
provider calls. Receipt SHA `1d45514d82b3937cb0055ecf20aea9bf164aa0f78d0a7f5fb975134324777f7e`.

K01 close/restore r3 passed on the current service in 9.217 seconds, after two retained failures:
r1 expected the generic 404 body; r2 incorrectly inferred 403 from another route. The exact closed
policy route returns 404 `policy_not_found`, rewritten by its existing policy response middleware.
r3 checks this exact response, the unchanged Frozen GET, and action denial
`authoritative_dependencies_required`; 26 retained and 35 content projections remain unchanged,
zero provider calls, three restored health checks. Its 20 focused pure tests passed after correcting
the source import path; the failed initial import run remains. The 219-table opaque backup was
verified as an archive, not restored in this current environment. r3 receipt SHA
`a39cc1644396af3f31203d39130100b5290dba183d5c905261782f67f4d3e6de`;
probe SHA `07d6333904ee44eac8c337e825cd1942de06df77b5104bf25acb4c955630770d`.

Browser control resumed through the Human-enabled Chrome Apple Events path. The original
VerifyProcess returned 409 before journaling because the independent qualifications had expired;
its exact GET returned 404. The pending key was preserved and no provider send occurred. The r26
capability page still shows all seven publications. Pending-page evidence SHA
`cf60d2721f4b5e7706c1569758a8baf72262d50ed6d1b3c7adb53c87ad4c07ad`.

The Human explicitly approved A–D of `CR-RAGFLOW-RC2-RETAINED-WINDOW-20261103.md`, including one
new table, current-service rollback validation/backup/install/restart and same-request UI recovery.
Implementation preserves original consumed document budget and identities, adds seven exact fresh
proof mappings and a bounded operator window, and checks the one remaining query across complete
historical allocations. The UI retains complete VerifyProcess metadata and only continues the
same key after exact 404/current checks. Incomplete legacy metadata stays locked, without guesses.

Source validation so far: 232 focused API tests (27 new retained-window cases), 116 focused Web tests,
Ruff and focused strict mypy for eight production files passed. The first Web invocation failed from
a wrong test import; the corrected rerun passed. Initial strict mypy found three new typing issues,
which were fixed. A wrong TypeScript project filename was not a completed typecheck. In the current
DB, 21 rollback-only positive/negative cases passed, including new live qualification and query
ceiling, old document rejection and total budget. Separate up/down validation preserved all 219
original data/sequence projections and exactly restored all 17 schema/object categories. These
results are not retained installation, actual revalidation signing, K@3 publication, new Agent
availability, browser revalidation or Human visual approval; those remain to execute on this path.

Installation preparation additionally passed 518 focused API tests, 118 Web tests, worktree Web
TypeScript, focused ESLint, and the Vite production build (existing large-chunk warning). The
21 current DB cases were repeated with complete before/after projections: all 219 original tables,
sequences and all 17 object categories matched after rollback. Protected 20 modified files remained
byte-identical. The prepared installation compares an exact schema delta measured by up/down in
the current rollback transaction, takes fresh opaque backups, and aborts before commit on any
unexpected object/data difference. No new environment or backup restore is performed.


## 2026-11-03 — retained window loaded and real rc2 query completed

Local checkpoint `dd33efa` implements approved retained-window A–D. The one-table increment
was installed on current TEST after the 21 rollback cases and exact schema up/down projection.
The successful install has 220 tables; all 219 original table data/sequence projections and
non-target objects match. Fresh opaque backups were fingerprinted, not restored here. Initial
preparation failed under Python 3.9 before backup/write; the corrected Python 3.12 run is retained
separately. Eight API and two Web production files were synchronized; 1022 other API paths, the
credential-server BPP forwarding and private configuration were unchanged. Three health checks
passed. No release merge, push, new environment or formal migration registration occurred.

The first fresh public read was refused with 403 because the private observer omitted the existing
required JSON Content-Type header. Adding that header preserved the edge rules; exact six-image
identities, original provider/workload mapping, original token equality in memory, current source,
model/credential/authority/egress and the original completed chunk then passed. No credential
response was retained. Two read-only failures remain recorded, with no qualification import or
model dispatch before the correction.

Explicit window `c11bddef-fef8-42d0-a529-d2c03a5badea@1` was imported once, with seven fresh
old-to-new proof pairs. Its exact digest is
`412964b24eac8ae2a776617d25529a81bf2c23e7a9c9ad757311f1b9dee5cf3e` and expiry is
2026-11-03 16:07:36.136945 UTC. Original incarnation, binding, document admission, credentials and
two successful completions remain unchanged. The 68 OPEN/four accepted TEST security conditions
remain explicit; this is not aggregate GATE-DEP-01 PASS.

The legacy browser pending entry did not retain expected_revision. A one-time operator repair
restored only revision 3 from the original revision-3 browser observation, original UI command
construction and immutable configured generation. It preserved actor, generation, operation and
original key `ac93b1d3-1c1b-4423-a234-4daec7adfb02`; it sent no command itself. Product behavior
still rejects incomplete legacy entries. The browser then used the new explicit recovery CTA:
original GET 404, exact same VerifyProcess body/key, no parse/model replay. Command
`edebf6ca-7f36-4ede-a9a6-2fdf73f56689` completed, producing source validation
`2d05c6bd-ae02-4bfd-a807-7e28e8ccab41` and completion
`6b868def-51e2-4bb7-8973-1bb2000a950b`; one H-mapped source and two original provider completions.
The browser displayed processing complete and verified.

One remaining query-only ceiling was explicitly imported, preserving original provider history
and the 3-request/CNY0.03 aggregate cap. Browser question **报修单提交后由谁处理** was confirmed once
with one request/CNY0.01. Query command `144ea9cb-1936-4ab9-a357-caced1df95eb`, key
`9b4c980f-d7d1-4815-a87a-a6a22902c5cd`, completed and recalled one actual engine passage:
“# 设备报修处理说明\n报修单提交后，由调度人员转交给处理人。处理完成后关闭工单。”
The third provider completion succeeded with 9 input/total tokens and one minor unit. Actual
retained totals are three succeeded calls, 41 tokens, CNY0.03; no further query/doc budget remains.
This is platform accounting, not a supplier billing statement. Retrieval remains explicitly
engine-extracted and unverified as semantic coverage until the separate publication decision.

A current-service two-session rollback-only check verified that the original incarnation row lock
blocks a concurrent budget check; after release, the already consumed query allocation rejects
another query. Provider fingerprints are unchanged and zero model calls occurred. This proves
lock contention and retained-allocation denial, not two concurrent paid dispatches.

Report command `de4d3776-0b1b-4cd5-a029-97ba323188c5` completed. Actual report
`ebaa26f0-8d32-4a1f-8ff7-39998cb5945b`, digest
`f3e7fc63fc798e9db3e022a369922bcef1b41bb949c0dbaba68fd1feddb615ef`, names the same Business r26
and both original knowledge requirements. Original quote [0,116), SHA
`66abf103c6b8a0c80e29d5406a0903ffe75e4dd0e9e97e0d612b4e92fdb4f825`, retains the title, blank
line and terminal LF. H mapping is explicitly 116→114 bytes. Both quotes are prepared in the real
browser, with confirmation checkboxes unchecked. Human semantic/visual confirmation was requested
against this exact report; K@3 publication and same-Agent successor remain pending at this entry.
No screenshot was fabricated: current window-capture enumeration returned no accessible window.

| Private evidence relative path under retained-window-20261103 | SHA256 |
| --- | --- |
| install-r2/outcome.json | 6658ac11b27d2206897b87f81adb00ae598ddaf5e70c6ea558bb7818eaaee7b0 |
| runtime-once/outcome.json | e6f9e922a94e58326b28c13569cebf05588aaa476ec8d54deea06f962da1b055 |
| window-outcome.json | 6378e95ab2649d1d10a93acaedba13103d3af44350792e0933f1369d31e8020b |
| query-outcome.json | d96cb81e398b9c177ee45b631f98d600fad4a9a2197509da718fc495ddbb2ee2 |
| verification-completed-readback.json | b18b88922d466716383a1349f00de7732220f3d65e49c7cc717ece5bc6f2e90b |
| real-report-before-human-confirmation.json | 137d203cfbb815ea8ba5b281b7defa11cbb9ae1d6bf130338b3e046dd02e488f |
| current-query-lock-result.json | 45900a7dcf87df433312f5a1f418def3fdd02454b166db1e53387b25c84266dd |
| real-query-final-readback.json | da2a07514c546f7d589fdc3382c518cb9132d12c5e0a6814fce9f5e3f8459a9e |

The bounded execution did not rerun all repository/independent suites, restore current backups,
restart after new retained facts, or complete the paused localhost lifecycle cases. Earlier
full-suite failures/skips and historical S FAIL remain. Current supplemental source checks are
518 focused API and 118 Web tests plus the separately overlapping 28/46 API groups, strict focused
mypy/Ruff, worktree Web typecheck, focused ESLint, build, baseline and diff checks. They are not
summed into a clean whole-repository claim. All 20 protected modified files remain untouched.

## 2026-11-03 — Human-confirmed knowledge publication and Agent r5 continuation

Human explicitly confirmed both requirement coverage and the actual report page for report
`ebaa26f0-8d32-4a1f-8ff7-39998cb5945b` / digest
`f3e7fc63fc798e9db3e022a369922bcef1b41bb949c0dbaba68fd1feddb615ef`.
Browser publication command `186fc44e-56cd-4d00-b7b9-8a0638fbfbb5` completed once, producing
formal knowledge r3 publication `2c224c85-ec32-4488-b5fb-84ec834f2a53`. The real source, mapped
extraction and both exact Human-confirmed requirements remain in the immutable report.

The same Agent was frozen at r5 `91575eb5-8861-4f10-b3e3-2588b9e0b18c`; database comparison
confirmed its configuration differs from r4 only by the explicit knowledge reference 2→3.
Seven Business r26 publications, interaction, model policy and old versions are preserved.
Entry configuration `273ee3f7-2ecd-423b-86c5-f155b16ce604@1` selects only the existing A/B Humans
and web. In continuation of approved K01 C exact successor configuration and retained-window B,
the two existing A/B `agent_test_runtime/read,test` rules append this exact frozen version after
readback. Policy34 retains all eight rules, the other six scopes, r4 and the same two members;
no additional action, audience, Business authority or role was added.

First r5 query claim `e377cf26-5417-4c75-9173-b86dd574a74e` failed at TLS before credential
resolution/request send. Its provider completion is blocked, with no output or usage. A separate
verified TLS-only probe succeeded without HTTP/credentials. Second explicit same-query claim
`9979c6f4-b347-4535-ab70-9b90783020c7` produced a real-provider single Query match (599 input,
49 output tokens, one minor unit). Gateway execution `8563c592-72f1-4e0f-9ee9-8b71863f7722`
timed out at its inherited three-second default. The independently retained callback receipt
later contains exactly A's three completed r26 instances. No Action or Business transition ran.
The original timeout and late receipt are retained; neither is promoted to passing evidence.

`agent/invocation_dispatch.py` now explicitly requests a bounded 15-second Query runtime and
20-second HTTP wait, within the existing 30-second/60-second adapter limits. The current-authority
callback and result/receipt matching remain intact, with no retry or relaxed acceptance. This
repairs the consumer's conformance-sized deadline, not a wire/schema/dependency change. Focused
validation: 98 tests (44 forwarding profile, 15 callback deadline, 27 Agent published knowledge,
12 published-source reads), Ruff and strict focused mypy passed. Actual loading and same-path
browser retest are pending at this checkpoint. RAG embedding ledger remains three calls/CNY0.03;
Agent intent accounting is separate. No further RAG calls or replay of passed work-order actions.

## 2026-11-03 — final scoped handoff: published K@3 and available Agent r5

**PASS_WITH_LIMITATIONS.** Task branch remains `codex/workorder-publish-20261031`; checkpoint
`9253871` contains the bounded Query deadline fix and its initial evidence. Prior retained-window
implementation `dd33efa` and evidence `dbd5f3d` remain. No new release merge/push/PR, schema change,
dependency artifact, role/action, Business, Analyst message or paid RAG request occurred in this
final continuation. Sources: P0 README/Execution/Architecture/DoD and active K01 C/retained-window
A–D approvals; P2 content-live-v2, published-knowledge and existing DSH forwarding contracts;
current code and actual browser/DB evidence. No new unresolved contract conflict was introduced.

### Loaded repair and exact passing evidence

The first reload preflight stopped before service shutdown because its older private preservation
checker expected the pre-query two-call content ledger. A new, separately retained preflight
checks the now completed three-call ledger and exact before/after evidence instead. Current-service
reload r2 synchronized only `apps/api/agent_platform_api/agent/invocation_dispatch.py`, leaving
1029 other API paths, private configuration and credential-server BPP forwarding unchanged.
API/Web-proxy/Keycloak health all returned 200; retained content/provider facts and original
unknown requests matched. No callback deadline, Gateway artifact or Web source was changed.

Browser repeated the exact query **请查询我的设备报修工单，告诉我当前处理状态。** once after repair.
Claim `c52b2532-6f09-45d8-b3ea-38be6de62a58` passed with result
`3af77512-28de-4cd4-9667-e2aa541f1837`, hash
`81c02ae744b3ae16195fa6b6f121a7b8897c33a4b3a6cb5b63b7a0f1ec5a4e14`.
Gateway `cb39da45-9ed1-44cf-baff-5a90aff85dc6` is success/known, with receipt
`37db2145-f027-4152-a472-f00dba7d4d8e`. All three returned instances belong to A and are completed.
This is a fresh passing result, not a promotion/replay of either failed claim. Its real Agent
intent call used 599 input/49 output tokens and one minor unit, separate from RAG accounting.

M logged in independently and referenced that exact result through the existing page to enable
configuration `273ee3f7-2ecd-423b-86c5-f155b16ce604@1`. Agent r5 availability revision1 is enabled,
hash `28da04769107ac41cc81535df64db54aeade661c74b1321686d0010dc57fa5d6`; r4 availability is unchanged.
A re-entered through the ordinary portal, which lists the exact r5 and its seven capabilities.
Ordinary runtime Conversation `a32b928a-1cb8-4cba-8115-75ce97f9906d` is owner A, version r5,
configuration273ee3f7@1, mode runtime/web. User message:

> 请按知识库原文告诉我，报修单提交后由谁处理？

Actual answer:

```text
以下为已发布知识《设备报修检索验证》修订 3 的原文：

# 设备报修处理说明

报修单提交后，由调度人员转交给处理人。处理完成后关闭工单。


出处：设备报修检索验证 / 2cdabbdc-7a2f-4b72-8ec8-0f9cc77add89@3；来源：报修处理说明.md（报修处理说明.md）；SHA-256：66abf103c6b8a0c80e29d5406a0903ffe75e4dd0e9e97e0d612b4e92fdb4f825
```

Turn `c4802d18-3dda-48d2-afe8-834e3b07227e` completed/revision3; response
`7213f39a-0ad4-49d5-8319-3d2860caa765`. Exact complete-string comparison passed, preserving all
116 original bytes including the terminal LF. Query/Action invocation, Action offer and provider
claim counts are all zero for this turn; no business effect was claimed. The response envelope's
real-provider provenance is configuration metadata, not evidence of an actual call. This uses
the approved published-original source path; it does not run a new live vector query per message.

C independently logged in: ordinary portal has zero available Agents; directly opening A's known
r5 conversation returns HTTP403 without its text. No r5 conversation was created for C. Browser
was returned to A's verified r5 knowledge answer. No screenshot was invented; actual report Human
visual approval is the explicit latest confirmation, while earlier synthetic approvals remain
separately labelled. Background-tab menu exit animations needed presentation completion during
Apple Events automation; this is not claimed as a product fix or Human visual evidence.

### Preservation, checks and remaining limits

- Database readback proves r4→r5 changes only `extra_knowledge` 2→3; same Agent, same r26 Business
  and all seven publications. Entry remains exactly A/B/web. Source-reader policy34 retains eight
  rules and two members; only existing exact Agent test read/test scopes append r5.
- Final repeatable-read assertions preserve all four observed completed instances, including
  original `6ee67082-49f2-4a04-80ba-f39ff9fa2c3b` and Agent work order
  `a78dc309-52cd-4e7b-a215-14f91d2ee0e5`. Original r4 six actions and ordinary music chat remain
  passed as recorded above. They were explicitly excluded from replay by retained-window B;
  do not claim all six actions/music chat were rerun on r5.
- Real RAG parse/readback/query/report/Human-confirmation/publication is complete for K@3. Its
  three succeeded provider completions are byte-identical to the pre-Agent observation: 41 tokens,
  CNY0.03, no remaining query/document budget. Formal r3 publication is in `live_publication`;
  old legacy `publication` remains r2. Old workspace header/index wording is not an admission claim.
- Ran 98 focused callback/forwarding/knowledge tests, Ruff, focused strict mypy, current-service
  reload/hash/data/health checks, browser positive/negative acceptance and final baseline/diff
  validation. Earlier 518 API/118 Web and current rollback/concurrency/fault/visual results remain
  scoped evidence; overlapping counts are not summed. Withdrawal/cancellation and their Human
  visual acceptance remain passed on their dedicated earlier instances.
- Did not rerun all repository/independent suites, the paused 16 localhost entries/43 cases, the
  complete 404-case BPP rerun, original K03 browser node, current-backup restore or full running-Web
  typecheck. Earlier broad API1236 passed/14 failed/32 errors/64 skipped, later 169 focused passes,
  and running-Web nine type errors do not amount to a clean full-suite pass. Historical S FAIL is
  retained and was not retried. Current backups were fingerprinted, not restored here.
- 68 dependency findings remain OPEN under the four accepted finite TEST conditions; original
  GATE-DEP-01/LiteLLM and whole K01/V1 are not declared closed. No PROD admission. The finite
  qualification window cannot renew itself. No SLA/external ticket integration, automatic workflow
  knowledge lookup, or transfer to another specific handler is proved; B handled both dispatch
  and processing. New TEST accounts/grants are retained as explicitly requested.
- The temporary Chrome Apple-events JavaScript setting still showed enabled after attempted menu
  cleanup. No disable success is claimed; manual closing remains a cleanup item, not a business
  acceptance gate. No credentials, private artifacts or protected files enter Git.

Next ready: review this scoped handoff; separate authorization/decisions would be needed to resume
the paused/full dependency gates or change the remaining product scope. Do not automatically start
another phase or replay passed work.

| Final private evidence relative to retained-window-20261103 | SHA256 |
| --- | --- |
| knowledge-published-exact-receipt.json | 62b66337944971e44d530c0e41a6c8d423418ba7e765df779fec23eaafb32c18 |
| query-deadline-runtime-r2/outcome.json | 7f46227bd975fa107bc90a1bd46f4ae2564cdfc53ddb86426eb853ba0710462f |
| agent-v5-query-passed-browser.json | 9d87bfbe5fd29915ade62b70893502a5874951103ea13d115465373bdb445481 |
| agent-v5-enabled-browser.json | 2f2ebf67ed87f5e22cf185e748d27af288fdf2ee4ccd81f95c2c65b67cbeb8e9 |
| agent-v5-knowledge-real-browser.json | 81369cd994baef014a6fb4a564dd25dd745b163d94a086df5a37be075f3a1dea |
| agent-v5-denied-conversation-browser.json | ba92d9125ea9469b796433eb72170302333736f79988078102ea1308e3de4c06 |
| agent-v5-final-readback.json | 1916cf530fd5a78fa4673058f11e3958731f479270539ee8ee5d83e84771c72e |
| knowledge-post-agent-readback.json | 10a1a70df7b3065c08d85b224721a8280532b1c8394b6987cce6b9dde3f2b54a |
| final-assertions.json | ee90c9b78bdbc73f7bd9751e1525d68efb521baf6798ecfe3499bc8bdf08ff0d |

## 2026-11-03 — resumed remaining checks on current services

Human asked to complete remaining work, then explicitly retained the paused DSH suites and the
instruction not to address dependency security findings. The previous scoped stop is superseded
only for this continuation. No new Business/Agent, Analyst message, paid model request, permission,
source schema change, release merge, push or PR was made.

Fresh full Web testing at source base `577c6e7` found **4046 PASS / 1 FAIL**: the existing Chinese
UI regression correctly rejected two untranslated TEST labels in ContentPublicationReview.
The production fix translates those two environment labels; OPEN findings and TEST-only meaning
are preserved. Existing publication/permission/no-auto-confirmation assertions remain. The final
full Web run passes **4047/4047, zero skips**, with full typecheck, ESLint and build passing.

The running Web's nine type errors were reproduced. Three old test files were selectively synced
from the task source, the missing shared parity JSON and content fixture/glossary were supplied,
and the private one-time BusinessWorkspace callback now returns false on its early guard and true
after successful readback, as required by its existing wrapper. That callback remains private;
no business-specific test button enters Git. The only loaded product change is the two translated
labels. Runtime typecheck and build pass; **175 focused runtime-copy tests** pass. Intermediate
missing-fixture/glossary failures remain recorded; no tests were dropped. Runtime source hashes
outside the exact file list remained unchanged. No API restart was needed.

The actual existing knowledge page in the browser displays the translated notice, 68 OPEN findings,
formal knowledge r3 publication and completed source processing. This was a read-only revisit;
no publish/processing/retrieval operation was repeated. Prior Human layout/content approval is
retained; this observation is not a new Human visual approval. Legacy processing/header projections
still differ from formal publication and are not used as admission facts.

Current CI Python mypy passes **957 files**. CI Ruff identified two PIE807 test-helper lambdas;
replacing them with `dict` preserves fresh-object semantics. CI Ruff and **65 pure K03 helper tests**
then pass, with no Docker/browser/database operation from those helper tests. This does not run the
original K03 owned-browser node or revive a paused DSH suite.

### Current-service platform restore

Approved K01 D backup/restore continued within the already running PostgreSQL container. A fresh
snapshot-consistent custom archive was restored once into the uniquely named verification database
`local_acceptance_restore_verify_20261103`; the retained platform database was never a restore target.
No new container, port, service, role/grant or volume was created, and no original schema or data was
rewritten. The verified database is retained with connections disabled after verification; no
runtime configuration points to it.

All **220 tables / 168658 rows**, sequence values and called flags match the captured source. The
first schema byte comparison failed on five PostgreSQL-reconstructed AND associations: four
`*_key_check` constraints and `role_dependencies_role_version_check`. The original mismatch is
preserved. A bounded comparator accepts only those exact nested-versus-flat AND forms with the
same operand order, bounds, regex and identifiers; every other schema byte must match. Each exact
predicate pair also agrees for 14 boundary/NULL inputs, and five comparator negatives reject changed
bounds, regex, operand or constraint name. No database constraint was changed. Current source data,
sequences and original schema bytes remain identical; initial role/database metadata checks also
passed. Result: **PASS_WITH_LIMITATIONS** for this same-cluster restore. This does not prove recreation
of global roles, credential recovery, engine volumes or disaster recovery on another host.

Archive SHA256: `7e5f4c39d3a8ca50d3dd03a84bcff377f1b2710668643141bbf3a9507610ef21`.
Normalized schema SHA256: `580e512478c06ada6970517cd1505473adc0f04bc0d6005eb0cf42fbb57b10e7`.
Private evidence is under `remaining-completion-20261103`; opaque backups/schema dumps and all
machine-specific files stay outside Git.

### Evidence correction and remaining boundary

BPP's previous “404 PASS” is the **union of 403 passes from the original 404-case run and the later
three-case migration repair run**, not a clean full 404-case invocation. The original one failure
remains in its XML. Likewise the earlier 1236/14/32/64 aggregate is the S1 integration grouping,
not a current clean broad API run. Individual repaired witnesses are retained without relabeling
historical aggregates or restarting already-passed independent suites.

The remaining different-person transfer requires new identity/membership and transfer authority
explicitly excluded by the prior three-account plan. The concrete proposed supplement is
[CR-K01-DISTINCT-TRANSFER](CR-K01-DISTINCT-TRANSFER-20261103.md); none of its writes have occurred.
Source inspection confirms transfer changes the current task assignee; submission/completion is
still required to advance a node. Existing B-only submission must not be called a cross-person transfer.

Paused DSH paths, security findings, original S FAIL, whole GATE-DEP-01/LiteLLM/V1 and the original
K03 browser/artifact-specific checks remain as previously bounded. No full repository/all-independent
aggregate PASS is claimed. Chrome's Apple-events JavaScript toggle still reads enabled after menu
attempts; no successful disable is claimed. Protected 20 tracked paths and release/v1 remain unchanged.

## 2026-11-03 — approved distinct-person transfer: entry repaired, exact conflict retained

**FAIL for this additional transfer acceptance; earlier passed Business/Agent results remain.**
Human approved [the same-r26 supplement](CR-K01-DISTINCT-TRANSFER-20261103.md). This continuation
uses the same current manual services and task branch, with no new Business/Agent/version, API
restart, migration, model/RAG call, release merge, push or PR. Sources: baseline README,
Context/Project Status, Execution Protocol, Product/Domain/Architecture/Access/UI/Frozen UI/DoD,
O02/O04/O07/O11 mappings, workflow-runtime v1 and the approved supplement. P0→P4 order remains.

Normal browser administration created recipient D `test-workorder-recipient-20261103`, Keycloak
subject `cc441198-a20a-4960-a7d0-9dda5fcae18b`, Platform Human
`edd3e1a1-cd87-4434-b6bf-e93e22296f93`, binding
`41ee1b58-455e-458d-baeb-89c10d4ffcd2` to the existing exact provider/issuer. Creation was followed
by immediate disable; enable happened only after binding and the two approved role assignments.
Credentials remained in memory only. Keycloak's password submission returned 204/success while
its credentials list remained empty; actual password authentication subsequently succeeded.
Full platform login has **not** succeeded: VERIFY_PROFILE requires email/first/last name, contrary
to this supplement's no-email clause. Proposed fictional values and the pending Human decision
are recorded in the CR. No profile fields were submitted. The existing separate Platform Human
profile projection still returns 503; no profile table or unrelated migration was added.

D's only two Business memberships are handler `aaa9145b-cebc-41c5-917f-f7018ecd4120` and new
`workorder-transfer-recipient-20261103`, ID `b2fdb968-b3f4-4eeb-8384-2576f28021d7`. No Platform Role,
Agent entry, source-reader, applicant or dispatcher membership was added. Normal complete-set
policy forms produced revisions35/36/37: D's self-owned submit, handler exact-new-instance read,
and B's dispatcher self-owned transfer. Readback compares **all 174 policy34 rules** to policy37:
all preserved, exactly those three rules added, each exact TEST/Business/r26. A/B/C grants remain;
C has no Business membership. The new role's catalog name/code is the explicit test code; no
invented human-profile success or display name is claimed.

### Loaded repair and browser results

The existing finite U editor omitted transfer. Under the approved transfer scope it now includes
only `human_task/transfer/self_owned`, intersected with the current Business catalog. The label is
“转交”; exact Business/version, TEST, existing denies, complete-set preview, confirmation and unknown
locks are unchanged. Tests cover the exact grant, preservation, absent catalog and rejection of all/
explicit-resource transfer scopes. Changed code is `business-role-policy.ts` and
`BusinessRoleCapabilityGrant.tsx`, with their existing tests; owning UI baselines record the bounded
approval. No backend guard was removed.

Source Web: **91 focused PASS; 4051 full PASS / zero skips; typecheck, ESLint, build PASS**.
Baseline validator and diff checks PASS. Running Web: full typecheck/build and the same91 tests PASS.
Only four exact source/test files were synced; one runtime test was an older known committed
revision and was backed up before updating. Other **505 source files** match their before hashes.
The initial HEAD-match preflight stopped before sync; the initial npm build wrapper failed because
its runtime `.bin/tsc` was absent, then the existing fixed toolchain ran both checks successfully.
These operational failures are retained, not counted as product passes. Existing chunk-size warning
remains. API/Web/Keycloak TLS health all200; credential-server and API source were untouched.

The **only** new instance is `816f112f-fd04-4cea-b568-dddaae5743ba`, r26
`ba7f1d1d-a5cb-43e6-bafa-7953358f624c`, titled “跨人转交复验 20261103”. Normal Runtime UI:

- A start command `05096cad-264a-48c3-8929-c46411b6d6c3` succeeded.
- A submit `46d85136-810f-43cf-bc37-c73c9b82ca7e` succeeded; original submit task completed.
- B claim `028fa962-e65e-466b-9c65-2694264d1106` succeeded. Dispatch task
  `faa2c0cd-7c72-4079-aed7-52015b0f9c5d` is assigned/revision3, current participant B.
- Before transfer grant: disabled button/access_denied and actual audit
  `ef8033c1-634a-4324-8e18-9a46efb49b5d`, policy36, `deny/no_matching_allow`.
- After browser saves policy37: transfer is still disabled, now `target_human_not_eligible`.
  `task_action_service.eligible_targets()` requires both the target scope and the **current node
  Role**; `validate()` requires that Role again for D's later submit. The supplement overlooked
  this existing frozen boundary. No transfer command was sent, no task assignment changed and no
  engine effect is claimed. A temporary third membership with exact inherited scope and explicit
  removal after this test is proposed in the CR, **not applied**.
- C's independent login/direct-open of the new instance returns403, without its business fields.
  Commands remain exactly the three succeeded requests above. No assertion says this is a new
  Agent natural-language test.

One read-only diagnostic queried the existing Flowable task table and observed B as assignee;
this is **not public-adapter acceptance evidence** and is not used to claim that boundary passed.
No engine data was mutated. Further engine-private diagnostics were stopped; the remaining
positive transfer needs the normal platform/public-adapter execution and correlation evidence.

### Preservation, unrun and next ready

Readonly snapshots preserve four completed old instances including original `6ee67082…`, formal
knowledge publication, provider completion ledger, Agent versions and availability. Three paid
RAG calls remain consumed; no new call or renewal. All20 protected tracked hashes and release/v1
`8282895` match; protected untracked work is not staged or cleaned. Private evidence and rollback
copies live under `distinct-transfer-20261103`, outside Git.

Unrun: D full login/transfer/submit/handling completion and transfer-positive browser acceptance,
new Human visual confirmation, full repository/all-independent aggregate and the paused DSH suites.
The complete BPP single-run, original K03/artifact-specific checks and prior explicit exclusions
remain. Security68 OPEN, old S FAIL, GATE-DEP-01/LiteLLM and whole K01/V1 stay unclosed. Existing
withdraw/cancel and earlier Agent natural-language results remain passed, not replayed. Chrome's
Apple-events JavaScript setting remains enabled; no cleanup success is claimed.

Next ready is **only** the two concrete CR decisions (D's mandatory fictional profile and temporary
current-node membership). Keep this same instance/task and all receipts; do not create another
instance, repeat start/submit/claim, weaken eligibility or treat elapsed time as approval.

## 2026-11-03 — 同一实例跨人转交完成，临时调度关系已撤销

**PASS_WITH_LIMITATIONS**，范围为获批的 CR-K01-DISTINCT-TRANSFER 及其两项精确补充。
Human 明确允许丁填写约定虚构资料，并允许临时调度关系、要求完成后移除；前一节的待决定
状态已被这一决定解决。此前失败和限制保留为历史，不把它们改写成成功。

任务分支 `codex/workorder-publish-20261031`，此前代码检查点87a6f74，运行源码继续使用原
候选树/Web副本。来源为 baseline README、CONTEXT、Project Status、Execution Protocol、
Architecture/Access/UI/Frozen UI/DoD、workflow-runtime v1、role-catalog v1、获批 CR 和实际
页面/正式 API/平台只读记录；保持 P0→P4 次序。本段只补执行记录，无新产品代码、迁移、依赖、
角色策略、业务、Agent、Analyst、服务重启或真实模型请求。原20个受保护文件及未跟踪工作保留。

### 已完成的同路径操作

丁在 Keycloak 的正常 VERIFY_PROFILE 表单提交获批的 example.test 虚构邮箱、名和姓后，
真实进入平台，Human ID仍为`edd3e1a1-cd87-4434-b6bf-e93e22296f93`。M 正常页面临时将丁
加入现有调度角色，assignment=`44d7db37-d46f-486f-8b90-57ff59dee12d`，创建时间
`2026-11-03T06:50:40.855628Z`。没有修改 realm 规则、Agent 受众或丁的其他角色。

继续原实例`816f112f-fd04-4cea-b568-dddaae5743ba`，固定 r26、原部署。已通过的 A 启动/提交、
B 认领三个回执原样保留，不再执行。四个新增操作均由对应真实登录人在浏览器确认一次：

| 主体 / 操作 | 命令 | 实际结果 |
| --- | --- | --- |
| B / 转交调度给丁 | `4bbfee0f-382e-40d8-934f-79f7cb694685` | succeeded；原任务修订3→5，未推进节点 |
| D / 提交调度 | `e6c78ad9-acd3-4ba7-a49c-691ba1dde2c0` | succeeded；调度修订7/completed，进入处理 |
| D / 认领处理 | `8bba3d54-2c68-43fb-93d8-e904bc370605` | succeeded；处理修订3/assigned |
| D / 完成处理 | `82c61e03-f3b4-4c5c-aeec-0236008baee7` | succeeded；处理修订5/completed，业务/流程完成 |

转交后的即时只读快照确认：调度 task仍为`faa2c0cd-7c72-4079-aed7-52015b0f9c5d`，
engine task仍为`7e1ab864-d74d-11f1-9c6a-b63c28c5b895`；乙参与人210f247d变为closed，
丁参与人50cbe175为active/order1。命令 payload=`engine_action:assign`，engine_user_id为丁，
trace=`9d77c5bb-0cee-4e47-bf73-d00708a2513f`，对应 policy37 的 allow/allowed 审计及
`任务已转交`事件`25ffe26f-2fc1-4a9a-95df-11e2403c93aa`。运行适配器通过既有公开 REST
执行 assign；成功回执和实际后续办理已验证。未额外采集独立 Flowable assignee GET，故不宣称
独立引擎读回证明；没有再次直接查询引擎私有表。

终态实例revision6，business_status_id=`d4e5f6a7-b8c9-4d0e-9f1a-2b3c4d5e6f04`，
workflow_state=completed，integration_status=succeeded。三个任务completed、无active参与人，
七个命令均succeeded/error_code=null；D实际页面显示业务及流程“已完成”、无可见活动任务。
处理任务为`9a06ab24-55f5-4139-ba42-429bac153a21`。这属于正常 Runtime 验收，不冒称Agent自然语言测试。

### 临时关系清理与保留验证

现有真实角色 UI 没有撤销成员控件，既有 `roleAdministration.revoke`/正式角色DELETE接口可用。
按用户已明确批准的撤销对象，通过同一 realm/client 的正常管理员 Authorization Code + PKCE
登录（内存凭据、TLS校验、无浏览器令牌提取），先确认M主体、实例终态和精确assignment，再对
`/v1/business-roles/1f8dd685-5159-4906-bb59-251fb6f1b2b9/assignments/44d7db37-d46f-486f-8b90-57ff59dee12d`
发出唯一DELETE。没有直接SQL写入、密码grant、权限绕过或未知请求重发。此操作方式差异如实保留。

返回原记录status=disabled、revoked_at=`2026-11-03T06:57:31.139949Z`，正式GET精确一致。
对应Outbox事件c405f7e4为assigned，e7b4a4aa为revoked；历史记录保留。随后M真实浏览器角色页
仅显示B，policy37六条策略仍完整。丁仅保留handler及专用submit两个active关系；丙无Business
成员且此前同实例403不重放。两项资料/角色冲突已解决，未删除节点角色检查。

最终只读断言通过：全部174条policy34规则保留，恰增加此前批准的三条TEST/本业务/r26规则；
四个原完成实例、知识live_publication、provider completion、Agent versions/availability及其
revisions共六组内容逐值或原摘要不变。RAG仍只有原三次/¥0.03，没有新请求或续期。
20个protected路径摘要、release/v1=`8282895`均未变；未暂存私有证据、node_modules或旧工作区内容。
API/Web/Keycloak三个TLS健康读取均HTTP200。

私有证据目录标签`distinct-transfer-20261103`（不提交生成物）：

| 文件 | SHA-256 |
| --- | --- |
| final.json | `d3ae27b55515d5620fa4ad169fd5e0386e7e595851f335cf731606a8e36ca6ae` |
| final-scope-verification.json | `e74c1618b29cd045e76ffaa4276497facb94a164f5e274993d77608b8807eac8` |
| after-transfer.json | `64765938f9999e037941fd2bb08f1b9705ecc7c59512dc2680d0b36014b34166` |
| temporary-revoke-receipt.json | `3f44a76e93d6ddab0196804b88d0443096b79f8b097b209c7d39dd271c757d58` |
| recipient-terminal.json | `f04a871d2c198d8ed2740e9ec2c52e6e07b03d55b6bb77937655e32e00855cf2` |
| dispatcher-cleanup-readback.json | `5e8669025d78f139c697a904d4a9fb18d737c3680dc4d6d42aa3c76a74c801fd` |

本轮私有脚本预检曾因相对argv与绝对__file__比较而停止在登录前；规范化路径后通过，之前未发
请求。最终比对脚本最初误把仅含两项前置的before-transfer快照当作三项；改为同时精确比较该
两项与after-negative中的三项后通过，没有修改真实数据或放宽断言。几个导航后即时点击发生
DOM未就绪/目标是链接的错误，均未发送业务命令，重新读取页面后正常操作。没有重复写入。

### 验证范围、版本与剩余限制

- 当前新增浏览器转交/丁完整办理、七回执/参与人/审计、精确成员撤销/Outbox、原数据和TLS检查通过。
  本轮只有文档变更，运行baseline validator和diff检查；不重跑无新代码的全Web套件或重启API。
- 前一代码检查点87a6f74的91定向、4051全Web、类型/lint/build及运行副本类型/build仍保留；
  5a4dced的Python mypy957文件、Ruff/65纯helper及当前库220表168658行实际恢复验证仍保留。
- 已发布Business r26/七能力、同一Agent`14f13701-c336-4728-a5a6-ced0bbbd9d1d`的r5
  `91575eb5-8861-4f10-b3e3-2588b9e0b18c`及K@3不变。r4的六项自然语言办理和音乐闲聊、r5的
  查询与知识原文验证分别保持此前精确范围；八轮原话及实际回复在2026-11-02自然语言验收节，
  r5原文在2026-11-03同Agent发布节。未将旧r4动作伪装成r5重跑。
- 未运行：暂停的DSH16入口/43案例，全仓/全部独立套件统一干净跑次、完整BPP404单跑、原K03
  浏览器及artifact专项、独立Flowable assignee GET、新Human视觉确认。已批准的旧视觉、撤回/取消、
  网络故障注入保留原范围。角色撤销页面入口仍缺失，当前清理已通过正式API完成。
- 安全68项OPEN及旧S FAIL保留，不重开处理；GATE-DEP-01、LiteLLM、整套K01与全平台V1未关闭。
  没有PROD、外部工单或SLA新验收，流程自动读取知识仍未证明。Chrome Apple Events JavaScript
  开关仍启用，不宣称已关闭。旧账户标签/个人资料投影限制仍保留。

Next ready：此批准补充的办理和临时关系清理已完成，停止该任务；任何未关闭总门禁仍按已记录
范围管理，不自动启动下一阶段、合入release、推送或开PR。
