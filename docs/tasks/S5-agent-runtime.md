# S5 — Agent Runtime Epic

## TASK / STATUS / BRANCH

- TASK: Phase 4 / S5, complete Agent Runtime Epic, started 2026-09-24.
- STATUS: FAIL - whole-Epic acceptance is not yet complete. CR-S5-001 A1+A2 was explicitly
  approved on 2026-09-24. Its authorization foundation is implemented; the newly evidenced
  CR-S5-002 permission-reference decision now blocks further implementation.
- BRANCH: `codex/phase4-s5-agent-runtime`, created at requested GATE-DSH-01 `9e419f7`.
- COMMITS: `51b959d` report; approved authority foundation/decision checkpoint follows locally,
  with its exact commit supplied in the handoff.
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
The pause is required by AGENTS/Execution Protocol, not by an unapproved test seam or model pin.

## CONFLICT REPORT / decision gate

[CR-S5-001](CR-S5-001-test-publication-and-authority.md) records A1 TEST publication/assembly
eligibility and A2 finite independent authority plus owner-only Conversation/Agent entry rules.
Status: APPROVED A1+A2 on 2026-09-24. Only that bounded decision is accepted.
Ordinary new APIs, additive S5 persistence, the permitted test model adapter and Platform-forwarding
DSH tools are implementation work, not separate blockers. S3 TEST deployment remains valid.

During CP1, the mandatory pre-freeze capability authorization reference was traced through the
actual S2/S4 resource catalog and S1 exact-version grant contract. No authoritative mapping exists.
[CR-S5-002](CR-S5-002-capability-authorization-requirement.md) records this distinct permission
definition/activation decision; it remains PROPOSED. Do not implement v4 or its suggested
authorization requirement before approval. This does not reopen approved A1+A2 or waive them.

## CP1a — approved current-authority foundation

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
