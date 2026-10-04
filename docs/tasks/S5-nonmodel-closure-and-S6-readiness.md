# S5 non-model continuation and S6 readiness review

Status: PASS_WITH_LIMITATIONS for this checkpoint; overall S5 remains FAIL.
Gate A NOT_PASSED; Gate B NOT_STARTED. S6/S7/PROD implementation NOT_STARTED here.

## Authority, sources and protected work

The user approved the proposed next step on 2026-10-04 at 03:55:14 UTC: verify CP3,
close bounded non-model S5 gaps, and prepare a concrete S6 implementation/acceptance
list. Product development and final real-model integration may be staged separately.
This records that direction without replacing earlier evidence or waiving any gate.
It does not authorize this checkpoint to start S6/S7, Gate B, real model tests,
credential access, provider adaptation, new contracts/permissions/migrations or dependencies.

Start branch: `codex/s5-remediation-real-test-delivery`.
Start HEAD: `85663cc8dfec1c784430b806e9232ec724623268`.
The prior CP3 task was stopped by the user. No active Git/Python test writer was
visible; existing host Vite and application helper processes were preserved. A process
inventory alone cannot establish the state of another application session.

Read AGENTS, canonical README, CONTEXT, historical protected PROJECT_STATUS,
Product/Domain/Architecture/UI/Frozen UI/Tech Stack/Dependency/V1 DoD/Execution
baselines, ADR index and immutable-version ADR, active S5 closure/remediation/CR,
CP3 report, owning HTTP/Conversation/Runtime contracts and frontend mapping.
P0 > P1 > P2 > P3 > P4 > P5 remains in force. No conflict requiring a new S5 rule
was found in the repaired behavior; no Figma, public DTO or backend semantics changed.

The CP3 protected snapshot contains all original 37 paths and four paused provider
drafts. All 41 hashes matched at start. These drafts remain unvalidated, unchanged,
unstaged and excluded from this checkpoint:
`provider_boundary.py`, `provider_http.py`, `deepseek_protocol.py` and
`tests/test_deepseek_protocol.py` under `apps/api/` (source files in `agent_platform_api/`).
No reset, clean, stash, push, PR, volume deletion or shared-service stop occurred.

## Independent CP3 verification

The actual commit has the reported parent `53b70c2` and 25 changed files. All 25
current file hashes match `.local/s5-cp3-20261004/checkpoint-final.json`.
Every recorded input of the final eight-group CP3 browser run matched before this
checkpoint's edits. Raw PG/HTTP, collection, frontend and browser evidence exists.
The old collection records 1300 non-model tests; the old full regression is retained
as historical evidence, not reported as newly rerun. Fresh targeted validation below
independently exercises the read boundary, source isolation and recovery behavior.

Code inspection confirms the closed exact-configuration GET, ordinary Human entry,
current source/dependency re-resolution, exact Business/version intersection, shared
per-row permissions and original IDs/cursors. Frontend checks configuration/version/
hash on every page and rejects drift or cursor cycles. No model call or business
mutation was added to the reader. Existing completed history/action permission and
unavailable composition remain independent. Empty-draft freeze prohibition is retained.

## Fixed non-model gap and validation

`useRuntimeRead` previously associated state with identity and reader but not refresh
revision. Clicking Refresh left old task rows/actions visible until the request
settled. A new browser check holds the refreshed HTTP response, then revokes access.
It failed with one stale row still present (`browser-refresh-red.txt`).

The shared hook now includes refresh revision in accepted result state. A refresh
immediately presents loading without old data, and only its corresponding response
can populate the view. Existing identity/source checks and late-result cancellation
remain. This neither grants permission nor changes backend authorization semantics.
The fixture delays the response before evaluating its simulated current denial.

Fresh evidence root: `.local/s5-nonmodel-20261004/`.

