# Workflow Runtime v1 — S3 implementation contract

Authority: S3 Epic and approved CR-S3-001 A1+A2 / CR-S3-002 A. TEST only. This document
describes the implemented boundary; acceptance evidence is recorded separately in the S3 task.

Approved S4 opt-in capability wait/continuation is specified separately in
[Blueprint v3](business-modeling.v3.md). S3 v1/v2 behavior and stored versions remain unchanged.

## Durable Human action commands (CP3, incremental implementation)

Actions use a confirmed expected task revision and actor-scoped idempotency key. The current
stored task, pinned instance/version, typed request and exact proposed participant plan are
persisted before any engine write. Reserving a task increments its revision without claiming
the action succeeded. One unresolved action per instance prevents conflicting field/cancellation
effects. The independent worker must recheck current authorization before a single dispatch.
Uncertain effects retain the reservation and require read-only evidence; they are never replayed.
Terminal success atomically records task/participant facts, receipt, events and Outbox; definite
failure releases the reservation without fabricating completion. New participant IDs are saved
once, not regenerated during recovery. Operational rollback retains all intents and evidence;
destructive migration rollback is only the guarded disposable Runtime bundle.

`POST /v1/human-tasks/{task_id}/actions` accepts `TaskActionRequest` and returns 202 with
`CommandReceipt` (`kind=task`). `GET /v1/human-tasks/{task_id}` requires separate current
Business `human_task/read` permission and authoritative participant/candidate/applicant relation.
The existing command-receipt route requires the original Human actor and current action authority;
Platform administration and Business instance read do not imply task actions. Unknown paths remain
denied by the authentication boundary. OpenAPI is generated from these typed routes.

The worker maps the approved engine effects to public task completion, claim, assignment update,
delegation resolution and owning-process cancellation. Delegate completion records a result and
returns handling to the original owner; only the owner's later completion advances the node.
Transfer/release/delegate assignment updates carry a platform command marker in the engine task
description. Claim recovery verifies the exact assigned Human and clean delegation state; resolve
recovery verifies the original owner and resolved delegation. These are observed state reconciliations,
not provider callback delivery evidence. Engine write credentials remain exclusive to the adapter.
Cancellation recovery requires exact process/definition/business-key history and its command-specific
delete reason. Platform cancellation atomically closes only open tasks/participants of that instance,
retaining all completed facts and leaving Business Status unchanged without an explicit mapping.
The S3 task and acceptance matrix record the real graph, Timer/status and frontend validation.

## Deployment command boundary (CP2)

### Bounded executable graph

The approved versioned definition extension keeps prior v1/v2 serialization unchanged when new
optional fields are absent. A v2 `timer` Workflow Node declares `timer_duration_seconds` (positive
integer, at most 315360000); its BPMN intermediate catch Timer must match that literal duration.
Only Flowable schedules and fires it. No application sleep, Calendar interpretation, repeating
schedule, boundary interruption or external-wait policy is inferred from this bounded Timer.

Human outcomes use existing explicit `target_node_id` declarations. Multiple outgoing paths,
whether directly from a Human node or its immediately following exclusive gateway, require every
completion outcome to select exactly one declared outgoing target. No default or expression is
inferred. The compiler emits platform-owned conditions against a digest of the declared outcome;
arbitrary source expressions remain prohibited. `platform_route` is the lowercase SHA-256 hex digest
of the UTF-8 outcome, written atomically with `platform_outcome` and the completion command marker.
One-outgoing merge gateways require no selection.
Flowable alone traverses the graph, including a declared return/supplement cycle.

A designated assignment may explicitly select the original instance applicant with
`applicant: true` and empty `user_ids`, instead of a fixed user. This selector grants no role or
action permission. Applicant-only supplement actions still require current explicit authority,
the original applicant relationship, declared editable fields and the same pinned instance/version.
Return targets must be configured Human nodes on the declared outgoing path, never arbitrary jumps
or an End node disguised as a supplement. Harmless incoming/outgoing BPMN references are validated
against graph edges and not forwarded as executable configuration.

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

