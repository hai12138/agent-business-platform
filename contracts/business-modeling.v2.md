# Business Modeling v2 — S3 contract foundation

Authority: approved CR-S3-001 A1+A2, 2026-09-23. This is a definition contract checkpoint,
not an executable Workflow Runtime or S3 acceptance claim. Shared fields/rules remain those
of [v1](business-modeling.v1.md); no existing Identity/Organization/Role DTO changes.

## Version and compatibility

- Explicit schema_version `2` requires a typed runtime_definition. Schema 1 rejects that
  field, even null, and continues serializing exactly as before; unknown fields still reject.
- Stored Draft/Revision/Frozen models and generated OpenAPI recognize both versions. v1
  serialized content and snapshot hashes remain unchanged. No mass data rewrite or migration.
- Write v2 through the existing authorized Draft save with expected_revision. A new runtime
  definition or change to it requires a new workflow artifact revision. Freeze creates a new
  immutable snapshot and retains earlier versions. This is not publication or deployment.
- Existing frontend S2 decoding deliberately recognizes v1 only. It fails explicitly on v2
  instead of silently dropping new fields; v2 UI integration remains CP5 work. Mock is not a
  fallback for real v2 records. The definition can be authored through the typed HTTP contract.

## Implemented definition subset

runtime_definition contains human_tasks and status_mappings, with bounded collections. Human
node configuration must match every semantic human_task exactly once. References are stable
platform IDs and exact workflow node IDs; unknown nodes, editable fields or targets reject.

Human Task Definition:

- node_id; assignment; actions; required explicit forbid_self_approval; editable_field_ids.
- The `mode: designated` shape has exactly one user_ids entry. This declares
  an ID, not proof the user is currently eligible. Runtime must resolve current identity/role/
  policy facts before assignment and before actions. Approved CR-S3-002 A adds typed `pool`
  (nonempty role scope, optional unit scope), `rule_based` (ordered rule/user selections),
  `multi_person` (all-required) and `any_one` (first positive) declarations. Stable selectors do
  not confer authority. Declaring a mode is not evidence its runtime lifecycle has been accepted.
- Actions have an exact action name, actor relationship, optional outcome/target_node_id,
  and mandatory confirmation (true only). Completion-family actions require an explicit outcome.
  A node cannot duplicate an action. Actor declarations are not authorization or caller claims.
- Optional `additional_actors` explicitly permits another handling relationship for the same action,
  such as a delegate submitting a result and the original assignee subsequently confirming. Duplicate
  relationships reject. Optional `target_scope`, `placement` (before/after/parallel) and `rule_id`
  encode the approved target/ordering/predicate choices. Absent extensions are omitted from serialization
  so existing v2 snapshots retain their shape. Historical incomplete actions remain readable, but TEST
  compilation rejects missing target scope, delegated-result action, participant order/completion or
  declared return path. No default engine behavior fills a missing lifecycle declaration.
- Exact names: complete, submit, approve, reject, return, claim, release, transfer, delegate,
  add_participant, withdraw, cancel. The corresponding S1 permissions are independent grants.
  Lifecycle effects are now fixed by approved CR-S3-002 A; accepting a declaration does not
  itself execute the effect or establish runtime implementation/acceptance.

Runtime Status Mapping:

- explicit event, from_id/to_id, optional workflow_node_id, rule_id and outcome;
- allowed events: instance.started, task.created, task.assigned, task.claimed,
  task.action_executed, task.completed, timer.fired, instance.completed, instance.failed,
  intervention.required;
- status/node/rule references must exist in the same Blueprint. Runtime mapping application,
  ambiguity detection and event correlation remain subsequent implementation, not this
  serializer's acceptance claim. Business Status never aliases workflow/task/integration state.

## Security and rollout

Freeze still applies S2 Test Ready and explicit S1 modeling authority. An incomplete runtime
definition is not automatically executable because S2 modeling readiness passes. TEST deployment
must independently validate executable semantics and authorization; no deployment endpoint is
introduced in this checkpoint. Public lifecycle commands and live actor facts remain S3 work.

CR-S6-ANALYST-AUTONOMY-001 narrows that gap without moving authority. One platform rule
set (`business.executable`) now backs propose, readiness and TEST compile: graph/BPMN
subset, capability-node bindings and Human Task actions/assignment. A proposal whose
candidate Draft has a workflow and runtime definition violating it fails with
`proposal_not_executable` and `problems`. Readiness adds fact `workflow/executable`
(Confirmed or Conflict), so `test_ready` implies these rules. Plugin qualification,
process-key and engine-only checks stay at deployment. Read-only
`GET /v1/businesses/{id}/executable-check` (modeling `read`) reports
`{business_id,revision,executable,problem}` for the current Draft and creates no
deployment or version. Modeling 422 bodies may add bounded `problems:[{path,type,message}]`.
Analyst proposal normalization keeps only platform-owned BPMN attributes/children, strips
sequence-flow conditions (routes are compiled from runtime targets), pins timers to the
runtime literal, derives empty `role_need` from referenced Roles, and bumps a reused
workflow revision whose content changed. Direct `save` and direct `POST .../proposals`
are not normalized and still reject reused revisions with `workflow_revision_reused`.

No external engine/private types, SQL, credentials, scripts, new package or middleware appear
in this contract. Retain old definitions and evidence on rollback; a v1-only reader must reject
v2 instead of coercing it to v1. Runtime shutdown/rollback must never erase completed facts.

Evidence: public typed-definition tests, exact pre-S3 v1 serialization hash, PostgreSQL
ModelingService save/freeze/read/history compatibility and the unchanged S1/S2 regressions.