| Validation | Result and evidence boundary |
| --- | --- |
| CP3 + Runtime reads + retained Task confirmation/execution + Turn integrity | **45 passed in 75.70s**, `pg-http-recovery.txt`; real isolated PostgreSQL and CP3 TCP HTTP; identity, availability, intent selection and external engine ports are explicitly controlled doubles. No provider or model-adapter test suite ran. |
| CP3 browser | **9 groups PASS**, `browser-refresh-green.txt`; exact version/Agent switches, shared IDs, source mismatch, delayed refresh/revocation, identity reset, Portal refresh and H5. Actual React/App with HTTP transport doubles. |
| Existing S5 browser | **14 groups PASS**, `browser-recovery.txt`; confirmation lock, late preparation, lost response/key reuse, failed Turn without automatic retry, persisted recovery/GET-only reload, H5, exact TEST navigation. HTTP transport doubles; no model execution. |
| Frontend | **78 files / 456 tests PASS**, lint/typecheck/build PASS; `web-*.txt`. Existing large-bundle warning unchanged. No backend provider/model tests were invoked. |
| Repository rules | Baseline PASS, REST-only Workflow scan PASS on 910 code files, root guardrail test PASS and whitespace check PASS. |

Current Web/H5 screenshots were agent-inspected for the affected shared page; this
is not full Figma conformance or human visual approval.

Detailed commands, source/log hashes and inherited evidence checks are recorded in
`validation.json` under that ignored root. The PG/runner IDs, task labels, immutable
images, network namespace, tmpfs, no published ports/no shared data mounts and readonly
source were rechecked against CP3 isolation evidence before tests. A real query returned
database/user `s1_identity_test`, address `127.0.0.1`, port `55432`. No old volume/container
was reset or deleted; test-owned fixture migrations run only within that isolated DB.
No backend production code changed, so the historical 1300-test set was not repeated.

## S6 existing product surfaces: read-only findings

These are source findings, not S6 implementation or new human visual approval.

| Surface / source | What exists | Actual remaining gap |
| --- | --- | --- |
| `/settings/models`; `features/System.tsx`, `data/system-admin.ts` | Model ID/provider/Base URL/environment/location/credential-reference form, revisions, verification and gateway preview | Model Registry/verification/credential APIs explicitly unsupported in API mode. Preview credentials are metadata, with real-secret input disabled. Connection evidence is synthetic; gateway synchronization is a preview record. |
| `/settings/model-policy`; `System.ModelPolicy` | Task-model selectors, concurrency/timeout/budget inputs, revision preview | No authoritative model-policy persistence/effective-policy/verification API or runtime pool binding from this page. A saved preview revision does not change a running policy. |
| `/agents/:id/model-policy`; `AgentWorkspace.tsx`, `AgentModelWorkspace.tsx`, `data/agent-workspace.ts` | Full preview policy editing; real Builder separately displays exact `model_policy` resource/version | Only Builder has the real Agent-specific branch. The policy route uses generic records, whose API adapter does not implement Agent/model listing. Existing Agent Draft API can retain exact references; real policy selection/validation remains missing. |
| `/resources/knowledge`, `/resources/knowledge/:id`, `/resources/requirements`, `/resources/retrieval`; `KnowledgeWorkspace.tsx`, `data/resources.ts` | Library/source/document/settings/version/verification/binding UI | Mock parsing/index transitions and text matching; PDF is explicitly simulated, web source does not fetch. No complete formal File/Attachment/Knowledge API, durable ingestion worker, immutable index/citation or permission-filtered retrieval. |
| `/resources/plugins`, `/resources/assets`, `/resources/dependencies`; `IntegrationWorkspace.tsx`, `resource-registry.ts` | Existing contextual registry/version/dependency/impact views | Preview generic records/links do not constitute a typed plugin lifecycle/executor or complete authoritative cross-resource dependency graph. Do not add a new global sidebar or business-specific plugin/template. |
| Business resources/bindings/readiness; `business/api.py`, `business/resources.py`, `business/readiness.py` | Real S2 search/confirm/bind/freeze seams, exact references, missing-dependency behavior; S4 has real governed capability/data-source services | Extend the owning authoritative catalogs instead of replacing these seams. Base PostgreSQL modeling catalog currently resolves roles/services; unsupported registries stay unavailable. Knowledge/model/plugin facts cannot be fabricated from browser preview records. |

