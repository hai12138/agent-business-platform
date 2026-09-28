# S5 — Agent Runtime Epic

## TASK / STATUS / BRANCH

- TASK: Phase 4 / S5, complete Agent Runtime Epic, started 2026-09-24.
- STATUS: PASS_WITH_LIMITATIONS - the ordinary Runtime browser loop, Analyst-to-Frozen
  browser path, three-business reuse, exception matrix and this round's regression passed
  on snapshot `5ba2ae5`. Real model quality remains NOT_VALIDATED. This is not PROD.
  CR-S5-001 and CR-S5-002 A1+A2 were explicitly approved on 2026-09-24. Neither is an open
  decision gate. Approval and foundation tests alone are not final S5 acceptance.
- BRANCH: `codex/phase4-s5-agent-runtime`, created at requested GATE-DSH-01 `9e419f7`.
- COMMITS: `51b959d` report; `6591e9b` authority foundation; subsequent local checkpoints below.
- No final S5 acceptance claim; no push, PR or next-Epic work.

## Sources, rules and protected work

Read root AGENTS, all canonical baseline files and ADRs 0001-0007/index; CONTEXT and protected
PROJECT_STATUS/diff; S1-01/02/03/access closure, S2-S4 tasks/acceptance and relevant approved CRs;
all current contracts; GATE-DSH-01 evidence and Gateway sources/build/tests/pin; Agent workspace,
model policy, Conversation, Portal and real My Work frontend plus relevant Figma mapping and
Frozen UI Rules. Existing previews are lower-priority evidence, not backend truth.

P0 Frozen Baseline/ADR > P1 formal Figma > P2 contracts > P3 code > P4 fixtures > assumptions.
The actual formal Figma design contexts/screenshots must be fetched before later UI edits; local
mapping inspection is not a new live design audit. No Figma write is authorized or performed.

Start status: empty index, 32 protected modified/untracked paths. Preserve
`docs/PROJECT_STATUS.md`, both untracked Phase 3 task records and all existing `spikes/**` paths
byte-for-byte and unstaged. Start SHA-256 values were captured locally. No `.local`, generated
evidence, external source checkout, secret or machine-specific artifact is committed.

Scope is the user's complete S5 request, not a minimum substitute. No S6 full model/RAG runtime,
Generic Plugin Runtime, S7 PROD, WeCom/Feishu runtime, complete Audit/Cost/Quota Center, DSH Core
change, new production dependency or unauthorized private engine access.

## Confirmed tests and skills

The user explicitly confirmed new tests through public Agent/Conversation/Router/Business Analyst
Service, Repository, HTTP API, migration up/down, DSH/model Provider Port and browser-visible
operations; existing S1-S4/Gateway regressions run unchanged. No private-method tests.

TDD governs later vertical red-before-green slices. Domain-modeling was used to distinguish
Frozen content, publication and entry/Business authority without silently changing the glossary.
Figma design-to-code governs later UI implementation, not an authorization to redesign.
Earlier pauses followed AGENTS/Execution Protocol; both reported decisions are now approved.

## CONFLICT REPORT / decision gate

[CR-S5-001](CR-S5-001-test-publication-and-authority.md) records A1 TEST publication/assembly
eligibility and A2 finite independent authority plus owner-only Conversation/Agent entry rules.
Status: APPROVED A1+A2 on 2026-09-24. Only that bounded decision is accepted.
Ordinary new APIs, additive S5 persistence, the permitted test model adapter and Platform-forwarding
DSH tools are implementation work, not separate blockers. S3 TEST deployment remains valid.

During CP1, the mandatory pre-freeze capability authorization reference was traced through the
actual S2/S4 resource catalog and S1 exact-version grant contract. No authoritative mapping exists.
[CR-S5-002](CR-S5-002-capability-authorization-requirement.md) records this distinct permission
definition/activation decision; A1+A2 is now APPROVED. Implement opt-in v4 and its non-granting
requirements without reopening CR-S5-001 or changing legacy reference meanings.

## 2026-09-28 node-sync approval — implementation resumed

The user explicitly replied **批准节点同步**. This authorizes only the node-sync scope described
below and closes that write-approval stop. Resume its retained failing public test before the
minimal implementation, then continue the already authorized S5 Epic. No Backend contract,
permission, binding semantic, dependency or architecture expansion follows from this approval.
The historical evidence below is retained; whole-Epic acceptance remains incomplete.

## 2026-09-28 ordinary Portal entry — real Flowable Start and Conversation Task Action

`test_agent_runtime_ordinary_flowable_e2e.py` reuses the running loopback Flowable and the pinned
forwarding Gateway. It does not replace `test_agent_runtime_flowable_e2e.py`.

The ordinary gate records selected-query TEST evidence for the exact Agent version, then an
explicit availability deployment. Before that deployment, `POST /v1/conversations` is denied.
The starter has no Agent TEST administration and cannot open a candidate TEST conversation.
After deployment, Portal `POST`/`GET /v1/conversations` opens normal `runtime` conversations.
Start offer, a separate Human confirmation, Gateway delivery and `RuntimeDispatcher` create one
Flowable instance. Gateway pending is asserted and is not success. My Work and the reviewer's
ordinary Conversation reference the same Human Task. A second offer and confirmation go through
the Gateway to `TaskDispatcher`. Query, Start and Task receipts stay distinct. Replay does not
add another instance or task effect.

Real: PostgreSQL, Platform, pinned Gateway 1.1.0, Flowable. Substitutes in this test only:
SyntheticVerifier and a marker `test_adapter`. Natural-language quality remains NOT_VALIDATED.
Verified: **1 passed in 34.40 seconds**. Checkpoint `1dc337c`. Analyst Frozen E2E, three-business
reuse, the negative matrix and full regression are still open. STATUS remains FAIL.

Live Figma was read after that checkpoint, before any further page edit: B02 创建业务 `9:9` and
B03 业务设计器 `9:10` in file `P3nNWP4bZcvk4AezStR52E`, including screenshots. No page or Figma
file was changed.

## 2026-09-28 Analyst browser through the formal API

The isolated server `apps/api/tests/analyst_browser_server.py` serves the current frontend build
and the formal API on `http://127.0.0.1:18083`. `VITE_DATA_MODE=api`. OIDC issuer is that
origin's `/synthetic-oidc`, public client `access-browser-public`, loopback HTTP allowed only
for this build. The browser logs in as synthetic `reader`. This identity is not a deployment
default. The generation worker uses the existing `test_adapter`; model quality remains
NOT_VALIDATED. PostgreSQL is the disposable `s1_identity_test` database. Port 5173 was not used.

`tools/frontend-s5-analyst-api.cjs` drove the existing pages: interview question, proposal diff,
reject, a later proposal, explicit accept, the same conversation id and Active Draft, an approved
field edit, a node execution-mode edit returned to platform-internal execution, and the dedicated
role-binding dialog. Freeze stayed unavailable until server test readiness, then created a Frozen
Version. Reload clears the memory token. After signing in again, the same version path still
shows Frozen, and the same `?analyst=` conversation still shows the retained messages. Ordinary
API node save rejects role, capability and node-kind changes; `business-api.test.ts` is 19 passed.
`npm run build` typecheck passed. No product entry or Figma edit was added.

The B02 header action that opens the current Active Draft designer now uses the formal label
「打开业务设计器」. It calls `existingDraftDesignerPath` and does not save, generate a blueprint,
or create a draft or revision. `business-designer-entry.test.ts` covers that path and the
rendered interview page. The page-bottom designer action uses the same function. The Analyst
browser harness selector matches the header; that browser loop was not re-run for the label.

API mode now uses the existing Portal, Conversation and H5 routes for ordinary runtime
conversations. `ConversationRuntimeClient` calls only `/v1/conversations`, messages, the single
current interaction, action offers, confirm and receipt. It does not call candidate TEST entry
or My Work submit. Send, offer preparation and confirm are separate requests. A pending receipt
throws from `completedActionReceipt`. After confirm, the page keeps reading the same invocation
until the worker writes the receipt; a not-yet-stored receipt is not shown as business success.
Unit tests: `conversation-runtime.test.ts` and `RealOrdinaryConversation.test.ts`, 5 passed.

## This-round acceptance, snapshot `5ba2ae5`

Commits after `345acfa`: `b236008` ordinary Runtime browser proof and receipt retry; `de60ee4`
unused import removed so frontend lint passes; `5ba2ae5` import order only. No push or PR.