## L08 workflow environment binding foundation

The approved current-local completion plan extends the trusted deploy/start implementation with
an explicit `WorkflowExecutionBinding` (`TEST` or `PROD`, default `TEST`). This is operator
composition, never a caller-supplied engine selector. Deployment fingerprints include the selected
environment; the same Frozen version retains its hash while different environments have separate
Deployment IDs, process keys, command identities and engine associations. An actor/key cannot be
reused across environments with different semantics.

Start enqueue, deployment receipt/read authority, deploy/start dispatch (including the final
pre-effect check), and read-only reconciliation resolve the stored deployment. Command Business/
version/target, instance applicant/definition/deployment and immutable snapshot must agree.
Environment mismatch performs no engine call and does not retarget or fail another worker's
command. Queue polling skips foreign-environment commands without starving its own commands.
Deploy/start authorization uses that exact target environment; a TEST grant cannot authorize PROD.
Unknown outcomes retain their original command and permit only exact read-only reconciliation.

This increment does **not** activate a PROD runtime: current HTTP deployment DTOs, retained SQL
constraint, authenticated lifecycle composition, Agent/model/publication/Task/adapter graph and
release preflight remain TEST-only. The installed lifecycle also rejects a differently bound
RuntimeService before engine startup. PROD deploy/start examples use memory persistence and a
synthetic engine in contract tests only. No schema, permission or historical snapshot changes are
part of this increment. Complete environment promotion remains L08 work, not an achieved claim.

### Human Task and instance authority continuation

Human Task services now bind the trusted Runtime repository and execution environment. Assignment,
candidate/transfer eligibility, task and instance reads, action enqueue and receipt reads derive
environment from the exact stored deployment and verify its instance/version/definition/snapshot.
An unbound instance authorizer rejects rather than assuming TEST; composing an already bound
authorizer for a different repository/environment rejects. Current role, relationship, scope and
Human-only checks are unchanged. List projections omit foreign-environment records.

Task dispatch and reconciliation additionally match the command, original request hash/key,
before/after/current task identity, instance, Business and version before engine reads or writes.
The final pre-effect check repeats target resolution. A foreign-environment command is retained;
queue polling continues with matching commands. A mismatch after the durable dispatch claim keeps
the original dispatching receipt for investigation. Read-only recovery never replays the effect.
Task observation also verifies the binding before reading the engine or materializing assignments.

This continuation has memory/synthetic PROD Human Task contract coverage only. Current SQL, public
activation and the complete Agent/model/capability/worker graph remain TEST-only. It does not add
grants, migrate history, declare complete environment promotion or authorize a production run.

## Approved lifecycle configuration

The full state matrix is [CR-S3-002 A](../docs/tasks/CR-S3-002-human-task-lifecycle.md).
Designated, ordered rule selection, pool, all-required (`multi_person`) and any-one assignment
are typed. Stable user/role/unit IDs are selectors, never grants. Rule selection requires exactly
one matching selection and currently eligible Human. Pool scope means any declared Business Role
and, when specified, membership in a declared organization unit; current enabled ancestry applies.
Duplicate IDs and incompatible assignment shapes reject; missing rules/fields reject.

Recorded work is not a cached scope grant. Every new action and queued dispatch re-evaluates
the current Human and the declared role/unit scope responsible for that work. A successful
immutable Claim/Transfer/Add-participant command supplies the creation provenance; delegated
handling uses the pinned Delegate target scope. Disabling a unit therefore denies subsequent
handling without deleting participants or history. The independent applicant relationship does
not inherit a reviewer's scope. Read-only recovery may record a verified effect already executed,
but cannot execute a new effect under revoked authority.

Multi-person, any-one and required before/after/parallel work use stable platform participant
facts. Non-final progress never completes the engine task; the one final aggregate outcome does.
Even local progress requires exact live engine task association and no unresolved delegation.
The platform does not implement workflow graph traversal or use this aggregation as a Timer.

