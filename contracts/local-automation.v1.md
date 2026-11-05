# Current-local automation v1

Authority: approved ordered current-local system plan, L05. This implementation extends the
existing Blueprint v5 plugin bindings; it does not rewrite older versions or mark historical
qualification gates passed. Existing notification activations remain valid.

## SLA

An SLA binding pins a published `sla` Manifest, exact active Service Identity, optional published
working-calendar Manifest and local notification Channel. Its node is an explicit Human Task.
`deadline_minutes` and `recipient: applicant` parameters must match the Business-owned
`configuration.sla` entry; working-time bindings also pin the same calendar reference there.
Elapsed deadlines and calendar deadlines are distinct. The calendar adapter computes and retains
an absolute UTC deadline from the original task-created timestamp. The calculation and exact
calendar/timezone hashes remain in the occurrence; changed calendars do not move existing deadlines.

Activation is explicit for an exact ready TEST deployment and snapshot. A future-only Workflow
Outbox subscription consumes original `task.created` events. `(activation,binding,task)` is unique.
Each occurrence uses an independent, platform-compiled Flowable timer process through the existing
public adapter: start → literal absolute timeDate → end. It never changes the Business workflow,
claims a task, finishes a Human Task or substitutes a Service Identity for a person.

Deploy/start attempts are journaled before writes. Lost/unknown replies are reconciled by the exact
process key and occurrence business key; zero/ambiguous observations do not trigger a repeat write.
An actual completed engine timer activity is required for a deadline effect. Time comparison alone,
HTTP success or a local worker wake-up is not a timer-fired fact. Pause suppresses dispatch/effects
without moving the absolute deadline. Resume/restart retains the same occurrence and observes the
same engine timer. Already completed/cancelled tasks suppress later reminders. A current eligible
applicant receives a local SLA notice; current original instance/task read authority still applies.

Activation/control/occurrence/state/notice/read records and identity-only Outbox entries are atomic,
append-only and idempotent. Current qualification, availability and independent plugin_runtime
permissions are rechecked. Existing plugin_runtime/read/activate/suspend/resume/reconcile and
notification_intent/read actions are reused; a Human never supplies engine IDs or raw event facts.
Unknown browser commands retain their original actor/key across refresh and normally recover by GET.
A pending activation also permits explicit same-key local transaction replay as detailed below.

## Trigger continuation

Scheduled/event Business starts will be a separate explicit binding and activation using retained
source evidence and a named applicant. They are not enabled by the SLA adapter or this contract's
presence. No cron parser, alternate scheduler service, new model call, external sender or PROD
execution is introduced here. Trigger completion remains a separate L05 acceptance item until its
implementation and current-service evidence are recorded.

## Installation and checks

Use additive proposal storage in the current local database after backup, rollback-only SQL checks
and prior-table fingerprint comparison. No existing data rewrite, schema reset or test fixture that
cleans the current database is allowed. Operational rollback removes new composition/consumer
admission and retains all records. Current service acceptance includes real expiry, completed-task
suppression, pause/restart/resume, duplicate source/dispatch, dropped-response recovery and Human
visual confirmation. Code/unit tests alone do not claim those outcomes.

## Current-local HTTP surface

Authenticated, current-authority routes: GET `/workflow-deployments/{id}/slas`, POST
`/businesses/{id}/sla-activations`, GET `/sla-activations/{id}`, POST
`/sla-activations/{id}/control`; GET `/sla-activation-receipts/{key}` and
`/sla-control-receipts/{key}` resolve only the original current actor's request.
GET `/sla-inbox` and `/sla-inbox/{id}`, POST `/sla-inbox/{id}/read` expose only the eligible
recipient's local reminder. Inbox uses bounded UUID pagination, 1–50 per page; no wildcard query
fields. Responses carry no-store. Activation reuses the exact version/snapshot/configuration digest
request; control requires expected revision and an idempotency key. Runtime reads include original
occurrence, durable timer state, and reminder outcome, without claiming external delivery.

`install_sla` is an explicit TEST composition over the already-installed notification runtime and
fixed CalendarAdapter. No deployment is activated automatically. Mixed notification/SLA versions
must activate each declared mechanism before starting a new instance. A notifications-only prior
version keeps the original activation and admission; no historical subscription is registered again.


Only a retained SLA activation supports explicit same-actor/key/body replay, after exact deployment
snapshot/configuration read-back. PostgreSQL actor/key and deployment uniqueness return the original
activation or commit it once with its subscription; this cannot dispatch an engine request or change
timer/control state. A missing receipt never generates a new key. This shares the local notification
activation recovery semantics described in `local-notifications.v2.md`.
