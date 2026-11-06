# Release Center v1

Authority: approved [CR A–D](../docs/tasks/CR-RELEASE-CENTER-COMPLETION-20261103.md).
This additive contract preserves existing TEST entry, publication and notification contracts.
Implementation status: TEST release governance and retained installation are implemented; current
runtime Web write-path verification is recorded in the local acceptance task. H5 success is pending.
PROD and external adapter execution are unavailable,
never inferred from TEST.

## Resources and routes

Prefix `/v1/release-center`; authenticated Human only. All responses are private/no-store.
Closed DTOs reject undeclared fields. UUID identifiers and bounded pagination are required.

| Method | Route | Meaning / independent authority |
| --- | --- | --- |
| GET | `/test-versions?limit=20&offset=0` | Existing configuration read + Agent version read; TEST facts |
| GET | `/records/{candidate,deployment,channel}` | Environment-scoped collection read and each stored-object read |
| GET | `/records/{kind}/{id}` | Exact stored-object read |
| GET | `/preflights/{id}` | Original report; candidate read |
| GET | `/history/{deployment,channel}/{id}` | Immutable history; current object read |
| GET | `/receipts/{operation}/{key}` | Actor-owned receipt; re-evaluate original command permissions |
| POST | `/candidates` | `agent_release/capture`, plus original configuration/version/availability read |
| POST | `/candidates/{id}/preflight` | `agent_release/preflight` |
| POST | `/candidates/{id}/promote` | `agent_release/promote` |
| POST | `/deployments/{id}/{pause,resume,disable}` | Corresponding `agent_release` action |
| POST | `/channels` | `conversation_channel_binding/create` and source Agent read |
| POST | `/channels/{id}/configuration` | `conversation_channel_binding/update` |
| POST | `/channels/{id}/verify` | `conversation_channel_binding/verify` |
| POST | `/channels/{id}/bind` | Channel update + exact target deployment read |
| POST | `/channels/{id}/rollback` | Channel update + exact target deployment rollback |

Collection scope is an independent grant; item filtering precedes visible pagination. `limit` is
1–100, offset 0–10000. Counts are **visible-page** counts, never global totals. The scan limit returns
an explicit error. Missing sources/failed reads are not empty success. Existing TEST enabled state
is a recorded availability state, not a full health metric. Source payloads contain no model inputs,
private test conversations or credentials.

## Commands and results

Every command requires `idempotency_key`, nonblank `reason` (max 2000), `confirmed=true`.
No command accepts an actor, authority decision, passed flag, state or arbitrary result.

- Capture: `configuration_id`, expected configuration/availability revision, target environment.
  Server captures the exact version, source configuration and enabled availability revision.
- Preflight: common command only. Result retains each Query/Action's execution evidence, current
  exact extra-knowledge/source checks under the command Human, and model binding/test-evidence
  digest checks. These checks perform no provider call. The aggregate TEST availability check
  additionally validates existing dependencies; no check claims every Agent intent or external
  channel has been exercised. Publish/resume/bind repeat these checks under the current Human;
  ordinary new-entry checks use the entering Human, never the historical deployer's grants.
- Promote: original `preflight_id`. Both original and fresh checks must pass for the same candidate
  digest. Creates an active, **unrouted** deployment; it does not automatically move an entry.
- Lifecycle: `expected_revision`; disabled is terminal. Resume rechecks current dependencies;
  pause/disable remain usable when dependencies are unavailable.
- Channel create/update: typed configuration; update also includes expected revision and enabled.
  Kind, Agent and environment cannot change. Configuration edits invalidate verification.
- Verify: expected revision. Web/H5 uses the shared TEST entry graph. External adapters currently
  report an unmet adapter check; saving references alone never means connected or verified.
- Bind/rollback: expected channel revision, exact deployment ID and expected deployment revision.
  Rollback target must occur in the same channel's retained history. Current target and source
  validation is mandatory. Audience must be a subset of the pinned TEST audience.

