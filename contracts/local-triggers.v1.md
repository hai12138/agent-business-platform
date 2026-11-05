# Current-local trigger execution v1

Authority: approved current-local completion plan, L05. This is the implementation contract for
Business-owned scheduled/event starts in the existing TEST service. Old versions, SLA activations,
manual starts and Agent references remain unchanged. No model call or external notification.

## Definition and explicit activation

Use the existing Blueprint v5 configuration.triggers and plugin_runtime. Each nonmanual trigger
name has one trigger binding with trigger_name. Schedule is a single explicit ISO8601 offset-bearing
instant (stored UTC, timezone UTC), executed by the existing absolute Flowable timer adapter.
Recurring cron and arbitrary expressions are unsupported; no platform scheduler/parser is added.
Event bindings additionally pin source_business_id, source_version_id and source_node_id. Only
original workflow task.completed events from that exact Human Task/version are eligible. The source
version must already be frozen; triggered instances cannot recursively match their own target version.
Published trigger Manifest and exact active Service Identity are independent prerequisites.

The activating Human is the explicitly named applicant, with independently granted plugin_runtime
activate/read/control and business_resource execute. Activation retains the exact target deployment,
snapshot, binding dependencies and typed initial fields; current field validation applies. The Human
reviews one named applicant, exact schedule/event filter and the initial form before confirmation.
The worker is an identified Service, never a Human Task assignee. There is no inferred applicant,
free-form incoming payload, HTTP webhook, script or user-supplied engine identity.

## Execution, retention and pause

Scheduled activation creates one immutable occurrence and one absolute timer. Event activation
registers a future-only Workflow Outbox subscription. Sources are read back from platform events,
commands, instances and tasks; envelope payloads are ignored. Each original event/binding is unique.
Current source-instance read authority applies to both the Service and applicant. A schedule requires
actual finished Flowable timer evidence, not a wall-clock comparison.

Once eligible, one local transaction enqueues the existing BusinessStart command and binds it to the
occurrence through a retained dispatch admission. The source is event or schedule, applicant remains
the confirming Human and timeline start events are system-sourced. Current applicant execute and
Service reconcile authority are checked before enqueue and again before engine dispatch. Original
command id/key is retained; dispatch/unknown reconciliation reuse the established Runtime worker.
Atomic database associations reject orphan event/schedule starts and mismatched applicant/version/
fields/source. A public API caller still cannot use event or schedule as a start source.

Pause prevents new occurrences, timer dispatch and command enqueue; it retains pending sources and
absolute deadlines. Resume catches up exactly once. A Business start already accepted before pause
continues through its existing command; pause does not cancel it or the resulting Human tasks.
A failed/revoked accepted command stays failed and is not replaced automatically. Retry/redelivery of
an original source never creates a second command or Business instance. Restart recovers journals.

## UI, storage and verification

Use existing designer proposal/confirmation, resource plugin, and TEST deployment panels. Show exact
source/target, applicant, next/actual timer facts, original command receipt and linked instance.
Uncertain commands retain original actor/key across refresh; read original receipts without generating
a new key. Empty, denied, paused, timer pending, command pending/unknown/failed and succeeded differ.

Install additive current-local proposal tables and append-only Outbox after backup and rollback-only
SQL validation. Extend the existing instance source constraint by event/schedule with a deferred
association guard; preserve every old row. Operational rollback removes trigger composition while
retaining accepted instances and journals. Down refuses when evidence exists.

Required evidence: actual schedule and event starts, original applicant/fields, completed Human tasks
still needing people, exact source mismatch/duplicate rejection, pause/restart/resume, unknown response
recovery, normal denied-user behavior and desktop/narrow Human visual. Until these pass, triggers
remain in progress; configuration publication and unit tests alone are not runtime acceptance.