Runtime desktop browser, `services/dsh-gateway/forwarding/test_ordinary_runtime_browser.py` and
`tools/frontend-s5-runtime-browser.cjs`, isolated origin `http://127.0.0.1:18084`, pinned
forwarding install, real Flowable `http://127.0.0.1:18090/flowable-rest/service`, disposable
PostgreSQL. Dedicated run before the import-only commit: **1 passed in 83.58s**. Starter
receipts were `pending`, `pending`, `pending`, `succeeded`. Visible labels were
`当前回执尚未成功：pending` then `当前回执已成功`. Reviewer used a second browser context.
My Work and Conversation showed Human Task `1bf39dcc-afab-45fd-b21d-454b5c892bc0`. Task
receipts included `pending` and `dispatching` before `succeeded`. Timeline showed events.
No `/human-tasks/.../actions` submit. The same gateway regression later collected this test
and it was not among the failures. H5 on the same server opened channel `h5`, showed the
start offer, and did not confirm. Evidence: `.local/s5-browser/runtime-api/result.json`.

Analyst to Frozen, this round, on `5ba2ae5`: isolated server port 18083, synthetic reader,
`test_adapter`, disposable PostgreSQL. Playwright `tools/frontend-s5-analyst-api.cjs` printed
PASS. Conversation `9072dc96-b96d-4b43-aa3b-6f7d889733f3`, business
`3af46f56-2087-4a8b-a265-df3e7b5cc17b`, versions path recorded. Model quality NOT_VALIDATED.

Three businesses, one generic capability runtime, no business-specific Core, router, table or
page: `test_newly_authored_businesses_share_real_capability_runtime` for 采购/query, 工单/action
and 剧场巡演道具交接/event. **3 passed** inside the 34-test matrix run, **69.91s**, real Flowable.
The same names' designated runtime case later passed when `S3_GATE_PROJECT` named the existing
`wf-gate-7e20ebcbbabd` gate. The browser loop itself is one generic human workflow, not three
separate browser businesses.

Exception coverage from that same 34-pass run, plus the later full regression:

| Case | Layer | Assertion |
| --- | --- | --- |
| No confirmation | `test_start_action_requires_a_separate_retained_human_confirmation_without_business_effect` | Routing and the offer do not create an instance or command; another subject cannot confirm |
| Duplicate confirm | same test | A repeated confirm returns the same invocation and does not add a business effect |
| In-flight revoke | `test_confirmed_start_cannot_be_replayed_after_current_authority_revocation` | user, role and capability-grant revocation block replay |
| Expired callback | `test_callback_is_durably_correlated_and_duplicate_cannot_advance_twice[expired]` | Expired callback is not a second effect |
| Duplicate callback | same test, `accepted` plus `conflict` | Duplicate delivery does not advance twice |
| Unknown result | same test, `unknown` and `action_unknown`; `test_task_intent_reserves_revision_and_preserves_plan_across_restart` | Unknown correlation or engine outcome stays unknown |
| Late result after cancel | same callback test, `late`; `test_cancellation_during_model_latency_preserves_claim_without_response_or_redispatch` | Late or cancelled work does not complete the claim |
| Configuration change | `test_action_test_dispatch_rechecks_test_authority_and_exact_configuration_after_confirmation` | Dispatch rechecks the exact configuration after confirmation |

Regression on this snapshot, disposable PostgreSQL and the existing Flowable, no volume delete:
`pytest apps/api/tests tests` **1296 passed, 2 setup errors** in 925.53s. Both errors were
Windows `10048` on port 55432 and **passed on immediate rerun**. `pytest -m integration` **638
passed, 1 setup error** in 858.47s; that error **passed on rerun**. Workflow adapter **54 passed,
1 failed** for missing `S3_GATE_PROJECT`; the designated 采购 case **passed** after pointing that
variable at the existing gate. Gateway with `services/workflow-adapter` on `PYTHONPATH`: the
non-artifact tests passed, including the Runtime browser test; artifact tests then **30 passed
in 31.65s** with `DSH_GATE_SOURCE` at `.local/dsh-gate-01/rebuild-source` commit `ddefc45` and
`DSH_GATE_TOOLS` at `.local/dsh-gate-01/offline-tools`. Frontend lint, typecheck and **381 tests
passed**. Production build passed with the existing chunk-size warning. F9 self-test passed.
F9 product **29/29 passed** only after the build process set `VITE_DATA_MODE=mock`; the ignored
`apps/web/.env.production.local` otherwise bakes API mode and the mock preview cannot load.
`mypy` 491 files passed. `tools/validate_baseline.py` passed. `tools/validate_s0.py` returned
`PASS_WITH_LIMITATIONS` for the two already recorded mirror and candidate-pin limits. `uv lock
--check --offline` passed. Ruff `apps/api tests tools` passed after `5ba2ae5`.

Real components: platform API, pinned Gateway forwarding 1.1.0, real Flowable, disposable
PostgreSQL, approved worker/dispatcher calls. Substitutes: `test_adapter` / `MarkerIntent`,
synthetic OIDC, `BrowserTokenVerifier` mapped to the existing trusted issuer. Those substitutes
are test-process only. Model quality is NOT_VALIDATED.

## 2026-09-28 Cursor continuation — real Flowable start and task effect

`build_start_action_scenario` accepts an engine. The existing fixture still uses the synthetic
ExternalEngine. A separate gate, `test_agent_runtime_flowable_e2e.py`, deploys and starts through
`WorkflowEngineAdapter` against the already running loopback Flowable, then completes the observed
Human Task once. Gateway pending is not the success assertion. The current S3 receipt, process
instance, My Work interaction and timeline are. Replay does not create a second effect.
This is one minimal business, candidate TEST conversation, `test_adapter` routing and a synthetic
OIDC verifier. It is not availability-enabled Portal entry, three-business reuse, Analyst E2E or
whole-Epic PASS.

Local continuation on `b5df682`. Protected paths stayed unstaged. The previously reported
node round-trip was already green. The remaining structured-mock failure was a role-reference
edit being saved; the bounded command now rejects role, capability and node-kind changes
with `unsupported` and leaves the Draft unchanged. Frontend unit suite: **372 passed / 67 files**.

The unexecuted Action admission tracer was run against the pinned forwarding 1.1.0 install
and disposable PostgreSQL. It passed. The Action-only delivery file then failed its confirmed
dispatch because that execution omitted the new admission port; the port is now installed for
that success path and in the opt-in runtime graph. Serial rerun: delivery **6 passed**,
admission **1 passed**, runtime composition **2 passed**, 73.50 seconds. Gateway 1.0.0 pin
was not modified. This is callback admission and pending Action delivery, not Flowable E2E,
model quality, browser acceptance or whole-Epic PASS.

## 2026-09-28 continuation — historical write-approval stop, not S5 acceptance

STATUS: FAIL — whole-Epic work is incomplete. Local checkpoints `47f1de0` (ordinary Runtime
composition/readback) and `0ca4656` (independent Analyst delivery) were committed; no push or PR.
Existing protected paths remain unchanged and unstaged. Frontend and Action-only work described
below remains uncommitted; it must not be mistaken for a finished release.

The environment's permission reviewer twice rejected the proposed Analyst-origin Mock
`saveNode` implementation, interpreting the earlier field-only slice as a remaining restriction
and requiring explicit user approval. No alternate tool, path or parent-agent write was used to
bypass that refusal. The new public round-trip test is retained and failing at
`apps/web/src/data/business-structured-mock.test.ts:26`: the displayed node edit has not updated
the typed S2-shaped Draft. No assertion was removed, skipped or weakened. This is a tool-authority
stop, not a newly chosen architecture or permission model.

Requested approval is limited to synchronizing an Analyst-created Mock Draft's existing node
name, execution mode and existing Rule reference with the typed definition, BPMN name and
display projection in one revision-checked atomic save. Preserve stable IDs, Human bindings,
UI references and immutable historical versions. Do not infer a Rule from text, grant a role,
change Backend contracts/schema, add dependencies or extend S6. User-facing approval phrase:
"批准节点同步：仅同步 Analyst-origin Mock Draft 既有节点字段，不扩展 Backend、权限或绑定语义。"

Fresh evidence at this stop:

- Analyst real PostgreSQL regressions: **52 PASS / 79.06 seconds**.
- Action-only TEST delivery: **6 PASS / 44.94 seconds**, actual pinned Gateway plus PostgreSQL.
  Cases cover explicit Human confirmation, no effect before confirmation, claim/source
  substitution denial, confirmed-Outbox atomic rollback, current pre-dispatch grant/config
  checks and restrictive migration 0045 rollback. These are delivery facts, not passing Action
  execution evidence or Agent availability. No Flowable E2E is claimed.