Receipt includes actor, operation, key, canonical request SHA-256, resource/revision/result IDs,
trace, time and required authority targets. Canonical request is recursively sorted compact UTF-8
JSON `{operation,id,body}` after closed DTO normalization. Same actor/operation/key with changed
body is 409; identical repeat returns the original receipt and never reapplies an old route switch.
Domain mutation, revision, receipt and identity-only Outbox commit in one serialized transaction.
The browser persists only pending request identity/hash, never credentials, full reason or form.
Unknown response/receipt 404 keeps a read-only pending lock. No automatic new-key retry.

## State and compatibility

A stable channel is unique by Agent/environment/kind. New Web/H5 conversations require the bound,
active deployment, verified current channel, exact configuration and original runtime authorization.
Disabled/unbound saved channels block new entry for that Agent/channel. An absent governance
binding preserves legacy TEST entry. Discovery filters non-current configurations. Existing
conversations and already accepted commands retain their original configuration and permissions;
replayed create commands recover their original conversation before applying new-entry admission.
No historical instance, business result, TEST availability or Agent snapshot is rewritten.

`PROD` is a distinct governance target, but the current runtime graph remains TEST-only. Its
`environment_runtime` check fails for PROD. No environment relabeling, PROD route takeover or
production execution is implemented by v1. A future bridge must span entry, workflow and action
execution under real environment authority before this check can pass.

Channel configuration variants: Web/H5; WeCom corporation/application and three credential
references; Feishu application and three credential references; API Service Identity, credential
reference and bounded request rate. These are UUID references, not secret values. External identity
mapping, network verification and receive/send adapters are still required for external routing.
API Service Identity cannot enter the Human-only shared entry graph.

## Current-route Conversation opening — L08 local continuation

`POST /v1/release-center/conversations` accepts the closed `RoutedConversationRequest`:
`agent_id`, `channel` (`web`/`h5`), `title`, `idempotency_key`, and optional
`fallback_configuration_id`. The server resolves the currently bound TEST deployment and exact
configuration inside the ordinary Conversation transaction. A stale Portal selection cannot choose
an obsolete bound version. A saved disabled, paused or unavailable route cannot fall back to a
legacy configuration. The fallback is only for existing TEST entries without a release binding,
and still requires matching Agent identity and full current entry authorization.

The original owner/key is resolved before new-admission checks. A matching Agent/channel/title
returns the original ordinary Conversation even after routing switches or pauses; a changed semantic
request conflicts. The fallback configuration is a selection hint, not part of routed retry identity.
`GET /v1/release-center/conversation-receipts/{key}` is a read-only original-request recovery.
Both endpoints recheck current Human and original entry/knowledge authority. They do not require
release management permissions, accept a Service as Human, send messages, execute models or confirm
Business actions. Subsequent turns, attachments, forms, confirmations and task execution use
the existing Conversation APIs and retained immutable source chain.

The Portal persists only owner/Agent/channel/key before submitting. An unknown response locks new
opens for that owner/channel and exposes a read-only recovery action, including after refresh.
404 remains unresolved; it is not proof that no create committed. Account/channel changes cannot
reuse another pending request. No new schema, grants, production bridge or external adapter is
introduced by this increment; those L08 items remain explicitly outstanding.

## Storage and activation

[Exact additive SQL proposal](../docs/proposals/release-center-v1.up.sql) creates eight tables in
`platform_release`, with restrictive references, immutable history, append-only receipts and
Outbox, deferred effect/receipt consistency and compare-and-swap heads. It does not install itself,
register a reused migration number, create grants, activate subscriptions or update existing rows.
Retained installation follows the CR's separate exact execution review. The source reader needs
no new schema; governance activation is explicit and requires the same authenticated TEST graph.
Operational rollback disables composition and restores compatible code; retained facts remain.

## Evidence

Pure state/HTTP and typed-client tests cover lifecycle, replay, conflict, current authorization,
unknown response recovery, environment blocking and source preservation. This is not retained
PostgreSQL, browser, external channel or production acceptance; those results are recorded separately.


The Web client interprets only finite release-center 409 codes as specific conflict explanations;
unknown or malformed response content retains a generic status error. Client copy does not change
server authority, state or replay semantics. Actual retained verification is recorded in
[the current-service task](../docs/tasks/RELEASE-CENTER-LOCAL-ACCEPTANCE-20261104.md).