## Evidence and rollback

### Event/status continuation

Trusted Runtime facts carry their owning instance, optional node/outcome and causal event. The
same platform transaction appends the fact and Outbox, evaluates only the pinned version's
explicit `status_mappings`, and persists any Business Status change with its own causal event
and Outbox. Matching requires the current from-status, event, optional node/outcome and typed rule.
No matching mapping leaves Business Status unchanged. Ambiguous matching or an unresolved rule
does not choose a winner: retain the observed fact, leave Business Status unchanged and record
an explainable intervention. A terminal Business Status cannot be reopened implicitly.
Engine history must match the exact platform instance/definition and configured node; missing
history or a transport failure is not completion or Business failure. Repeated observations must
deduplicate by engine occurrence, without discarding earlier participant, event or Outbox facts.

Additive `0012_runtime_event_context` supplies optional node/outcome, causal event, status before/after,
controlled error code and engine-occurrence identity on retained Runtime Events. A partial unique
index prevents duplicate instance/event/engine-occurrence facts. Existing event content is not rewritten.
Initial task assignment and successful actions emit explicit facts; action execution precedes the
distinct aggregate-completion fact. Business Status may change only through the declared mapping.
Mapping diagnostics do not recursively execute another mapping; they retain their cause and error.

The trusted worker validates complete bounded historic-activity pages and exact process/definition/
platform-business-key association. Declared sequence-flow history is accepted as connectivity evidence,
not converted into task/Timer facts. Only finished configured Timer occurrences emit `timer.fired`.
Timer observations apply before the independently verified `instance.completed` fact. Unknown engine
cancellation, missing history and transport errors retain state. Open platform work prevents completion;
unresolved action receipts prevent new observations overtaking the reserved action/field revision.
All these reads use public REST; no action replay, private schema, job-execute API or new grant is added.

Finished Human activity history must additionally carry its public engine task ID. Every reported
Human occurrence must match a completed platform task for the same instance and configured node,
without a pending command; unknown or duplicate occurrences fail closed before observation effects.
Activity pages must keep the same bounded total and cannot overrun it. A historic engine end is not
permission to silently complete work that the platform never verified.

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
- `POST /v1/business-instances` returns 202 with the durable start receipt. Unknown fields, invalid
  typed/required values and client-supplied external authoritative fields return controlled 422.
  A required field listed in any human task `editable_field_ids` may be absent at start.
  `submit`, `approve` and `complete` require the required fields in that node's
  `editable_field_ids`. `reject` and `return` require only the start-required fields, so missing
  fields owned by any human task cannot block early rejection or return. `claim`, `release`,
  `transfer`, `delegate`, `add_participant`, `withdraw` and `cancel` require no business field
  values (Human-approved 2026-11-20; `runtime/fields.py` `LIFECYCLE_ONLY`). Supplied values are
  still type-, bounds- and source-checked.
  File input requires an attachment capability not yet implemented; it is not silently accepted.
- `GET /v1/business-instances/{id}` requires current exact Business/Version `business_resource / read`
  in TEST, using the stable instance ID as resource selector and the stored applicant as owner.
  Start receipts require that read authority plus original actor identity. Deployment grants do not
  imply read/execute authority. Disabled/revoked actors fail on the next request, including retries.
- Start dispatch uses the existing exact Business/Version `business_resource / execute` grant in
  TEST, checked again on dispatch. The resource selector is the deployment ID and the prospective
  instance owner is the verified applicant. Deployment Platform authority alone cannot start it.
- Workflow completion records workflow state only; absent explicit status mappings leaves the
  separate Business Status unchanged. Shared task projections are described below.

The start response must include a nonempty process ID, the exact stored definition ID and the
platform instance ID as its business key. Missing/foreign association records an unknown outcome,
never binds the instance and never authorizes replay. Field values and comments must be representable
in platform persistence: NUL text and nonfinite/overflowing numeric values are controlled input
rejections, not database errors or partial runtime facts.