- Ordinary HTTP/factory tests passed as recorded in CP3d below. Backend CI Ruff passed; mypy
  passed on **489 files**; baseline validation passed.
- Frontend full unit suite: **370 passed, 1 failed / 67 files**. The failure is the blocked
  node-sync tracer above. Frontend lint/typecheck/build passed separately. The existing >500 kB
  bundle warning remains. Full CI is therefore not green.
- Four browser-visible Mock/Hybrid scenarios passed: retained questions after reload; pending
  Proposal with no Draft mutation until explicit accept; explicit Role binding and refreshed
  TEST-only readiness; formal Designer typed field edit returning to the same Analyst Draft.
  Browser field-options tracer was RED before the narrow control correction and GREEN after.
- Independent frontend public tests repaired stable UI node references across repeated proposals
  and cross-workspace Start/Send key races. Five new concurrency checks passed three repeated
  runs. These controlled Storage/Web Locks tests are not a real two-tab browser race claim.
- Live formal Figma B02/B03/B05/B11 context/screenshots were read. B05 and B11 renders were
  inspected; existing native multi-select/copy/density differences remain documented scope, not
  a new full visual acceptance. Generated evidence stays under ignored `.local/s5-browser/`.

Additional unfinished tracer: `test_agent_runtime_action_admission_integration.py` was written
but not executed; its new trusted admission module is not implemented. Its purpose is exact
claim admission again at the signed callback after in-flight configuration drift. It is retained
as unfinished work, not counted as a passing/full Gateway regression. Existing delivery-only
fixtures and production Action execution files were not modified for that new test.

NEXT READY: explicit node-sync write approval, then resume the same S5 Epic. Complete typed
Designer parity, freeze/version UI, trusted callback admission and Action evidence, Agent TEST/
deployment management and Portal/Conversation wiring, both real bounded E2Es/three Businesses,
full S1-S4/Gateway regressions, H5 and full browser/visual/anti-drift gates. Do not start S6.

## CP5c — independent Analyst HTTP delivery (`0ca4656`)

The trusted generation worker can discover committed accepted requests using a bounded
Repository query and their matching request events. HTTP returns accepted without calling the
model or inheriting authentication across model latency. Current original-Human authority is
checked before claim and completion; completed/failed/generating/cancelled/archived jobs are not
silently replayed. No new endpoint, migration, dependency, background HTTP task or S6 provider.

Two public HTTP/worker tracers passed, including idempotent readback, no Draft/proposal effects
from questions, independent current revoke checks, ambient transaction rejection and retained
failed attempts. All Analyst regression files: **52 passed in 79.06 seconds**, isolated real
PostgreSQL, no skips. Root CI Ruff and mypy **489 files** passed; baseline validator passed.
The batch stops on its first rejection/failure. Scheduling, provider configuration, browser
freeze and whole-Epic real E2Es are still required; this is not final acceptance. Contract:
`contracts/business-analyst.v1.md`.

## CP3d — ordinary Runtime delivery and current interaction readback (`47f1de0`)

An independent worker now consumes retained ordinary messages using exact TEST model bindings;
the authenticated interaction GET returns only selected current S3 projections. A historical
response is denied immediately after availability disable without erasing history. Candidate
tests and normal Runtime remain distinct. A typed operator factory and explicit `create_app`
injection install one consistent graph, never an implicit model, grant or availability. No HTTP
worker endpoint, BackgroundTask network call, automatic Action confirmation or dispatch is added.

Public ordinary worker test passed with actual pinned Gateway prerequisite evidence. HTTP owner/
denial/disable tests: **2 passed in 21.98 seconds**. Factory plus main opt-in injection tests:
**2 passed in 17.45 seconds**. Anonymous/other owner and forged HTTP worker/confirmation requests
deny; an unconfigured callback still returns 503. Source model/OIDC/Workflow Ports are test
substitutes, not real Flowable E2E or model-quality evidence. No new migration or dependency.
The bounded worker batch currently stops on its first rejection/failure; durable facts remain and
no attempt is silently reset. Full delivery scheduling, Agent-only Action proof, frontend and the
whole-Epic gates remain unfinished. Contract: `contracts/conversation.v1.md`.

## CP4f — actual Agent Query TEST evidence and explicit availability (`7aeba55`)

Exact TEST model bindings now feed retained claim/attempt/dispatch/result facts, with one actual
pinned Gateway Query scenario and full assembled dependency validation. Passing evidence does not
activate an Agent. A separate currently authorized deployment binds the exact result/configuration;
normal entry never borrows the historical tester's permissions. Current disable preserves history
and remains possible when model/publication/configuration dependencies drift. Contracts:
`contracts/agent-runtime-test.v1.md` and the additive entry contract reference.

0040 and 0044 add owned restrictive sources, immutable history and atomic Outbox. Tests reject
rehashed source substitutions and rollback partial result/availability events. 0044 down is
disposable-fixture-only and may remove populated owned availability; it is not operational history
rollback. Unknown downstream references fail atomically. No old migration, dependency or DSH Core
changed. Existing forwarding tests only extract a shared fixture helper; their assertions remain.

Public model/context checks: 49 passed. Complete application evidence/rollback checks: 14 passed
with real PostgreSQL. Fresh complete pinned Gateway evidence regression: **11 passed in 99.02
seconds** on 2026-09-28, including explicit deploy/disable, stale sources, revoked authority,
Outbox rollback, actual receipt recovery, source substitution and migration roundtrip.
Coverage remains selected Query, not Action-only Agent evidence or a complete real Flowable E2E.
Model/OIDC/Workflow test substitutes are explicit. HTTP composition, ordinary runtime, Action-only
proof, UI and all whole-Epic gates continue. This is not final S5 acceptance.

## CP4e — Conversation Human Task Actions (`37f014d`)

Task offers pin the original Task, revision, declared input and immutable selected capability;
only a separate explicit owner confirmation authorizes admission. The signed pinned Gateway
callback enqueues the existing S3 Task Action and atomically retains its reservation, command,
dispatch admission, immutable association and Outbox. Current entry/capability/S3 authority is
rechecked before effects and receipt reads. Existing Instance source and Task identity remain;
My Work retains the same completed Task. No model/chat text is treated as consent.

0042 extends owned source guards additively, rejects orphan Task admissions and forged associations,
and leaves old 0038/0039 files and Start payload/hash serialization unchanged. Rollback refuses
retained Task history before changing guards. A pre-existing Start executes under 0042, survives
down/up unchanged and still produces one effect. Task Outbox failure rolls back the original S3
reservation/command and new linkage together. Contract: `contracts/conversation-action.v1.md`.

Fresh 2026-09-28 Task/Start/projection and original S3 dispatch/Task regression: **54 passed in
232.12 seconds**, real isolated PostgreSQL, no skips. The actual pinned Gateway + Human HTTP Task
test separately passed; its Workflow Port and OIDC verifier are explicitly synthetic. This is not
real Flowable or the complete Runtime Agent E2E. Existing assertions remain intact; the old shared
Start fixture only gained an explicit type-narrowing assertion for the additive DTO union.
Repository CI typecheck (479 files), backend lint and baseline checks passed. The broader optional
strict invocation from the API directory reports pre-existing import-export/annotation issues;
it is not reported as a passing whole-project strict check. No dependency or protected work changed.

## CP5b — Analyst cancellation, safe failure and archive (`da9618d`)

Owner/current-propose cancellation and archive now retain original messages, jobs, proposals and
accepted S2 facts. Late results cannot reopen a cancelled Turn or archived Conversation. Model
faults retain a safe failed attempt without provider diagnostics, auto-retry or inferred Business
failure; a failure-recording storage fault leaves the existing generating claim intact. Completion
authority rejection is kept distinct. The Human HTTP surface adds only typed cancel/archive,
never model-output/failure submission. Existing S2 error mapping remains unchanged.

0041 preserves 0035 source guards and adds finite transitions, an immutable archive snapshot and
atomic Outbox association. Tests cover current owner/revision/authority, in-flight cancellation
and archive, rehashed source forgery, failed-event rollback, immutable history and down refusal.
Fresh 2026-09-28 complete Analyst plus two Task execution checks: **52 passed in 98.67 seconds**,
no skips, real isolated PostgreSQL. This comprises 50 Analyst tests and two separate Task tests;
the latter remain part of the uncommitted Task checkpoint. The new lifecycle HTTP test initially
expected generic 409, then was corrected to the existing S2 422 Analyst error mapping with exact
codes; no existing assertion or production error mapping changed. No browser or real-model claim.

