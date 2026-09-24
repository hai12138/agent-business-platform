# CR-S5-002 — pre-freeze capability requirements versus live execution grants

## Status

APPROVED A1+A2 by explicit user decision on 2026-09-24. CR-S5-001 remains approved.
Option B is not selected. The proposal below is retained as decision history; approval is not
S5 acceptance and does not authorize automatic execution grants.
Its finite action catalog/current-authority foundation is implemented; 839 backend/PostgreSQL
and 285 frontend regression tests passed at this checkpoint.
This report concerns an additional mandatory dependency inside existing capability declarations.

## CONFLICT REPORT / concrete reproduction

1. `apps/api/agent_platform_api/business/domain.py`, `CapabilityDeclaration`, requires
   `authorization: ResourceReference` for every Query/Action declaration.
2. `business/readiness.py`, `references`, classifies that exact reference as
   `ResourceKind.POLICY` (`business_permission_policy`); `evaluate` requires it to resolve before
   Test Ready. `business/service.py`, `freeze`, checks readiness **before** assigning a new
   Business Version UUID. This preserves the accepted S2 freeze contract.
3. `persistence/business_resources.py` resolves real Business Roles and Service Identities only.
   `capability/modeling_catalog.py` adds real Enterprise Capabilities and delegates other kinds
   to that base. Neither resolves a Business Permission Policy reference. S2's three-business
   acceptance explicitly uses a **synthetic** policy resource in
   `apps/api/tests/test_business_dynamic_acceptance.py`; it is not real publication evidence.
4. S1 `authorization/service.py`, `validate_policy`, requires an exact Business ID **and**
   Business Version UUID for every Business-domain `PermissionPolicy`. These are live execution
   grants/revocations, not a pre-freeze modeling catalog. The next Frozen version ID does not yet
   exist when the mandatory pre-freeze dependency is evaluated.
5. `docs/baseline/DOMAIN_MODEL.md`, Business Permission Policy / Runtime Permission, and ADR 0004
   require separately versioned Business policy semantics, current facts and no prompt grants.
   CR-S5-001 requires authoritative dependency evidence and forbids implicit grants; it did not
   define a pre-freeze authorization requirement or change this existing reference's meaning.

Public-seam reproductions in new `test_agent_publication_prerequisite.py` pass:

- A structurally ready real PostgreSQL Business with a capability authorization reference has
  MissingDependency, freeze rejects `test_ready_required`, and no Frozen version is created.
- A Business Capability execution policy without exact Business Version rejects validation.

This is not a missing ordinary CRUD endpoint. Implementing a resolver alone still requires deciding
whether the reference denotes an authoring requirement, a live grant, or a new policy-definition
aggregate. Treating a random/preallocated future UUID as an existing version, using another
version's policy, fabricating an authoritative catalog row, dropping the requirement or publishing
a synthetic Frozen snapshot would choose or bypass that permission meaning without approval.

## Recommended A — explicit non-granting authoring requirement (A1+A2)

### A1 — opt-in typed authorization requirement

Add an opt-in next Blueprint schema version (v4) with an explicit **Business Capability
Authorization Requirement**. It is a Business-owned definition of constraints that must hold
when that capability runs, **not** an S1 PermissionPolicy grant or a new enterprise-global asset.

- For v4 capability declarations, accept exactly one of legacy `authorization` reference or
  the new closed `authorization_requirement`. No inference between them. Legacy v1-v3 payloads,
  validation, hashes and unresolved-reference behavior remain unchanged.
- The new requirement identifies the exact operation/resource category, nonempty explicit
  `any_of_roles` references to existing enterprise-global Business Roles, and an explicit
  existing V1 Data Scope constraint. It contains no user assignments, allow/deny grant, engine
  expression, script, wildcard future action or caller-supplied authoritative facts.
- Query maps only to Business Capability query; Action maps only to action and the explicitly
  selected existing S3 operation. The execution mapping cannot invent Human Task actions.
  Required roles must be confirmed, enabled, exact-version resources during modeling/freeze.
  Their runtime eligibility additionally uses current role/assignment/membership state.