## Recovery worker and retained facts

Runtime failure descriptions distinguish `retryable`, `non_retryable`, `conflict`,
`intervention_required` and `reconciliation_needed`. A retryable observation permits another read,
never automatic replay of a workflow write. An uncertain write always requires read-only exact
reconciliation regardless of transport error code. Stale/duplicate-conflicting commands require
refresh and reconfirmation; invalid declarations/inputs require correction. Unresolved assignment,
rule/engine mismatch or verified Timer execution failure requires an explained intervention.
These classifications neither grant recovery authority nor change Business Status. HTTP Runtime
error responses and command views expose only controlled codes and safe next-step categories.

Read-observation diagnostics are append-only technical evidence, separate from Business conclusions.
Each instance/observation-scope revision retains a controlled failure classification or an explicit
recovered fact and atomic Outbox. Unchanged observations deduplicate. A healthy read can resolve a
transport observation issue; a Timer execution intervention remains open until independently verified
workflow completion. Missing dead-letter jobs alone are not proof of repair. Diagnostic writes never
invoke Business Status mappings or authorize engine management. Runtime views may show a sanitized
warning under the owning instance's existing read authority; this is not a general Technical Trace or
Audit Center grant, and raw engine exceptions/payloads are not stored or exposed.

Additive `0013_runtime_diagnostics` separates `task_observation`, `workflow_observation` and
`timer_execution` so a later transport failure cannot hide an unresolved Timer intervention. The
worker reads bounded public `management/deadletter-jobs` filtered by process and timers only;
each result still requires exact stored process and definition association. Job exception bodies
are discarded. One-shot observation returns failure if a current diagnostic remains open; polling
may continue reads without replaying writes. Migration down is disposable-only and RESTRICT.

Command HTTP views retain the original receipt fields and add nullable `failure` classification.
`dispatching` and `outcome_unknown` require reconciliation even if the underlying error is normally
read-retryable. The persisted receipt contract is unchanged; classification is a read projection.

The standalone adapter worker processes at most 100 commands per pass with stable-ID keyset paging.
Continuous mode cycles pages so unresolved first-page commands cannot starve later work. The cursor
is not a permission cache; current S1 facts are checked for every new engine write. A restarted worker
starts its scan again without repeating already-dispatching operations. HTTP never runs the worker.

Read-only reconciliation searches a generated unique process key for a deployment or the exact
definition plus platform instance correlation key in engine history for a start. Only one verified
match changes a dispatching/unknown receipt to succeeded. No match, multiple matches or unavailable
engine leave it unresolved. This records prior facts, not a new action or replay under old authority.
Business failure is never inferred from HTTP failure or absence of an observation.

Additive `0009_runtime_fact_guards` rejects mismatched deployment/instance version pins, mutation of
historical identity/source/owner facts, physical deletion and reopening a terminal instance. Repository
state changes require the exact current receipt and a successful single-row engine-binding update.
Operational rollback retains records; guarded test down is atomic with the preceding runtime migration.

Consult the S3 acceptance matrix for public-seam, real-engine and browser evidence. This contract
does not imply PROD, external capability execution or complete V1 product acceptance.

## Shared query and Interaction projections (CP5)

All routes below require a currently enabled, fact-complete Human. Service identities cannot use
these interactive views. The response is a projection, not a grant or a second task store.

