# S3 — Workflow Runtime Epic

## TASK / STATUS

Phase 4 / S3 — Workflow Runtime Epic, start gate on 2026-09-23.
**STATUS: FAIL** — implementation is blocked by the user's explicit stop condition 2
(requires an S1/S2 core Domain Contract change), not by a failed Flowable gate or runtime test.
**CR-S3-001 is proposed, not approved.** No S3 product implementation has begun.

## Start gate and sources

- Exact requested base: `89da7b3c4d72030e4f87b8bd72a35b246317fdbe`.
- Branch: `codex/phase4-s3-workflow-runtime`, created from that base.
- Existing modified `docs/PROJECT_STATUS.md`, untracked Phase 3 task records
  `PHASE3-SPIKE2-dsh-runtime-adapter.md`, `PHASE3-SPIKE3-keycloak-platform-user-casbin.md`
  and untracked `spikes/**` are protected. SHA-256 snapshot covers 32 non-ignored files.
  The index was empty. This new report is the only owned change.
- Sources read: AGENTS; baseline README and task-triggered canonical baseline files;
  CONTEXT and protected Project Status; ADR index and accepted ADRs 0001–0007;
  S1 records, S2 modeling/acceptance records, GATE-WF-01 record; contracts index,
  Access Control/Business Modeling/Role Catalog v1 and Business Capability schema;
  current S2 typed definitions and S1 action validation; workflow-adapter runbook/public
  port; relevant Runtime/My Work/Dynamic Interaction code and Figma implementation mapping.
- Authority remains P0 Frozen Baseline/ADR > P1 formal Figma > P2 contracts > P3 code >
  P4 fixtures > P5 assumptions. Existing preview behavior is not production authorization.
- Scope: controlled TEST deployment, stable platform instances/tasks, real REST-backed
  Flowable execution, current S1 authorization, independent states, concurrency/idempotency,
  timers, transactional evidence, shared My Work and existing generic frontend integration.
- Acceptance: all 15 requested real runtime scenarios; procurement, ticket and a third
  dynamic Business; unchanged S1/S2 regression, PostgreSQL/rollback, adapter, backend/frontend,
  baseline and Figma anti-drift checks. No weaker substitute is selected here.
- Exclusions: PROD publication, S4 capability execution, DSH, Agent/Conversation/RAG/plugin/
  channel runtime, new production dependencies, private engine databases, push and PR.

## CONFLICT REPORT — CR-S3-001

### Required decision

May S3 make bounded, backward-compatible extensions to **S2's versioned Blueprint definition**
and **S1's finite task-action authorization contract**? The Epic asks for these runtime
capabilities but separately instructs stopping before changing either core contract.
That explicit stopping condition applies; general implementation authority is not an override.

### Evidence and effect

| Source at the requested base | Observed boundary and requested difference |
| --- | --- |
| `contracts/business-modeling.v1.md`, Domain and mutation rules | Blueprint v1 is closed and typed; complete definitions are frozen with an integrity hash. |
| `apps/api/agent_platform_api/business/domain.py:10–13`, `:160–172`, `:288–302` | Unknown fields are forbidden; schema version is exactly 1. WorkflowNode has role/policy/requirement and precondition references, but no typed assignment mode, designated users, action set, delegation/participant or return configuration. |
| S3 request, Human Task and Task Assignment sections | Allowed actions must depend on Business Version and Node Configuration; designated/rule/pool/multi-person/any-one assignment is required where applicable. |
| `apps/api/agent_platform_api/authorization/catalog.py:42–49` | Human Task catalog contains only read, claim, complete, approve, reject and return. |
| `apps/api/agent_platform_api/authorization/service.py:84–85`, `:146–162`; `contracts/access-control.v1.md`, Decision target contract | Unknown actions deny; policies for unknown actions are invalid. S3 additionally names submit, release, transfer, delegate, add participant, withdraw and cancel. |
| `docs/baseline/DOMAIN_MODEL.md:166–169` | Task assignment, ownership, approval constraints and current checks are authoritative facts; arbitrary UI metadata cannot replace them. |
| `docs/frontend/FIGMA_IMPLEMENTATION_MAP.md`, Runtime approval R02/R03/R09/R11/R12 | Existing examples require same-instance return/resubmit, immutable versions and current task authority. They are not a general multi-person/delegation definition contract. |