Contract: `contracts/business-analyst.v1.md`. Frontend/worker composition, bounded message query,
full real E2Es and whole-S5 gates remain unfinished. No new dependency, global resource, permission,
publication, protected-file edit or push.

## CP4d — exact-target Conversation Query (`fb73e30`)

The Router now presents permitted instance detail and the same task projection used by My Work,
not only collection summaries. The additive closed Query preparation requires an explicit stable
target ID. Source, exact version/node, declared fields and current capability plus S3 authority
are checked at preparation, transport admission, callback and historical receipt reads. An old
receipt cannot expose a newly forbidden target or field. Query performs no workflow/task command.

0043 adds restrictive target references and independent source/receipt guards without rewriting
0037 or any stored legacy request/hash. Red tests demonstrated that recomputed hashes alone could
attach nonexistent targets or mismatched receipt summaries; the new guards reject both. Targeted
writes require the migration, populated target history refuses down, and empty up/down/up plus
unknown downstream-reference rollback refusal preserve prior guards. No new dependency or grant.

Fresh 2026-09-28 PostgreSQL/public HTTP targeted Query, unchanged Invocation/integrity/HTTP, Router
security and task-projection regression: **37 passed in 143.70 seconds**, no skips. Scoped Ruff and
strict mypy (7 files), baseline validation and protected-path SHA-256 check passed. All 32 protected
paths remain unchanged and unstaged. Contract: `contracts/agent-invocation.v1.md`. Workflow/model
Ports here are explicitly synthetic; this is not new actual Gateway/Flowable or browser evidence.
Task execution, runtime availability, frontend and full Epic acceptance continue separately.

## CP4c — explicit Conversation Start Action (`00b59f9`)

Start offers retain an exact routed/current projection and explicit Human fields. Confirmation
is a separate owner action bound to offer hash and Conversation revision; neither operation causes
Business effects. Signed Gateway callbacks derive the stored owner and recheck current entry,
published capability/dependencies and S3 authority before atomically creating the original Runtime
command, `conversation` Instance and execution link. S3 dispatch rechecks current authority again.
The old public start route remains api/admin_test-only. A real stored confirmation alone cannot
commit an orphan trusted start; 0039's deferred association guard rejects it.

The Router now presents current start targets and the same exact Human Task projections used by
My Work. An enabled read projection is not confirmation; task Action execution remains unfinished.
The Action HTTP contract separates offer, explicit confirmation, signed forwarding and current
receipt. Gateway journal replay may retain pending after S3 succeeds; only immutable references
are compared and current Runtime outcome remains separately readable. See
`contracts/conversation-action.v1.md`. Normal runtime composition still defaults to unavailable.

0038/0039 add owned immutable causes and execution associations with atomic Outbox. Populated
Conversation effects refuse down before any guard is removed; the original source constraint
round-trips in empty fixtures. Rejected authority and retained history are not erased.

Fresh 2026-09-28 evidence: HTTP Action admission plus unchanged Query HTTP regression **2 passed
in 12.92 seconds**. The actual pinned Gateway -> Platform HTTP -> PostgreSQL Action test **1 passed
in 10.06 seconds**, preserving one command across transport replay and reading its current outcome.
The external Workflow Port in that test is synthetic, not real Flowable. An initial fixture reused
an engine's fixed process ID from its earlier publication test and correctly hit the unique guard;
using the existing distinct-ID external Port fixture fixed that premise without weakening production.
The expanded Start/Router/HTTP/migration plus unchanged S3 command/Repository regression passed
**24 tests in 107.98 seconds**. Independent fault injection across offer, confirmation and execution
Outbox passed **3 tests in 19.49 seconds**: each failing transaction leaves no new effect or consumed
idempotency key. Ruff, full strict mypy (461 files) and baseline validation passed. Full staged
source inspection and independent Action HTTP/dispatch/test inspection found no blocking issue;
these bounded checks are not a whole-S5 security review or final acceptance.
The final combined actual pinned Gateway Query + Action regression passed **2 tests in 18.20
seconds** before the scoped local commit. All 32 protected paths remained unchanged and unstaged.

No new dependency, DSH Core change, engine-private access, protected-file change or push.
Task Action confirmation, Agent runtime evidence/availability, actual Flowable E2E, frontend and
browser/visual acceptance remain required for the same S5 Epic.

## CP4b / CP5a — retained Query invocation and Analyst application (`b47a443`)

Query invocation now pins the exact routed Conversation/Turn/Agent/capability and server-generated
correlation IDs. The independently authenticated callback rechecks current stored-Human authority;
the Query result and Outbox commit atomically. Historical results are immutable but every row remains
subject to current visibility. Disabled Human/role/grant, cross-owner access, forged source/hash,
ambient-transaction dispatch and signature/correlation tampering deny. This is collection Query
only, not Action admission or inferred Business success. See contracts/agent-invocation.v1.md.

The Analyst application retains owner-bound modeling dialogue, messages, generation jobs and explicit
confirmation against S2 Drafts. Questions/proposals are not accepted facts. Resource resolution,
bindings/readiness/freeze reuse S2; explicit reject retains the rejected Proposal and permits a new
message to request a revision. Typed HTTP routes do not accept model output. The trusted worker
derives the original Human from stored cause, checks current S1 propose authority before and after
model latency, and never fabricates a login session or holds a platform transaction across it.
No implicit confirmation, resource creation, runtime publication or PROD release is introduced.
See contracts/business-analyst.v1.md. All language evidence is explicitly test_adapter.

Migrations 0035 and 0037 add only owned Analyst/Invocation history, restrictive source associations
and atomic Outbox. Up/down/up, unknown downstream rollback denial, immutable history, forged sources,
event correlation and failure atomicity are tested at the agreed public seams. Operational rollback
retains all facts. Existing migrations, S1-S4 contracts/grants and protected paths are unchanged.

2026-09-28 fresh PostgreSQL results: Analyst Service/HTTP/resource/confirmation/rejection/migration
suite **26 passed in 37.60 seconds**; Query invocation/integrity/HTTP/dispatch security **26 passed in
124.84 seconds**. Analyst worker and in-flight revocation checks passed in a later combined **5 passed
in 17.43 seconds** run (the other three checks cover the separate unfinished Action-confirmation
slice). An initial worker fixture was mistakenly started before another PostgreSQL run exited and
hit a fixture teardown deadlock; after waiting for completion, serial reruns passed without code
or test-assertion changes. PostgreSQL runs remain serialized. Ruff and strict mypy (440 files) passed
at this checkpoint boundary; later additive work receives its own checks.

Normal Query worker/model composition, Agent availability evidence, Action/Flowable execution and
frontend/browser acceptance remain unfinished. Unconfigured runtime routes fail closed rather than
silently using mocks. The real pinned Gateway-to-Platform/PostgreSQL Query test was rerun separately:
**1 passed in 13.84 seconds**; its actual HTTP/DSH/PG path uses only model/IdP test Ports and does not
write Workflow facts. This is not full Agent/Workflow acceptance. Analyst message history is ordered
but not yet paginated; model context is bounded separately. No push or whole-S5 completion claim.

The complete staged Analyst review found a repository-level confirmation association gap: a
rehashed nested proposal ID or Conversation revision could disagree with its retained source.
Both public Repository tracers first failed on PostgreSQL. The uncommitted 0035 guard now binds
the request to the exact S2 proposal and original accepted Turn revision, not a later mutable
Conversation revision. The focused integrity/normal-confirmation/migration rerun passed
**13 tests in 22.29 seconds**. No S2 behavior, legacy migration or existing assertion changed.

## CP4a — separately pinned Platform-forwarding Gateway (implementation continues)

Gateway 1.1.0 preserves wire v1 and the frozen DSH Core/source while exposing only fixed
platform_query/platform_action tools carrying a stored Invocation reference. Parent-owned IPC and
independently signed loopback callbacks cannot nominate actors, targets, grants or confirmation.
The explicit adapter profile checks the new payload pin; default 1.0.0 and its accepted artifact
remain unchanged. Typed Action command receipts preserve pending/failed/unknown states independently
of transport success. Durable lifecycle SSE is not token streaming or Business completion.