| GET route | Result / current authority |
| --- | --- |
| `/v1/human-tasks` | `TaskPage`; each row independently checks `human_task/read` and its actor relationship. Optional `business_id` and `instance_id` only narrow results. |
| `/v1/human-tasks/{id}/interaction` | Task, pinned Business summary, visible node fields and configured action intersection. Same read requirement; each action separately checks current authority/state/rules/target eligibility. |
| `/v1/business-instances` | `InstancePage` of summaries under exact Business/Version instance read authority; optional `business_id`. No field values in a summary. |
| `/v1/business-instances/{id}/detail` | Pinned summary, visible UI fields, read-only node metadata and independently readable tasks. Business read does not imply task read. |
| `/v1/business-instances/{id}/timeline` | Causally ordered retained Business events and separately typed sanitized diagnostics under the instance read authority. No general Trace/Audit access. |
| `/v1/workflow-deployments` | `DeploymentPage`, optional `business_id`; current deployment or start authority. No executable artifact or engine credential. |
| `/v1/workflow-deployments/{id}/start-interaction` | Exact ready TEST deployment and visible typed fields under current start authority. Only `api` and `admin_test` sources; confirmation required. |

List queries scan at most 100 stable-ID rows per request. `after_id` and nullable `next_cursor`
form the keyset contract. Permission filtering can leave a page empty while its cursor is non-null;
consumers must not interpret that as the end or a total count. Detail includes `next_task_cursor`
for additional independently authorized task pages. Query filters never supply principal identity.

Interaction fields come only from the pinned visible UI declaration. Editing additionally requires
the node's declared field set and PlatformOwned source. Rules needing submitted editable values
set `requires_input`; submission still validates all fields and rules. Target choices reuse current
server eligibility and lifecycle checks. Projection creates no command, event, assignment or grant.
Disabled choices carry safe classified reasons. No UI condition replaces final command validation.

Start interaction `required` flags use the start-phase rule above. A published Business Action
projection with one selected task action uses that action's phase-required set. General task/detail
projections retain definition metadata. These contextual flags do not rewrite the pinned Blueprint,
change readonly/source/authority checks, or replace the separate Human confirmation.

Timeline queries reject more than 10,000 events explicitly rather than presenting a truncated
history as complete. Recorded causal parents precede their effects, including identical timestamps
and reverse random-ID order. Repository event and Outbox reads share this chronology; no stored
event timestamp or historical identity is rewritten. Causal cycles fail closed.

## Human Task fact boundary (CP3)

An engine task observation is internal worker input, not a caller-supplied task API. The platform
validates exact stored definition/instance and configured node before materializing a stable Human
Task ID. Repeated observations identify the same task; another engine task on a return path creates
a new occurrence and retains earlier facts. Participants receive stable work-record IDs, distinct
from the task and engine identifiers. Initial selection intersects declared selectors, current Human
facts and independently evaluated action grants. Unresolved selection is intervention, never skip.

An unresolved, still-open task with no participant work may be re-observed after current S1 facts
are repaired. The same immutable selector, node precondition, role binding and distinct action grants
are evaluated again. Successful resolution retains the task/engine occurrence and earlier intervention
evidence, advances its revision and records the new assignment with Outbox. Repeated unresolved reads
do not churn revisions. This performs no engine write, arbitrary reassignment, implicit grant, node
skip or version rewrite. It does not reopen completed/cancelled work or replace existing participants.

Engine-origin events have no fabricated Human actor or command; those fields may be null with an
explicit engine source. Human commands retain actor/receipt association. Task events carry their
own aggregate revision and owning instance ID for a unified Timeline. Events and their Outbox rows
are atomic and retained. This extends evidence typing, not permission to infer Business Status.

## 节点完成通知投递（R7）

人工任务进入 `completed` 终态后，由后台步骤（`NodeNotificationWorker`）在该时刻解析收件人：去重、排除办理该节点的人、
只保留启用的人员；每个收件人写一条站内通知，按 (task_id, terminal_revision, recipient) 幂等。投递异步进行，
失败不影响流程且下一轮重试；处理标记表 `node_notification_runs` 记录已处理的任务修订。消息为固定模板，不含业务字段值，例如“借用审批：流程「编号 f63a425f」的节点「主管审批」已由张三通过”。办理人名称取人员资料姓名，其次登录用户名，再次“未命名用户”；动作取结果码的中文标签（approved→通过、rejected→驳回、returned→退回、completed→完成，其余为“处理”）。