Generic frontend `HttpRepository` explicitly rejects unsupported modules; `MockRepository`
persists preview records in browser localStorage. Neither is a production secret store.
Agent TEST model policy is explicit `test_adapter` composition; Analyst has a closed
model Port. Neither establishes a general S6 registry or real supplier readiness.

## Proposed next S6 batches and acceptance (not authorized implementation)

1. **Define the minimum S6 CR packet first.** Enumerate exact owning contracts,
   permission actions/scopes, persisted tables/migrations and rollback, versioned
   model/credential/knowledge/plugin references, and the existing formal boards to
   reuse. Preserve historical payloads/grants and all S5 evidence. Split provider
   adaptation/model tests from registry work while the user's pause remains active.
2. **Model Registry and policy metadata.** Reuse the three existing model/policy
   surfaces; persist server-owned drafts/revisions and exact references, separate
   Platform AI and Agent Runtime pools, keep unverified resources unavailable.
   Acceptance: real PG/public HTTP create/read/revise/restart retention, stale revision
   conflict, cross-scope denial, revoked reference, tightening-only effective policies
   and browser reload from API. No synthetic result may enable a real provider.
   Credential work needs an explicit secure-store/owner decision; ordinary APIs return
   only references/status, never secret bytes. Current 4 paused files stay excluded.
3. **File and Knowledge lifecycle.** Define File/Attachment/Knowledge separation,
   actual stored-content ownership, source revisions and durable ingestion claims.
   Reuse upload/source/settings/version UI. Acceptance: missing/oversize/unsupported
   source denial, resumable/idempotent job state, failure/restart recovery, immutable
   published version/index, old citations preserved and no fabricated PDF success.
   Parser/storage/index dependencies require their own approved gate before use.
4. **Authorized retrieval and confirmed binding.** Reuse Retrieval/Requirements and
   S2 binding endpoints; add approved authoritative knowledge catalog integration.
   Acceptance: current per-document/version access checked before result/citation,
   revoked/expired/cross-Business knowledge denied, explicit coverage/validity/access
   confirmation, frozen references unchanged after a new index/version. Requirements
   originate in Business modeling; no manual global requirement creation. Retrieval
   hits are evidence, not automatic fulfillment or Business Facts.
5. **Generic plugin and dependency binding.** Reuse contextual Plugin/Asset/Dependency
   views and S2 typed Business configuration. First bound manifest/version/configuration
   validation and impact reads; do not invent a general code-upload executor. Acceptance:
   exact source/version/schema validation, current scope, disable/revision impact,
   immutable historical references and no enterprise-global resource creation by AI.
   Runtime execution, new grants or external effects need the explicitly approved
   contract; S7 channels/releases are excluded from this batch.

For each future authorized batch, label real PG/API/browser validation separately
from parser/provider/model doubles. The first actionable next step is review/approval
of the bounded contracts/permissions/persistence packet, not silently switching the
preview pages to writable generic CRUD.

## Retained acceptance and stop boundary

CP1/CP2/CP3/CP4/CP5 have bounded implementation/evidence; this checkpoint improves
shared refresh behavior and verifies selected non-model paths. It does not complete
S5 or V1. Real models and their integration/quality/cost/egress tests remain paused.
Complete three-Business Web/H5/Flowable/Gateway system journeys, independent third
Business after Core freeze, real SSO, human visual approval and formal persistent
deployment/readiness/restart remain outstanding. No third scenario was invented.

The user's staged-development direction permits planning later product work while
these items stay explicit. It does not mark Gate A passed or authorize Gate B before
Gate A. S6/S7 execution requires its own approved task/CR; no stage order or acceptance
criterion was rewritten here. Stop after this checkpoint; do not automatically start S6.
