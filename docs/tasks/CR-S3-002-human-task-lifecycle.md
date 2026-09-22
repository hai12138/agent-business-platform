# CONFLICT REPORT — CR-S3-002: Human Task lifecycle semantics

State: **APPROVED — Option A**, 2026-09-23, by the product decision owner in the task.
The decision resolves the lifecycle stop; CP2–CP6 resume under the bounded rules below.
CR-S3-001 A1+A2 remains approved. The original rationale and alternatives are retained as history.

## Why this needs a decision

The requested modes/actions name capabilities, but do not uniquely determine their effects.
For example, after one of three reviewers approves, should the node advance or await two more?
After a delegate completes work, should the workflow advance or return to the original assignee?
These choices change persisted task state, Flowable progression, authorization, event history,
idempotent action receipts and the My Work/Interaction Schema shown to the same users.

Choosing an engine default or copying a preview scenario would silently make product policy.
The approved CR-S3-001 A1 explicitly retains the stop for these unresolved state decisions.
Ordinary SQL, REST, migration, timer and test implementation remains authorized; those are not
the reason for this stop. No new dependency or failed Flowable gate is involved.

## Evidence inspected

- S3 request: Human Task / Task Assignment sections list modes and applicable actions, and
  stop condition 6 requires a decision for an undefined major cross-module rule.
- `docs/tasks/S3-workflow-runtime.md`, approved A1: no delegated authority to choose undefined
  major product semantics; ambiguous configuration must not become executable.
- `docs/baseline/DOMAIN_MODEL.md`, Human Task: current permission, assignment, ownership and
  approval constraints are authoritative; no aggregation/delegation completion matrix is specified.
- `docs/baseline/FROZEN_UI_RULES.md`, typed states, shared tasks, action confirmation and terminal
  restrictions: constraints on implementation, not a definition of multi-person result aggregation.
- Live Figma read on 2026-09-23:
  [R03](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=129-589)
  specifies single-actor approval checks, separate reject/return confirmation and repeat-submit
  safety; it is explicitly an example, not a universal backend state machine.
  [H10](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=193-1204)
  defines node/permission/state/rule intersection and durable shared tasks.
  [H12](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=193-1206)
  defines logical commands, confirmed revisions and structured results.
  [H17](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=249-6)
  defines dynamic actions, distinct states, atomic Outbox and version/environment separation.
  These inspected specifications do not settle the choices below. This is not a claim that
  every Figma board was re-audited in S3. No Figma source was modified.

## Option A — approved bounded V1 state rules

All choices must be explicit in the immutable node configuration; absence is a deployment
readiness error, not a runtime guess. Every action still needs current S1 permission, correct
actor relationship, state/revision and idempotency validation. No configured action grants access.

| Area | Approved rule |
| --- | --- |
| Designated / rule-based | Designated selects one stable Human ID. A rule-based node uses ordered typed predicates with explicit candidates; exactly one matching selection is required. Zero/multiple matches or no currently eligible Human enters intervention, never skip/admin fallback. No arbitrary executable expression. |
| Candidate pool / claim | Resolve current eligible Humans from declared existing roles/organization constraints. Unclaimed work cannot be completed. Claim atomically gives one eligible actor ownership of handling; release by that current assignee returns it to the declared pool. |
| Multi-person / any-one | Version explicitly selects all-required or any-one acceptance. Each participant has durable work/history. All-required advances only after all required positive results; any-one advances on the first accepted positive result. An explicit reject outcome closes the round through its declared reject path; concurrent outcomes serialize by revision, later attempts conflict. Remaining open work closes without changing earlier completed facts. No hidden quorum or majority rule. |
| Transfer | Permanent replacement of the current assignee by a currently eligible Human in the node's declared target scope; retain old assignment/action history. Transfer grants no new role or permission. |
| Delegate | Temporary handling by an eligible Human while retaining the original assignee as owner. Delegate completion records a delegated result and returns handling to the original assignee for confirmation; it does not itself advance the workflow. No nested delegation in this bounded V1. |
| Add participant | Explicit before/after/parallel placement in the version. Added required work must complete before the node may advance; no implicit removal/replacement of required participants. Rejection uses the node's declared reject path. Unknown participant ordering/completion rules reject deployment. |
| Return | Only a declared workflow return/supplement path and editable-field set. Keep the same instance and pinned version; never erase completed history or jump to an arbitrary caller-supplied node. Existing applicant-only supplement examples remain valid. |
| Withdraw / Cancel | Both terminate still-running execution of the owning instance, leaving completed tasks/facts intact. Withdraw additionally requires the original Human applicant; Cancel requires explicit Business authority, never Platform administrator implication. The node/version must allow the operation in the current state. Neither compensates external effects or reopens a terminal instance. |
| Completion outcomes | Complete/Submit/Approve/Reject carry an explicit version-defined outcome and follow the declared workflow path; they do not directly fabricate Business completion. Business Status follows separate versioned event mappings. Rejection is not automatically an infrastructure failure. |

This proposal adds no workflow execution by the platform itself: the adapter must map approved
effects to supported public Flowable operations, with controlled unknown/reconciliation semantics.
No arbitrary engine jump/management shortcut is authorization. S4 external capability effects and
compensation remain excluded. If an approved effect cannot be safely mapped, report that concrete
failure rather than silently changing its meaning.

## Option B

The owner supplies different explicit aggregation, delegate return/advance, add-participant and
withdraw/cancel scope rules. Keep the same frozen-version, authorization and evidence boundaries.
Reducing the requested S3 modes/actions is a separate acceptance change, not an automatic fallback.

## Impact and validation after approval

- Record only the accepted rules in the owning Domain baseline and runtime contract, with typed
  schemas for configuration, participant/assignment history and action receipts. Extend the
  partial v2 definition rather than inventing product behavior in Flowable XML or React fixtures.
- Keep prior v1/v2 snapshots unchanged; already frozen incomplete declarations stay non-executable.
  Explicit authoring creates new workflow/draft revisions and Frozen candidates. No running-instance
  migration, production deployment, new role grants, dependency or destructive data conversion.
- Add platform-owned persistence and atomic Outbox for assignment/action/state events. Mapping to
  Flowable remains REST-only and pinned to exact version/deployment/definition/instance identities.
- Verify every matrix row through public Service/Repository/API and real engine integration;
  include concurrent opposite outcomes, revoked/disabled actors, illegal targets, double claim,
  delegate result versus final completion, participant ordering and terminal-state negatives.
- Verify both My Work projections show identical task facts and new revisions. Reuse formal generic
  interactions; no new page, Figma change or invented product navigation is authorized.
- Rollback stops new commands while retaining instances, completed tasks, mappings and evidence.
  Do not delete facts or route existing instances onto another definition. Disposable migration
  rollback must preserve S1/S2 and refuse unknown foreign references.

## Approval and execution boundary

Approval authorizes implementation, not an acceptance claim. At approval, only the CR-S3-001
contract foundation was implemented and regression-tested. Continue CP2–CP6 against Option A;
record implementation and evidence in S3-workflow-runtime.md. Do not reopen approved choices or
silently substitute engine defaults. All original scope, security and preservation limits remain.
