# Local notifications v2 — current TEST execution

Approved by LOCAL-SYSTEM-COMPLETION-PLAN-20261104 L05. This extends the existing
`generic-plugin-runtime.v1.md` notification profile with actual platform inbox delivery,
explicit activation, pause/resume and read evidence. Existing immutable Business versions,
0060 source guards and notification-channel `local_intent_only` remain unchanged.
No external channel send or model request occurs.

## Configuration and activation

The existing deterministic `set_plugin_runtime` proposal/confirmation creates Blueprint v5
in the same Business. Each notification names an existing Human task node, exact published
notification manifest and channel, an enabled exact Service Identity, `event=task.completed`
and `recipient=applicant|completing_actor`. No inferred role or privilege is created.
The installed adapter is the existing `task-completed-local-notification.v1` profile.
Calendar/SLA/event/schedule profiles remain separate work until implemented and verified.

`GET /v1/workflow-deployments/{id}/notifications` requires current Business `plugin_runtime/read`
and returns the exact deployment/version/snapshot/configuration digest, optional activation
and latest control, plus at most 50 recent occurrences. `POST /v1/businesses/{id}/notification-activations`
uses ActivateNotificationRuntime, requires `plugin_runtime/activate`, validates the immutable
snapshot and currently available dependencies, and requires a completed TEST deployment.
One activation is retained per deployment. One future-only Workflow subscription is registered
per distinct declared Service Identity in that same transaction; historical events are skipped.
Activation, initial enabled control, every subscription link and activation/control Outbox are atomic.

The installed composition is explicitly selected with `notification_runtime_enabled=True`.
It requires the same authenticated TEST database/workflow graph. It wires modeling readiness,
RuntimeService, workflow dispatch, candidate Action start and Agent confirmed start to the same
notification admission. Default composition remains unchanged. Start requires current activation;
deployment validates dependencies before activation exists. Already running Human tasks may finish
while notifications are paused; pausing stops the notification consumer, not the business workflow.

## Delivery and lifecycle

`POST /v1/notification-activations/{id}/control` accepts expected_revision, enabled, reason and
idempotency_key. Independent existing `plugin_runtime/suspend|resume` authority applies.
Controls are append-only, alternate enabled state with exact revision CAS, and retain prior history.
Resume revalidates exact dependencies and recovers any dead original local deliveries; it never
changes their event IDs or repeats an external effect. Pending events remain ordered in the existing
Outbox/Inbox delivery mechanism. Retry and receipt semantics come from EventDispatcher.
A restarted worker reads existing subscriptions and does not register or replay them again.

The consumer reloads the original platform Workflow event and Outbox by ID, ignoring untrusted
message payload fields. Only a post-activation task.completed of this exact deployment/version/node
with the original succeeded Human command and causal task.action_executed qualifies. The existing
0060 SQL guard also checks the actual before/after task command, terminal revision, workflow instance,
actor, trace and outcome. Each (activation, binding, task, command) creates one occurrence and intent;
semantic duplicates and transport retries cannot create a second intent. Intent, occurrence and
runtime Outbox commit with the delivery Inbox acknowledgment or all roll back.
Current worker `plugin_runtime/reconcile` and instance read apply. Recipient current task and
instance read determine queued versus blocked; denied recipients receive no readable inbox item.

## Inbox and receipts

`GET /v1/notification-inbox?limit=20&after_id={uuid}` returns only queued intents for the current
Human that still pass `notification_intent/read`, task read and instance read. Limit is 1–50;
the UUID cursor advances even over denied items, so a filtered empty page is not necessarily the end.
GET `/v1/notification-inbox/{id}` applies the same checks. POST `/{id}/read` takes a UUID request key
and creates one immutable owner read record plus Outbox. Repeating a read returns its first record;
using an existing read key for another notification conflicts. Mark-read requires the same current
read authority; it grants no business operation. Browser recovery reads that same inbox item and
requires retained read evidence before unlocking. Notification content is projected from the fixed
business/node and original terminal event, with links to the retained instance.

