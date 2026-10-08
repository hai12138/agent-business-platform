# Notification Channel governance — v1

Authority: CR-S6-C5-003, explicitly approved 2026-10-08. Backend metadata for TEST
local notification intent recording only. No external transport, credentials,
addresses, message templates, sender, delivery claim or automatic grants.

## Closed content and lifecycle

Configuration is exactly `{name, environment: "TEST", mode: "local_intent_only"}`.
Name is a nonblank string of at most 160 characters. Unknown fields reject. Identity,
environment, mode and Human creator owner never change. Every accepted command adds
one immutable revision, identity-only event and actor-bound receipt atomically.
Create makes revision 1; update uses optimistic expected_revision. Publish copies the
current configuration into a new revision and publishes that exact revision number.
Disable copies configuration into a new revision and permanently disables new commands.
There is no re-enable, delete, owner transfer or implicit publication.

Historical content/digest stays fixed. Historical reads and exact published reads show
current disabled state separately. PublishedChannel reports `schema_validated=true`
and `external_delivery_enabled=false`; neither creates Runtime qualification. Drafts
cannot be resolved as published versions. New drafts do not replace published search
results. Modeling uses authoritative exact Channel metadata and current Human read
rights; disabled versions retain identity/digest but are unusable for new bindings.
Other resource kinds preserve their existing exact-version behavior.

## API and authority

Base path `/v1/notification-channels`; authenticated current Human only. Five independent
Platform actions on `notification_channel`, TEST: read/create/update/publish/disable.
Collection read/create needs ALL scope. Exact reads/commands use stored ID/creator owner
and existing Data Scope semantics. No administrator/bootstrap or Manifest-right inheritance.

| Method / suffix | Body / result | Action |
| --- | --- | --- |
| GET base | `{items,next_offset}` | read, ALL then each row |
| POST base | configuration, reason, idempotency_key → ChannelReceipt, 201 | create, ALL |
| GET `/{id}` | current ChannelRecord | read |
| GET `/{id}/revisions` | revision page | read |
| GET `/{id}/revisions/{revision}` | exact ChannelRecord | read |
| POST `/{id}/revisions` | configuration, expected_revision, reason, idempotency_key | update |
| POST `/{id}/versions` | expected_revision, reason, idempotency_key | publish |
| GET `/{id}/versions/{version}` | exact PublishedChannel | read |
| POST `/{id}/availability` | expected_revision, disabled=true, reason, idempotency_key | disable |
| GET `/{id}/receipts/{operation}/{key}` | original actor's ChannelReceipt | original operation |

Reason length 1–2000; UUID identities/idempotency keys. Revision/version paths are canonical
decimal 1..1,000,000,000. Pages accept only limit 1..100 (default 50) and offset 0..10000
(default 0); unknown/duplicate query keys reject. No total exposing unauthorized resources.
Other endpoints accept no query keys. Closed body/422 errors never echo supplied values.
401 invalid authentication; 403 current denial; 404 absent record/version/actor receipt;
409 stale revision, disabled/new command or idempotency mismatch; 422 invalid input;
503 unconfigured protected service. No public execute/send route.

Current authorization is checked before receipt lookup, including replay. Key scope is
actor + operation + key; request digest includes target/operation/full closed body.
Same authorized request returns its original receipt; altered target/body returns 409.
Another actor cannot fetch it. Revocation blocks replay and receipt retrieval. Create
response loss is recovered by resubmitting the identical authorized command/key; a new
key would be a new command. No client blind retry is implied.

## Persistence and delivery

Explicit migration 0059 owns `platform_channel.channel`, `channel_revision`,
`channel_version`, `channel_receipt`, `outbox`. Current revision has a deferred exact FK;
history is immutable (including TRUNCATE denial), with RESTRICT dependencies. SQL checks
enforce closed local-intent configuration and canonical-text/content/digest agreement.
Immediate guards bind parent/revision/event/receipt/publication sources; deferred guards
require complete event/receipt/version effects. These ensure relational consistency,
not authentication of an arbitrary privileged direct-SQL caller.

The existing platform transaction/security latch serializes authorization and mutation
with revoke/disable. No decision cache or second permission engine. HTTP success waits
for commit. Outbox payload is exactly schema=`notification-channel.v1`, id, aggregate_id,
revision, operation, actor_id, trace_id. It carries no configuration or message content.

Fixed stream `notification_channels` uses existing EventDispatcher, durable Inbox and
installed local journal consumer. Operator subscription is explicit and defaults to
future_only; replay_existing is explicit. Startup never registers, replays or sends.
Delivery success here means local observation recorded, not a notification delivered.

Operational rollback stops new admission/consumption, preserving all facts and grants.
Transactional down/up is limited to owned disposable fixtures; an unknown dependent
blocks the entire down. No previous migration, version, grant or instance is rewritten.

## Acceptance boundary

Channel metadata unblocks a real authoritative Channel reference. It does not pass
Calendar, Business freeze, runtime activation, task source validation, occurrence/SLA
or notification-intent execution. Those require their own persisted evidence and current
authority. Human Web/H5/visual, real SSO/model/channel delivery and V1 remain separate.