Two fresh offline builds reproduce archive 49faffa334389029be1de42946a1ae73fe130cd08ea509bc01384555461163fc
and payload fd1dab0ecf95de844cab0b2b474a2fba14d8653ca311e070fb02d32183404c05. Exact provenance and
license closure are recorded in forwarding/artifact.lock.json and the three root manifests; no
new dependency, frozen Core edit or original Gate pin change. Generated artifacts stay ignored.

2026-09-28 independent no-PostgreSQL verification: **87 passed in 55.24 seconds**, comprising
25 unchanged Gate cases, 3 forwarding build/adapter cases, 44 profile cases and 15 callback-signature
cases. A subsequent wrapper repeat exposed a 300 ms startup assumption in its deadline test:
the deadline could expire before forwarding, correctly yielding no unknown external effect. The
test now explicitly observes callback admission with a separated deadline budget, preserving all
original outcome assertions. That case passed **5 consecutive repeats**, and the complete rebuilt
forwarding wrapper passed **31 Node tests**, zero skips. Production artifact bytes were unchanged.

This checkpoint covers transport/build/profile, not complete Agent Runtime. Gateway-level callbacks
are test stubs; the separate Platform/Query integration is retained for its next checkpoint.
Real Conversation Action/Workflow dispatch, Agent runtime evidence, browser journeys and final S5
acceptance remain unfinished. Baseline/dependency static validation retains only the existing mirror
and S6-candidate limitations. No push or protected-file changes.

## CP3d — durable routing attempts and current-visible responses (implementation continues)

Migration 0036 adds immutable source-bound routing claims/responses and the additive Turn lifecycle,
without modifying 0034. The claim and routing revision commit before model latency; completion is
atomic with its response. Cancellation can win while the model runs. Faults retain a failed attempt
without provider diagnostics or automatic potentially billed retry. Completed retries reuse the
same response, never call the model again, and still enforce current owner/entry and visibility.

Public tests exposed two distinct clarification leaks: history with empty selected choices still
contained model text about a revoked candidate, and partial revocation during model latency left
another candidate available. Reads now recheck the full presented claim; completion discards model
clarification if any presented exact reference is no longer visible. History remains immutable.
Only authorized collection Queries are routed here; no Action target, confirmation, Business effect,
real model, successful Agent test or normal runtime enablement is inferred from Turn completion.

Router/history/revocation and prior transaction regressions: **4 passed in 16.65 seconds**.
Cancellation, provider fault, empty migration down/up and populated-history rollback denial:
**4 passed** in the later combined **5 passed in 18.47 seconds** run (the fifth case separately
verified real Gateway Query integration). Resumed combined Conversation/Turn/Routing/HTTP regression:
**27 passed in 110.67 seconds** on isolated PostgreSQL. Ruff, strict mypy (428 files) and baseline
validation passed. Local checkpoint: `8e26a84`; no push.
Whole-Epic acceptance is incomplete. Current model evidence is explicitly test_adapter; claimed
routing/failed-attempt recovery remains non-automatic and must not be disguised as retry success.

## CP3c — current-authority projections and Query routing (implementation continues)

Runtime dependency lookup now resolves exact published S4 bindings from current registry/test/
source/binding/permit facts, separately from consumer catalog-management permissions. Authoring gates
are unchanged; no publisher identity or grant is borrowed. Existing Deprecated bindings remain
eligible, Disabled dependencies deny, and the Frozen source hash is revalidated. A genuine S4
publication/composition tracer first failed at the authoring lookup, then passed with the runtime
dependency Port; unavailable composition and revoked source/service facts fail closed.

The ephemeral Query Router filters exact assembled/currently authorized collections before the
model sees names/data, validates closed choices and distinguishes single/ambiguous/no-match/
clarification. A new tracer exposed the in-transaction model call; it now executes outside the
security transaction and rechecks entry/dependencies/Business authority afterward. The first
public read-only Action projections return exact currently permitted start/task fields and the
single mapped enabled task action, without creating intent, command or Business effects.

Query Router/security/transaction and real S4 dependency/composition tests: **19 passed in 51.12
seconds**. These are PostgreSQL/public Model or Workflow Port tests, not real model quality or
Flowable/Gateway E2Es. Durable routing/clarification, confirmation, runtime availability and dispatch
remain unfinished S5 work. No HTTP routing bypass, dependency, migration or old regression edit.
Action projection scenarios: **8 passed in 22.17 seconds**, including exact-version/kind mismatch,
Service/disabled Human/publication rejection, current grant revocation, actual task-owner scope and
invisible input fields. The initial disabled-Human fixture attempted to disable the last access
administrator and was correctly rejected by S1; it was corrected to an ordinary explicitly assigned
Human without altering that invariant or any production guard. Ruff and strict mypy passed at the
400-file checkpoint; baseline and whitespace validation passed.

## CP5 prerequisite — atomic runtime-definition interview (`dd407e6`)

The existing S2 proposal contract now accepts `set_runtime_definition` using its unchanged typed
RuntimeDefinition. It is applied with the other operations before final Blueprint validation, so
new workflow nodes and their interaction definitions can be proposed atomically. No accepted Draft
fact changes until explicit Human confirmation; no implicit schema upgrade, permission, deployment,
binding, freeze, global resource or migration is introduced. Legacy v1 rejects the operation's
runtime payload; missing configuration and dangling nodes reject the complete proposal.

The public PostgreSQL tracer first failed at the unknown operation discriminator, then passed after
the additive type/union change. Four new Service scenarios plus unchanged v4 HTTP and runtime
Blueprint regressions: **18 passed in 4.42 seconds**, no skips. This is a prerequisite for the
Business Analyst Conversation, not proof of a model or full Analyst E2E. Other CP3/CP4/CP5 work
continues independently and is excluded from this checkpoint.

## CP3b — retained Messages and accepted Turns (`fc72f07`)

Added owner/current-entry Message/Turn Service, Repository and HTTP interfaces. A send binds one
immutable user message to its exact Conversation revision and Agent Version/hash; matching retries
return the same Turn only after current admission, while changed input conflicts. Text cannot claim
an assistant/system/tool role, supply a result or stand in for Human confirmation. Bounded ordered
history and exact-conversation reads preserve owner isolation. Pre-dispatch cancellation retains
messages/revisions and has no Business effect; running execution cancellation is a later slice.

Migration 0034 adds only owned message/turn/history/Outbox objects with restrictive source references,
exact deferred message/head-history associations, immutable evidence and atomic mutation/events.
Fixture up/down/up retains 0033/Agent sources; unknown downstream FKs block rollback atomically.
Operational rollback retains all history. No existing migration or S1-S4 contract was rewritten.

Public Service/HTTP/Repository/migration tests: **18 passed in 47.54 seconds**, real isolated
PostgreSQL and no skips. First Service tracer failed on the missing module; HTTP failed at the
authenticated missing route before minimal wiring. Current Human/audience/channel revocation,
forged source/owner/message/hash, injected system role, Outbox failure, immutable history and rollback
are covered. Original Conversation HTTP plus S1/Agent HTTP regression at CP3a: **32 passed in
28.34 seconds**. This is not final S5 or Agent/Gateway/Workflow end-to-end acceptance. Router and
runtime dependency validation are parallel unfinished work, excluded from this checkpoint.

## CP3a — owner-bound Conversation and context foundation (`207bdb3`)

Added Conversation Service/Repository/HTTP and migration 0033 with fixed Human owner, exact
Agent Version/hash, immutable creation mode/request and retained creation-time entry policy reference.
Current entry is rechecked on create/retry/read/list/history/archive; old policy snapshots grant
nothing. Owner-filtered listing exposes no cross-owner total. Archive retains all source/history
facts and does not undo Business execution. Normal entry remains unavailable until matching Agent
runtime evidence is implemented. Explicit candidate-test creation is separately authenticated and
requires current agent_test_runtime/test plus selector/audience/channel; it is not a denied-runtime
fallback or a worker/tool endpoint. No caller may supply owner, mode or successful-test fields.

ContextBuilder emits agent-context/1 with seven typed immutable provenance/trust layers. It verifies
the exact Agent snapshot, selected capability subset and Runtime Business/version/task associations.
All text remains subordinate to platform policy and cannot grant permissions, confirm Human intent
or become a Business Fact. There is no model/Provider call, secret storage, implicit capability
selection or S6 feature. Contract: conversation.v1.md. Eligibility, sensitive-data filtering/egress,
messages, routing and execution integration remain subsequent slices.

