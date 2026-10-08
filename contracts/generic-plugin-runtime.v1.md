# Generic Plugin Runtime v1

Authority: CR-S6-C5-001 A1+A2+A3, explicitly approved 2026-10-08. TEST-only initial
governance scope in this checkpoint. This contract does not qualify Calendar, send
notifications, invoke models, grant permissions or change Blueprint v1-v4 wire/hashes.

## Manifest governance

`ManifestConfiguration` is closed: `name` (1–160), `mechanism` (`sla`, `calendar`,
`trigger`, `notification`), `environment: TEST`, `parameters` (at most 50 unique named
closed specifications), `dependencies` (at most 50 unique kind/UUID/exact-version
references), `timer_semantics` (`elapsed`, `working_time`, `none`),
`pause_policy: retain_absolute_due_date`, `interrupting: false`.
Parameters are finite boolean/integer/text/resource-reference values; names are bounded
ASCII identifiers, text/integer bounds are explicit. No nested arbitrary object schema,
script, expression, code upload, secret value or executable endpoint exists.

Every accepted create/update/publish/disable advances the aggregate revision once.
Revision-bound publication clones the selected configuration into a new immutable journal
revision; that accepted revision is also the published version identifier. Configuration
digests remain identical across publication/disable. Draft revisions are immutable.
Publishing validates the manifest schema; runtime qualification is
reported separately and cannot be inferred from Published. Disabled availability is
current and applies to every historical version, without deleting versions.

Closed routes:

| Route | Operation / authority |
| --- | --- |
| GET/POST `/v1/plugin-manifests` | bounded page / create; independent Platform Human read/create |
| GET `/{id}` | current revision/availability, current read |
| GET `/{id}/revisions` and `/{id}/revisions/{revision}` | bounded history / exact revision, current read |
| POST `/{id}/revisions` | configuration + reason + expected_revision + idempotency_key, independent update |
| POST `/{id}/versions` | expected_revision + reason + idempotency_key, independent publish |
| GET `/{id}/versions/{version}` | immutable exact version plus current availability/qualification, independent read |
| POST `/{id}/availability` | disabled:true + expected_revision + reason + idempotency_key, independent disable |
| GET `/{id}/receipts/{operation}/{key}` | actor-bound command receipt; current original-operation authority |

Create also requires a caller key; actors/traces are server-derived. The stable Human
creator remains the resource owner across revisions. Collection read/create require
installation-wide TEST authority; resource-scoped read uses the exact GET/history routes.
Idempotency keys are scoped to actor + operation and bind the target and canonical body.
Reusing a key with
another canonical request returns 409; same-request replay returns its durable original
receipt after current authorization. Update/disable use CAS, create and publication
never accept duplicate identities or mutable latest. Disabled drafts cannot be revised
or published. Query parameters are closed and single-valued; page limit 1–100/offset
0–10000, revision/version canonical positive integers. Input rejection never echoes data.

## Business opt-in authoring and deferred execution

The independent [Blueprint v5 authoring contract](business-modeling.v5.md) provides
closed Business-owned `plugin_runtime` declarations through the existing Human
proposal/confirmation path. Old v1-v4 reject this field and retain exact serialization.
Draft bindings pin manifest revision, Service Identity, optional node/Calendar/channel
and typed exact parameter references. Qualified Calendar rule/tzdata, Manifest parameter
matching and governed worker admission remain required before dependent freeze/execution.
Unresolved draft metadata is never execution authorization or a grant.

Calendar qualification requires immutable rule/data, supported IANA timezone/DST and
holiday matrix plus a real qualification owner. No positive Calendar issuer is installed
at this checkpoint. Every v5 has mandatory `plugin_runtime/qualification` MissingDependency
and cannot freeze/compile; successful catalog lookup cannot issue qualification.
No activation, occurrence command or notification endpoint is installed; dependent
freeze/activate/dispatch must deny until qualification passes.
Full C5 remains incomplete until the approved real runtime/calendar/two-Business matrix
passes. The platform does not implement a scheduler/cron parser/calendar rule engine.

Runtime reads/activate require exact stored Business/version/deployment/TEST context and
independent `plugin_runtime` actions. Occurrence suspend/resume/reconcile is revision/key
bound; current original Instance/Task authority intersects. Worker dispatch uses an
existing governed Service Identity and rechecks current permission, qualification,
availability and egress. No caller engine ID/address or raw external event is accepted.
Only existing public Workflow adapter seams may perform engine operations. Unknown
write outcomes must be reconciled by exact markers before retry.

Future notification states permitted by the approved runtime package are local
`queued`/`blocked` intents with exact Instance/Task/channel references. There is no external sender and no delivered
claim. `notification_intent/read` intersects original Instance/Task read authority.

## Persistence, delivery and rollback

0058 owns `platform_plugins`: manifest aggregate/revisions/published versions, immutable
command receipts and identity-only Outbox. Current state and immutable history are
separate. Parent identities, configuration digests and event/receipt/version relationships
are guarded; an atomic operation commits all its records or none. UPDATE/DELETE/TRUNCATE
of history is rejected. Execution envelopes, occurrences, intents and their adapters
remain deferred to the qualified runtime slice; 0058 does not create them.

The new `plugins` event stream reuses installed PostgreSQL Outbox/Inbox/local delivery;
consumer delivery is distinct from notification delivery. No automatic subscription or
worker grant is created. Operational rollback removes new Manifest admission/routing and
any explicitly
registered future-only subscription from composition, retaining versions/receipts/events.
There is no activation/worker in this checkpoint. Restrictive down is only for newly owned
disposable test resources; unknown dependents refuse it atomically. Existing engine and
platform snapshots/grants/instances are not migrated or rewritten.