The missing fields alone are not proof that BPMN cannot encode assignment. However, defining
new platform semantics inside opaque BPMN extensions would still introduce a **new definition
contract**. Putting them in prompts, generic string settings, frontend fixtures or an unversioned
runtime side table would not preserve the required validated, immutable Business Version authority.
Using `complete` or generic `execute` for every new operation would silently broaden old grants:
permission to complete a task must not automatically authorize delegation or cancellation.

This report does **not** assert a conflict between Frozen and controlled TEST deployment.
S3 expressly authorizes that deployment boundary; Frozen alone still grants no execution or PROD
eligibility. Likewise, new runtime tables, REST operations, pagination, APIs and tests are ordinary
authorized S3 work once the contract boundary is resolved. GATE-WF-01 remains PASS.

### Option A — recommended, approve A1 + A2 together

**A1 — explicit versioned S2 runtime-definition extension.** Permit a new Blueprint schema
version for typed node assignment, applicable action configuration and explicit outcome/status
mapping needed by S3. Preserve all v1 reading, validation, history and immutable hashes. Authoring
an executable definition is an explicit new Draft revision and Frozen version, never a rewrite
of an existing Frozen artifact. Missing mandatory runtime configuration fails deployment readiness;
there is no inferred administrator, implicit permission, arbitrary script or hidden default action.

The typed definition must distinguish assignment selection, task actor relationships, permitted
actions and workflow outcomes. Explicit references bind platform users, existing global Business
Roles, organization scope and policies. Node outcomes/return targets and editable fields must be
validated against the exact workflow and data definition, not procurement/ticket conditionals.
Configurations that cannot be unambiguously interpreted remain non-executable. Approval of this
contract extension does not delegate undefined major product semantics: any genuinely unresolved
cross-module state decision still follows the original stop condition 6.

**A2 — explicit S1 action-catalog extension.** Retain the existing six Human Task catalog actions
and add distinct `submit`, `release`, `transfer`, `delegate`, `add_participant`, `withdraw`, `cancel`
actions for the corresponding requested operations. Catalog membership never grants permission.
Require explicit Business/Version-scoped policies plus current actor/assignment/node/state checks.
No alias to `complete`, wildcard, administrator bootstrap expansion, Platform-to-Business grant,
Service-as-Human or cached ALLOW is introduced. New runtime resource mappings must use the owning
domain and explicit policies; existing `business_resource` read/execute grants cannot be silently
expanded into deployment, cancellation or intervention administration authority.

Keep the existing identity/organization/role DTOs and S1 policy semantics unchanged. If typed task
relationship facts need extension, constrain it to representing the approved assignment modes;
do not relax existing deny rules. Record the exact public contract before implementation and tests.

**Option B — owner supplies a narrower acceptance or alternative contract.** For example, limit
runtime to existing action vocabulary and existing expressible definitions. This is not the full
requested S3 and requires an explicit scope/acceptance change; it cannot receive a full S3 PASS.

Decision requested: approve **CR-S3-001 A (A1+A2)**, or specify B. No option is applied by this report.

### Impact, rollout, compatibility and rollback

- Domain/contracts: after approval update owning baseline/CONTEXT terminology as needed, versioned
  Business Modeling and Access Control contracts, generated OpenAPI, and a runtime contract.
  Record durable decisions in an ADR only where justified. Do not modify protected Project Status.
- UI: retain formal page layouts and generic components, and backend-derived action availability.
  Update integration/gap/mapping evidence after implementation. No Figma edit or redesign authorized.
- Persistence: additive platform-owned runtime migrations, stable platform IDs, exact version/engine
  mappings, retained timeline/audit and atomic Outbox. Do not rewrite old migrations or S1/S2 facts.
- Security: every new action requires current S1 authorization. Explicit grants and configuration,
  rather than aliases, prevent old permission sets from acquiring new authority accidentally.
- Dependencies/operations: existing approved stack and REST adapter only; no new package or middleware.
  Controlled synthetic local TEST validation, no production deployment or credentials.
- Existing versions/instances: v1 artifacts retain their exact identity/content. An incompletely
  configured v1 stays readable but fails runtime readiness, unless an explicit validated compatible
  interpretation already exists. Never backfill semantics into frozen data or migrate running instances.