Public Conversation Service/HTTP/repository/migration scenarios: **14 passed in 39.15 seconds** with
real isolated PostgreSQL, no skips. ContextBuilder: **23 unit tests passed in 0.16 seconds**.
Both service and HTTP tracers first failed on missing implementation/routes. Source forgery,
Service owner, stale entry snapshot, mode rewriting, Outbox failure, immutable history and restrictive
rollback are covered. Ruff and full-target mypy passed (374 files). Previous entry/Agent/S1 HTTP
regression was **32 passed in 24.25 seconds**; full S5 regression/real execution/browser gates remain.

The first HTTP patch was blocked by automatic safety review over perceived candidate-test scope.
Read-only checks of the already-approved CR (independent TEST action, existing Agent test UI and
ordinary APIs) and the actual Human/entry call chain supplied missing authority evidence. Re-review
allowed the same bounded patch; no bypass or new permission decision was introduced. Protected
paths and the old Gateway artifact remain untouched. This is not whole-Epic acceptance.
NEXT READY: persisted Messages/Turns, deterministic prefilter/router/clarification and Human intent,
then real forwarding and matching runtime availability plus remaining CP4-CP7 acceptance.

## CP2b — current TEST entry configuration (`da9c295`)

Added a separate revisioned runtime configuration for an exact Agent Version/hash, with closed
Human-or-Business-Role selectors intersected with explicit TEST Human audience and Web/H5 channels.
Independent agent_test_runtime/deploy configures entry; read and test remain distinct actions.
Role/assignment revocation, disabled Human, Service identity, absent audience and unavailable
channels deny current candidate-test entry. Entry never grants a Business permission or alters an
immutable Agent. Saving configuration is not enabling it: normal entry fails closed until a later
trusted matching Agent-execution-evidence availability implementation is installed. Candidate
testing is an explicit trusted seam, not an HTTP fallback or a successful runtime acceptance claim.

Migration 0032 owns configuration heads/revisions, normalized Human/Business Role selector references
and atomic Outbox. Exact source guards, digest validation, complete selector references and immutable
history reject forged sources or partial saves. Operational rollback retains facts; fixture down
is restrictive/transactional and blocks unknown downstream references. The verified-Human HTTP API
provides exact-version PUT configuration and GET configuration/history only; closed DTOs reject
actor nomination, evidence IDs and passed/enabled flags. Contract: agent-entry.v1.md.

Public entry/configuration/HTTP/migration tests: **20 passed in 45.04 seconds**; current-role,
independent grant, identity and closed-policy tests: **27 passed in 32.66 seconds**, with real isolated
PostgreSQL and no skips. HTTP tracer first failed at the authenticated missing route after an
explicit grant, then passed with the minimal route/application wiring. Ruff and full-target strict
mypy passed. The preceding CP2a 951-test full regression and 25+2 frozen Gateway results remain
prior-checkpoint evidence, not new S5 execution or whole-Epic acceptance. Frontend is unchanged.
No new dependency, original regression assertion, old migration, provider-private data or protected
file changed. CP2 runtime evidence/explicit availability closes after stored Conversation execution;
it is not waived by this configuration slice. NEXT READY: owner-only Conversation/context/router,
stored Human confirmation, real Gateway dispatch and remaining CP2/CP4-CP7 gates.

## CP2a — Agent authoring and exact assembly (`ee7d2ff`)

Added a stable Agent aggregate, closed editable configuration, immutable revision history and exact
Agent Versions. The assembly unit is an individual TEST publication: a single Agent can select
multiple capabilities from one Business and multiple Businesses without implicitly expanding the
remaining capabilities. Freeze reloads current publication/dependency facts and stores exact
IDs/hashes. Matching current-revision freezes return one stable version; later draft edits do not
rewrite it. Disabled dependencies prevent another freeze while historical reads remain intact.

Agent management requires independent current agent_definition actions. Bootstrap/ownership grants
nothing; Service and disabled Human cannot author/read/list. HTTP inputs reject actor nomination,
Business definitions, authoritative snapshots and test/availability flags. Model/knowledge refs are
exact content references only (moving aliases reject), not proof of provider or S6 availability.
Runtime availability/entry policy and Agent-specific execution evidence remain separate, not yet
implemented by this checkpoint; no Agent deploy/enable API or automatic activation is present.

Migration 0031 owns platform_agent drafts/revisions/versions, exact dependency edges and Outbox.
Source guards and restrictive references bind immutable content to accepted revisions and actual
published capabilities. Public tests verify optimistic revision conflict, cross-Business selection,
forged associations, stale/disabled authority, create/update/freeze Outbox rollback, up/down/up source
preservation and atomic rollback refusal with downstream references. Contract: agent-assembly.v1.md;
OpenAPI derives from closed Agent DTOs. No old migration, original regression assertion, dependency,
Business contract, frontend page or protected work changed.

Combined Agent unit/PostgreSQL/HTTP/migration and publication/current-authority regression:
**49 passed in 38.31 seconds**, no skips. Ruff and strict mypy (355 files), baseline validator and
offline uv consistency (31 packages) passed. Frontend lint/typecheck/build and
285 tests / 62 files passed during this checkpoint; existing >500 kB warning remains. Complete
backend and guardrail regression: **951 passed in 683.43 seconds**, real isolated PostgreSQL,
no failures/skips. The unchanged frozen Gateway suite passed **25 tests in 17.73 seconds** and,
serially afterward, **2 S4/PostgreSQL compatibility tests in 6.22 seconds**; original artifact
hash and source pin are unchanged. All 32 protected paths match this continuation's captured hashes
and remain unstaged. These are regression results, not the new S5 forwarding/Agent E2Es. Formal Figma
A03 (28:343) design context and screenshot were read live for later integration; no UI edit or
browser visual comparison was performed. No S5 Gateway/Flowable E2E, human visual approval or
whole-Epic acceptance is claimed.
NEXT READY: separate Agent TEST runtime/entry and Conversation-bound execution, then CP3-CP7.

## CP1g — durable Action publication evidence (`d927373`)

Added explicit server-recorded Start/task Action evidence and migration 0030. The owning service
reloads a succeeded S3 command under current owner/TEST/capability/S3 authority, including after
task completion and on repeated requests. Evidence, passing test and Outbox event commit together;
failure rolls all three back without changing the already successful Business effect. Pending,
failed, unknown, forged or mismatched receipts cannot supply proof. Reconciliation remains S3's
read-only recovery; evidence recording never replays an external Action or publishes automatically.

HTTP POST action-tests/{id}/evidence accepts only an empty closed object and returns the matching
PublicationTest. Database guards compare the complete receipt to the stored succeeded command;
composite references preserve candidate/digest/actor. Query evidence/publications remain unchanged
through normalized index backfill and subsequent registration. Down restores Query-only references
only before any Action evidence exists; afterward it refuses and operational rollback retains all
facts while pausing admission/dispatch. Downstream references block rollback atomically.

Public tests cover Start/task success, explicit/idempotent evidence and publication, pending/failed/
unknown denial, current permission revocation after completion, forged receipts and mismatched
candidate/digest/actor, Outbox rollback, Query history compatibility and guarded migration down/up.
External Workflow Ports are synthetic, not real Flowable or Agent/DSH E2E evidence. No new dependency,
old migration rewrite, original regression assertion change or automatic grant was introduced.
Ruff passed; strict mypy passed on 345 files; baseline validator and offline uv consistency passed.
Combined real PostgreSQL/HTTP/migration/publication/query and unchanged S3 workflow/task regression:
**48 passed in 129.27 seconds**, no skips. This is checkpoint evidence, not the full S5 acceptance.
NEXT READY: CP2 Agent aggregate/assembly, then Conversation-bound runtime Actions and CP3-CP7.

## CP1f — candidate TEST Action intents (`5818d8a`)

Added Start/task Action input, immutable intent Service/Repository and migration 0029. A verified
Human's explicit request pins the candidate, exact version/deployment/task, action, fields,
revision and idempotency input. Enqueue atomically stores the existing S3 command, additional
dispatch admission, immutable intent and publication Outbox event. Typed fields cannot exceed
the declaration; S3 retains its validation and task authority. TEST starts correctly remain
admin_test; no Conversation source or actor nomination is accepted. Matching retries recheck
current authority and do not repeat external effects; different input conflicts.

The S5 worker Port re-resolves stored Human/candidate/digest/target, independent TEST authority,
current capability requirements/grants and readiness, followed by S3's own current checks.
Default workers deny guarded intents. Owner-only current receipt reads also enforce TEST and
Business/S3 authority. HTTP POST candidates/{id}/action-tests returns 202 ActionIntent;
GET action-tests/{id} returns the associated current S3 receipt. No HTTP worker bypass exists.