- The requirement is immutable as part of the exact Frozen Business Version. It does not need
  a future Business Version ID or an existing execution grant to be structurally Test Ready.
  This does not make it executable or bypass independent TEST execution/publication evidence.
- Do not silently reinterpret legacy `business_permission_policy` references as requirements.
  They continue to require their actual authoritative resolver. No global Policy Center or
  policy-library CRUD is introduced merely to make this S5 path pass.

### A2 — explicit confirmation and runtime intersection

- Business Analyst may propose the requirement using existing resources; validation/diff and
  explicit authorized Human confirmation apply it to the Business Draft. Reuse existing S2
  propose/confirm authority. The Agent Builder cannot modify it, create roles or assign users.
- After an exact Business Version exists, a separately authorized administrator configures
  its real S1 Business policies through the existing policy-management boundary. Neither
  confirming/freezing the requirement nor publishing/testing the Agent installs those grants.
- Runtime requires **both** the pinned requirement constraints and current exact S1 grants,
  followed by current S3 task/instance rules and S4 machine/egress checks where applicable.
  Requirement matching alone never permits an action. Current explicit DENY, disabled actor,
  revoked role/membership and missing authoritative scope facts still deny.
- Reuse the already-approved S1 Data Scope meanings; no new scope, descendant inference or
  administrator exception. A requirement may narrow current authority, never expand it.
  Unsupported/missing authoritative scope relationships deny rather than infer ownership.
- This adds no finite action beyond approved CR-S5-001 and does not broaden bootstrap,
  existing modeling grants into execution grants, Human/Service eligibility or TEST/PROD access.

## Alternative B

Define and approve a separate Business Permission Policy authoring/version/reservation lifecycle
first, including how an exact version-scoped grant can be referenced before freezing. Then resume
S5 with that accepted contract. This is broader than A and remains a prerequisite decision, not
permission to invent a future UUID or weaken exact-version validation in S1.

## Impact / compatibility / rollout / rollback

- Additive opt-in Blueprint v4 definition/serialization/readiness and public API decoding;
  existing v1-v3 definitions, S1 policy models, migrations and running instances remain unchanged.
  No old snapshot rewrite, automatic capability conversion or downgrade coercion.
- The same existing Business proposal/diff and Agent read-only contract views display the typed
  requirement. No new navigation, generic policy editor, Figma-file change or business-specific UI.
  Live formal contexts must be inspected before affected frontend edits.
- PostgreSQL persistence reuses the versioned Blueprint payload boundary; add only separately
  needed S5 publication/runtime objects. Do not add a duplicate permission engine or registry.
- Update Domain/Product/Architecture/Access baselines, CONTEXT, opt-in modeling contract,
  capability runtime contract and affected mapping/tests after approval only.
- Public tests: no grant from requirement/confirmation/freeze; absent/foreign/malformed requirement
  rejects; roles must preexist; unsupported scope fails closed; current permission/role revocation
  and explicit deny win; no Agent editing; exact v1-v3 hash compatibility; old unresolved references
  remain blocked. Run unchanged S1-S4, real PG/Flowable/Gateway and full S5 acceptance afterward.
- Operational rollback stops v4 authoring/admission while retaining snapshots, grants, receipts,
  Business Instances and audits. Older readers must reject v4, never treat it as v1-v3. No production
  down or running-instance migration. Unknown external writes remain held and are not replayed.
- No dependencies, middleware, DSH Core change, S6 or PROD release. Test adapters do not resolve
  authoritative permission resources or waive this gate.

## Recorded decision

`批准 CR-S5-002 A（A1+A2）` selects the explicit requirement/runtime-grant separation above.
Implementation may proceed within A1+A2. Preserve the approved CR-S5-001 authorization checkpoint,
legacy fail-closed behavior and already-confirmed public test seams.