- Rollout: approved contracts first, then public-seam tested runtime slices, then opt-in real frontend.
  Rollback stops new runtime commands and preserves versions, instances and pending evidence. A reader
  that cannot understand a new schema must reject it, never reinterpret it as v1. Destructive down
  is restricted to guarded disposable databases; unknown references must block down atomically.

## Checkpoints and validation after approval

1. CP1: approved contract/baseline extensions, compatibility and explicit runtime-definition tests.
2. CP2: TEST deployment, stable instance/start contract and exact engine/version mapping; real REST
   tracer bullet, current authorization, idempotent writes and reconciliation of uncertain outcomes.
3. CP3: persisted tasks and assignment, server-derived actions, concurrency/revocation/self-approval
   negatives and atomic evidence. No unresolved assignment may skip a node or acquire extra privilege.
4. CP4: real timers, independent status mapping, failure/intervention/recovery and timeline; restart
   persistence, immutable old-instance pinning and Outbox rollback checks.
5. CP5: existing Runtime/My Work/Dynamic Interaction frontend real API wiring and visible browser QA;
   same task IDs in global and Agent-filtered projections; no Conversation Runtime implementation.
6. CP6: A/B/C dynamic real acceptance, all 15 requested scenarios, unchanged S1/S2 plus adapter/PG,
   migration up/down preservation, backend/frontend full checks, baseline and F9 anti-drift.

Use public Service/Repository, HTTP, migration, WorkflowEnginePort and visible browser seams.
Do not weaken existing tests or substitute Mock behavior for real integration acceptance. Each
checkpoint stages explicit owned paths, reviews the complete staged diff, verifies protected hashes
and creates a local commit. Stop at S3 handoff; do not begin S4.

## Current handoff

| Required field | Current result |
| --- | --- |
| TASK / STATUS | S3 Workflow Runtime Epic / FAIL: pending CR-S3-001, not a runtime-test failure. |
| BRANCH | codex/phase4-s3-workflow-runtime |
| COMMITS / CHECKPOINTS | CP0 report-only; enclosing commit supplies the SHA. CP1–CP6 not started. |
| WORKFLOW DEPLOYMENT / BUSINESS INSTANCE | Not implemented; existing GATE-WF-01 is not platform runtime acceptance. |
| RUNTIME STATE MODEL / HUMAN TASK | Required separation recorded; no runtime state machine created. |
| TASK ASSIGNMENT / TASK ACTIONS / AUTHORIZATION | S1/S2 untouched; A1/A2 pending approval. |
| CONCURRENCY / IDEMPOTENCY / TIMER | No new S3 implementation or validation. |
| RUNTIME EVENTS / FAILURE / RECOVERY | No new runtime Outbox or recovery implementation. |
| TRIGGER CONTRACT / TIMELINE | Not created. |
| DYNAMIC INTERACTION / FRONTEND INTEGRATION | Read-only source inspection; no frontend changes or live visual acceptance. |
| MIGRATIONS / API / CONTRACTS | None added, changed or executed. |
| TEST RESULT | Report validation only; S1/S2, adapter, PostgreSQL, frontend/backend and browser suites not rerun at this stop. |
| DYNAMIC WORKFLOW ACCEPTANCE / S3 FINAL ACCEPTANCE | Not executed; S3 is not complete. |
| BASELINE VALIDATION | PASS: tools/validate_baseline.py on 2026-09-23; whitespace check PASS. |
| SECURITY FINDINGS | Aliasing new actions to old grants risks privilege expansion; no vulnerability exploit or penetration test claimed. |
| FILES | Only docs/tasks/S3-workflow-runtime.md. |
| ARCHITECTURE DECISIONS | No new decision adopted. Flowable REST/private-database boundary and TEST-only scope preserved. |
| LIMITATIONS | All S3 implementation and runtime acceptance remain pending. |
| DEFERRED ITEMS | Original excluded Epics, PROD and unapproved dependencies remain excluded. |
| NEXT READY | User decision on CR-S3-001, then resume approved S3 only. |

Domain-modeling was used to distinguish assignment/action/outcome definition from runtime facts
and expose the contract boundary. No baseline, ADR, schema, production code, lock or Figma source
was changed. No new dependency, database operation, push or PR occurred.