This checkpoint does not yet convert succeeded Action commands into PublicationTest evidence;
Action publication remains closed. No automatic evidence, publication or Agent availability.
Bounded Action receipt mappings reject declared Business output fields until an explicit output
mapping is implemented. Query mappings and prior schemas remain compatible. Contract and domain
glossary distinguish intent, execution receipt and evidence. No dependency or old migration was
changed. Final focused PostgreSQL/HTTP/migration/Query/admission and unchanged S3 task regression:
**36 passed in 101.70 seconds**. Ruff passed; strict mypy passed on 339 files; baseline and offline
uv consistency (31 packages) passed. Frontend lint/typecheck/build passed and all 285 tests in
62 files passed; the existing >500 kB bundle warning remains. Outbox-failure testing proves command,
instance, admission and intent roll back together; up/down/up preserves prior version/candidate
facts, and a downstream reference blocks down. External Workflow Ports remain synthetic; full
S1-S4/Gateway, real Flowable, browser and complete S5 E2Es remain CP7 obligations, not claimed here.
NEXT READY: matching durable Action publication evidence, then CP2-CP7.

## CP1e — durable dispatch admission (`73b3a7d`)

Added migration 0028 with immutable command-to-admission associations, and a trusted additional
admission Port in both existing S3 dispatchers. Guarded commands fail closed without that Port;
current checks run before durable dispatch reservation and again under the security transaction
before an effect. Existing unbound S3 commands preserve their original behavior and authority.
Unknown external effects still recover through read-only observations, never blind replay;
local participant-action recovery requires admission because it commits an unperformed effect.

This slice supplies dispatch infrastructure only, not S5 Action publication or Conversation
confirmation. The owning S5 service must atomically persist its intent/binding and implement
current candidate/publication, capability, Human and context checks. No dependency, public S3
HTTP DTO, old migration or original S1-S4 regression test was changed. Operational rollback pauses
workers and retains associations; it must never expose guarded commands to pre-enforcement code.
Contract: `contracts/runtime-dispatch-admission.v1.md`. Public PostgreSQL dispatch/migration and
unchanged S3 dispatch/task/aggregation regressions: **41 passed in 110.06 seconds**. Ruff passed;
strict mypy passed on 332 files; baseline validator passed. Tests cover missing Port, first and
last admission denial, single external attempt, uncertain-outcome recovery, local-effect recovery,
atomic enqueue rollback, immutable association and restrictive down/up. Synthetic external Ports
are explicitly test-only; no fresh Flowable/Gateway/browser or whole-Epic acceptance is claimed.
NEXT READY: CP1 Action intent/evidence service integration, then the remaining CP2-CP7 checkpoints.

## CP1d — exact-target Query runtime (`b1d949b`)

Added a trusted shared Query Service for published execution and independently authorized
candidate testing, supporting collection summaries, exact instance detail and exact task
interaction. It uses existing S3 facts/services, not copied task state. Target Business/Version
and node must match the immutable mapping; caller-supplied scope/owner facts are impossible.
Current Human, capability requirements/live grants, actual self-owned facts and independent S3
read/relationship decisions are rechecked. Output fields are the declared/currently visible S3
projection. Unmapped contract fields fail explicitly instead of disappearing during execution.

Closed target input and typed execution result are stored together; a restarted repository restores
the same candidate/digest/input/result association. Candidate testing and runtime share execution
logic, but only the former accepts Frozen candidates under explicit Platform TEST authority.
Existing query-test HTTP bodies remain valid and now accept bounded target/cursor fields. No
public end-user invocation bypass, dependency, new migration or S1-S4 change was introduced.

New PostgreSQL tests cover collection publication/disable/current authority, instance/task exact
targets under all/self-owned scopes, S3 revocation despite capability permission, immutable old
version rejection, field projection, unmapped field rejection and evidence restoration. External
Workflow observations are explicitly synthetic Provider Port evidence; platform authorization,
repositories, services and facts are real. They are not fresh Flowable or S5 Gateway E2Es.
Validation: **36 focused tests passed in 47.71 seconds**, including the unchanged S3 query,
v4 legacy-hash and current-authority regression. Ruff passed; strict mypy passed on 329 files;
baseline validator and whitespace check passed. The previous CP1c full backend/frontend/Gateway
results remain historical checkpoint evidence, not a fresh full-suite or whole-S5 claim.
NEXT READY: durable start/task Action test evidence and dispatch-time admission, then CP2-CP7.

## CP1c — query TEST publication checkpoint (`3807bb8`)

Added owned `platform_publication` migration 0027 and Domain/Service/Repository/HTTP layers.
Candidates pin exact immutable Business/Version/declaration/mapping hashes; current dependency
validation and independently granted TEST authority are mandatory. Existing S3 PostgreSQL
instance queries produce durable execution results and matching test receipts. Client-supplied
success flags reject. Explicit publish is evidence-backed and idempotent; separate disable state
immediately prevents new resolution while preserving all immutable content and prior facts.

Source guards reject cross-Business version substitution; restrictive/composite references bind
actors, exact candidate digests and passing receipts. Lifecycle changes and events are atomic,
including tested Outbox failure rollback. Disabling a required role prevents new resolution or
publication; explicit administrative disable remains possible when dependencies are unavailable.
The API uses the current verified Human boundary and adds no bootstrap grant or unauthenticated
execution seam. No dependency or old migration/test file changed.

Public tests: 4 PostgreSQL/HTTP/migration scenarios passed (6.46 seconds), covering admission,
missing evidence, wrong source association, request-flag rejection, current dependency failure,
duplicate publication/disable, atomic Outbox failure and up/down/up with downstream-reference
protection. Ruff and strict mypy passed (326 files). Frontend lint/typecheck/build passed;
285 tests / 62 files passed, with the existing >500 kB bundle warning. Complete unchanged backend
and guardrail suite plus S5 tests: **868 passed in 566.86 seconds**, real isolated PostgreSQL,
no failures/skips. Frozen Gateway regression: **25 passed in 20.45 seconds**, followed serially
by **2 S4/PostgreSQL compatibility cases passed in 5.41 seconds**. The original fixed artifact
hash, source pin and existing assertions are unchanged. Offline uv consistency: 31 packages;
baseline validator passed. Dependency validator retains only its two prior mirror/candidate-pin
limitations. All 32 protected hashes match the start snapshot and remain unstaged. Real Flowable,
new S5 Gateway forwarding and browser/visual/anti-drift gates remain later CP7 work; these prior
Gateway conformance tests do not prove Agent runtime or Business Action execution.

Contract: `contracts/business-publication.v1.md`. Implemented execution evidence is currently
`instances` Query only; actual empty query results are not Flowable Action or end-to-end Agent
evidence. Remaining query targets, Action evidence, Agent/Conversation/Gateway/frontend and full
CP7 gates remain required. This is not whole-Epic acceptance or a new approval stop.
NEXT READY: continue CP1 exact-target queries and durable Action execution evidence, then CP2-CP7.

## CP1b — approved requirement/grant separation (`f92ebdc`)

Implemented opt-in Blueprint v4 with a closed capability authorization requirement, distinct
from legacy permission references and S1 grants. Existing Business Role references are checked
at Human proposal confirmation and again at freezing. Direct create/save cannot bypass confirmation.
Generated OpenAPI includes the new typed requirement and `set_capabilities` interview operation.
No new endpoint, migration, dependency, global resource or automatic grant is introduced.

The trusted BusinessCapabilityAuthorization application seam intersects current S1 decisions
with required roles and the existing scope evaluator; it never converts a requirement into a
permission policy. Rejection evidence survives the service's own transaction. The owning runtime
must still resolve stored target/version facts and apply current S3/S4 checks before effects.
S3/S4 recognize explicit v4 while retaining their existing compiler and capability execution rules.

New public checks: proposal/diff/confirmation/freeze over real PostgreSQL and HTTP; no implicit
grants; direct-save denial; missing/stale/disabled/Platform-role references; unchanged v1-v3 hashes
captured independently from `6591e9b`; malformed/ambiguous requirements; current revoke/DENY,
missing scope facts and wrong target/version/PROD denial. 25 focused tests passed. Ruff passed;
strict mypy passed on 316 files; baseline validator passed. Affected modeling/authorization/compiler
regression: 182 passed in 40.35 seconds with real isolated PostgreSQL and no skips. Full-Epic
regression, real engine/Gateway and browser gates remain required before the final S5 handoff.

