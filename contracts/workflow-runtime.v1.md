# Workflow Runtime v1 — S3 implementation contract

Authority: S3 Epic and approved CR-S3-001 A1+A2 / CR-S3-002 A. TEST only. This document
is updated with implementation checkpoints; it is not a full Epic acceptance claim.

## Deployment command boundary (CP2)

- The trusted Runtime Service accepts an exact stored Business ID and immutable Version ID.
  The application must authorize current Human actor before enqueue and again before dispatch.
- Explicit `platform / workflow_deployment / deploy` policy in environment `TEST` authorizes
  deployment only. It is a new Runtime resource mapping, not an alias for modeling `freeze`,
  Business `execute` or Human Task actions. ADMIN_ACTIONS/bootstrap stays unchanged. The
  deployment selector is the stored Business ID so explicit-resource policy can bound authoring.
  It confers no permission to start, read Business facts or perform Human actions.
- A generated stable platform Deployment ID binds Business, immutable Version/hash, compiled
  artifact/hash, unique process key and exact engine deployment/definition. Never start by key
  or latest. New deployments never retarget existing mappings.
- An actor-scoped idempotency key identifies an exact command fingerprint; identical retries
  return the durable receipt, different content conflicts. Authorization still runs on retries.
- Enqueue commits platform intent and Outbox atomically without calling the engine. A worker
  commits `dispatching` before a single REST write. Crashed/uncertain writes are not blindly
  retried: `outcome_unknown` requires read-only correlation/reconciliation.
- Receipts have independent integration state: pending, dispatching, succeeded, failed or
  outcome_unknown. None is a Business Status. A deployment error cannot mark a Business completed.
- Accepted deployment compilation must reject unknown executable extensions/scripts/expressions,
  unsupported capability execution and ambiguous paths. The original Frozen XML is never mutated.

## Approved lifecycle configuration

The full state matrix is [CR-S3-002 A](../docs/tasks/CR-S3-002-human-task-lifecycle.md).
Designated, ordered rule selection, pool, all-required (`multi_person`) and any-one assignment
are typed. Stable user/role/unit IDs are selectors, never grants. Rule selection requires exactly
one matching selection and currently eligible Human. Pool scope means any declared Business Role
and, when specified, membership in a declared organization unit; current enabled ancestry applies.
Duplicate IDs and incompatible assignment shapes reject; missing rules/fields reject.

## Evidence and rollback

Platform-owned `platform_runtime` stores commands, deployments, events and Outbox. Every SQL
value is parameterized. No engine/private schema is accessed. Operational rollback stops new
commands/dispatch and preserves evidence. Destructive migration down is only for the guarded
disposable test database and uses RESTRICT, never cross-schema CASCADE.

## Current HTTP and start seams

- `POST /v1/workflow-deployments`: exact business/version, `environment: TEST`, idempotency_key;
  returns 202 with a durable command receipt, never performs engine writes inside HTTP.
- `GET /v1/workflow-deployments/{id}`: current deployment authority; metadata without BPMN payload.
- `GET /v1/runtime-commands/{id}`: original actor and current command authority; no cross-user receipt.
- Business Start declares deployment_id, source, idempotency_key and stable-ID fields. The Domain
  service currently enables api/admin_test sources only; conversation/event/schedule adapters are
  explicitly disabled. Its stable instance ID is the engine correlation business key, not an engine ID.
- Start dispatch uses the existing exact Business/Version `business_resource / execute` grant in
  TEST, checked again on dispatch. The resource selector is the deployment ID and the prospective
  instance owner is the verified applicant. Deployment Platform authority alone cannot start it.
- Workflow completion records workflow state only; absent explicit status mappings leaves the
  separate Business Status unchanged. HTTP start/instance/task projections remain subsequent work.

Full task lifecycle, browser integration and final real acceptance are not supplied merely by this
checkpoint; consult the S3 task for current implementation.