GET `/v1/notification-activation-receipts/{key}` and `/v1/notification-control-receipts/{key}` are
current-actor exact-key reads that recheck the original action authority. They do not invoke commands.
The client preserves pending identity before a write, blocks another write while unknown, and recovers
through GET after refresh. 404, unavailable service or a mismatched record do not prove non-execution.
The server's current authorization applies again to every retained receipt. Responses are no-store.

Existing plugin/channel creation already has actor/key idempotency but previously required the unknown
created ID to recover. GET `/v1/plugin-manifest-creation-receipts/{key}` and
`/v1/notification-channel-creation-receipts/{key}` now expose that original create receipt after current
create authority. No new permission is introduced. The resource page offers explicit save and publish
for the installed task-completion notification profile and local inbox channel.

## Persistence and validation

Use existing 0060 unchanged (four tables) plus proposal `local_notification_controls.up.sql`
(four tables: runtime_control, runtime_subscription, notification_read, control_outbox). No migration
registry row is added. Down is allowed only for empty new tables; retained evidence prevents removal.
Current installation requires backup, rollback-only SQL validation and old-table digest comparison.
No reset, trigger bypass or source-table rewriting is allowed in current-service tests.

Local evidence and remaining work are in LOCAL-SYSTEM-L05-20261104. Schema compilation and unit tests
are not a real workflow/browser acceptance; that is recorded separately after current-service replay.


## Service identity selection and existing administration

The local L05 implementation exposes an existing Service Identity separately from Humans in the
organization Users page. GET `/v1/service-identities?limit=50&offset=0` extends the existing authorized
directory projection, using current `service_identity/read` and Service owner facts. Authorized IDs
are paged before LIMIT; disabled identities remain administratively visible. Unknown/repeated query
parameters are rejected and responses are no-store. No permission or schema is added.

Creation/lifecycle and Service business-role assignment use the existing identity/machine routes.
No external identity binding, credential, Human conversion or automatic role grant is performed.
These legacy write routes have no command receipt. Unknown writes lock subsequent writes across
refresh; the user may read and explicitly adopt a matching current resource/role relation. That
observation is labeled as current state, not proof of which request created it. The service name
is unique; selecting an existing identity does not implicitly assert original request ownership.

The existing Business-role permission editor now exposes installed `plugin_runtime` actions
(read/activate/suspend/resume/reconcile) and `notification_intent/read`, and explicit-version
`business_resource/read` with all scope for a notification Service. Every addition still fixes
TEST, one Business and one immutable version, retains all previous rules, and needs explicit
preview/save. No permission is implied by selecting a Service or publishing a manifest.


## L05 mixed SLA compatibility and exact local activation replay

The additive `local_notification_mixed_sla` proposal replaces only the activation source function:
it compares notification activation bindings with the ordered notification subset of the exact
frozen v5 snapshot. The original snapshot, deployment, version, TEST and nonempty binding checks
remain. Notifications-only activations retain identical semantics. The 0060 migration is unchanged.

The default browser recovery remains GET. An explicit “恢复原启用请求” operation is additionally
available only for a pending local notification activation. It reuses the same actor, idempotency key,
exact version, snapshot/configuration digests and original reason after re-reading that deployment.
It is one PostgreSQL transaction with actor/key and deployment uniqueness; an already accepted
activation returns its original receipt, otherwise the same intent is accepted once. It cannot
replay an engine write, resource publication, read, control or external notification. Missing receipts
do not imply rejection and never generate a new key. Current action authority and dependencies are
rechecked. This explicit idempotent replay repairs a retained local activation after a transaction
failure without replacing the user's original request or creating a duplicate subscription.

## 原生节点通知来源（R7）

除插件收件箱 `/v1/notification-inbox` 外，新增原生来源：`GET /v1/node-notifications?limit=`（仅本人，返回
`{items:[{id,instance_id,task_id,business_name,node_name,message,created_at,read_at}], unread}`）与
`POST /v1/node-notifications/{id}/read`（仅本人已读）。界面在同一铃铛中合并两种来源，未读数相加。
表 `platform_runtime.node_notifications`（迁移 0104）。