Contract: `contracts/business-modeling.v4.md`. Runtime availability, TEST publication evidence,
Agent/Conversation, live Gateway and both full S5 E2Es remain subsequent checkpoints, not implied
by this definition/authority slice. Frontend has not changed; v4 UI decoding/integration remains
CP6 and older clients must fail explicitly rather than downgrade. No new visual acceptance claim.
NEXT READY: continue CP1 TEST publication/runtime mapping under approved CR-S5-001/002.

## CP1a — historical approved current-authority foundation (`6591e9b`)

- Applied only CR-S5-001 A1+A2 to the owning Product/Domain/Architecture/Access baselines and
  baseline index; glossary terms distinguish TEST Publication, Agent Version, Agent Entry Policy
  and Conversation. These are decisions, not claims that all their runtime behavior is implemented.
- Added the exact 14 approved finite catalog actions without changing ADMIN_ACTIONS, roles,
  assignments, Data Scope, Casbin model or the old S1 policy shape.
- Added a trusted AgentAuthorization application Service that reads current PostgreSQL-backed
  S1 facts/policies, requires Human identity and TEST, records decisions and fails closed. It
  expects an owning application to resolve the target first; it is not a public actor-ID API.
- Public AuthorizationService tests first failed on all 14 unknown actions, then passed with
  the bounded catalog change. Real PostgreSQL AgentAuthorization test first failed on the absent
  module, then passed with explicit grants, wrong target, Service denial and immediate revocation.
- Added two public prerequisite guards: unresolved capability permission prevents freezing and
  cannot create a version; a Business execution grant cannot omit an exact Business Version.
  These preserve the current failure boundary; they do not implement the proposed CR-S5-002 fix.
- No new S5 HTTP route, migration, database schema, publication record, Gateway artifact, model
  adapter or frontend wiring yet. No existing regression test source or assertion was edited.

Validation: 17 focused S5 cases PASS (including real PostgreSQL), backend Ruff PASS and strict
mypy 312 files PASS; offline uv consistency 31 packages PASS; baseline validator PASS. Frontend
unchanged: lint/typecheck/build PASS, 285 tests / 62 files PASS, existing >500 kB bundle warning.
Full backend/PostgreSQL regression: 839 passed, no skips, in 607.99 seconds on 2026-09-24
(`apps/api/tests` plus root `tests`, using the isolated PostgreSQL fixture database). All 32
protected path hashes match the start snapshot and remain unstaged. Real
Gateway/Flowable/browser/H5/anti-drift gates have not been rerun at this stopped foundation;
no whole-Epic, real-Agent E2E, visual or production acceptance is claimed.

ARCHITECTURE DECISIONS: CR-S5-001 accepted; CR-S5-002 only proposed. SECURITY FINDINGS: authority
foundation preserves denial/revocation and domain separation, but this is not a security audit.
MIGRATIONS: none. API / CONTRACTS: additive access catalog documentation only, no endpoint/DTO change.
BUSINESS ANALYST E2E / RUNTIME AGENT E2E / DYNAMIC AGENT ACCEPTANCE: not run.
LIMITATIONS / DEFERRED ITEMS: CP1 publication and CP2-CP7 incomplete; no S6/S7/PROD.
NEXT READY: user decision on CR-S5-002 A1+A2; continue the same S5 Epic, not another task.

## CHECKPOINTS — implementation plan after approval

| Checkpoint | Delivered invariant and main acceptance |
| --- | --- |
| CP1 Publication/runtime contract | Exact immutable Business Capability mapping, independent current authority, durable TEST evidence/publication; Frozen alone cannot assemble; PostgreSQL/rollback and compatibility |
| CP2 Agent aggregate/assembly | Draft revisions, individually selected exact capabilities, immutable Agent Version, reference-only model/knowledge and explicit TEST availability; no Business edits/grants |
| CP3 Conversation/context/router | Owner-bound Messages/Turns, version/task refs, trusted layering, deterministic prefilter, ambiguity/no-match/clarification; explicit revision-bound Human intent |
| CP4 Gateway dispatch | New reproducible Platform-forwarding artifact; real public DSH ToolRuntime -> Platform BusinessCapabilityRuntime -> current S3/S4 checks; durable idempotency, structured results, lifecycle SSE/cancel/unknown |
| CP5 Business Analyst | Generic dynamic interview via model Port, S2 proposal/validation/diff/revise/reject/confirm/binding/readiness/freeze; no global-resource creation or business templates |
| CP6 Existing frontend | Real repositories/services behind formal Agent/Conversation/Portal/Business modeling/My Work surfaces; shared interaction components, Web/H5, default preview retained, real API denial never falls back |
| CP7 Acceptance/handoff | Both real bounded E2Es, three-business reuse with third authored after Core, unchanged S1-S4/Gateway and real PostgreSQL/Flowable, security, browser/visual/anti-drift/static/build/baseline; local commits only |

Each checkpoint is built as public-boundary vertical slices, not bulk speculative tests or a
horizontal implementation dump. Read live formal nodes before affected UI edits. Preserve original
test assertions, old immutable versions and Gateway conformance. Stage explicit owned paths only,
inspect complete staged diff and recheck protected hashes at each local checkpoint.

Migrations will use the next available ordered IDs after 0026; exact names/order belong to the
implemented vertical slice, not speculative migration files. Schema/contract changes are additive
under S5 and the approved CR only. Operational rollback retains facts; down is fixture-only.

## Historical report-checkpoint evidence ledger (before approval)

| Required handoff field | Current result |
| --- | --- |
| BUSINESS CAPABILITY RUNTIME / AGENT DOMAIN / AGENT ASSEMBLY | Planned; TEST publication and authority awaiting CR-S5-001 |
| DSH INTEGRATION / TOOL BOUNDARY | Existing accepted Gate retained; conformance tools are not real Business effects; no S5 forwarding tool yet |
| CONVERSATION / CONTEXT MANAGEMENT / PROMPT LAYERING | Planned; no formal S5 runtime persisted |
| ROUTER / CLARIFICATION | Planned; preview routing is not formal authorization |
| BUSINESS ANALYST AGENT / BUSINESS INTERVIEW | Planned; test model adapter allowed, not real-model quality evidence |
| RESOURCE RESOLUTION / CONFIRMATION | Existing S2 public contracts retained; Conversation integration not implemented |
| AGENT EXECUTION / MY WORK INTEGRATION / STRUCTURED INTERACTION | Existing S3 facts retained; no Agent-to-task authority or fact duplication introduced |
| STREAMING / CANCELLATION | Gate lifecycle-only limits retained; no token-delta claim or rollback of Business effects |
| MODEL POLICY BOUNDARY / KNOWLEDGE BOUNDARY / MEMORY BOUNDARY | References only in S5; no S6 runtime or free-form authoritative personal memory |
| PORTAL / FRONTEND INTEGRATION | Existing preview/real S3 overlays unchanged; no new visual acceptance |
| MIGRATIONS / API / CONTRACTS | None changed/applied at this report checkpoint |
| TEST RESULT | No new test written; confirmed seams retained; runtime/regression/browser suites not rerun for report-only work |
| BUSINESS ANALYST E2E / RUNTIME AGENT E2E / DYNAMIC AGENT ACCEPTANCE | Not run; no S5 acceptance evidence |
| S5 FINAL ACCEPTANCE | FAIL — decision gate; not complete |
| BASELINE VALIDATION | PASS - baseline validator and report whitespace checks; all 32 protected hashes unchanged |
| SECURITY FINDINGS | Identified risk of implicit publication/grants/actor impersonation; no production vulnerability or security fix claimed |
| FILES | Only this task record and CR-S5-001 |
| ARCHITECTURE DECISIONS | Existing frozen rules preserved; no proposed option adopted |
| LIMITATIONS | Implementation not started; historical Gate/S4 test passes are not fresh S5 passes |
| DEFERRED ITEMS | All implementation checkpoints pending approval; S6/S7/PROD remain outside this task |
| NEXT READY | Explicit CR-S5-001 A1+A2 decision; then CP1 within S5, using already confirmed tests |

## Report checkpoint validation

`python tools/validate_baseline.py`: PASS on 2026-09-24. Report whitespace check PASS; all
32 protected paths have identical SHA-256 values to the start snapshot and remain unstaged.
No code, dependency, schema, database, runtime process or existing frontend state changed by
this documentation checkpoint. Runtime/static/build/browser suites were not rerun for these
two report-only documents; earlier Gate/S4 results remain historical evidence, not fresh passes.
