# Conversation Action admission v1

S5 / CR-S5-001. TEST only. This slice implements published **Start and Human Task Actions**.
No new role, grant, Business state, dependency or PROD release is created.

## Human cause and command ownership

An ActionOffer records one currently authorized routed choice, immutable Agent/capability source,
exact deployment, editable input fields, Conversation revision and current projection hash.
An explicit owner confirmation pins the offer hash and revision. Neither creation nor confirmation
enqueues a command. Chat text, model choices and a guessed Turn ID cannot confirm an Action.

The independently authenticated Gateway callback carries only the retained invocation reference.
Platform resolves its original Human, rechecks current entry, exact publication/dependencies,
Business Capability grant and S3 start authority. First admission commits one immutable execution
link, original S3 start command, dispatch admission, `conversation` Instance source and Outbox
atomically. The S3 worker repeats current authorization immediately before the external effect.

The narrow trusted S3 `start_from_conversation` method requires the owning confirmation/execution
association in the same transaction. A deferred database guard rejects orphan starts even with
a real confirmation ID. The original public S3 start route still refuses `source=conversation`.
No `admin_test` alias, copied task state or direct DSH-to-engine path is introduced.

## HTTP

All Human routes require the current verified Human, exact owner and application-level authority.
DTOs are closed: caller actor, result, command ID and execution correlation fields reject.

| Method and route | Input / result |
| --- | --- |
| POST `/v1/conversations/{id}/turns/{turn}/action-offers` | closed `StartActionPreparation` or `TaskActionPreparation` -> immutable `ActionOffer` (201) |
| POST `/v1/conversation-action-offers/{offer}/confirm` | offer hash, expected Conversation revision, literal `confirmed:true`, idempotency key -> `ConfirmedActionInvocation` (201) |
| GET `/v1/conversation-action-invocations/{id}/receipt` | current-authorized `ConversationActionReceipt` |
| POST `/internal/agent-invocations/execute` | independent signed Gateway callback; verified `mode=action` selects Action execution |

Preparation includes the exact publication ID, typed `start` deployment target, bounded input
fields, expected Conversation revision and idempotency key. The server generates all execution,
request and trace correlations. Matching retries recheck current authority before returning retained
references; changed input/key associations conflict. Disabled Humans, revoked roles/grants, wrong
owner or invalid current entry fail closed. Unconfigured services return 503, never mock success.

The internal callback uses the same closed body, size bound, independent HMAC, freshness and
correlation rules as [Query invocation v1](agent-invocation.v1.md). A Bearer token alone cannot
invoke it. Current authority denial is 403; correlation/source conflicts are 409; malformed or
unauthenticated callbacks reject. Provider/database diagnostics do not cross this boundary.

## Transport versus Business outcome

`ConversationActionDispatcher` uses the explicitly pinned forwarding Gateway profile, fixed
`platform_action` tool and only `invocation_ref` input. All admission transactions commit before
network I/O. There is no user-supplied endpoint, key, actor, authority or target.

Gateway `success` means a typed forwarding acknowledgment, not Workflow or Business success.
Its durable journal may retain an earlier `pending` receipt after S3 advances. Dispatch compares
immutable invocation/execution/trace/result/command references, not the cached command state.
The authenticated receipt API reads the current original S3 command (`pending`, `dispatching`,
`succeeded`, `failed`, `outcome_unknown`) and never infers success from natural language.

The receipt contains references and command state only. Instance fields, tasks and timelines must
still use existing current-authorized Runtime read projections; start authority is not read authority.
Transport cancellation/timeout does not roll back a committed command or Business fact. Existing
Gateway unknown-effect/no-replay semantics and S3 reconciliation remain authoritative.

## Human Task Actions

Task preparation uses `target.kind=task_action`, an exact platform Task ID and expected Task
revision, declared editable fields, optional target Human/comment, expected Conversation revision
and idempotency key. The published immutable capability mapping supplies the action; clients cannot
nominate an action, actor, command or consent in preparation. Router eligibility and preparation
reuse the current S3 interaction projection; they do not create a new task or implicit confirmation.

After explicit owner confirmation, current entry, exact capability requirements/live grants and
S3 eligibility are rechecked. First Gateway admission uses the existing S3 TaskActionService and
atomically retains its command, original Task reservation, guarded admission, execution association
and Outbox. Existing Instance source/applicant and Task identity remain unchanged. Both dispatch
admission and S3's current-authority check run before the effect. Revocation fails closed.

Idempotent reads use the retained command's original before-state for exact mapping/scope checks,
then current authority and the current command receipt. A successfully completed task need not
remain executable to read that receipt; completion does not restore a revoked grant. My Work keeps
the same completed Task history instead of a copied Conversation task.

## Persistence and rollback

0038 owns immutable offers, confirmations and their Outbox. 0039 owns execution associations and
Outbox and additively extends the owned Runtime source constraint under the approved CR.
Composite/restrictive foreign keys, exact-source guards and immutable/truncate guards retain causes.
SQL request values are parameterized; only fixed owned metadata identifiers are quoted in DDL.

0039 down refuses any Conversation start/execution fact before removing a guard. Empty-fixture
up/down/up restores the old source constraint; unknown downstream references refuse rollback
atomically. Operational rollback disables admission and retains all Business/confirmation facts.

0042 additively extends the offer and execution source guards with a Task operation discriminator,
Task references and immutable input/command checks. It leaves 0038/0039 files and stored Start
payloads/hashes unchanged. A deferred guard rejects a Task admission without its owning execution
association. The migration recognizes the actual PostgreSQL-canonical prior constraints and refuses
unknown variants. Down refuses retained Task offers/executions before dropping enforcement; it can
retain old Start associations while restoring the original Start-only constraints. Up/down/up with
pre-existing Start history, orphan rejection and Outbox rollback are publicly tested.

## Evidence boundary

Real PostgreSQL tests cover owner confirmation, source forgery, revocation before dispatch,
idempotency, current receipts, orphan rejection and restrictive migrations. The standalone pinned
Gateway test uses actual DSH/HTTP/PostgreSQL; its Workflow effect is an explicitly synthetic Port.
It is not a real Flowable, whole Runtime Agent, browser or full-S5 acceptance claim.

## Approved policy Action checks — K01-BPP P3

The approved [publication policy branch](business-publication.v1.md) and
[dispatch guard obligations](runtime-dispatch-admission.v1.md) apply to this existing TEST path.
This document does not implement or activate them. Offer/projection, explicit confirmation,
Gateway enqueue, pending claim and final effect guard resolve the fixed policy version/current head
and current Human/entry/live grant/Role/scope/S3 facts. Policy enabled state is neither consent nor
execution authority. Task ownership remains the unique current original participant; client facts
or Conversation owner cannot substitute. Management read is not required of the runtime employee.

Keep original intent/command/admission/execution/Outbox atomicity, HMAC and single-effect behavior.
Revocation before final admission yields zero calls; already-admitted calls and unknown outcomes
follow the documented guard ordering and observation-only recovery, never timeout/re-enable replay.
Completed-task receipt reads use the retained before-state and current policy/authority checks;
the task need not still be actionable, and completion never restores revoked access. New actions
require fresh checks. No new DTO, copied My Work task, state rewrite or unrelated S3 behavior change.
