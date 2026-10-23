# Blueprint v4 — non-granting capability authorization requirements

Authority: approved CR-S5-002 A1+A2, 2026-09-24. Opt-in `schema_version: "4"` retains the
existing v2/v3 runtime definition and capability-node checks. No existing snapshot is migrated.

## Closed declaration

Each v4 capability carries exactly one of the original `authorization` resource reference or
`authorization_requirement`. Neither, both, unknown fields, duplicate capability IDs, unknown
actions/scopes and mismatched Query/Action declarations reject. Legacy v1-v3 reject the new
requirement and retain exact serialized bytes/hashes. A legacy reference still needs its own
authoritative resolver; v4 does not make unavailable policy resources resolvable.

The requirement has:

- `resource_type`: exactly `business_capability`;
- `action`: `query` for Query, `action` for Action;
- `any_of_roles`: 1..100 unique existing Business Role references (platform UUID + exact version);
- `scope`: one existing S1 V1 Data Scope, explicitly supplied;
- `resource_ids`: unique nonempty platform IDs only for `explicit_resources`, empty otherwise;
- `workflow_operation`: mandatory for Action, absent for Query; `start` or an existing typed S3
  Human Task action. It does not declare a new task operation or replace its immutable node rules.

These are definition constraints, not allow/deny policies, assignments, scripts or grants. The
owning publication mapping must resolve an exact supported operation, input/output and target;
this definition alone is not publication or a runtime dispatch contract.

## Human confirmation and readiness

Existing `/v1/businesses/{id}/proposals` accepts `set_capabilities` in structured interview
operations. The proposal retains typed values and a section diff; it does not mutate the Draft.
Existing current S2 propose/confirm grants and verified Human identity govern the HTTP boundary.
Confirmation checks each new requirement's role against the real enabled exact Business Role.
Platform Roles, missing/disabled/stale references fail without closing the pending proposal.

Direct create cannot introduce requirements. Direct Draft save cannot add, remove or change
the capability-to-requirement mapping; use an explicit proposal and confirmation instead. Legacy
capability authoring remains unchanged. Freeze rechecks current exact role dependencies, pins
them in dependency edges and the snapshot, and creates no execution grant. Later role disable
blocks new readiness/dispatch without modifying previously frozen content or historical facts.

Agent Builder cannot edit the requirement. Existing separately authorized S1 policy administration
must grant actual exact Business/Version execution after freezing; nothing grants automatically.

## Runtime constraint boundary

`BusinessCapabilityAuthorization` is a trusted application service for an already-resolved pinned
declaration and target, not an HTTP actor/role/facts API. It reads current PostgreSQL-backed S1
facts and policies. It requires Human, exact Business/Version, capability identity and TEST, then
intersects a matching live grant with current required roles and the pinned Data Scope constraint.
It reuses the S1 scope evaluator without converting requirements into permission policies.
Current DENY, disabled actor, revoked assignment, absent scope facts and version mismatch deny.

The owning runtime must resolve stored publication/instance/task facts and subsequently apply
current S3/S4 operation, lifecycle and machine/egress checks. This service does not by itself
implement publication, dispatch, Conversation or Agent execution. Those remain S5 checkpoints.

## Approved independent policy reference branch — K01-BPP P3

[CR-K01-BPP-001 A–F](../docs/tasks/CR-K01-BPP-001-business-permission-policy-20261023.md)
and [policy management v1](business-permission-policy.v1.md) authorize the following extension.
This section specifies future consumption; no resolver, API/schema or runtime is implemented here.
The original inline requirement branch and old v1–v3 payloads, hashes and eligibility are unchanged.

Only the existing capability `authorization` branch may reference this Business-owned registry.
Its exact UUID/canonical decimal version must belong to the same Business, match Query/Action and,
for Action, the mapped existing workflow operation. It remains exclusive with the inline requirement;
never copy a resolved definition into that requirement or reinterpret an unrelated legacy reference.
New reference creation, removal or replacement requires an explicit `set_capabilities` proposal and
current Human confirmation. Direct create/save cannot change this new binding. Requirement bindings
are metadata dependencies only: they cannot fill capability authorization or confer execution.

Selection, confirmation, Draft readiness and freeze require the current enabled definition version,
current management read plus Business read and readable eligible exact Role dependencies, in addition
to original propose/confirm/freeze authority. A stale Draft requires explicit reselection/confirmation;
no automatic upgrade. Freeze pins the exact policy and its transitive Role dependencies using existing
dependency edges/snapshot representation and hash rules. Mutable enabled/etag/authority facts are not
frozen permission grants. No new Blueprint field/schema version or old snapshot rewrite is authorized.

Runtime consumes the frozen exact definition, even after the head advances, and checks current head
availability, enabled Human, exact Business/Version/capability live grant, current required Role facts
and assignments, fixed scope and original S3/S4 constraints. Runtime users need no management read;
the trusted service resolves the definition and denies unavailable/mismatched dependencies. Disable
blocks every version; enable only permits fresh checks and never replays failed/unknown commands.
Top-level `permission_policies` and `WorkflowNode.permission_policy` are not supported consumers:
retain old data, reject new authoring in these positions, and block test readiness/publication for
unsupported consumption even if an ID resolves. No generic rule language or new permission follows.

## Storage, rollout and rollback

### S5 dynamic interview runtime definition

The existing proposal endpoint additionally accepts the closed `set_runtime_definition` operation,
whose `value` is the existing typed RuntimeDefinition. Workflow, data/status schema and runtime
definition operations are validated together as one final Blueprint, permitting a dynamically
discovered Human Task to be proposed without an invalid intermediate Draft. Missing, dangling or
ambiguous node/field/action references still reject. This operation cannot change schema_version;
legacy v1 rejects runtime definitions and no existing version is upgraded or rewritten. The diff
remains pending until the independently authorized Human confirmation. It does not deploy, execute,
grant, bind or freeze anything. The generated OpenAPI includes this operation; no migration or
new Business state/action is introduced.

The existing versioned Blueprint JSON, revisions, proposals, dependency edges and immutable
snapshot store are reused; this slice adds no migration, dependency or global registry. OpenAPI
is generated from the typed models. Adopt v4 explicitly; no old-to-new coercion or automatic
grant provisioning. Older readers must reject v4, never drop fields or downgrade it. Operational
rollback stops v4 authoring/admission and retains snapshots, policies, receipts and business facts.
Destructive schema rollback remains confined to the existing disposable PostgreSQL tests.
